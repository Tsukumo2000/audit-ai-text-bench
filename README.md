# 内审领域中文 AI 文本检测 Bench

> 生成日期：2026-12-01
> 规模：480 条 / 120 组（每组 1 条人写 + 3 条 AI）
> 领域：finding / report / policy / summary

---

## 一、数据结构

每条一行 JSON：

```json
{
  "id": "S0001",
  "pair_id": "P0001",
  "text": "待检测的中文文本",
  "label": 0,
  "domain": "finding",
  "source": "human",
  "question": "前缀（用于追溯）",
  "model_version": "",
  "params": {},
  "origin": "文档标题｜URL",
  "doc_id": "c10758168"
}
```

**关键字段说明：**

| 字段 | 含义 |
|---|---|
| `label` | 0 = 人写，1 = AI 生成 |
| `source` | human / deepseek / qwen / kimi |
| `pair_id` | 同一组内 4 条共享一个 pair_id（1 人写 + 3 AI） |
| `doc_id` | 人写文本的来源文档；AI 文本继承其锚点所在文档 |
| `question` | 人写 = 该段的实际前缀；AI = 生成时用的完整 prompt |

---

## 二、生成方式

**方式 B：同前缀续写**

```
1. 从人写文本里取前 60-110 字作为前缀（`question` 字段）
2. 让模型接着往下写（prompt 要求：同文风、不重复已给内容、约 N 字）
3. AI 的 text = 前缀 + 模型续写内容
```

**因此 AI 文本的开头与人写**必定**一致**——这是有意设计，用于锁定起点、只对比续写风格。

**模型与参数：**

| source | model_version | temperature |
|---|---|---|
| deepseek | deepseek-chat | 0.7 |
| qwen | qwen-plus | 0.7 |
| kimi | kimi-k3 | **1.0**（该模型只接受 1） |

**⚠️ kimi 是推理模型，temperature 与其他两家不同，分析时需注意。**

---

## 三、数据分布

### 总量

| | 人写 | DeepSeek | Qwen | Kimi | 合计 |
|---|---|---|---|---|---|
| finding | 34 | 34 | 34 | 34 | 136 |
| report | 31 | 31 | 31 | 31 | 124 |
| policy | 26 | 26 | 26 | 26 | 104 |
| summary | 29 | 29 | 29 | 29 | 116 |
| **合计** | **120** | **120** | **120** | **120** | **480** |

### 长度

| | 平均字数 | 中位数 |
|---|---|---|
| 人写 | 223.9 | 220 |
| DeepSeek | 226.6 | 221 |
| Qwen | 237.9 | 234 |
| Kimi | 230.0 | 224 |

### 划分

| | 组数 | 条数 |
|---|---|---|
| train | 84 | 336 |
| dev | 18 | 72 |
| test | 18 | 72 |

**按 pair_id 划分**，同一组的人写和三家 AI 一定落在同一个集合里。

---

## 四、已知限制

**① 只做了 4 个领域，缺 3 类**

```
缺：working_paper（工作底稿）/ risk（风险分析）/ email（审计邮件）
原因：公网上找不到"真人写的真实文件"，只有模板
```

**② 人写语料来自 16 篇文档，分布不均**

```
finding   8 篇，最多一篇贡献 16 条
report    3 篇，最多一篇贡献 13 条
policy    3 篇，最多一篇贡献 17 条
summary   7 篇，最多一篇贡献 6 条
```

**要做文档级划分（train/test 用不同文档）时，3 篇支撑 31 条会不够。**

**③ AI 文本 100% 复制前缀**

检测器可能学到"开头重复 = AI"，这是设计带来的偏差。**评测时应考虑去掉前缀再比。**

**④ kimi 用 temperature=1，其他两家 0.7**

推理模型的限制，无法对齐。

---

## 五、怎么用

```python
import json

def load(path):
    return [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]

train = load("out/split/train.jsonl")
dev = load("out/split/dev.jsonl")
test = load("out/split/test.jsonl")
```

**评测建议：**

```
① 先跑整体准确率
② 再按 source 分组看：同一检测器对 DeepSeek/Qwen/Kimi 的识别率是否一致
③ 再按 domain 分组看：哪类公文最难判
④ 如果准确率异常高（>95%），先查是不是学了"前缀重复"这个捷径
```

---

## 六、文件清单

```
bench.jsonl              480 条全量
out/human_pool.jsonl     人写语料池（1653 条，含未用到的）
out/ai_pool.jsonl        AI 生成池（473 条）
out/split/train.jsonl    336 条
out/split/dev.jsonl       72 条
out/split/test.jsonl      72 条
out/bench_stats.json     整体统计
out/split/split_stats.json  划分统计
raw/human/txt/           人写原文档
raw/human/pdf/           审计署 PDF
tools/                   全部脚本
```
