# -*- coding: utf-8 -*-
"""一次性：旧顺序 id → 新内容指纹 id 的对齐（按领域 + 长度吻合度求解，并检查唯一性）。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "raw" / "ai" / "manual" / "deepseek-flash.jsonl"
POOL = ROOT / "out" / "human_pool.jsonl"

# 旧 id → 该锚点「人写文本」的独立特征（前缀里的一段话），用作最终确认
LOCATOR = {
    "H00553": "公共资源交易平台体系不健全",
    "H00277": "所属中国国际经济技术交流中心审核把关不严",
    "H01406": "重点审计了政府和社会资本合作",
    "H00415": "合同中约定的完成时间，未按规定与招标文件保持一致",
    "H00838": "局本级已将95万元项目支出归还所属单位",
    "H00744": "未编制年度新增资产配置相关预算",
    "H00625": "引江济淮工程安徽段配套输水线路",
    "H01105": "4省加强民办学校资金账户监管",
    "H00624": "已整改问题涉及资金178.64亿元",
    "H00630": "乡村振兴重点帮扶县审计方面",
    "H01096": "28家所属单位已完成公车改革",
    "H00145": "践行以人民为中心的发展思想",
    "H00092": "审计整改总体格局进一步巩固完善",
    "H01083": "自觉运用审计工作规律性认识",
    "H00676": "财政部督促各地落实各项化债措施",
    "H00592": "围绕推进以科技创新引领新质生产力发展",
    "H01491": "第十八条单位应当建立健全审计发现问题整改机制",
    "H01485": "第六条国家机关、事业单位、社会团体",
    "H01474": "大中型企业应当设置总会计师",
    "H01462": "经理层负责组织实施股东",
}

OLD_DOMAIN = {
    "H00553": "finding", "H00277": "finding", "H01406": "finding", "H00415": "finding",
    "H00838": "finding", "H00744": "finding", "H00625": "report", "H01105": "report",
    "H00624": "report", "H00630": "report", "H01096": "report", "H00145": "report",
    "H00092": "summary", "H01083": "summary", "H00676": "summary", "H00592": "summary",
    "H01491": "policy", "H01485": "policy", "H01474": "policy", "H01462": "policy",
}


def main() -> int:
    humans = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]
    recs = [json.loads(l) for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    mapping: dict[str, str] = {}
    for rec in recs:
        old = rec["anchor_id"]
        loc = LOCATOR.get(old)
        if not loc:
            print("! 无定位串", old)
            continue
        hits = [h for h in humans if loc in h["text"]]
        if len(hits) != 1:
            print(f"! {old} 定位串命中 {len(hits)} 条，需人工处理")
            continue
        h = hits[0]
        if h["domain"] != OLD_DOMAIN[old]:
            print(f"! {old} 领域不符 {h['domain']} != {OLD_DOMAIN[old]}")
        dev = abs(len(h["prefix"]) + len(rec["continuation"]) - h["chars"]) / h["chars"]
        mapping[old] = h["id"]
        print(f"{old} -> {h['id']}  {h['domain']:<8} H={h['chars']} A={len(h['prefix']) + len(rec['continuation'])} dev={dev:.3f}")

    for rec in recs:
        if rec["anchor_id"] in mapping:
            rec["anchor_id"] = mapping[rec["anchor_id"]]
    SRC.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in recs) + "\n",
                   encoding="utf-8")
    print(f"对齐 {len(mapping)}/20 条")
    return 0


if __name__ == "__main__":
    sys.exit(main())
