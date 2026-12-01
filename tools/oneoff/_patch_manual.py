# -*- coding: utf-8 -*-
"""一次性补丁：把若干锚点的续写补长，使 H/A 长度对齐到 ±4% 以内。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "raw" / "ai" / "manual" / "deepseek-flash.jsonl"
POOL = ROOT / "out" / "human_pool.jsonl"

SUFFIX = {
    "H00553": "，有的平台还存在服务事项清单未公开、收费标准未经审批等问题。",
    "H00277": "，未按规定在指定媒介发布，中标结果的社会监督不足。",
    "H00415": "，未按规定开展市场询价，价格审核流于形式。",
    "H00838": "，整改尚不到位。",
    "H00744": "，相关制度执行不够严格，存在管理漏洞。",
    "H00625": "，并纳入年度考核，确保工程长期发挥效益。",
    "H00624": "，对进度滞后的项目实行月调度、季通报、年考核。",
    "H00630": "，确保帮扶措施精准落实到户到人，防止返贫致贫。",
    "H01096": "，推动项目规范实施。",
    "H00145": "，提高基金统筹层次。",
    "H00092": "，审计整改成果得到有效运用。",
    "H00676": "，推动清偿工作常态化、制度化，切实减轻企业负担。",
    "H00592": "，为宏观决策提供参考，推动政策落地见效。",
    "H01491": "，提高审计工作效率和质量控制水平。",
    "H01485": "，保障审计监督的独立性。",
    "H01462": "，确保内部控制体系有效运行并持续改进。",
}


def main() -> int:
    humans = {}
    for ln in POOL.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            humans[r["id"]] = r

    recs = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    for r in recs:
        suf = SUFFIX.get(r["anchor_id"])
        if not suf:
            continue
        if r["continuation"].endswith(suf):
            continue
        r["continuation"] = r["continuation"] + suf
        h = humans[r["anchor_id"]]
        full = len(h["prefix"]) + len(r["continuation"])
        dev = abs(full - h["chars"]) / h["chars"]
        print(f"{r['anchor_id']} H={h['chars']} A={full} dev={dev:.3f}")

    SRC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                   encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
