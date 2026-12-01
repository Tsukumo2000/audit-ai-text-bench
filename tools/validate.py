# -*- coding: utf-8 -*-
"""交付前硬校验：字段、标签、平衡、长度、去重、中文字符、敏感信息。

用法：python validate.py [bench.jsonl]
退出码 0 = 全部通过；1 = 有硬约束不满足。
"""
from __future__ import annotations

import json
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

import config
from textutil import cn_ratio, jaccard, ngrams, sensitive_hits, sha16

REQUIRED = ["text", "label", "domain", "source", "question", "model_version", "params"]
AI_SOURCES = set(config.MODELS) - {"human"}
MAX_DUP = 0.75


class Report:
    def __init__(self) -> None:
        self.errors: list[str] = []
        self.warns: list[str] = []
        self.lines: list[str] = []

    def err(self, msg: str) -> None:
        self.errors.append(msg)

    def warn(self, msg: str) -> None:
        self.warns.append(msg)

    def say(self, msg: str = "") -> None:
        self.lines.append(msg)

    def to_md(self) -> str:
        out = ["# 校验报告", ""]
        out += [f"- 错误：{len(self.errors)}", f"- 警告：{len(self.warns)}", ""]
        out += ["## 检查明细", ""] + self.lines + [""]
        if self.errors:
            out += ["## 错误", ""] + [f"- {e}" for e in self.errors] + [""]
        if self.warns:
            out += ["## 警告", ""] + [f"- {w}" for w in self.warns] + [""]
        return "\n".join(out)


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else config.ROOT / "bench.jsonl"
    rows = []
    rep = Report()

    n_bad = 0
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as e:
            rep.err(f"第 {i} 行不是合法 JSON：{e}")
            n_bad += 1
    rep.say(f"- 文件：`{path.name}`，样本 {len(rows)} 条，解析失败 {n_bad} 行")

    # ---- 字段
    for j, r in enumerate(rows, 1):
        miss = [k for k in REQUIRED if k not in r]
        if miss:
            rep.err(f"第 {j} 条缺字段 {miss}")
            continue
        if r["label"] not in (0, 1):
            rep.err(f"第 {j} 条 label 非法：{r['label']}")
        if r["domain"] not in config.DOMAINS:
            rep.err(f"第 {j} 条 domain 未知：{r['domain']}")
        if r["label"] == 0 and r["source"] != "human":
            rep.err(f"第 {j} 条 label=0 但 source={r['source']}")
        if r["label"] == 1 and r["source"] not in AI_SOURCES:
            rep.err(f"第 {j} 条 label=1 但 source={r['source']}")
        if not r["question"]:
            rep.err(f"第 {j} 条 question 为空（需记录前缀以便追溯）")
        if r["label"] == 1:
            if not r["model_version"]:
                rep.err(f"第 {j} 条 AI 样本缺 model_version")
            if "temperature" not in (r["params"] or {}):
                rep.err(f"第 {j} 条 AI 样本 params 缺 temperature")
        else:
            if r["model_version"]:
                rep.err(f"第 {j} 条人类样本不应有 model_version")
        if not (config.LEN_MIN <= len(r["text"]) <= config.LEN_MAX):
            rep.err(f"第 {j} 条长度 {len(r['text'])} 越界 [{config.LEN_MIN},{config.LEN_MAX}]")
        cr = cn_ratio(r["text"])
        if cr < 0.6:
            rep.err(f"第 {j} 条中文字符占比仅 {cr:.2f}")
        hits = sensitive_hits(r["text"], config.SENSITIVE_PATTERNS)
        if hits:
            rep.err(f"第 {j} 条命中敏感信息 {hits}")
        bad_punct = re.findall(r"。，|，。|。。|；，|，；|：。|、。|，、", r["text"])
        if bad_punct:
            rep.err(f"第 {j} 条标点异常 {bad_punct[:3]}")

    # ---- 平衡
    by_label = Counter(r["label"] for r in rows)
    h, a = by_label[0], by_label[1]
    rep.say(f"- 人写 {h} 条 / AI {a} 条，比例 {h / max(1, len(rows)):.2%}")
    if h != a:
        rep.err(f"人写与 AI 数量不相等（{h} vs {a}），违反 50:50")
    by_dom = defaultdict(Counter)
    for r in rows:
        by_dom[r["domain"]][r["label"]] += 1
    rep.say("")
    rep.say("| 领域 | 人写 | AI | 长度中位数(人/A) |")
    rep.say("|---|---|---|---|")
    for d in sorted(by_dom):
        c = by_dom[d]
        lh = [len(r["text"]) for r in rows if r["domain"] == d and r["label"] == 0]
        la = [len(r["text"]) for r in rows if r["domain"] == d and r["label"] == 1]
        rep.say(f"| {d} | {c[0]} | {c[1]} | {int(st.median(lh)) if lh else 0}"
                f"/{int(st.median(la)) if la else 0} |")
        missing = c[0] - c[1]
        if missing:
            rep.err(f"领域 {d} 人写/AI 不平衡（差 {missing}）")

    # ---- 配对
    pairs = defaultdict(dict)
    for r in rows:
        if r.get("pair_id"):
            pairs[r["pair_id"]][r["label"]] = r
    devs = []
    for pid, p in pairs.items():
        if 0 not in p or 1 not in p:
            rep.err(f"配对 {pid} 不完整")
            continue
        hh, aa = p[0], p[1]
        if hh["domain"] != aa["domain"]:
            rep.err(f"配对 {pid} 领域不一致")
        q = hh["question"]
        if not (hh["text"].startswith(q) and aa["text"].startswith(q)):
            rep.err(f"配对 {pid} 两条文本并未共享同一前缀")
        if hh["question"] != aa["question"]:
            rep.err(f"配对 {pid} question 不一致")
        dev = abs(len(hh["text"]) - len(aa["text"])) / len(hh["text"])
        devs.append(dev)
        if dev > config.LEN_TOL_STRICT:
            rep.err(f"配对 {pid} 长度偏差 {dev:.1%} 超过 {config.LEN_TOL_STRICT:.0%}")
    if devs:
        rep.say("")
        rep.say(f"- 配对数 {len(pairs)}，长度偏差：均值 {st.mean(devs):.2%}，"
                f"最大 {max(devs):.2%}，≤3% 的占 {sum(1 for d in devs if d <= .03) / len(devs):.0%}")

    lh = [len(r["text"]) for r in rows if r["label"] == 0]
    la = [len(r["text"]) for r in rows if r["label"] == 1]
    if lh and la:
        rep.say(f"- 长度均值 人写 {st.mean(lh):.1f} / AI {st.mean(la):.1f}，"
                f"差 {abs(st.mean(lh) - st.mean(la)) / st.mean(lh):.2%}")

    # ---- 重复
    shas = Counter(sha16(r["text"]) for r in rows)
    dups = [s for s, c in shas.items() if c > 1]
    if dups:
        rep.err(f"存在 {len(dups)} 组完全重复文本")
    grams = [(r["text"][:24], ngrams(r["text"])) for r in rows]
    near = 0
    for i in range(len(grams)):
        for j in range(i + 1, len(grams)):
            if jaccard(grams[i][1], grams[j][1]) >= MAX_DUP:
                near += 1
                if near <= 5:
                    rep.err(f"近似重复：{grams[i][0]}… ↔ {grams[j][0]}…")
    rep.say(f"- 近似重复对(13-gram Jaccard≥{MAX_DUP})：{near}")

    rep.say(f"- 模型覆盖：{dict(Counter(r['source'] for r in rows))}")

    md = rep.to_md()
    (config.OUT / "validation_report.md").write_text(md, encoding="utf-8")
    print(md)
    print("\n结论：", "通过 ✅" if not rep.errors else f"未通过 ❌（{len(rep.errors)} 项）")
    return 0 if not rep.errors else 1


if __name__ == "__main__":
    sys.exit(main())
