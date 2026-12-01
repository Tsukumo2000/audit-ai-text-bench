# -*- coding: utf-8 -*-
"""公开语料采集：审计署「公告报告」「法律法规」栏目。

产出：
  raw/human/pdf/<doc_id>.pdf      原始 PDF
  raw/human/txt/<doc_id>.txt      抽取后的纯文本（UTF-8）
  raw/human/manifest.jsonl        每篇一行：doc_id/title/url/date/chars/sha256
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
from pathlib import Path

import requests
import fitz  # PyMuPDF
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
PDF_DIR = ROOT / "raw" / "human" / "pdf"
TXT_DIR = ROOT / "raw" / "human" / "txt"
MANIFEST = ROOT / "raw" / "human" / "manifest.jsonl"

BASE = "https://www.audit.gov.cn"
UA = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

COLUMNS = [
    ("n5/n25", "审计署公告及解读"),
    ("n5/n26", "审计署报告及解读"),
    ("n6/n36", "法律法规"),
]

NOISE_PATTERNS = [
    r"^【?(关闭|打印|返回|字号)[^】]*】?$",
    r"^【(大|中|小)】$",
    r"版权信息",
    r"主办单位：中华人民共和国审计署",
    r"京ICP备",
    r"京公网安备",
    r"网站标识码",
    r"审计署微信公众号",
    r"审计署头条号",
    r"审计署强国号",
    r"^简体$", r"^繁体$", r"^英文$", r"^网站地图$", r"^无障碍浏览$",
]


def session() -> requests.Session:
    s = requests.Session()
    s.headers.update(UA)
    return s


def get(s: requests.Session, url: str, tries: int = 3) -> requests.Response:
    last = None
    for i in range(tries):
        try:
            r = s.get(url, timeout=30)
            r.encoding = r.apparent_encoding or "utf-8"
            if r.status_code == 200:
                return r
            last = RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"fetch failed {url}: {last}")


def list_details(s: requests.Session, column: str) -> list[str]:
    """栏目列表页 → 详情页 URL（尝试 index_1..index_4 翻页）。"""
    found: list[str] = []
    pages = [f"{BASE}/{column}/index.html"]
    pages += [f"{BASE}/{column}/index_{i}.html" for i in range(1, 5)]
    for p in pages:
        try:
            r = get(s, p)
        except Exception:  # noqa: BLE001
            continue
        for m in re.findall(r'href="\.\./\.\./n\d+/n\d+/c\d+/content\.html"', r.text):
            href = m.split('"')[1]
            url = BASE + "/" + href.replace("../../", "")
            if url not in found:
                found.append(url)
        time.sleep(0.6)
    return found


def clean_inline(html: str) -> tuple[str, str]:
    """详情页 → (标题, 正文文本)。"""
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    title = ""
    h = soup.find(["h1", "h2"], class_=re.compile("title")) or soup.find("h1")
    if h:
        title = h.get_text(strip=True)
    if not title and soup.title:
        title = re.sub(r"_审计署网站$", "", soup.title.get_text(strip=True))
    body = ""
    for sel in ["#zoom", ".TRS_Editor", "#content", ".content", "div.article"]:
        node = soup.select_one(sel)
        if node and len(node.get_text(strip=True)) > 200:
            body = node.get_text("\n", strip=True)
            break
    lines = [ln.strip() for ln in body.split("\n")]
    lines = [ln for ln in lines if ln and not any(re.search(p, ln) for p in NOISE_PATTERNS)]
    return title, "\n".join(lines)


def pdf_links(html: str) -> list[str]:
    out = []
    for m in re.findall(r'href="([^"]+\.pdf)"', html, flags=re.I):
        out.append(m)
    return out


def pdf_text(path: Path) -> str:
    doc = fitz.open(path)
    chunks = []
    for page in doc:
        chunks.append(page.get_text("text"))
    doc.close()
    raw = "\n".join(chunks)
    raw = raw.replace("\u3000", " ")
    lines = []
    for ln in raw.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if re.fullmatch(r"[-—\s]{0,4}\d{1,3}[-—\s]{0,4}", ln):  # 页码
            continue
        lines.append(ln)
    return "\n".join(lines)


def main() -> int:
    for d in (PDF_DIR, TXT_DIR):
        d.mkdir(parents=True, exist_ok=True)
    s = session()
    manifest = []
    seen_ids: set[str] = set()

    for column, col_name in COLUMNS:
        details = list_details(s, column)
        print(f"[{col_name}] 详情页 {len(details)} 个", flush=True)
        for url in details:
            doc_id = re.search(r"(c\d+)/content\.html", url)
            if not doc_id:
                continue
            doc_id = doc_id.group(1)
            if doc_id in seen_ids:
                continue
            seen_ids.add(doc_id)
            try:
                r = get(s, url)
            except Exception as e:  # noqa: BLE001
                print("  ! detail", url, e, flush=True)
                continue
            title, body = clean_inline(r.text)
            links = pdf_links(r.text)
            text_parts: list[str] = []
            pdfs: list[str] = []

            if len(body) >= 300 and not links:
                text_parts.append(body)

            for pu in links:
                pu_abs = pu if pu.startswith("http") else requests.compat.urljoin(url, pu)
                try:
                    pr = s.get(pu_abs, timeout=60)
                    if pr.status_code != 200:
                        print("  ! pdf", pu_abs, pr.status_code, flush=True)
                        continue
                    p = PDF_DIR / f"{doc_id}.pdf"
                    p.write_bytes(pr.content)
                    pdfs.append(p.name)
                    text_parts.append(pdf_text(p))
                except Exception as e:  # noqa: BLE001
                    print("  ! pdf", pu_abs, type(e).__name__, str(e)[:80], flush=True)
                time.sleep(0.8)

            text = "\n".join(t for t in text_parts if t).strip()
            if len(text) < 300:
                print("  - skip (too short)", doc_id, title[:40], flush=True)
                continue
            (TXT_DIR / f"{doc_id}.txt").write_text(text, encoding="utf-8")
            manifest.append({
                "doc_id": doc_id,
                "column": col_name,
                "title": title,
                "url": url,
                "chars": len(text),
                "pdfs": pdfs,
                "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            })
            print(f"  + {doc_id} {len(text):>7}字  {title[:46]}", flush=True)
            time.sleep(0.8)

    with MANIFEST.open("w", encoding="utf-8") as f:
        for row in manifest:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"\n完成：{len(manifest)} 篇 -> {MANIFEST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
