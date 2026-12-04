# -*- coding: utf-8 -*-
"""AI 侧样本生成。

两种入口：
  A) 调模型：python gen_ai.py --provider deepseek --model deepseek-chat --plan demo
  B) 导入外部生成结果（本机无 API key 时用；每条都可追溯）：
     python gen_ai.py --import raw/ai/manual/deepseek-flash.jsonl \
         --provider deepseek --model deepseek-v4.1-flash --plan demo

产出 out/ai_pool.jsonl，字段与 human_pool 对齐，另含 prompt / raw_len / reject 等审计信息。
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

import config
from textutil import hit_patterns, ngrams, pick_prefix, sha16

POOL = config.OUT / "human_pool.jsonl"
AI_POOL = config.OUT / "ai_pool.jsonl"
AI_LOG = config.OUT / "ai_calls.jsonl"


# ------------------------------------------------------------ 选锚点
def clean_anchor(row: dict, min_cn: float = 0.75) -> bool:
    t = row["text"]
    if not (config.LEN_MIN <= len(t) <= config.LEN_MAX):
        return False
    if row["prefix_chars"] < config.PREFIX_MIN:
        return False
    if row["prefix"][-1] not in "。；！？":
        return False
    if sum(1 for c in t if "\u4e00" <= c <= "\u9fff") / len(t) < min_cn:
        return False
    # 表格碎片：分号/数字密度过高
    if t.count("；") > 8 or len(re.findall(r"\d", t)) > len(t) * 0.22:
        return False
    return True


DOMAIN_SIGNALS = {
    "finding": ("发现", "未按", "违规", "存在", "不到位", "不严", "薄弱", "问题"),
    "report": ("建议", "整改", "处理", "问责", "落实"),
    "policy": ("应当", "不得", "负责", "管理", "制度", "建立"),
    "summary": ("完成", "取得", "成效", "累计", "共", "推进"),
}


def select_anchors(pool: list[dict], plan: dict[str, int], seed: int = 2026) -> list[dict]:
    rng = random.Random(seed)
    by_domain: dict[str, list[dict]] = {}
    for domain, total in plan.items():
        need = total // 2                     # 领域内人写/AI 各一半
        cands = [r for r in pool if r["domain"] == domain and clean_anchor(r)]
        rng.shuffle(cands)
        sig = DOMAIN_SIGNALS.get(domain, ())
        cands.sort(key=lambda r: (
            -sum(1 for s in sig if s in r["text"]),   # 体裁特征词命中多者优先
            abs(r["chars"] - 230),                    # 长度居中
        ))
        by_domain[domain] = cands[:need]

    # 交错排列：每轮从各领域各取一个，保证任何前缀切片都领域均衡
    chosen: list[dict] = []
    idx = {d: 0 for d in by_domain}
    while any(idx[d] < len(by_domain[d]) for d in by_domain):
        for d in by_domain:
            if idx[d] < len(by_domain[d]):
                chosen.append(by_domain[d][idx[d]])
                idx[d] += 1
    return chosen


# ------------------------------------------------------------ 提示词
def build_prompt(anchor: dict) -> tuple[str, int]:
    prefix = anchor["prefix"]
    need = max(60, anchor["chars"] - len(prefix))
    user = config.PROMPT_PREFIX_CONT.format(n=need, prefix=prefix)
    return user, need


# ------------------------------------------------------------ 调用
def call_api(provider: str, model: str, prompt: str, need: int,
             temperature: float, timeout: int = 120) -> tuple[str, dict]:
    cfg = config.MODELS[provider]
    key = os.environ.get(cfg["key_env"], "")
    if not key:
        raise RuntimeError(f"缺少环境变量 {cfg['key_env']}")
    # 推理模型（kimi-k2.6/k3 等）思维链会占用 token 预算，
    # 需要额外预留；且它们只接受 temperature=1
    REASONING_HINTS = ("kimi-k3", "kimi-k2.6", "reasoner", "-r1", "thinking")
    is_reasoning = any(h in model.lower() for h in REASONING_HINTS)
    if is_reasoning:
        temperature = 1.0
        max_tokens = int(need * 2.2) + 2048      # 给思维链留足
    else:
        max_tokens = int(need * 2.2) + 64

    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你是一名中文公文写作助手，只输出正文。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    r = requests.post(cfg["base_url"].rstrip("/") + "/chat/completions",
                      headers={"Authorization": f"Bearer {key}",
                               "Content-Type": "application/json"},
                      json=payload, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:200]}")
    data = r.json()
    msg = data["choices"][0]["message"]
    text = msg.get("content") or ""
    # 兜底：个别实现会把思维链塞进 content，按标记切掉
    for marker in ("<|thinking|>", "思考过程：", "【思考】"):
        if marker in text:
            text = text.split(marker)[-1]
    # 若 content 为空但 finish_reason=length，说明思维链吃光了预算
    if not text.strip() and data["choices"][0].get("finish_reason") == "length":
        raise RuntimeError("思维链占满 max_tokens，content 为空")
    usage = data.get("usage", {})
    return text, usage


# ------------------------------------------------------------ 清洗与校验
def tidy(text: str) -> str:
    t = text.strip()
    t = re.sub(r"^```[a-z]*\s*|\s*```$", "", t)
    t = re.sub(r"^(续写[:：]?|以下为续写[:：]?|正文[:：]?)\s*", "", t)
    t = t.strip().strip('"“”')
    t = re.sub(r"\s+", "", t)                # 中文正文不留空格
    return t


def check(anchor: dict, full: str) -> str | None:
    text = full
    if len(text) < config.LEN_MIN or len(text) > config.LEN_MAX:
        return f"长度越界({len(text)})"
    if hit_patterns(text, config.BAD_AI_PATTERNS):
        return "命中过滤词:" + ",".join(hit_patterns(text, config.BAD_AI_PATTERNS))
    dev = abs(len(text) - anchor["chars"]) / anchor["chars"]
    if dev > config.LEN_TOL:
        return f"长度未对齐(偏差{dev:.2f})"
    return None


# ------------------------------------------------------------ 两条入口
def gen_via_api(args, anchors: list[dict]) -> int:
    cfg = config.MODELS[args.provider]
    model = args.model or cfg["model"]
    out = []
    results: dict[str, tuple[str, dict]] = {}

    def work(a: dict):
        prompt, need = build_prompt(a)
        for attempt in range(3):
            try:
                text, usage = call_api(args.provider, model, prompt, need, args.temperature)
                return a, prompt, need, text, usage, None
            except Exception as e:  # noqa: BLE001
                err = f"{type(e).__name__}: {str(e)[:160]}"
                time.sleep(2 * (attempt + 1))
        return a, prompt, need, "", {}, err

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        for a, prompt, need, raw, usage, err in ex.map(work, anchors):
            cont = tidy(raw) if raw else ""
            full = a["prefix"] + cont if cont else ""
            reason = err or (check(a, full) if cont else "空返回")
            rec = {
                "anchor_id": a["id"], "domain": a["domain"], "source": args.provider,
                "model_version": model, "temperature": args.temperature,
                "mode": "prefix_continuation", "prompt": prompt,
                "continuation": cont, "text": full, "chars": len(full),
                "usage": usage, "reject": reason, "sha16": sha16(full) if full else "",
                "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            out.append(rec)
            with AI_LOG.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(f"  {'ok ' if not reason else 'REJ'} {a['id']} {a['domain']:<8} "
                  f"{len(full):>4}字 {reason or ''}", flush=True)
    accepted = [r for r in out if not r["reject"]]
    with AI_POOL.open("a", encoding="utf-8") as f:
        for r in accepted:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"生成 {len(out)} 条，通过 {len(accepted)} 条 -> {AI_POOL}")
    return 0


def import_manual(args, anchors: list[dict]) -> int:
    """导入外部模型生成结果。记录里必须给 anchor_id + continuation。"""
    path = Path(args.import_file)
    recs = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    by_anchor = {a["id"]: a for a in anchors}
    accepted, rejected = [], []
    for r in recs:
        aid = r.get("anchor_id", "")
        a = by_anchor.get(aid)
        if a is None:
            rejected.append({**r, "reject": "锚点不在本轮选取范围"})
            continue
        cont = tidy(r.get("continuation", ""))
        full = a["prefix"] + cont
        reason = check(a, full)
        rec = {
            "anchor_id": aid, "domain": a["domain"], "source": args.provider,
            "model_version": r.get("model_version") or args.model,
            "temperature": r.get("temperature", None),
            "mode": "prefix_continuation",
            "prompt": build_prompt(a)[0],
            "continuation": cont, "text": full, "chars": len(full),
            "usage": {}, "reject": reason, "sha16": sha16(full),
            "origin": str(path), "note": r.get("note", ""),
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        }
        (accepted if not reason else rejected).append(rec)
        print(f"  {'ok ' if not reason else 'REJ'} {aid} {a['domain']:<8} {len(full):>4}字 "
              f"{reason or ''}", flush=True)
    # 幂等：同一 (锚点, 模型) 的旧记录先剔除，重跑不会堆重复
    def key(r: dict) -> tuple:
        return (r.get("anchor_id"), r.get("model_version"))

    reused: dict[tuple, dict] = {}
    if AI_POOL.exists():
        for ln in AI_POOL.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                reused[key(r)] = r
    touched = {key(r) for r in accepted} | {key(r) for r in rejected}
    keep = [r for k, r in reused.items() if k not in touched]
    with AI_POOL.open("w", encoding="utf-8") as f:
        for r in keep + accepted:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    if rejected:
        with AI_LOG.open("a", encoding="utf-8") as f:
            for r in rejected:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"导入 {len(recs)} 条，通过 {len(accepted)}，拒绝 {len(rejected)}，"
          f"库中累计 {len(keep) + len(accepted)} 条")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="deepseek", choices=list(config.MODELS))
    ap.add_argument("--model", default="")
    ap.add_argument("--plan", default="demo", choices=["demo", "full", "plan4"])
    ap.add_argument("--limit", type=int, default=0, help="只处理前 N 个锚点")
    ap.add_argument("--temperature", type=float, default=config.DEFAULT_TEMPERATURE)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--import", dest="import_file", default="")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--anchor-file", default="",
                    help="从文件读 anchor id 列表（每行一个），覆盖 --plan")
    ap.add_argument("--skip-existing", action="store_true",
                    help="跳过 ai_pool 里已有的 (provider, anchor) 组合")
    args = ap.parse_args()

    plan = {"demo": config.DOMAIN_PLAN_DEMO,
            "full": config.DOMAIN_PLAN,
            "plan4": config.DOMAIN_PLAN_4}[args.plan]
    if not POOL.exists():
        print("先跑 ingest_human.py")
        return 1
    pool = [json.loads(l) for l in POOL.read_text(encoding="utf-8").splitlines() if l.strip()]
    # 有 anchor 文件时，直接从 pool 按 id 取，不走 plan 抽样
    if getattr(args, "anchor_file", ""):
        from pathlib import Path as _Path
        _want = [x.strip() for x in _Path(args.anchor_file).read_text(encoding="utf-8").splitlines() if x.strip()]
        _by_id = {r["id"]: r for r in pool}
        anchors = [_by_id[i] for i in _want if i in _by_id and clean_anchor(_by_id[i])]
        print(f"从 anchor 文件载入 {len(anchors)} 个")
    else:
        anchors = select_anchors(pool, plan, 2026)

    if args.skip_existing and AI_POOL.exists():
        done = set()
        for line in AI_POOL.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                r = json.loads(line)
            except Exception:
                continue
            if r.get("source") == args.provider and not r.get("reject"):
                done.add(r.get("anchor_id"))
        before = len(anchors)
        anchors = [a for a in anchors if a["id"] not in done]
        print(f"跳过已生成 {before - len(anchors)} 个，剩余 {len(anchors)} 个")
    if args.limit:
        anchors = anchors[:args.limit]
    print(f"锚点 {len(anchors)} 个：" +
          json.dumps({d: sum(1 for a in anchors if a["domain"] == d) for d in plan},
                     ensure_ascii=False))

    if args.dry_run:
        for a in anchors[:3]:
            prompt, need = build_prompt(a)
            print("-" * 50)
            print(f"[{a['id']} {a['domain']} H={a['chars']}字 need={need}字]")
            print(prompt)
        return 0

    if args.import_file:
        return import_manual(args, anchors)

    missing = [p for p in config.MODELS if not os.environ.get(config.MODELS[p]["key_env"])]
    if args.provider in missing:
        print(f"没有 {config.MODELS[args.provider]['key_env']}，"
              f"可用：{[p for p in config.MODELS if p not in missing] or '无'}\n"
              f"→ 先填 key，或用 --import 导入外部生成结果。")
        return 2
    return gen_via_api(args, anchors)


if __name__ == "__main__":
    sys.exit(main())
