# -*- coding: utf-8 -*-
"""采集公开制度类文本（内审规定、内部控制规范等）→ raw/human/txt/。

这些是真实人类起草、公开发布的规范性文件，用于 policy 领域的人写样本。
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
TXT_DIR = ROOT / "raw" / "human" / "txt"
MANIFEST = ROOT / "raw" / "human" / "manifest.jsonl"

UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# (doc_id, 标题, URL, 领域, 备注)
URLS = [
    ("policy_11hao", "审计署关于内部审计工作的规定（审计署令第11号）",
     "https://www.gov.cn/gongbao/content/2018/content_5288830.htm", "policy",
     "国务院公报2018年第13号"),
    ("policy_nkzj", "企业内部控制基本规范（财会〔2008〕7号）",
     "https://fgk.mof.gov.cn/ui/src/views/law_html/64453.html", "policy",
     "财政部财政法规库"),
    ("policy_11hao_b", "审计署关于内部审计工作的规定（审计署令第11号）",
     "https://www.gov.cn/zhengce/2018-01/12/content_5712794.htm", "policy",
     "中国政府网政策库"),
    ("policy_11hao_c", "审计署关于内部审计工作的规定（审计署令第11号）",
     "http://jinanaudit.jinan.gov.cn/col31374/art/2025/art_31374_4782931.html", "policy",
     "济南市审计局转载"),
    ("policy_nkzj2", "企业内部控制基本规范（财会〔2008〕7号）",
     "https://policy.mofcom.gov.cn/claw/clawContent.shtml?id=319", "policy",
     "商务部政策库（备份源）"),
]

NOISE = [
    r"责任编辑", r"打印本页", r"关闭窗口", r"分享到", r"扫一扫",
    r"网站地图", r"版权所有", r"京ICP", r"主办单位", r"技术支持",
    r"^(上一篇|下一篇)", r"当前位置",
]


def extract(html: str) -> str:
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "nav", "header", "footer"]):
        tag.decompose()
    body = ""
    for sel in ["#UCAP-CONTENT", ".pages_content", "#content_body", ".content",
                "#zoom", ".TRS_Editor", "div.article", "article", "#detail"]:
        node = soup.select_one(sel)
        if node and len(node.get_text(strip=True)) > 500:
            body = node.get_text("\n", strip=True)
            break
    if not body:
        body = soup.get_text("\n", strip=True)
    lines = []
    for ln in body.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if any(re.search(p, ln) for p in NOISE):
            continue
        lines.append(ln)
    return "\n".join(lines)


def main() -> int:
    TXT_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    if MANIFEST.exists():
        for ln in MANIFEST.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                manifest.append(json.loads(ln))
    known = {m["doc_id"] for m in manifest}

    for doc_id, title, url, domain, note in URLS:
        if doc_id in known:
            print("skip (already)", doc_id)
            continue
        try:
            r = requests.get(url, timeout=30, headers=UA)
            r.encoding = r.apparent_encoding or "utf-8"
            if r.status_code != 200:
                print("!", doc_id, r.status_code)
                continue
            text = extract(r.text)
            if len(text) < 500:
                print("!", doc_id, "too short", len(text))
                continue
            (TXT_DIR / f"{doc_id}.txt").write_text(text, encoding="utf-8")
            manifest.append({
                "doc_id": doc_id, "column": "制度规范", "title": title, "url": url,
                "chars": len(text), "pdfs": [], "domain_hint": domain, "note": note,
                "sha256": hashlib.sha256(text.encode()).hexdigest()[:16],
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })
            print(f"+ {doc_id} {len(text)}字 {title}")
        except Exception as e:  # noqa: BLE001
            print("!", doc_id, type(e).__name__, str(e)[:100])
        time.sleep(1.0)

    with MANIFEST.open("w", encoding="utf-8") as f:
        for row in manifest:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("manifest rows:", len(manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
