# -*- coding: utf-8 -*-
"""二次对齐：剩余 3 条按「定位串 + 长度吻合」唯一确定。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "raw" / "ai" / "manual" / "deepseek-flash.jsonl"
POOL = ROOT / "out" / "human_pool.jsonl"

LOC = {
    "H00553": ("公共资源交易平台体系不健全", "finding"),
    "H00145": ("践行以人民为中心的发展思想", "report"),
    "H00092": ("审计整改总体格局进一步巩固完善", "summary"),
}


def main() -> int:
    humans = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]
    ids = {h["id"] for h in humans}
    recs = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    n = 0
    for rec in recs:
        old = rec["anchor_id"]
        if old in ids or old not in LOC:
            continue
        loc, dom = LOC[old]
        cands = []
        for h in humans:
            if loc not in h["text"] or h["domain"] != dom:
                continue
            dev = abs(len(h["prefix"]) + len(rec["continuation"]) - h["chars"]) / h["chars"]
            cands.append((dev, h))
        cands.sort(key=lambda x: x[0])
        if not cands or cands[0][0] > 0.06:
            print(f"! {old} 无合适候选")
            continue
        if len(cands) > 1 and cands[1][0] <= 0.06:
            print(f"! {old} 仍不唯一：{[(round(d, 3), h['id']) for d, h in cands[:3]]}")
            continue
        rec["anchor_id"] = cands[0][1]["id"]
        n += 1
        print(f"{old} -> {cands[0][1]['id']} dev={cands[0][0]:.3f}")
    SRC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                   encoding="utf-8")
    print("二次对齐", n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
