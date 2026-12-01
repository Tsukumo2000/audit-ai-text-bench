# -*- coding: utf-8 -*-
"""人工抽看：按领域随机打印若干条，用于质检。

用法：python inspect_pool.py [finding report ...] [--n 2]
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

POOL = Path(__file__).resolve().parent.parent / "out" / "human_pool.jsonl"


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n = 2
    for a in sys.argv[1:]:
        if a.startswith("--n="):
            n = int(a.split("=")[1])
    rows = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]
    print("total:", len(rows), Counter(r["domain"] for r in rows))
    random.seed(11)
    domains = args or ["finding", "report", "summary", "policy"]
    for dom in domains:
        sub = [r for r in rows if r["domain"] == dom]
        print("\n" + "#" * 10, dom, len(sub))
        for r in random.sample(sub, min(n, len(sub))):
            print(f"[{r['id']} {r['doc_id']} {r['chars']}字]")
            print(r["text"])
            print("-" * 40)
    return 0


if __name__ == "__main__":
    sys.exit(main())
