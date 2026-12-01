# -*- coding: utf-8 -*-
"""诊断：逐对打印长度偏差与相似度，定位被闸门挡下的配对。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config                      # noqa: E402
from textutil import jaccard, ngrams  # noqa: E402

OUT = config.OUT


def main() -> int:
    humans = {json.loads(l)["id"]: json.loads(l)
              for l in (OUT / "human_pool.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()}
    ais = [json.loads(l) for l in (OUT / "ai_pool.jsonl").read_text(encoding="utf-8").splitlines()
           if l.strip()]
    for a in ais:
        h = humans.get(a["anchor_id"])
        if not h:
            print("NO H", a["anchor_id"])
            continue
        dev = abs(len(a["text"]) - len(h["text"])) / len(h["text"])
        sim = jaccard(ngrams(a["text"]), ngrams(h["text"]))
        flag = []
        if dev > config.LEN_TOL_STRICT:
            flag.append("LEN")
        if sim >= 0.60:
            flag.append("SIM")
        print(f"{a['anchor_id']} {h['domain']:<8} H={len(h['text']):>3} A={len(a['text']):>3} "
              f"dev={dev:.3f} sim={sim:.2f} {' '.join(flag)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
