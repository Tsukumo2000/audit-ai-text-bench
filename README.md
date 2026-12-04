# 内审领域中文 AI 文本检测 Bench

> 更新：2026-12-04
> 规模：584 条 / 146 组（每组 1 条人写 + 3 条 AI）
> 来源：41 篇公开文档，5 个机构，2008-2026 九个年份，12 种体裁

---

## 一、数据结构

```json
{
  "id": "S0001",
  "pair_id": "P0001",
  "text": "待检测的中文文本",
  "label": 0,
  "domain": "report",
  "source": "human",
  "source_org": "四川省审计厅",
  "doc_year": 2024,
  "genre": "整改情况报告",
  "question": "前缀（用于追溯与续写对齐）",
  "model_version": "",
  "params": {},
  "origin": "文档标题｜URL",
  "doc_id": "rep_sc_zg_2023",
  "chars": 245,
  "ai_overlap_chars": null,
  "ai_overlap_ratio": null,
  "ai_continuation_chars": null
}
```

### 字段说明

| 字段 | 含义 |
|---|---|
| `label` | 0 = 人写，1 = AI 生成 |
| `source` | human / deepseek / qwen / kimi |
| `domain` | 业务领域：finding / report / policy / summary |
| `genre` | **题材体裁**：审计工作报告 / 整改情况报告 / 解读文章 / 内控规范 / 会计准则 / 部门规章 等 12 种 |
| `source_org` | **来源机构**：审计署 / 财政部 / 证监会 / 上海市审计局 / 四川省审计厅 / 湖南省审计厅 |
| `doc_year` | **文档年份**（从标题或正文提取） |
| `ai_overlap_chars` | **AI 文本开头与人写前缀逐字相同的字数**（仅 AI 行有值） |
| `ai_overlap_ratio` | 上述字数 ÷ AI 文本总长 |
| `ai_continuation_chars` | 纯生成部分字数 = chars − ai_overlap_chars |
| `doc_id` | 来源文档；同一文档的多条共享此值 |
| `pair_id` | 同一组内 4 条共享 |

**`domain` 与 `genre` 是两个维度：**
- `domain` 回答「这条东西在审计工作里是什么用途」
- `genre` 回答「它的文体是什么」

例：`domain=report` 的样本可能 `genre=整改情况报告`，也可能 `genre=审计工作报告`。

---

## 二、生成方式

**同前缀续写（方式 B）**

```
1. 从人写文本取 60-110 字前缀（按句末标点切齐）
2. 让模型接着往下写，要求同文风、不重复已给内容、约 N 字
3. AI 的 text = 前缀 + 模型续写
```

**AI 文本开头必定与人写一致，这是有意设计**——锁定起点，只对比续写风格差异。

**实际重合情况（实测）：**

| 模型 | 平均字数 | 与人写偏差 | 重合字数 | 重合率 | 纯生成字数 |
|---|---|---|---|---|---|
| 人写 | 240.7 | — | — | — | — |
| DeepSeek | 245.5 | +2.0% | 94 | 40% | 152 |
| Qwen | 255.6 | +6.2% | 94 | 38% | 162 |
| Kimi | 248.5 | +3.2% | 94 | 39% | 155 |

**⚠️ AI 文本约 40% 是人写原文。** 做严格评测时建议：
- 用 `ai_overlap_ratio` 过滤高重合样本
- 或只用 `ai_continuation_chars` 部分（需自行截取）

**模型与参数：**

| source | model_version | temperature |
|---|---|---|
| deepseek | deepseek-chat | 0.7 |
| qwen | qwen-plus | 0.7 |
| kimi | kimi-k3 | **1.0**（该模型只接受 1，且为推理模型） |

---

## 三、数据分布

### 总量

| | 人写 | DeepSeek | Qwen | Kimi | 合计 |
|---|---|---|---|---|---|
| finding | 28 | 28 | 28 | 28 | 112 |
| report | 42 | 42 | 42 | 42 | 168 |
| policy | 32 | 32 | 32 | 32 | 128 |
| summary | 44 | 44 | 44 | 44 | 176 |
| **合计** | **146** | **146** | **146** | **146** | **584** |

### 来源机构

| 机构 | 组数 | 文档数 |
|---|---|---|
| 审计署 | 80 | 17 |
| 四川省审计厅 | 33 | 9 |
| 财政部 | 20 | 7 |
| 上海市审计局 | 9 | 6 |
| 湖南省审计厅 | 4 | 2 |

### 体裁（12 种）

整改情况报告 42 组 / 解读文章 44 组 / 审计工作报告 20 组 / 部门规章 10 组 / 审计结果公告 8 组 / 内控规范 6 组 / 会计指引 5 组 / 鉴证准则 4 组 / 会计准则 2 组 / 审计准则 2 组 / 实施办法 2 组 / 会计制度 1 组

### 年份

2008(6) / 2010(2) / 2018(10) / 2021(8) / 2022(24) / 2023(20) / 2024(33) / 2025(20) / 2026(23)

### 每篇取样上限

```
report 域   每篇最多 8 条
其余三域    每篇最多 6 条
```

**目的：避免"一篇文档出 30 条"，让检测器学到的是文风差异而非文档特征。**

---

## 四、划分（两套，按需选）

### 4.1 按 pair 随机划分（`out/split/`）

| | 组数 | 条数 |
|---|---|---|
| train | 102 | 408 |
| dev | 21 | 84 |
| test | 23 | 92 |

**⚠️ 同一文档的样本可能同时出现在 train 和 test，存在泄漏风险。指标会偏高。**

### 4.2 按文档划分（`out/split_doc/`）★推荐

| | 文档数 | 组数 | 条数 | finding | report | policy | summary |
|---|---|---|---|---|---|---|---|
| train | 26 | 88 | 352 | 15 | 26 | 19 | 28 |
| dev | 7 | 25 | 100 | 7 | 2 | 6 | 10 |
| test | 8 | 33 | 132 | 6 | 14 | 7 | 6 |

**已验证三个集合的 doc_id 无交叉。** 领域内按 70/15/15 分层切分。

**推荐用这一套**——它衡量的是「能不能识别没见过的文档里 AI 写的部分」。

---

## 五、已知限制

**① 只做了 4 个领域**

缺 working_paper（工作底稿）/ risk（风险分析）/ email（审计邮件）。
原因：公网上找不到「真人写的真实文件」，只有模板。

**② report 域只有 8 篇文档**

其中 3 篇来自审计署（各 8 条），其余来自四川、湖南。每篇取 8 条，单篇占比偏高。

**③ AI 文本 100% 复制前缀，平均占 38-40%**

这是设计带来的。检测器可能学到「开头重复 = AI」这个捷径。
**评测时务必同时报两个数：完整文本准确率 / 去掉重叠部分后准确率。**

**④ kimi 是推理模型，temperature 锁死 1**

有思维链（已在代码层剔除，不入库）。与其他两家不同条件，分析时注意。

**⑤ policy 域是条款体，人写和 AI 的差异可能天然就小**

条款有固定格式（"第一条……应当……"），AI 模仿容易。这类文本检测器准确率可能显著低于其他三类。

---

## 六、文件清单

```
bench.jsonl                  584 条全量
out/bench_stats.json         整体统计
out/split/                   随机按 pair 划分（有泄漏风险）
out/split_doc/               按文档划分（推荐）
out/human_pool.jsonl         人写语料池 2403 条
out/ai_pool.jsonl            AI 生成池
raw/human/txt/               41 篇原始文本（另有若干未使用的）
tools/                       全部脚本
```

---

## 七、复现

```bash
# 1. 抓公开语料
python tools/harvest_public.py

# 2. 切分入库
python tools/ingest_human.py

# 3. 生成 AI 样本（需 DASHSCOPE_API_KEY / DEEPSEEK_API_KEY / KIMI_API_KEY）
python tools/gen_ai.py --provider qwen --model qwen-plus --plan plan4 --limit 50
python tools/gen_ai.py --provider deepseek --model deepseek-chat --plan plan4 --limit 50
python tools/gen_ai.py --provider kimi --model kimi-k3 --plan plan4 --limit 50

# 4. 构建 bench
python tools/build_bench.py

# 5. 划分
python tools/split.py
```
