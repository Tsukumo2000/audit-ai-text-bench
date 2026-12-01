# -*- coding: utf-8 -*-
"""配对与平衡：human_pool + ai_pool → bench.jsonl

规则：
  * 只收「同一锚点」的 H/A 对（同前缀续写，起点完全一致）；
  * 每对长度偏差 ≤ LEN_TOL；
  * 全库跨条近似重复检测（13-gram Jaccard）；
  * 按领域配额裁剪，严格 1:1。
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter
from pathlib import Path

import config
from textutil import jaccard, ngrams, sha16

POOL = config.OUT / "human_pool.jsonl"
AI_POOL = config.OUT / "ai_pool.jsonl"
BENCH = config.ROOT / "bench.jsonl"
STATS = config.OUT / "bench_stats.json"

DUP_TH = 0.75          # 跨样本近似重复阈值
PAIR_DUP_TH = 0.60     # 同一对内部 H/A 相似度上限（过高说明 AI 只是在抄人写原文）


def load(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default="demo", choices=["demo", "full", "all"])
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    humans = {r["id"]: r for r in load(POOL)}
    ais = load(AI_POOL)
    plan = {"demo": config.DOMAIN_PLAN_DEMO, "full": config.DOMAIN_PLAN}.get(args.plan, None)

    pairs = []
    for a in ais:
        h = humans.get(a.get("anchor_id", ""))
        if not h or a.get("reject"):
            continue
        if h["domain"] != a["domain"]:
            continue
        dev = abs(len(a["text"]) - len(h["text"])) / len(h["text"])
        if dev > config.LEN_TOL_STRICT:
            continue
        if jaccard(ngrams(a["text"]), ngrams(h["text"])) >= PAIR_DUP_TH:
            continue
        pairs.append({"h": h, "a": a, "dev": dev})

    # 配额裁剪：长度偏差小的优先
    pairs.sort(key=lambda p: (p["h"]["domain"], p["dev"], p["h"]["id"]))
    if plan:
        kept, cnt = [], Counter()
        for p in pairs:
            d = p["h"]["domain"]
            if cnt[d] < plan.get(d, 0) // 2:
                kept.append(p)
                cnt[d] += 1
        pairs = kept

    # 全局去重
    uniq, grams, dropped = [], [], []
    for p in pairs:
        gh, ga = ngrams(p["h"]["text"]), ngrams(p["a"]["text"])
        hit = next((j for j, g in enumerate(grams)
                    if max(jaccard(gh, g), jaccard(ga, g)) >= DUP_TH), None)
        if hit is not None:
            dropped.append((p["h"]["id"], uniq[hit]["h"]["id"]))
            continue
        grams.extend([gh, ga])
        uniq.append(p)
    pairs = uniq
    if dropped:
        print(f"跨样本近重复剔除 {len(dropped)} 对：{dropped}")

    rng = random.Random(args.seed)
    rng.shuffle(pairs)

    rows = []
    for i, p in enumerate(pairs, 1):
        h, a = p["h"], p["a"]
        pid = f"P{i:04d}"
        prefix = h["prefix"]
        rows.append({
            "id": f"S{i * 2 - 1:04d}", "pair_id": pid,
            "text": h["text"], "label": 0, "domain": h["domain"],
            "source": "human", "question": prefix, "model_version": "",
            "params": {},
            "origin": f"{h['title']}｜{(h['section'] or '正文')[:30]}｜{h['url']}",
        })
        rows.append({
            "id": f"S{i * 2:04d}", "pair_id": pid,
            "text": a["text"], "label": 1, "domain": h["domain"],
            "source": a["source"], "question": prefix,
            "model_version": a["model_version"],
            "params": {
                "temperature": a.get("temperature"),
                "mode": a.get("mode", "prefix_continuation"),
                "sampling": "session-default" if a.get("temperature") is None else "explicit",
                "prompt_version": "v1",
            },
            "origin": f"同前缀续写｜锚点 {h['id']}｜{a.get('origin', 'gen_ai.py')}",
        })

    with BENCH.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    stats = {
        "samples": len(rows),
        "pairs": len(rows) // 2,
        "by_label": dict(Counter(r["label"] for r in rows)),
        "by_domain": {d: dict(Counter(r["label"] for r in rows if r["domain"] == d))
                      for d in sorted({r["domain"] for r in rows})},
        "by_source": dict(Counter(r["source"] for r in rows)),
        "len_mean_h": round(sum(len(r["text"]) for r in rows if r["label"] == 0)
                            / max(1, len(rows) // 2), 1),
        "len_mean_a": round(sum(len(r["text"]) for r in rows if r["label"] == 1)
                            / max(1, len(rows) // 2), 1),
    }
    STATS.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    print(f"-> {BENCH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
