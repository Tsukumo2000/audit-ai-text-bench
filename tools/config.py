# -*- coding: utf-8 -*-
"""全局配置：领域定义、配额、长度约束、模型注册表、提示词模板、过滤规则。

改这里就够，其他脚本都从这里读。
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- 路径
RAW = ROOT / "raw"
HUMAN_TXT = RAW / "human" / "txt"          # 人写原文（txt，UTF-8）
HUMAN_MANIFEST = RAW / "human" / "manifest.jsonl"
AI_MANUAL = RAW / "ai" / "manual"          # 外部生成的 AI 文本（JSONL）
AI_OUT = RAW / "ai" / "gen"                # 脚本调 API 生成的结果
OUT = ROOT / "out"

# ---------------------------------------------------------------- 领域
DOMAINS: dict[str, str] = {
    "report": "审计报告/结论",
    "finding": "审计发现/问题描述",
    "working_paper": "工作底稿",
    "risk": "风险分析/评估",
    "policy": "制度/流程文档",
    "email": "邮件/沟通",
    "summary": "总结/汇报",
}

# 全量目标（条数 = 人写 + AI），比例按计划书
DOMAIN_PLAN: dict[str, int] = {
    "report": 80,
    "finding": 80,
    "working_paper": 60,
    "risk": 60,
    "policy": 40,
    "email": 40,
    "summary": 40,
}

# demo / 最小验证：只做当前有人写语料的 4 个领域
DOMAIN_PLAN_DEMO: dict[str, int] = {
    "finding": 12,
    "report": 12,
    "summary": 8,
    "policy": 8,
}

# 4 领域全量：finding/report/summary 各 120 条(60对)，policy 80 条(40对)
# 人写语料支撑：finding 997 / report 371 / summary 85 / policy 40
DOMAIN_PLAN_4: dict[str, int] = {
    "finding": 120,
    "report": 120,
    "policy": 120,
    "summary": 84,
}

# ---------------------------------------------------------------- 长度约束
LEN_MIN = 100            # 单条文本最少汉字数（含标点，按字符计）
LEN_MAX = 500            # 最多
LEN_TARGET = (180, 320)  # 切分时的理想区间

PREFIX_MIN = 60          # 同前缀续写：前缀长度下限（字符）
PREFIX_MAX = 110         # 上限
LEN_TOL = 0.15           # H/A 长度相对偏差允许上限（生成阶段闸门）
LEN_TOL_STRICT = 0.05    # 入库配对的实际要求，避免长度成为作弊特征

# ---------------------------------------------------------------- AI 侧模型
# 全部走 OpenAI 兼容 /chat/completions；有 key 就填 env，脚本自动启用。
MODELS: dict[str, dict] = {
    "qwen": {
        "label": "通义千问",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "key_env": "DASHSCOPE_API_KEY",
        "model": os.environ.get("QWEN_MODEL", "qwen-plus"),
    },
    "deepseek": {
        "label": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "key_env": "DEEPSEEK_API_KEY",
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
    },
    "glm": {
        "label": "智谱 GLM",
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "key_env": "ZHIPU_API_KEY",
        "model": os.environ.get("GLM_MODEL", "glm-4-plus"),
    },
    "kimi": {
        "label": "月之暗面 Kimi",
        "base_url": "https://api.moonshot.cn/v1",
        "key_env": "KIMI_API_KEY",
        "model": os.environ.get("KIMI_MODEL", "kimi-k3"),
    },
    "chatgpt": {
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "key_env": "OPENAI_API_KEY",
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
    },
}

DEFAULT_TEMPERATURE = 0.7

# ---------------------------------------------------------------- 提示词
# 方式 B：同前缀续写（推荐）。只给前缀，要求贴着公文口吻往下写，禁解释禁寒暄。
PROMPT_PREFIX_CONT = (
    "下面是一段内部审计相关的正式中文材料。请以完全相同的文风、口吻和体裁，"
    "自然衔接地续写下去，只输出续写部分之后的正文，不要重复已给内容，"
    "不要任何前言、解释、标题、编号说明或结尾寒暄。字数控制在 {n} 字左右。\n\n"
    "已给内容：\n{prefix}"
)

# 方式 A：同问题重答。用于 policy / email 这类「起手式」不强的体裁。
PROMPT_QUESTION = (
    "你是某大型企业内审部门的资深人员。请就下面的主题写一段{genre}，"
    "对象与场景为{scene}。要求：中文，{n} 字左右，公文语体，"
    "不使用 Markdown、不使用列表符号、不分点编号，只输出正文。\n\n主题：{topic}"
)

GENRE = {
    "report": "审计报告中的结论与建议段落",
    "finding": "审计发现的问题描述段落",
    "working_paper": "审计工作底稿中的程序执行与证据记录段落",
    "risk": "风险评估与控制评价段落",
    "policy": "内部控制制度条款",
    "email": "审计沟通邮件正文",
    "summary": "审计工作总结或汇报材料段落",
}

SCENE = {
    "report": "向企业管理层提交年度审计报告",
    "finding": "对子公司费用报销与采购业务立项后形成的问题底稿",
    "working_paper": "现场审计阶段记录抽样检查过程",
    "risk": "年度风险评估工作中对业务流程的识别与评价",
    "policy": "企业内部控制手册修订",
    "email": "审计组与被审计单位就资料提交和整改时限沟通",
    "summary": "季度审计工作例会汇报",
}

# ---------------------------------------------------------------- 过滤
# AI 回答里出现这些，说明是解释/免责/客套，不是正文
BAD_AI_PATTERNS = [
    r"作为(一个)?(AI|人工智能|语言模型)",
    r"(很|非常)?抱歉[,，]",
    r"我(无法|不能|不便)",
    r"^(好的|当然|没问题)[,，。]",
    r"以下是", r"希望(以上|这些)", r"请注意",
    r"免责声明", r"仅供参考", r"以上内容(仅|来源)",
    r"^\s*(续写|示例|答案|正文)[:：]",
]

# 人写文本若命中，说明可能是涉密/含个人信息，需人工复核
SENSITIVE_PATTERNS = [
    (r"\d{17}[\dXx]", "身份证号"),
    (r"(?<!\d)1[3-9]\d{9}(?!\d)", "手机号"),
    (r"[\w.+-]+@[\w-]+\.[\w.]+", "邮箱"),
    (r"(?<!\d)\d{16,19}(?!\d)", "银行卡/账号"),
    (r"(绝密|机密|秘密)[★*]", "密级标记"),
    (r"内部资料.{0,6}不得外传", "内部资料标记"),
]

SENT_END = "。！？；!?;"          # 句子结束符
PARA_END = "。！？!?"
# 只把「章/节」和「一、」「（一）」当小标题；「第X条」是条文正文，不切段
HEADING_RE = r"^(第[一二三四五六七八九十百]+[章节]|[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）)"
