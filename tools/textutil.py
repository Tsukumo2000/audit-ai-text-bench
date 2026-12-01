# -*- coding: utf-8 -*-
"""文本工具：清洗、断句、切段、去重指纹、敏感信息扫描。"""
from __future__ import annotations

import hashlib
import re
from typing import Iterable

from config import HEADING_RE, LEN_TARGET, PREFIX_MAX, PREFIX_MIN, SENT_END

CJK = re.compile(r"[\u4e00-\u9fff]")
NUM_CJK = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff\d])")
CJK_NUM = re.compile(r"(?<=\d)\s+(?=[\u4e00-\u9fff])")
CJK_NUM2 = re.compile(r"(?<=[\u4e00-\u9fff])\s+(?=\d)")


# ------------------------------------------------------------ 清洗
def normalize(text: str) -> str:
    """去掉 PDF 换行造成的空格、脚注、页眉页脚等噪声。"""
    t = text.replace("\u3000", " ").replace("\xa0", " ")
    lines = []
    for ln in t.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if ln.startswith("*") and len(ln) < 200:      # 脚注
            continue
        lines.append(ln)
    t = "".join(lines)                                # 中文排版：断行直接接上
    t = re.sub(r"[ \t]+", " ", t)
    t = NUM_CJK.sub("", t)
    t = CJK_NUM.sub("", t)
    t = CJK_NUM2.sub("", t)
    t = re.sub(r"\s+(?=[，。！？；：、）】」』%])", "", t)
    t = re.sub(r"(?<=[（【「『])\s+", "", t)
    t = re.sub(r"\.{3,}|…{2,}", "……", t)
    t = re.sub(r"[—－]{2,}", "——", t)
    t = re.split(r"免责声明[:：]", t)[0]          # 法规网站页脚
    t = re.split(r"本网站(不承担|对)", t)[0]
    return t.strip()


def is_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 40:
        return False
    if s[-1] in "。！？，；：":
        return False
    return bool(re.match(HEADING_RE, s))


def split_sections(text: str) -> list[tuple[str, str]]:
    """按「一、/（一）/第X章」这类小标题切成 (heading, body)。"""
    sections: list[tuple[str, str]] = []
    cur_head, buf = "", []
    for ln in text.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if is_heading(ln):
            if buf:
                sections.append((cur_head, "\n".join(buf)))
            cur_head, buf = ln, []
        else:
            buf.append(ln)
    if buf:
        sections.append((cur_head, "\n".join(buf)))
    return [(h, normalize(b)) for h, b in sections if normalize(b)]


# ------------------------------------------------------------ 断句 / 切段
def split_sentences(text: str) -> list[str]:
    out, buf = [], ""
    for ch in text:
        buf += ch
        if ch in SENT_END:
            # 引号/括号收尾的句子把后续符号一起带上
            out.append(buf)
            buf = ""
    if buf.strip():
        out.append(buf)
    # 合并「」。""」这类被切断的引号尾巴
    merged: list[str] = []
    for s in out:
        if merged and (merged[-1].count("“") > merged[-1].count("”")):
            merged[-1] += s
        else:
            merged.append(s)
    return [s.strip() for s in merged if s.strip()]


def _hard_split(sent: str, max_len: int) -> list[str]:
    """单句超长：在逗号处切开。"""
    if len(sent) <= max_len:
        return [sent]
    parts, buf = [], ""
    for seg in re.split(r"(?<=[，、；：])", sent):
        if len(buf) + len(seg) <= max_len or not buf:
            buf += seg
        else:
            parts.append(buf)
            buf = seg
    if buf:
        parts.append(buf)
    out: list[str] = []
    for p in parts:
        while len(p) > max_len:
            out.append(p[:max_len])
            p = p[max_len:]
        if p:
            out.append(p)
    return out


def segment(text: str, lo: int = LEN_TARGET[0], hi: int = LEN_TARGET[1],
            hard_max: int = 500) -> list[str]:
    """把一段连续正文切成若干 100~500 字的语义单元。"""
    sents: list[str] = []
    for s in split_sentences(text):
        sents.extend(_hard_split(s, hard_max))
    units, buf = [], ""
    for s in sents:
        if buf and len(buf) + len(s) > hi:
            units.append(buf)
            buf = s
        else:
            buf += s
        if len(buf) >= lo and buf and buf[-1] in "。！？":
            units.append(buf)
            buf = ""
    if buf and len(buf) >= lo // 2:
        units.append(buf)
    return [u for u in units if lo <= len(u) <= hard_max]


def pick_prefix(unit: str, pmin: int = PREFIX_MIN, pmax: int = PREFIX_MAX) -> tuple[str, str]:
    """取同前缀续写的「前缀」：按句累加到 pmin~pmax。"""
    sents = split_sentences(unit)
    if not sents:
        return "", unit
    pre, rest = "", list(sents)
    while rest and len(pre) < pmin:
        pre += rest.pop(0)
    if len(pre) > pmax:                     # 首句就超长：退到标点处
        cut = max((i for i, c in enumerate(pre[:pmax]) if c in "，、；："), default=-1)
        if cut < pmin:
            cut = pmax
        rest.insert(0, pre[cut:])
        pre = pre[:cut]
    return pre, "".join(rest)


# ------------------------------------------------------------ 统计 / 指纹
def cn_ratio(text: str) -> float:
    chars = [c for c in text if not c.isspace()]
    if not chars:
        return 0.0
    return sum(1 for c in chars if CJK.match(c)) / len(chars)


def ngrams(text: str, n: int = 13) -> set[int]:
    """13-gram 指纹（中文近似重复检测的常用粒度）。"""
    t = re.sub(r"\s+", "", text)
    if len(t) < n:
        return {hash(t)} if t else set()
    return {hash(t[i:i + n]) for i in range(len(t) - n + 1)}


def jaccard(a: Iterable[int], b: Iterable[int]) -> float:
    sa, sb = set(a), set(b)
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def sha16(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def hit_patterns(text: str, patterns: list[str]) -> list[str]:
    return [p for p in patterns if re.search(p, text)]


def sensitive_hits(text: str, patterns) -> list[str]:
    return [name for pat, name in patterns if re.search(pat, text)]
