# -*- coding: utf-8 -*-
"""列出本轮锚点（含前缀与所需续写字数），用于人工核对 / 手写续写任务。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import config            # noqa: E402
from gen_ai import build_prompt, select_anchors  # noqa: E402

POOL = config.OUT / "human_pool.jsonl"


def main() -> int:
    plan = config.DOMAIN_PLAN_DEMO if (len(sys.argv) < 2 or sys.argv[1] != "full") \
        else config.DOMAIN_PLAN
    pool = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]
    anchors = select_anchors(pool, plan)
    out = []
    for a in anchors:
        _, need = build_prompt(a)
        out.append({"anchor_id": a["id"], "domain": a["domain"], "chars": a["chars"],
                    "prefix": a["prefix"], "need": need, "text": a["text"]})
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
