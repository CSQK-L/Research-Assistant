# Khoj 记忆机制评测

独立的 Retrieval-only 框架，只读取本地公开数据，不修改记忆架构、Hybrid RAG、
DeepSeek 或现有 frames_ir 评测。所有默认离线测试使用程序 Fixture，不代表公开数据成绩。

## 当前能力与边界

| 能力 | 状态 |
| --- | --- |
| 官方 LoCoMo JSON、PersonaMem-v2 文本 CSV + 32K 历史加载 | 已实现，真实实验需自行提供数据 |
| 固定抽样、输入/标签隔离、指标、JSONL、配对比较 | 已实现，离线单测验证 |
| Legacy 写入与近期 + 向量检索 | 已实现，需独立 PostgreSQL、迁移与本地 Embedding 权重 |
| 答案 F1 / MCQ Accuracy | 已实现，读取外部生成的 prediction JSONL；框架不生成答案 |
| Topic / topic_no_index | 明确未接入，退出码 2；没有 Legacy fallback |
| End-to-end 记忆提取 | 仅保留入口和预算参数，退出码 2，不执行模型调用 |
| 自动模型调用、LLM judge、生产压测 | 未实现，也不是本次目标 |

代码职责：`datasets.py` 定义只含历史的请求类型、标签独立的样例类型、加载与抽样；
`ingest.py` 隔离和写入语料；`backends.py` 定义 Retriever Protocol 和适配器；
`metrics.py` 纯函数评分；`run.py` 运行、导出和答案评分；`compare.py` 严格配对比较；
`test_eval_adapters.py` 离线测试；`pytest.ini` 隔离仓库全局数据库 fixture。
`PLAN.md` 记录实施计划与关键取舍。

## 官方数据和支持的字段

LoCoMo 来源：[官方仓库](https://github.com/snap-research/LoCoMo)，
[数据结构说明](https://github.com/snap-research/LoCoMo/blob/main/README.MD)，
文件为 `data/locomo10.json`。建议自行放到 `/path/to/locomo/data/locomo10.json`。
不读取 observation、session_summary、event_summary，也不下载图片。当前文本协议只使用
turn 的 text，忽略图片与图像 caption；因此不覆盖图像证据题的完整语义。

类别按官方 [evaluation.py](https://github.com/snap-research/LoCoMo/blob/main/task_eval/evaluation.py)
及 [evaluation_stats.py](https://github.com/snap-research/LoCoMo/blob/main/task_eval/evaluation_stats.py)
核对：`1=multi_hop`、`2=temporal`、`3=open_domain`、`4=single_hop`、`5=adversarial`。
前者对 1 使用多答案评分，对 2/3/4 使用普通 F1，并对 3 处理分号；后者按
`[4,1,2,3,5]` 顺序输出类别。此映射不是论文叙述的编号顺序。

PersonaMem-v2 来源：[官方仓库](https://github.com/bowen-upenn/PersonaMem-v2)、
[官方 Hugging Face 数据](https://huggingface.co/datasets/bowen-upenn/PersonaMem-v2)。
本实现按官方 [prepare_benchmark.py](https://github.com/bowen-upenn/PersonaMem-v2/blob/main/data_generation/prepare_benchmark.py)、
[contexts_builder.py](https://github.com/bowen-upenn/PersonaMem-v2/blob/main/data_generation/contexts_builder.py)
和 [inference.py](https://github.com/bowen-upenn/PersonaMem-v2/blob/main/inference.py) 核对字段。
支持 `benchmark/text/benchmark.csv`，必需列为 `persona_id`、`user_query`、
`correct_answer`、`incorrect_answers`、`chat_history_32k_link`。问题是 role/content 对象，
接受 JSON 或 `ast.literal_eval` 安全解析的 Python 字面量；候选错误答案是列表。
历史是独立 JSON：`{"metadata": {"persona_id": ...}, "chat_history": [{"role": ..., "content": ...}]}`。
只接受文本 content；不把 PersonaMem-v1 或多模态数据静默当作本版本。

目录保持官方相对路径，例如：

```text
/path/to/personamem-v2/
├── benchmark/text/benchmark.csv
└── data/chat_history_32k/chat_history_<timestamp>_persona<N>.json
```

通过 `--data-root /path/to/personamem-v2` 解析 CSV 中的历史路径，拒绝绝对路径和越界路径。
只加载抽中问题的历史文件；未下载这些文件会明确报错，不以 gold snippet 代替。
框架不会自动下载任何数据。请保存下载 revision；manifest 中的文件 SHA256 和样例/历史
指纹会进一步固定本地版本。

## 协议与防泄漏

`MemoryEvalCase` 是评测器对象；Adapter 仅接收其 `request()` 返回的
`RetrievalRequest(case_id, user_id, query, history)`。历史仅保留白名单字段
source_id、session、speaker、text、timestamp；不传答案、evidence、has_answer、
偏好标签、画像说明或相关 gold 片段。题目类别只用于抽样和结果分析。

LoCoMo 两个人物均保留姓名和发言顺序，作为一个对话语料空间。不会把 speaker_a
伪装成 Khoj 用户、speaker_b 伪装成助手。每条 turn 作为一条原始记忆，格式为
`[source_id | session | timestamp] speaker: text`。PersonaMem 按官方 role 保留说话人，
source_id 使用历史文件中的稳定位置 `message_<index>`。不把每道题的正确偏好写入记忆。

这测量的是固定原始对话语料上的读取能力，**不是记忆提取质量**。
端到端协议未来需另行规定如何将历史交给提取器，不能把此模式的 Recall 当作完整链路质量。

Legacy 真实调用 `UserMemoryAdapters.pull_memories(limit=10, window=7)` 和
`search_memories(limit=top_k)`，按 `api_chat.py` 的顺序拼接后按记忆 ID 去重，
最后施加统一实验 Top-K 和 Token 预算。实际模式记录为 `recent+vector`。
`KHOJ_RETRIEVAL_MODE=hybrid` 控制文档 RAG，不会把 UserMemory 检索变成 BM25。

**基线的顺序限制：**近期结果在前，默认 Top-K=10 且近期记忆够 10 条时，向量独有
结果不能进入前 10；此时 Recall@5/10 主要衡量近期记忆。提高 Top-K（例如 20）可以让
答案上下文包含更多向量结果，但不会改变前 10 的顺序。不能把结果解释为纯向量检索质量。
Khoj 原始 chat 注入整个去重集合，本框架额外施加预算，因此也不等同于线上 chat 全链路。

每个 dataset user + 历史 + Embedding 权重/配置指纹映射到一个独立、禁用登录的测试用户，
所有 variant 共用同一语料身份；不同历史版本/用户/模型配置隔离。
只允许数据库名 `test_memory_eval_<name>`，且必须与 Django 实际连接名称一致。
不接收真实用户 ID/Agent ID；使用全新用户空间避免默认 Agent 查询范围扩张。
事务内锁用户、验证已有行、仅补充缺失记忆；遇到身份冲突、外来记忆、重复行或不兼容
search_model 会拒绝，绝不删除或覆盖。更换权重产生新的隔离身份，不复用旧向量。
每次准备语料仅刷新本测试用户记忆的 updated_at，保证近期窗口可重复；created_at 和
raw 不变，原始历史日期仍在 raw 中。这模拟一次导入后的读取，而非生产历史老化。
框架不自动创建、迁移或清理数据库。

## 离线测试和加载烟测

在仓库根目录执行（当前 venv 已有依赖）：

```bash
uv run --offline --no-sync pytest -q tests/evals/memory/test_eval_adapters.py
# 等价，不经过 uv 缓存：
.venv/bin/pytest -q tests/evals/memory/test_eval_adapters.py
.venv/bin/python -m tests.evals.memory.run --help
```

指定测试文件时会自动选择本目录 pytest.ini，切断父 conftest 的数据库依赖。
完整仓库 pytest 仍使用项目全局数据库 fixture，需正常测试数据库配置。

真实文件加载/抽样命令（需先放好数据；没有下载真实数据时不能视作公开实验验证）：

```bash
.venv/bin/python -m tests.evals.memory.run \
  --dataset locomo --data-path /path/to/locomo/data/locomo10.json \
  --sample-size 80 --conversation-count 4 --seed 42 --top-k 10 \
  --max-memory-tokens 2048 --dry-run --output /tmp/locomo-plan.jsonl

.venv/bin/python -m tests.evals.memory.run \
  --dataset personamem-v2 --data-path /path/to/personamem-v2/benchmark/text/benchmark.csv \
  --data-root /path/to/personamem-v2 --sample-size 40 --seed 42 \
  --dry-run --output /tmp/persona-plan.jsonl
```

LoCoMo 先按 seed 选择最多 4 个对话，再按 `(user_id, category)` 轮转抽样；PersonaMem
按画像和 pref_type（缺失则 conversation_scenario）分层。输入排序后再固定随机抽样，
同一文件版本/参数得到相同 case IDs。超出可用题数报错，不暗中减少题数。
`--dry-run` 不初始化 Django、不写数据库、不检索、不评分；比较器拒绝将它当作成绩。

## Legacy 实验

先自行准备独立 PostgreSQL 测试数据库并完成 Khoj 迁移，以及已下载的本地
SentenceTransformer 模型目录。Embedding 配置必须是 local，禁止远程 Embedding 端点；
设置 HF/Transformers offline 且 local_files_only，框架不会自动下载模型。
下列命令参数已由 CLI 核对；真实运行需要把占位路径和数据库连接改成你的配置：

```bash
POSTGRES_DB=test_memory_eval_local POSTGRES_PORT=15432 \
  .venv/bin/python -m tests.evals.memory.run \
  --dataset locomo --data-path /path/to/locomo/data/locomo10.json \
  --variant legacy --phase retrieval --sample-size 80 --seed 42 \
  --top-k 10 --max-memory-tokens 2048 \
  --eval-database test_memory_eval_local --embedding-path /path/to/local/gte-small \
  --output /tmp/locomo-legacy.jsonl
```

PersonaMem 同理替换 dataset、data-path、data-root 和 sample-size=40。
框架只运行本地 Embedding；不调用答案模型或提取模型。`model_calls=null` 表示现有适配器
无法准确追踪模型调用数，不能将其解读为零次本地推理。

每次输出三个文件，存在时拒绝覆盖：

- `*.jsonl`：逐题检索、来源、时间、预算、监督标签和分数。
- `*.manifest.json`：case ID 清单、样例指纹、数据 SHA256、参数、Embedding 权重指纹及指标汇总。
- `*.inputs.jsonl`：供外部答案模型使用，仅含 case_id、query、无标记候选项、预算内 memories。

**仅 inputs 文件适合交给答案生成器。不要把 result 或 manifest 发给被测模型。**
Memory Token 使用固定本地 Embedding tokenizer 计算完整注入文本（含分隔换行），
不包含问题和 MCQ 选项，也不代表任何 DeepSeek tokenizer 的精确开销。记录为
`provided_tokenizer`，manifest 记录 tokenizer 身份与权重指纹。
库调用 `evaluate()` 未提供 tokenizer 时只能使用明确标记的 `utf8_byte_upper_bound`；
这是保守代理预算，不是真实模型 Token 数。整条记忆按顺序取前缀，不切碎文本。
Recall 使用预算前的 Top-K 排名，另存 injected IDs 用于核对真正注入的内容。

## 答案评分与比较

框架不发起答案模型调用。外部生成器只读取 inputs 文件，输出 JSONL：

```json
{"case_id":"locomo/<sample_id>/qa_0","prediction":"hiking"}
```

PersonaMem 的 options 顺序由 SHA256(case_id) 固定洗牌，不沿用官方脚本中跨进程不稳定的
hash()；答案支持精确候选文本、裸字母或独立行 `Final Answer: B`。
候选项本身可提供给答题模型，但没有正确项标记，且不提供给检索器。
需要使用本框架导出的顺序，不能直接导入另一种候选洗牌的字母答案。

```bash
.venv/bin/python -m tests.evals.memory.run \
  --dataset locomo --data-path /path/to/locomo/data/locomo10.json \
  --variant legacy --phase score --sample-size 80 --seed 42 \
  --top-k 10 --max-memory-tokens 2048 \
  --retrieval-results /tmp/locomo-legacy.jsonl \
  --predictions-path /tmp/legacy-predictions.jsonl --answer-model my-fixed-model-and-prompt-v1 \
  --output /tmp/locomo-legacy-scored.jsonl

.venv/bin/python -m tests.evals.memory.compare \
  /tmp/locomo-legacy.jsonl /tmp/locomo-topic.jsonl --output /tmp/ab.json
```

比较命令需两份真实、配对结果；Topic 接入前没有合法 Topic 结果可比。离线单测已用
Mock 检索和 Fixture 验证写入、score 和比较流程，不伪造 Topic 成绩。
读取 summary 或比较 JSON 的 `left/right` 看均值及 scored/not_scored，`paired` 为共同
可评分题目的平均差值（right-left），`improved/regressed/changes` 列出逐题变化。
一题可以同时有某指标改善和另一指标退化。

比较器验证数据集、文件/历史/样例指纹、case IDs、phase、seed、Top-K、Token 预算、
Embedding/tokenizer、答案模型和其余声明参数完全相同，variant 和 prediction 文件摘要
允许不同。拒绝缺题、多题、重复 ID、配置不符、dry-run、失败/未支持的结果。
可评分覆盖率不同会分别报告分母；差值只基于共同可评分对。

指标定义：

- Evidence Recall@5/10：去重 gold evidence 命中数 / gold 总数。AllEvidence 是全部命中。
  gold 缺失、来源映射不可靠、请求 Top-K 小于对应 K 时为 null（not_scored）。
  排名中多条记忆共享一个来源不会重复计分。
- LoCoMo 答案分数明确命名 **normalized_token_f1**：小写、移除标点和 a/an/the 后的
  Counter Token F1。参考过官方实现，但没有其 Porter stemming、and 删除、category 1
  逗号多答案协议和 category 3 分号处理，**不宣称与官方论文 F1 等价**。
  category 5 及缺少 reference/prediction 时不评分。
- PersonaMem-v2：确定性 MCQ Accuracy。汇总 correct、scorable、accuracy、unparseable。
  提供了却无法解析的回答记错并单独计数，未提供预测不记零。
- retrieval_ms 只含 retrieve 调用，不含导入、模型初始化和 Token 编码；memory_tokens
  是预算内文本计数；candidate_count 是最终 Top-K 候选数。

LoCoMo F1/证据召回与 PersonaMem 选择题 Accuracy 的任务和分母不同，不能合并为一个
Overall Accuracy。分层抽样改变原始类别比例，小样本均值只适合本次配对比较。

## 未来 Topic 和端到端接入

修改 `backends.py::TopicMemoryBackend`：在项目真正提供 MemoryService/MemoryRetriever
后，注入其**实际公开服务接口**，实现 `retrieve(request, *, top_k) -> RetrievalResult`。
目前仓库没有这个接口，因此不能提供一个虚构的方法名作为已验证调用。
从 `ingest_history()` 得到隔离用户和 ID 映射，传给真实服务，返回有序的 MemoryHit；
来源映射缺失需标为不可评分，不得猜来源。`topic_no_index` 必须真正关闭该服务的索引。
随后在 `run.py::retrieve_cases` 的 backend 构造位置根据 variant 选择新适配器，并将
`main()` 的未接入拒绝替换为服务可用性检查。必要时扩展 ingestion Adapter 适配同一固定
语料，但不能把变体专属提取结果冒充相同 Retrieval-only 语料。
`datasets.py`、`metrics.py`、`compare.py` 不需要为服务实现变化而重写。

接入并完成其接口测试后，目标命令为：

```bash
# 当前执行会明确退出 2；以下仅为未来目标。
POSTGRES_DB=test_memory_eval_local POSTGRES_PORT=15432 \
  .venv/bin/python -m tests.evals.memory.run \
  --dataset locomo --data-path /path/to/locomo/data/locomo10.json \
  --variant topic --phase retrieval --sample-size 80 --seed 42 \
  --top-k 10 --max-memory-tokens 2048 \
  --eval-database test_memory_eval_local --embedding-path /path/to/local/gte-small \
  --output /tmp/locomo-topic.jsonl
```

分别运行 legacy/topic/topic_no_index，相同模型、输入、seed 和预算，比较 retrieval 结果；
再用同一个固定答案模型/提示词生成各自 prediction，分别 score 后比较答案指标。
新的模型/提示词或采样参数要开新实验，不能与旧配置直接计算 A/B 差值。

`--phase end-to-end --max-model-calls N` 目前始终明确未支持，无付费调用。
未来引入提取/回答服务时必须先实现总调用预算（含重试）、调用记录、显式启用开关和
新的端到端转换协议。那时才可能产生付费 LLM 调用，不能把当前预留入口当作完整预算执行器。

## 本次验证记录（2026-10-31）

- `UV_CACHE_DIR=/tmp/khoj-memory-uv-cache UV_NO_SYNC=1 UV_OFFLINE=1 uv run pytest -q tests/evals/memory/test_eval_adapters.py`：26 passed。
  同一目录的 Ruff check/format 检查通过。
- `POSTGRES_PORT=15432 PGCONNECT_TIMEOUT=5 .venv/bin/pytest -q tests/test_memory_settings.py tests/test_rank_fusion.py tests/test_hybrid_retrieval.py tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py --maxfail=1 --tb=short`：207 passed，4 条既有依赖弃用警告。
- 完整入口 `.venv/bin/pytest -q --maxfail=1 --tb=short`（同样的端口配置）：89 passed、2 skipped、1 failed 后停止。
  失败为 `tests/test_bm25_retriever.py::test_returns_existing_contract`，
  `src/khoj/database/adapters/__init__.py` 中 raw_query 与 None original_query 拼接异常。
  单独运行该既有测试同样失败；目录外代码未改动。没有宣称完整仓库测试通过。
- 独立数据库 `test_memory_eval_smoke_57d9559257` + 缓存本地 gte-small 模型：
  Fixture 导入、重复导入（保持 2 条）、真实近期/向量调用、来源映射、无关测试用户隔离、
  独立进程 CLI、固定抽样、结果写入、答案 score、比较、Topic 返回 2 均通过。
  数据库保留供复查，没有清空业务数据库。
  本次烟测命令和记录保存在 `/tmp/khoj-memory-smoke/check.py`、`recheck.py`、
  `integration.log`、`recheck.log`；它们不是公开数据集成绩。
- 未下载或运行真实 LoCoMo/PersonaMem-v2 全集、80/40 题主实验、Topic 或端到端链路；
  未调用 DeepSeek 或其他付费模型。
