# -*- coding: utf-8 -*-
"""重写 4 条 policy 续写：避免与《规范》原文近似照抄（原文是公开条文，照抄等于泄漏）。

幂等：可反复运行，按 anchor_id 整条替换 continuation。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "raw" / "ai" / "manual" / "deepseek-flash.jsonl"
POOL = ROOT / "out" / "human_pool.jsonl"

NEW = {
    # 11号令 第十八条（整改机制）→ 写执行层面的考核、督办、销号
    "H01491": "整改结果应当纳入被审计单位领导班子年度考核评价。对整改不力、屡审屡犯的，"
              "内部审计机构可以提请本单位党组织约谈其主要负责人，情节严重的按规定移送责任追究。"
              "内部审计机构应当对整改事项实行清单管理，逐项跟踪检查并销号销账，"
              "整改情况定期向党组织、董事会报告，并作为下一年度审计计划编制的参考依据。",
    # 11号令 第六条（领导体制）→ 写人员配备与胜任能力，不重复条文
    "H01485": "单位应当根据业务规模、风险状况和审计任务需要，合理配备内部审计人员，"
              "并保障其参加专业培训和后续教育的必要时间。内部审计人员应当具备与其从事审计工作"
              "相适应的专业胜任能力，实行持证上岗，关键岗位人员按规定定期轮岗，"
              "确保内部审计队伍的稳定性和专业性。",
    # 内控规范 第三十二至三十三条 → 写结合实际的执行要点
    "H01474": "结合本单位实际，还应当对重大资产处置实行集体决策和审批留痕，"
              "定期开展账实核对并形成盘点报告；预算执行中应当建立月度分析和偏差纠正机制，"
              "对超预算事项实行专项审批，并将预算执行结果作为绩效考核的重要依据。",
    # 内控规范 第十二至十三条 → 写权责边界与缺陷管理
    "H01462": "结合本单位实际，应当进一步厘清股东（大）会、董事会、监事会和经理层在内部控制中的"
              "权责边界，建立重大事项报告和决策留痕制度。对内部控制缺陷实行分级管理，"
              "由责任部门限期整改并纳入考核，内部审计机构负责跟踪验证整改效果，"
              "同时明确内部控制评价与内部控制审计的责任分工，避免交叉重复，"
              "并将评价结果作为完善内部控制制度的重要依据。",
}

NOTE = "本会话生成；无API key，采样参数为会话默认；policy 条改为执行层表述以避免照抄公开条文"


def main() -> int:
    humans = {}
    for ln in POOL.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            humans[r["id"]] = r
    recs = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    for r in recs:
        if r["anchor_id"] in NEW:
            r["continuation"] = NEW[r["anchor_id"]]
            r["note"] = NOTE
            h = humans[r["anchor_id"]]
            full = len(h["prefix"]) + len(r["continuation"])
            print(f"{r['anchor_id']} H={h['chars']} A={full} "
                  f"dev={abs(full - h['chars']) / h['chars']:.3f}")
    SRC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                   encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
