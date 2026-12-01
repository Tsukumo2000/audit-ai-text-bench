# -*- coding: utf-8 -*-
"""人写语料加工：清洗 → 切段 → 过滤 → 去重 → 领域标注 → human_pool.jsonl

只处理真实人类文本（公开审计公告/报告/制度）。任何「模拟人写」都不进这里。
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import config
from textutil import (cn_ratio, jaccard, ngrams, pick_prefix, segment,
                      sensitive_hits, sha16, split_sections)

OUT_POOL = config.OUT / "human_pool.jsonl"
OUT_REJECT = config.OUT / "human_rejected.jsonl"
OUT_STATS = config.OUT / "human_stats.json"

# 体裁 → 领域规则（按小标题关键词）
REPORT_KEYS = ("建议", "整改", "处理", "问责", "结论")
SUMMARY_KEYS = ("总体", "评价", "工作部署", "工作成效", "形势", "概况")

# 明显不适合当样本的体裁
SKIP_TITLE = ("答记者问",)


def doc_type(title: str) -> str:
    if "整改情况" in title:
        return "rectify"
    if "审计工作报告" in title:
        return "workreport"
    if "审计结果" in title:
        return "result"
    if "解读" in title:
        return "commentary"
    if "规定" in title or "规范" in title:
        return "policy"
    return "other"


def map_domain(dtype: str, heading: str) -> str:
    if dtype == "policy":
        return "policy"
    if dtype == "commentary":
        return "summary"
    if any(k in heading for k in SUMMARY_KEYS):
        return "summary"
    if any(k in heading for k in REPORT_KEYS):
        return "report"
    return "finding"


def strip_tables(text: str) -> str:
    """公告末尾的「问题清单」是表格抽取产物，语序已乱，直接截断。"""
    for marker in ("审计查出的主要问题", "审计发现问题清单", "问题清单如下"):
        start = 0
        while True:
            i = text.find(marker, start)
            if i < 0:
                break
            if "序号" in text[i:i + 80]:
                return text[:i]
            start = i + 1
    return text


def main() -> int:
    config.OUT.mkdir(parents=True, exist_ok=True)
    manifest = [json.loads(l) for l in
                config.HUMAN_MANIFEST.read_text(encoding="utf-8").splitlines() if l.strip()]

    pool: list[dict] = []
    rejects: list[dict] = []
    accepted_grams: list[set[int]] = []
    seq = 0

    for meta in manifest:
        doc_id = meta["doc_id"]
        title = meta.get("title", "")
        if any(k in title for k in SKIP_TITLE):
            rejects.append({"doc_id": doc_id, "title": title, "reason": "体裁不符(问答)"})
            continue
        dtype = doc_type(title) if meta.get("domain_hint") != "policy" else "policy"
        path = config.HUMAN_TXT / f"{doc_id}.txt"
        if not path.exists():
            continue
        raw = path.read_text(encoding="utf-8")
        raw = strip_tables(raw)

        for heading, body in split_sections(raw):
            domain = map_domain(dtype, heading)
            for unit in segment(body):
                reason = None
                if not (config.LEN_MIN <= len(unit) <= config.LEN_MAX):
                    reason = "长度越界"
                elif cn_ratio(unit) < 0.60:
                    reason = "中文字符占比过低"
                elif sensitive_hits(unit, config.SENSITIVE_PATTERNS):
                    reason = "命中敏感信息:" + ",".join(sensitive_hits(unit, config.SENSITIVE_PATTERNS))
                elif re.search(r"\d{4}年\d{1,2}月\d{1,2}日", unit) and len(unit) < 140:
                    reason = "公告日期型短句"
                else:
                    grams = ngrams(unit)
                    if any(jaccard(grams, g) >= 0.8 for g in accepted_grams[-4000:]):
                        reason = "近似重复"
                if reason:
                    rejects.append({"doc_id": doc_id, "reason": reason, "text": unit[:60]})
                    continue

                prefix, _ = pick_prefix(unit)
                pool.append({
                    # 内容指纹型 id：加工流程调整时不会整体漂移
                    "id": "H" + sha16(unit)[:10],
                    "domain": domain,
                    "doc_id": doc_id,
                    "doc_type": dtype,
                    "title": title,
                    "url": meta.get("url", ""),
                    "section": heading,
                    "text": unit,
                    "chars": len(unit),
                    "prefix": prefix,
                    "prefix_chars": len(prefix),
                    "sha16": sha16(unit),
                })
                accepted_grams.append(ngrams(unit))

    with OUT_POOL.open("w", encoding="utf-8") as f:
        for row in pool:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    with OUT_REJECT.open("w", encoding="utf-8") as f:
        for row in rejects:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    by_domain = Counter(r["domain"] for r in pool)
    lens = sorted(r["chars"] for r in pool)
    stats = {
        "units": len(pool),
        "rejected": len(rejects),
        "by_domain": dict(by_domain),
        "by_doc_type": dict(Counter(r["doc_type"] for r in pool)),
        "chars_min": lens[0] if lens else 0,
        "chars_p50": lens[len(lens) // 2] if lens else 0,
        "chars_max": lens[-1] if lens else 0,
        "docs_used": len({r["doc_id"] for r in pool}),
    }
    OUT_STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print("reject reasons:", Counter(r["reason"].split(":")[0] for r in rejects))
    return 0


if __name__ == "__main__":
    sys.exit(main())
