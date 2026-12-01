# -*- coding: utf-8 -*-
"""划分 train/dev/test：按「对」划分，同一对的两条永远落在同一侧（防泄漏）。

用法：python split.py [--train 0.7] [--dev 0.15]
输出 out/split/{train,dev,test}.jsonl + out/split/split_stats.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

import config

BENCH = config.ROOT / "bench.jsonl"
OUTDIR = config.OUT / "split"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", type=float, default=0.7)
    ap.add_argument("--dev", type=float, default=0.15)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()

    rows = [json.loads(l) for l in BENCH.read_text(encoding="utf-8").splitlines() if l.strip()]
    pairs: dict[str, dict[int, dict]] = defaultdict(dict)
    for r in rows:
        pairs[r["pair_id"]][r["label"]] = r

    by_domain: dict[str, list[str]] = defaultdict(list)
    for pid, p in pairs.items():
        if 0 in p and 1 in p:
            by_domain[p[0]["domain"]].append(pid)

    rng = random.Random(args.seed)
    assign: dict[str, str] = {}
    for domain, pids in by_domain.items():
        rng.shuffle(pids)
        n = len(pids)
        n_train = max(1, int(round(n * args.train)))
        n_dev = max(1, int(round(n * args.dev))) if n >= 4 else 0
        for i, pid in enumerate(pids):
            assign[pid] = ("train" if i < n_train
                           else "dev" if i < n_train + n_dev else "test")

    OUTDIR.mkdir(parents=True, exist_ok=True)
    buckets: dict[str, list[dict]] = {"train": [], "dev": [], "test": []}
    for pid, p in pairs.items():
        if pid not in assign:
            continue
        buckets[assign[pid]].extend([p[0], p[1]])

    stats = {}
    for name, items in buckets.items():
        items.sort(key=lambda r: r["id"])
        (OUTDIR / f"{name}.jsonl").write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in items) + "\n",
            encoding="utf-8")
        stats[name] = {
            "samples": len(items),
            "pairs": len(items) // 2,
            "by_domain": dict(Counter(r["domain"] for r in items)),
            "by_label": dict(Counter(r["label"] for r in items)),
        }
    (OUTDIR / "split_stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(stats, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
