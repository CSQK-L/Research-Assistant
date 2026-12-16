# Khoj Memory Upgrade PR-0～PR-3 阶段性验收报告

验收日期：2026-10-31（Asia/Shanghai）。审查依据：**本轮开始时的本地工作树**，不沿用上一轮实现报告的通过结论。

## 1. 总体结论

**不通过。当前不宜直接进入 PR-4 实现。**

配置隔离、增量 Schema、Topic/Link 权限、迁移样本保真、规则与 Mock Provider 降级、单批次检索、真实 Memory BM25 SQL、RRF 和最终 Hydration 均有通过证据。重新执行后，**402 项 Memory 核心验收及指定旧功能回归用例全部通过**；但补充的跨组件诊断确认了两个现有测试未覆盖的 P1 功能缺陷：

1. PR-2 已完成上下文消歧，但 PR-3 没有使用消歧后的关键词，BM25 模式可对明确存在且有权限的记忆返回空结果。
2. 饮食约束相关性正则把 `minutes` 中的 `nut` 当作食物线索，默认候选配额下，项目约束可挤掉真实花生过敏记忆。

另确认四项 P2 问题：显式路径使独立中文别名证据丢失、Unicode alias 的 SQL/Python 归一化不一致、已有实体得到上下文印证后仍保留指代、程序化父主题配额接受小数并导致运行时异常。详见第 6 节。

**本轮未发现已证实的 P0：**没有复现跨用户或非默认 Agent 越权、SQL 注入、迁移样本丢失、检索失败扩大权限，或由 PR-0～PR-3 引起的 DeepSeek 回归。这只覆盖本报告实际测试范围，不代表不存在其他问题。

额外检查原有 Entry BM25 时，18 passed、5 failed、1 skipped；5 个失败均来自 HEAD 已存在的 `original_query=None` 拼接问题，作为独立基线缺陷记录，不归因于本次记忆改造。

本轮**没有修复 Bug、修改业务实现或现有测试、升级依赖、安装扩展、操作业务库、提交或推送 Git**。仓库仅新增本报告。临时诊断脚本和 JUnit/日志在 `/tmp/khoj-memory-acceptance/`；它们不是新增的仓库测试。

## 2. 测试环境、Git 状态与安全边界

| 项目 | 本轮实际结果 |
|---|---|
| 分支 | `feature/bm25-hybrid-search`，跟踪同名 origin 分支 |
| HEAD | `d9a7ac9c37862f6ce9ed9cf239510eee258ff64c` |
| 提交主题 | `feat: add bm25 lexical & hybrid search, deepseek integration` |
| Python | 3.12.3，使用仓库 `.venv/bin/python` |
| PostgreSQL | 15.19，读取测试连接 `version()` 确认 |
| pgvector / pg_search | 0.8.7 / 0.26.3，读取 `pg_extension` 确认 |
| 数据库 | 仅 `127.0.0.1:15432` 的既有 disposable `test_memory_pr01` |
| 初始暂存区 | 空；最终 HEAD 和暂存区未变 |
| 初始工作树 | 4 个 tracked 文件有修改，另有 PR-0～PR-3 等未跟踪文件；不是干净分支 |
| 模型调用 | 规则或 Mock Provider/embedding；不调用真实收费服务 |
| 网络保护 | 验收 runner 限制 Python socket 外连，仅允许本机 PostgreSQL 测试端口；HF/Transformers 离线 |

起始 tracked 改动为：`src/khoj/database/models/__init__.py` 和 `src/khoj/processor/conversation/{anthropic,google,openai}/utils.py`。models 为新增 Memory 元数据；三个 Provider utils 的差异是删除空响应警告中的消息正文。这些均是本轮开始前已有改动。

PR-0～PR-3 的 Memory 模块、adapter、migration、命令、测试及已有 docs 尚未被 Git 跟踪；它们确实存在并参与本次审查和测试，不能仅通过 `git diff` 判断范围。

本轮执行并记录了 `git status --short --branch`、`git log -1 --format='%h %H %s'`、`git branch -vv`、`git diff --name-status`、`git diff --cached --name-status`。开始时保存了 790 个既有文件的 SHA-256，结束核对这些文件内容不变。

### 配置

本轮 shell 中 `load_memory_config()` 的实际结果：

```text
pipeline=legacy              retrieval_mode=vector
reranker=rules               index_strict=False
observability=True           analyzer_mode=hybrid
analyzer_history_messages=6  analyzer_context_chars=4000
analyzer_query_chars=4000    analyzer_timeout_seconds=8.0
analyzer_llm_calls=1         analyzer_token_budget=2048
router_max_topics=12         router_max_depth=3
router_max_alias_candidates=8  router_max_parents=3
dense_top_k=20               bm25_top_k=20
structured_top_k=4          structured_reserved=2
fallback_top_k=4            final_top_k=10
rrf_k=60                    retrieval_query_chars=4000
```

专项测试显式构造 vector/bm25/hybrid 及 strict/non-strict 配置，未修改业务运行环境变量。核心枚举和布尔环境值的空串、纯空格、非法值均实测抛 ValueError；混合大小写及首尾空白可正常归一化。`MemoryConfig` 冻结，加载时创建新实例。

### 数据库操作范围

先只读检查已有扩展、表、索引和 migration graph，再执行原有隔离数据库测试。现有迁移保真测试会在测试库切换 0100/0101；现有 BM25 测试包含临时列/索引改名并回滚，以及测试库内显式创建/幂等确认索引。这些操作**仅发生于上述 disposable 测试库**，没有在用户业务库回滚 Schema、回填数据、删除或重建真实索引。

没有执行 `CREATE EXTENSION`、业务库 backfill apply 或删除数据库。额外跨组件诊断只写合成测试数据，包在一个最终回滚的事务中；日志末尾确认为 `SYNTHETIC_TRANSACTION_ROLLED_BACK`。

## 3. 文件映射与验收矩阵

以下位置均为当前工作树代码行号。

| PR | 实现文件与关键位置 | 对应测试 |
|---|---|---|
| PR-0 | `src/khoj/processor/memory/config.py:10` MemoryConfig、`:80` load_memory_config；`contracts.py:13` 模式枚举 | `tests/test_memory_feature_flags.py`、`tests/test_memory_settings.py` |
| PR-1 | `src/khoj/database/models/__init__.py:857` UserMemory；`models/memory.py:20` MemoryTopic、`:100` MemoryTopicLink；`adapters/memory.py:23` MemoryTopicAdapters；`migrations/0101_memory_topic_metadata.py`；`management/commands/backfill_memory_metadata.py:25` | `tests/test_memory_schema.py`、`test_memory_topic_index.py`、`test_memory_backfill.py` |
| PR-2 Analyzer | `src/khoj/processor/memory/query_analyzer.py:185` rule_plan、`:249` llm_decision、`:269` MemoryQueryAnalyzer；`contracts.py:38` MemoryQueryPlan | `tests/test_memory_query_analyzer.py` |
| PR-2 Router | `src/khoj/processor/memory/topic_router.py:19` MemoryTopicRouter；`database/adapters/memory.py:174` 元数据查询；`contracts.py:60` TopicRoutingResult | `tests/test_memory_topic_router.py` |
| PR-3 | `src/khoj/processor/memory/retrieval.py:45` ACL、`:65` Topic 验证、`:95` Structured、`:140` Dense、`:162` Retriever；`bm25.py:25` 候选 SQL；`rank_fusion.py:9` RRF；`contracts.py:74` MemoryHit、`:89` 结果契约；`database/management/commands/setup_memory_bm25_index.py` | `tests/test_memory_retrieval.py`、`test_memory_rank_fusion.py`、`test_memory_bm25.py` |

交叉代码：旧 Memory adapter 在 `src/khoj/database/adapters/__init__.py:2341`，Chat 注入在 `src/khoj/routers/api_chat.py:977`。文档 RAG 在 `search_type/`、`routers/helpers.py`；新 Memory 模块仅复用数据库目录类型/兼容检查等基础设施，不调用 Entry 的检索业务。Provider 交叉主要是上述日志脱敏和 Analyzer 复用既有 `send_message_to_model`。

### PR-0

| 检查项 | 状态 | 证据 | 问题/范围 |
|---|---|---|---|
| legacy 默认及五项开关 | PASS | config.py:10、80；feature_flags 24 项；独立纯配置诊断 | 默认 legacy/vector/rules，不启用新链路 |
| 非法、空值、大小写配置 | PASS | `pure_probe.log` 中 18 个非法环境值均 ValueError，混合大小写成功 | 程序化父配额另见 A-06 |
| Memory/文档模式隔离 | PASS | 两个 resolver 独立；`test_configs_are_independent`；Retriever 模式测试 | 未发现共享可变配置覆盖 |
| 配置不可变及无需 Django 导入 | PASS | frozen dataclass；`test_import_and_loading_need_no_django_or_network` | 纯测试无需 DB 即通过 |
| 旧 pull/search/save 兼容 | PASS | schema/settings 32 项相关测试，包含旧读不筛新状态的冻结行为 | 不将新 Retriever 的 active 规则强加旧链路 |
| Chat 默认不调用新 Analyzer/Retriever | PASS | api_chat.py:977 仍为两个旧 adapter；新增类仅在独立模块出现；旧方法回归通过 | 新链路切换属 PR-5 |
| Memory enabled 的 HTTP→Prompt 注入完整场景 | BLOCKED | 已有 transport 回归将 `ais_memory_enabled` Mock 为 False（test_hybrid_chat.py:157） | 没有现成完整场景；本轮不补写仓库测试，不能将 memory-off HTTP 测试冒充此验证 |
| 生产默认路径无额外新 LLM | PASS | Chat 未接新模块；规则充分的 Mock 调用次数为 0 | 不证明真实 Provider 的远端可用性 |

### PR-1

| 检查项 | 状态 | 证据 | 问题/范围 |
|---|---|---|---|
| UserMemory 13 类元数据字段 | PASS | models/__init__.py:868；schema 9 项 | nullable 时间、importance/confidence、来源/替代/hash/version 均核对 |
| L1～L4 与 UNCLASSIFIED，非持久化 L5 | PASS | MemoryType 枚举；working_memory 的 full_clean 拒绝测试 | choices 与 validation 不等于对任意绕过 ORM 的 SQL 都强制校验 |
| 原 PK/raw/vector/外键保留 | PASS | additive migration 保真测试完整比较 id/raw/embeddings::text/user_id/agent_id/search_model_id/时间戳 | 实测历史样本范围见第 7 节 |
| Migration graph、模型一致性 | PASS | 唯一 leaf 0101、conflicts={}、makemigrations --check --dry-run 无变化 | 无业务库迁移 |
| Topic 层级、唯一性、归一化、循环 | PASS | models/memory.py:36、46；topic_index 19 项 | 最多三级；层级身份不可原地移动 |
| Link 多对多、唯一、级联清理 | PASS | models/memory.py:100；多对多/删除/重复测试 | 无 Link 的旧记忆合法 |
| User/Agent 精确 scope | PASS | adapters/memory.py:25、102；跨用户/Agent 和伪造 owner 测试 | 默认 reader 跨同用户 Agent 可见是旧语义 |
| 增量保存兼容与原子性 | PASS | save_memory_with_topics:139；失败注入后 Memory/Topic/Link 均为 0 | 旧 save_memory 未改调用方式 |
| Backfill dry-run、限额、续跑、幂等 | PASS | backfill 命令及 10 项现有测试 | apply 仅在测试库；逐行失败恢复；不臆造 Topic、不调用 LLM |
| 历史无 TopicLink 检索机会 | PASS | Retriever 无链接兜底测试和跨组件未知主题诊断 | NULL/异模型 embedding 的限制另列，不承诺自动向量迁移 |

### PR-2 Analyzer

| 检查项 | 状态 | 证据 | 问题/范围 |
|---|---|---|---|
| 规则优先、smalltalk 跳过 | PASS | query_analyzer.py:185、249；33 项测试及五类诊断 | 明确主题、早餐、无上下文指代均 0 次 LLM |
| 实体、任务、时间与约束 slots | PASS | 规则参数化测试、带时区相对时间测试 | 不生成过敏原等未知事实 |
| 有限近期历史、排除工具/文件载荷 | PASS | recent_context:117；历史截断、原生 Khoj history、跨请求隔离测试 | 默认 6 条/4000 字符 |
| 既有 Provider 分发、最多一次增强 | PASS | KhojMemoryAnalysisLLM:52；Mock 调用 0/1；生产适配器 capability 测试 | 一次业务增强不等于 Provider 没有既有 transport retry |
| 不支持结构化输出、非法 JSON、超时降级 | PASS | 33 项含 JSON/schema/timeout/provider 错误与日志测试 | 没有新增 DeepSeek client |
| 不访问长期正文、不信任虚构 Topic/ACL | PASS | Analyzer 无 Memory ORM；Pydantic extra=forbid、evidence grounding；恶意输出测试 | Hint 仍须由 Router 解析 |
| 已有实体得到上下文确认的消歧 | FAIL | `pure_probe.log` 两个只差 BM25 的输入行为不同 | A-05，P2 |
| 消歧结果被下游正确消费 | FAIL | 跨组件 `context_lexical_gap` | A-01，跨 PR-2/PR-3 接口问题 |

### PR-2 Router

| 检查项 | 状态 | 证据 | 问题/范围 |
|---|---|---|---|
| 路径/名称/常规别名匹配 | PASS | topic_router 24 项 | Unicode/多证据边界单列 |
| 歧义、父子展开、深度/数量/顺序 | PASS | bounded matching/summary/ambiguity/parent 测试 | 不任意把同名 BM25 指定为 Project-A |
| User/Agent/alias/展开权限 | PASS | router scope 参数化测试 | 不以模型 Hint 绕过 topic scope |
| 元数据查询，无正文/Dense/BM25 | PASS | adapter.only 元数据投影；CaptureQueriesContext 测试未见 UserMemory/Entry/embedding/description 读取 | Router 不执行 fallback，只给信号 |
| 无主题/歧义/截断/未消歧 fallback | PASS | topic_router.py:157；对应测试 | coverage_unknown 默认 True，不声称已覆盖所有旧记忆 |
| Topic 命中后无链接旧记忆兼容 | PASS | Retriever 在正文召回前检查无链接元数据并启用兜底 | 不要求 Router 为此读取长期正文 |
| 显式路径与独立中文 alias 同时存在 | FAIL | 真实 PostgreSQL 诊断：漏掉 alias Topic，fallback=False | A-03，P2 |
| Unicode alias casefold 一致性 | FAIL | `Straße 参数` 实测未选中唯一匹配 Topic | A-04，P2 |
| 程序化父节点预算非法类型 | FAIL | 1.5 被配置接受，实际 route 抛 TypeError | A-06，P2 |

### PR-3

| 检查项 | 状态 | 证据 | 问题/范围 |
|---|---|---|---|
| 独立 async API、统一 Memory 契约 | PASS | retrieval.py:162；contracts.py:74；25 项 retrieval 测试 | hits/memories 同序、按真实 memory_id |
| 单轮、无后置 Planner/覆盖判断 | PASS | 代码无 Analyzer/Router 重调用；五类链路均 analyze=1、route=1、embedding=1 | 多条 SQL 属同一预定批次 |
| vector/bm25/hybrid 分支隔离 | PASS | modes 参数化测试、成功/降级状态测试 | bm25 不暗中调用 embedding |
| Structured 基础槽位/类型/寒暄/限额 | PASS | 早餐/任务/资料及 smalltalk 测试 | 相关性边界失败单列 |
| 饮食 Structured 排除明显无关约束 | FAIL | 默认配额下四条 minutes 项目约束挤掉过敏记忆 | A-02，P1 |
| Dense 模型/维数/Topic/Top-K | PASS | 真 pgvector 计算、异模型/异维 CASE、Topic 和过滤测试 | 不对 NULL search_model 猜测兼容模型 |
| Dense query vector 复用 | PASS | 测试和诊断每请求 1 次 embedding，主题/兜底共享 | 上下文查询选择另见 A-01 |
| 预定有界 fallback、老记忆机会 | PASS | routing 消费、无链接记忆、计数及 SQL LIMIT | 无主题复用全局正常通道，无重复票；上限由 dense/bm25 配额控制，而非另做第二条相同全局 SQL |
| BM25 真正检索 UserMemory | PASS | 25 项 lexical 测试，16 项真实 pg_search 集成；最终 --check ready | 独立于 Entry 索引 |
| BM25 参数化/空输入/特殊字符/限额 | PASS | 原有 literal/SQL 注入样式/中文/超长/invalid limit 测试 | 特殊字符串作为搜索值，不作为 SQL 执行 |
| 所有通道 ACL/active/有效期早于 LIMIT | PASS | 真 SQL、跨用户及 A1/A2、伪造 Topic/Link、时间测试 | 额外构造 User B 30 条更重复关键词记忆，未挤走 A 的 Top-1 |
| BM25 缺索引/错误、strict/non-strict | PASS | 真实索引缺失场景、Mock backend、实际 SQL 除零异常及 savepoint 恢复 | 成功通道保留，不放宽授权，不虚报缺失通道为成功 |
| 实际卸载 pg_search 后的运行 | BLOCKED | 本轮不卸载既有扩展；未提供第二个无扩展实例 | 缺扩展逻辑通过 Mock 验证；正常真实 BM25 已实测，不混淆两者 |
| RRF 公式/去重/UUID/稳定/Structured 配额 | PASS | 7 项纯测试和独立数值计算 | 不使用 entry_id，也不融合原始距离分数量纲 |
| Hydration 批量读取、重授权、排序/状态/删除 | PASS | 专项测试；诊断删除合成候选后结果空、filtered_count=1；候选批次仅 1 次完整正文 SELECT | 无越权补齐，无逐候选正文 N+1 |
| 指代消歧后的 BM25 正文召回 | FAIL | 同一目标明确 RRF 查询返回 ID，指代查询为空 | A-01，P1 |

**NOT_APPLICABLE：**PR-4 Reranker/CoverageChecker/ContextBuilder、PR-5 正式 Chat 切换、PR-6 生命周期和事实抽取、PR-7 完整 A/B 质量评测不在本轮通过门槛内。`tests/evals/memory` 的数据适配与离线测试不等同于已经完成 PR-7。没有因这些能力尚未实现而报缺陷。

## 4. 关键代码路径与真实数据库证据

### 4.1 Legacy 与保存路径

`/api/chat` 的 `api_chat.py:977` 在原有 memory enabled 条件下，调用 `UserMemoryAdapters.pull_memories` 和 `search_memories`，按 id 去重。新配置不会自动把此处重定向到 topic pipeline；topic dispatch 仍由 `require_available_pipeline` 阻止提前启用。

原 save_memory 保存 raw/vector/search_model，非默认 Agent 写 agent FK，默认 Agent 归一为 NULL。显式新接口 `save_memory_with_topics` 检查用户设置，以线程敏感桥接进入原子事务，复用旧保存，然后 ensure_topic_path、link_memory_topics，最后补 hash/version。Topic 和 Link 的普通保存重新检查数据库中的端点归属；普通 update/bulk_create 可以绕过模型 clean，因此 Retriever 的再次校验是必要的，现有恶意关联测试确实覆盖了此风险。

Migration 0101 依赖 0100，只增加字段、表、索引和约束；未改变原 raw/vector/PK/旧 FK。backfill dry-run 不写，apply 逐行事务，仅补 hash 和已有 Link 的版本，不根据文本臆造主题、不改变 updated_at 的旧近期记忆语义。

### 4.2 Analyzer 与 Router

Analyzer：rule_plan → bounded recent_context → llm_decision → 必要时一次既有 Provider 分发 → 严格 schema/evidence 校验 → MemoryQueryPlan。异常回退 rules_fallback，日志仅记录模式、耗时和异常类型。规则充分时不调用模型；无上下文的模糊指代保留不确定性。

Router：先匹配 canonical_path，再通过 PostgreSQL 字面正则匹配归一化名称与 JSON alias，之后按证据处理同名歧义、有限父节点及摘要子节点扩展。权限过滤在每次查询内，投影只有 metadata。其 alias 归一化及 exact 后证据构造存在已复现问题，不因此否定全部正常匹配测试。

### 4.3 Retriever、BM25、RRF 与 Hydration

Retriever：统一授权 scope → 在正文召回前决定主题/global/unlinked 范围 → Structured → Dense → BM25 → 预定 fallback → RRF/结构化保留 → 重新授权批量取正文。没有返回不足后重跑 Analyzer/Router 的路径；ORM 查询经 thread_sensitive 顺序运行，没有 asyncio.gather 共享连接。

Dense 的 WHERE 限定 user/agent/status/时间/Topic/search_model/vector_dims，并用 CASE 保护 cosine 运算，防止优化器重排时计算异维向量。BM25 使用 Value 参数化字面文本和独立 UserMemory 索引，返回 ID/分数/1-based rank；没有调用 Entry adapter。

本轮捕获的真实外层 SQL 结构为：

```sql
SELECT id, pdb.score(id) AS bm25_score
FROM database_usermemory
WHERE status = %s AND user_id = %s AND agent_id = %s
  AND (valid_from IS NULL OR valid_from <= %s)
  AND (valid_to IS NULL OR valid_to > %s)
  AND (expires_at IS NULL OR expires_at > %s)
  AND EXISTS (...授权且精确 scope 的 TopicLink...)
  AND (raw ||| %s)
ORDER BY bm25_score DESC, id ASC LIMIT 1;
```

上例是为阅读简化的结构；未经简化的实际 SQL 保存在 `probe-final.log` 的 `RANKED_SQL_BEGIN/END`，插值仅含合成 fixture 值。代码中的查询值使用绑定参数。inner EXISTS 的 LIMIT 1 仅判断合法关联是否存在，不是先截断全体用户候选。外层 Top-K 前已经具有全部 ACL 和有效期约束。

RRF 独立计算，Dense `[M1,M2,M3]` 与 BM25 `[M2,M4,M1]`，k=60 的实际结果为：

| 顺序 | Memory | 实际分数 | 手算 |
|---:|---|---:|---|
| 1 | M2 | 0.03252247488101534 | 1/62 + 1/61 |
| 2 | M1 | 0.032266458495966696 | 1/61 + 1/63 |
| 3 | M4 | 0.016129032258064516 | 1/62 |
| 4 | M3 | 0.015873015873015872 | 1/63 |

Hydration 在融合后再次应用 User/Agent/status/时间条件，按候选 ID 一次批量取完整对象，再按融合顺序重排。诊断中候选被删除后返回空，filtered_count=1；没有为了补足数量放宽权限。

### 4.4 BM25 实际索引状态

本轮初始和测试后只读检查均确认：

```text
Database: test_memory_pr01
PostgreSQL version: 15.19 (Debian 15.19-1.pgdg12+2)
pg_search version: 0.26.3
pgvector version: 0.8.7
BM25 index name: khoj_user_memory_bm25_v1
BM25 index table: public.database_usermemory
BM25 index status: ready: valid managed Memory BM25 index
BM25 index definition: CREATE INDEX khoj_user_memory_bm25_v1 ON public.database_usermemory USING paradedb (id, ((raw)::pdb.icu), user_id, agent_id, status, memory_type, valid_from, valid_to, expires_at)
```

`--check`/`--dry-run` 的代码路径不执行 DDL。创建路径对版本、列、目标表、索引定义与权限做预检，带有限锁/语句超时、advisory lock 和事务后核实。幂等测试只运行于隔离测试库。生命周期测试比较 Entry 全部索引定义前后相同；当前该测试库没有 Entry ParadeDB 索引，不能据此声称验收了业务库 Entry 实际索引的查询性能。

### 4.5 五类跨组件诊断与性能

临时脚本直接调用真实 Analyzer → Router → Retriever，只有模型/embedding 边界替换；Topic、Memory、pgvector 和 BM25 均为真实数据库组件。构造 User A/User B、A1/A2、30 条其他用户高关键词重复记忆及无 Link 的旧记忆。

| Case | 实际行为 | Analyzer/Router/LLM 次数 | embedding 次数 | 判定 |
|---|---|---|---:|---|
| 明确 Khoj/BM25 | 找到授权路径，Dense/BM25 对同一 Memory 累积 RRF | 1/1/0 | 1 | PASS |
| 近期上下文指代 | Mock 增强得到 BM25；返回相关 Active Task 的 Structured 候选 | 1/1/1 | 1 | PASS，正文关键词消费另见 A-01 |
| 隐含早餐约束 | 无字面相似度要求，通过 Structured 返回花生过敏 | 1/1/0 | 1 | PASS，污染候选反例见 A-02 |
| 未知项目、无历史 | 不编造路径，保留指代，返回授权的无 Link 兜底候选 | 1/1/0 | 1 | PASS |
| 越权高相关数据 | 结果仅属于 User A/A1；Top-1 没有被 User B/A2 挤占 | 1/1/0 | 1 | PASS |

最近一次单请求实测毫秒数（合成小数据、Mock 模型、无并发，**不是生产延迟或 P95/P99**）：

| Case | Analyzer | Router | Retriever | 全链路 |
|---|---:|---:|---:|---:|
| 明确主题 | 1.118 | 25.797 | 55.665 | 82.644 |
| 上下文指代 | 0.849 | 20.672 | 49.587 | 71.167 |
| 早餐约束 | 0.178 | 10.593 | 29.565 | 40.392 |
| 未知主题 | 0.242 | 11.025 | 26.593 | 37.920 |
| 跨用户干扰数据 | 0.094 | 21.058 | 38.656 | 59.859 |

一次指定主题 Hybrid + 预定 unlinked fallback 实测 32 条 SQL，其中 3 条候选排序查询、1 条完整 Memory 正文 SELECT；其余为权限/Topic/目录/事务查询。没有逐条正文 N+1 或重复生成 embedding，但重复目录和授权检查值得后续优化。没有分别测量 structured/dense/bm25 分支毫秒数，因此不编造这些指标。Analyzer 的 wait_for 可限制调用方等待，但不能终止已在线程中运行的同步 Provider；这项既有实现限制尚无真实慢 Provider 压力测量。

## 5. 本轮实际执行的测试

所有数量从本轮 JUnit/退出码及日志读取；含重复执行项，**不能将表中 PASS 简单相加当作唯一测试数**。

| 命令（工作目录为仓库根） | PASS | FAIL | SKIP | 结果 |
|---|---:|---:|---:|---|
| `.venv/bin/python -m pytest -q -c tests/evals/memory/pytest.ini tests/evals/memory/test_eval_adapters.py --junitxml=/tmp/khoj-memory-acceptance/eval.xml` | 26 | 0 | 0 | PASS，纯离线数据适配/评测工具，不是完整 A/B |
| `.venv/bin/python -m pytest --noconftest -c /dev/null -q tests/test_memory_rank_fusion.py tests/test_memory_feature_flags.py --junitxml=/tmp/khoj-memory-acceptance/pure.xml` | 31 | 0 | 0 | PASS，无 DB/Provider |
| `run.py -q <10 个 Memory 文件，见下方> --junitxml=/tmp/khoj-memory-acceptance/memory.xml --log /tmp/khoj-memory-acceptance/memory.log` | 183 | 0 | 16 | PASS，16 项真实扩展场景按开关跳过 |
| `run.py --real-bm25 -q tests/test_memory_bm25.py --junitxml=/tmp/khoj-memory-acceptance/bm25.xml --log /tmp/khoj-memory-acceptance/bm25.log` | 25 | 0 | 0 | PASS，其中 16 项真实 pg_search 场景 |
| `run.py -q <6 个 RAG/DeepSeek 文件，见下方> --junitxml=/tmp/khoj-memory-acceptance/regression.xml --log /tmp/khoj-memory-acceptance/regression.log` | 203 | 0 | 0 | PASS，RAG 49 + DeepSeek 154 |
| `run.py -q tests/test_bm25_retriever.py --junitxml=/tmp/khoj-memory-acceptance/entry-bm25.xml --log /tmp/khoj-memory-acceptance/entry-bm25.log` | 18 | 5 | 1 | FAIL，原有 Entry 基线问题 B-01；无扩展状态测试因已安装扩展跳过 |
| `run.py probe --log /tmp/khoj-memory-acceptance/probe-final.log` | 不计 pytest 数量 | 不计 pytest 数量 | — | 退出码 0 表示诊断执行完成；输出同时包含通过路径与已复现缺陷，不能将其写为全部 PASS |
| `.venv/bin/python /tmp/khoj-memory-acceptance/pure_probe.py` | 不计 pytest 数量 | 不计 pytest 数量 | — | 配置/Mock 消歧/RRF 数值诊断，结果在 pure_probe.log |
| `run.py inspect` 及 `run.py inspect --log /tmp/khoj-memory-acceptance/environment-final.log` | — | — | — | 只读目录/迁移检查通过，1 个 staticfiles 环境警告 |
| `ruff check`（本轮 Memory 实现、migration、命令及 9 个 Memory 测试文件）；`git diff --check` | — | — | — | PASS，未执行 --fix |

表中 `run.py` 的完整前缀均为 **`.venv/bin/python /tmp/khoj-memory-acceptance/run.py`**。

10 个 Memory 文件的实际顺序：

```text
tests/test_memory_feature_flags.py tests/test_memory_schema.py
tests/test_memory_topic_index.py tests/test_memory_backfill.py
tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py
tests/test_memory_retrieval.py tests/test_memory_rank_fusion.py
tests/test_memory_bm25.py tests/test_memory_settings.py
```

6 个 RAG/DeepSeek 文件的实际顺序：

```text
tests/test_rank_fusion.py tests/test_hybrid_retrieval.py
tests/test_hybrid_search.py tests/test_hybrid_chat.py
tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py
```

runner 固定 `DJANGO_SETTINGS_MODULE=khoj.app.settings`、`POSTGRES_DB=memory_pr01`、`POSTGRES_HOST=127.0.0.1`、`POSTGRES_PORT=15432`、`PGCONNECT_TIMEOUT=5`、`USE_EMBEDDED_DB=false`、`HF_HUB_OFFLINE=1`、`TRANSFORMERS_OFFLINE=1`，由 pytest 的 `--reuse-db` 使用 `test_memory_pr01`；只有 `--real-bm25` 才设 `KHOJ_TEST_BM25=1`。inspect/probe 则显式连接 `test_memory_pr01`，并在运行前检查库名。该 runner 不创建数据库或安装扩展，测试写入由既有 pytest fixtures 负责。

可用同样环境直接运行 `uv run pytest -q <上述文件>` 重现既有用例；本轮使用已有 venv 的 pytest.main，未安装或更新依赖。临时 probe 的完整可执行代码、完整 SQL 和输出均保留在 `/tmp/khoj-memory-acceptance/`；关键缺陷也在下节提供不依赖随机 PK 的复现步骤。

现有测试对 user/agent/状态/时间/模式、合法及非法 JSON、特殊文本、RRF 数学值等并非只做“返回数量”断言；具有真实 PostgreSQL 证据。**但单组件测试通过仍未覆盖多个跨组件契约与语言边界，不能推出阶段全面通过。**

## 6. 发现的问题

### A-01：消歧关键词没有进入正式正文召回

- **严重程度：P1；已复现。所属阶段：PR-2/PR-3 接口，主要修复点在 PR-3。**
- **位置：**`src/khoj/processor/memory/query_analyzer.py:328`；`retrieval.py:201`、`:204`。
- **实际行为：**Analyzer 输出 `retrieval_queries=('继续刚才的工作', 'RRF')`，Router 正确选中 alias=RRF 的真实 Topic；Dense 固定拿第一个非空查询，BM25 固定拿 plan.query，新增上下文关键词均没有用于正文排名。在 bm25 模式，指代查询返回空，明确 `RRF 参数` 查询返回目标。
- **预期行为：**在同一个预定检索批次中，消费已经完成消歧、具有证据支持的查询信息；不能把新增关键词永久放在永不使用的位置。无需新增第二轮规划或多次 embedding。
- **复现步骤：**建立 Topic FactTopic、alias `RRF`，关联 UNCLASSIFIED Memory `RRF k 60`；history=`我们正在检查 RRF 参数。`；query=`继续刚才的工作`；Mock 增强返回实体/hint RRF、未消歧列表空；运行完整链路，mode=bm25。对照明确 query=`RRF 参数`。
- **证据：**`probe-final.log` 的 context_lexical_gap：target=1100、reference_ids=[]、explicit_ids=[1100]；Analyzer/Router/LLM 均只调用一次。
- **影响范围：**依靠近期上下文识别对象的合法记忆，尤其非 Structured 类型，在 BM25 模式可完全漏召回；Hybrid 的 Dense 也未利用新增上下文。不是 Provider 不可用或权限限制造成。
- **建议修复：**在现有契约内明确首选语义查询/词法关键词的消费规则，将有证据的消歧信息用于当前批次；保持最多一次 embedding 和无后置 Planner。补充“明确查询有结果、同对象指代查询也有机会召回”的集成测试。

### A-02：`nut` 子串把项目时限当成饮食约束并挤掉过敏记忆

- **严重程度：P1；已复现。所属阶段：PR-3。**
- **位置：**`src/khoj/processor/memory/retrieval.py:113`、`:115`、`:122`、`:134`。
- **实际行为：**裸正则分支 `nut` 命中 `minutes`。四条高 importance 的 `Project build must finish in N minutes` 被识别为早餐相关 constraint，占满默认 structured_top_k=4；importance 较低的真实花生过敏记忆没有进入候选，其他通道也未召回它。
- **预期行为：**Structured 应为当前任务相关约束保留机会；项目构建时限不是饮食信息，不应因子串偶合占满配额。
- **复现步骤：**同一授权 Agent 建立一条 `用户对花生过敏` constraint（importance=.1），四条上述项目 constraint（importance=1）；保持默认配额；query=`推荐适合我的早餐。`。使用固定 embedding 让过敏正文与 query 的 Dense 距离超过阈值，验证 Structured 的独立保护作用。
- **证据：**`probe-final.log` 的 dietary_substring_gap：allergy=1063，returned=[1104,1103,1064,1102,1101]，allergy_present=false，structured=4、dense=1、bm25=0。之前同一五类基础链路、没有这些干扰约束时，过敏记忆被 Structured 召回。
- **影响范围：**早餐/饮食约束召回可受常见英文非食物词干扰。当前尚未接 Chat，因此未观察到实际错误医疗/饮食回答；这里认定的是候选召回缺陷，不是推测已经造成用户伤害。
- **建议修复：**对英文食物词使用词边界或受控词形，并审查其他宽泛子串；用非食物干扰约束验证默认配额下仍能保留相关约束。无需实现 PR-4 复杂 Reranker。

### A-03：匹配一个显式路径后丢弃独立中文 alias 证据

- **严重程度：P2；已在真实 PostgreSQL 复现。所属阶段：PR-2 Router。**
- **位置：**`src/khoj/processor/memory/topic_router.py:76`、`:80`、`:82`。
- **实际行为：**只要存在 exact path，构造后续匹配 evidence 时便排除整个 plan.query。Analyzer 没有将未引用的中文别名单独提为实体；剩余 Latin hints 又被 path 组件去重，从而漏掉另一主题。
- **预期行为：**路径去重只应抑制重复组件，不应删除其他独立主题证据。
- **复现步骤：**建立 `Khoj/RAG/BM25` 和另一个 Topic Other/Lexical，alias=`词法检索`；让规则 Analyzer 分析 `Khoj/RAG/BM25 和 词法检索参数`，再路由。
- **证据：**probe-final 的 independent_alias_after_path：expected_topic=20，selected=[18,17,16]，missing=true、fallback=false；选中的仅显式路径及其父节点。
- **影响范围：**明确多主题请求中的中文 alias，以及可能被实体分词截断的 C++ 等证据；不是越权问题。现有测试手动提供 Provider hint，未覆盖此输入。
- **建议修复：**保留原查询的独立证据，仅排除已覆盖路径组件的重复匹配。

### A-04：SQL lower 与 Python casefold 不一致导致 Unicode alias 失配

- **严重程度：P2；已在真实 PostgreSQL 复现。所属阶段：PR-2 Router。**
- **位置：**`src/khoj/database/adapters/memory.py:219`；`src/khoj/processor/memory/topic_router.py:80`、`:94`。
- **实际行为：**Python 将 `Straße` casefold 为 `strasse`，SQL alias 仅 lower 为 `straße`。SQL 预筛选不命中，后续 Python 正确匹配没有机会运行。
- **预期行为：**同一归一化契约应贯穿 SQL 候选过滤和 Python 匹配。
- **复现步骤：**建立名称 UnicodeTopic、alias=`Straße`；query/hint=`Straße 参数` / `Straße`，在同一用户/Agent 下路由。
- **证据：**probe-final 的 unicode_alias：expected_topic=21，selected=[]、missing=true；无其他重名或权限干扰。
- **影响范围：**具有 casefold/lower 差异的 Unicode 别名。alias 内空白折叠还存在同类静态疑点，但本轮没有用实际 DB 单独复现，不将其记为已发生事实。
- **建议修复：**统一持久化别名的规范化形式或实现等价、安全、有界的查询规范化，避免 SQL 预过滤丢失合法候选。

### A-05：当前查询已含实体时，上下文印证不能清除指代

- **严重程度：P2；纯 Python + Mock 已复现。所属阶段：PR-2 Analyzer。**
- **位置：**`src/khoj/processor/memory/query_analyzer.py:313`、`:314`。
- **实际行为：**grounded 只考虑“不在当前 plan.explicit_entities 中”的实体。历史已经明确 BM25，LLM 也返回 BM25 并说明无未消歧指代，但 query 中已出现 BM25 时反而不能清除 `刚才的`。
- **预期行为：**上下文证据可以印证当前实体，消歧不应要求一定新增一个实体。
- **复现步骤：**history=`我们正在修改 Khoj 的 BM25 参数。`；相同 Mock 输出 explicit_entities/topic_hints BM25、unresolved=[]；分别分析 `继续刚才的工作` 和 `继续刚才的 BM25 工作`。
- **证据：**pure_probe.log：前者 refs=()，后者 refs=('刚才的',)，两者均只调用一次 Mock LLM。
- **影响范围：**不必要地启用全局 fallback，扩大同用户授权范围内的候选噪声；没有扩大 User/Agent 权限。
- **建议修复：**依据上下文是否支持实体/指代消歧判断，不以“实体此前是否已出现”为必要条件。

### A-06：程序化 router_max_parents 接受小数后在 Router 崩溃

- **严重程度：P2；已复现。所属阶段：PR-0/PR-2 配置边界。**
- **位置：**`src/khoj/processor/memory/config.py:71`；`src/khoj/processor/memory/topic_router.py:139`。
- **实际行为：**`replace(MemoryConfig(), router_max_parents=1.5)` 构造成功；route_sync 将其传给 range(min(...))，抛 TypeError。
- **预期行为：**整数预算应在配置构造时拒绝非法类型，而不是进入数据库路由后崩溃。
- **复现步骤：**构造上述 config，对任意授权用户路由普通 BM25 QueryPlan。
- **证据：**pure_probe 的 PROGRAMMATIC_CONFIG_ACCEPTED 和 probe-final 的 fractional_parent_budget outcome=TypeError。
- **影响范围：**程序化配置/实验参数覆盖；不是核心环境字符串解析失败。bool 等类型也被部分预算接受，但本轮没有将其直接等同于已发生崩溃。
- **建议修复：**统一预算类型校验，明确排除 bool，并在配置入口抛清晰 ValueError。

### B-01：原有 Entry BM25 的默认 original_query=None 导致 TypeError

- **严重程度：P1；已复现；已有基线缺陷，不属于记忆升级新增回归。所属阶段：既有文档 RAG。**
- **位置：**`src/khoj/database/adapters/__init__.py:2203`，`raw_query + original_query`；参数默认值在 `:2176`。
- **实际行为：**直接调用 `EntryAdapters.search_with_bm25('BM25', user, max_results=2)` 时先抛 TypeError，未进入预期查询/异常处理。
- **预期行为：**可选参数的默认值应可安全处理，正常返回或传播真正的 DB 错误。
- **复现步骤：**运行本轮表中的 `tests/test_bm25_retriever.py`；五个失败包括 test_returns_existing_contract、三组 test_parameterized_query_filters_before_limit、test_database_failure_is_not_silenced。
- **证据：**entry-bm25.xml / entry-bm25.log：18 passed、5 failed、1 skipped，五处均为相同的 str + None TypeError；`git show HEAD:src/khoj/database/adapters/__init__.py` 确认该行在 HEAD 中已存在，本轮 hash 未变。
- **影响范围：**省略 original_query 的直接 Entry lexical/hybrid 调用；不能据此断言所有 Chat RAG 都失败，实际 search_documents 传入原始 query 的 49 项文档回归已通过。
- **建议修复：**另行获准后以小范围修复处理可选值，并重跑此文件及文档模式测试；本轮不修改文档代码或测试。

## 7. 已知测试盲区与证据边界

| 项目 | 范围/状态 | 后续需要 |
|---|---|---|
| 本阶段应有的缺陷回归 | A-01～A-06 的现有用例缺失；本轮仅诊断确认，没有补写仓库测试 | 修复时补入正式回归，不能仅保留 /tmp 脚本 |
| Legacy memory-enabled HTTP→Prompt | BLOCKED；旧方法和关闭记忆的 transport 测试不能完整替代 | 另行补一个启用记忆、Mock Provider 的 HTTP/WebSocket 场景 |
| 真实迁移历史数据规模 | 已验证 0100→0101 单条历史 Memory 的 raw/vector/PK/user/search/时间戳精确保留，agent=NULL | 未实测业务全量库、多个非空 Agent/来源关系历史样本，不承诺所有现实脏数据均通过 |
| 真实 pg_search 缺扩展实例 | 未卸载扩展，缺失逻辑靠 Mock；SQL 失败和缺索引则有真实验证 | 若需完整环境矩阵，另提供独立无扩展 PostgreSQL；本轮不安装/卸载扩展 |
| 真实远端 Provider 及模型质量 | 用户明确禁止收费调用，均为 Mock/离线；正常/非法 JSON/错误/超时处理有测试 | 真实服务可用性、延迟、token 费用不能从本轮推出；不是本阶段阻断缺陷 |
| Dense 模型演进 | 实测异模型、异维过滤；NULL/其他 search_model 不参与当前向量计算 | 未覆盖同一 SearchModelConfig 被原位改为不同权重后的兼容判断；不要求本 PR 自动迁移 embedding |
| 海量 Topic/并发规模 | 有界扩展及小规模并发建 Topic 测试通过 | 没有大规模 Topic/alias、真实并发检索和连接压测；实验阶段可延后 |
| 全仓库 suite | 本轮运行所有指定回归及额外 Entry 单元文件，没有运行整个 pytest suite | 不能把 402 项通过写为全仓库通过 |
| 前端构建 | Django check 有 staticfiles.W004：`src/khoj/interface/compiled` 不存在 | 环境告警，未证明会影响本轮后端记忆组件；没有前端 UI 验收 |
| PR-4～PR-7 | NOT_APPLICABLE | 最终问答质量、Coverage、Context token 预算和完整新旧 A/B 非本阶段门槛 |

没有仅靠 Mock 声称真实 BM25 通过；本轮 16 项真实 SQL 集成与完整查询链路实际执行。没有仅比较行数声称迁移无损；现有迁移测试比较关键字段完整元组。也没有将静态怀疑（如 alias 内空白折叠、真实 Provider 线程长期运行）写成已经在业务环境发生的事故。

## 8. 后续建议

**必须修复，进入 PR-4 前：**

1. A-01：统一消歧后的语义/词法查询消费规则，使本轮“指代为空、明确查询有结果”的反例通过。
2. A-02：纠正饮食词子串误命中，确保干扰约束存在时仍有相关过敏候选机会。
3. 为两项修复补正式集成回归，并重跑 402 项核心/指定回归。不能用 PR-4 Reranker 掩盖上游没有召回目标的问题。

**建议修复或补验证：**

- A-03～A-06；特别是本项目多语言 alias 和多主题查询属于可预期输入。
- 补 Legacy memory-enabled 的实际 transport/prompt 注入场景，以及更多非空 Agent 的历史迁移样本。
- B-01 另开允许范围内的小修复，使文档 BM25 基线重新变绿；与 Memory PR-0～PR-3 的责任归属分开记录。

**可以延后：**

- 降低反复读取数据库目录和校验 scope 的固定 SQL 开销，优化前保持 ACL 一致性。
- 真远端 Provider/embedding 联调、大规模 Topic/并发、生产分位延迟。
- PR-4 Reranker/Coverage/ContextBuilder、后续 Chat 切换与完整 A/B；这些不应在本次只读验收中提前实现。

## 9. 最终验收意见

| 问题 | 最终意见 |
|---|---|
| PR-0 是否通过 | **有条件通过**：配置、隔离、旧 adapter 与默认链路冻结有证据；memory-enabled HTTP→Prompt 完整场景仍缺现成测试，程序化父预算有 P2 |
| PR-1 是否通过 | **通过（限本报告实测样本）**：Schema、Topic/Link、原子性、backfill 和迁移样本保真均通过；不代表业务全量迁移已执行 |
| PR-2 是否通过 | **有条件通过**：规则、一次增强、降级、常规路由/权限通过；存在 A-03～A-05 等 P2 与 A-01 跨组件契约问题 |
| PR-3 是否通过 | **不通过**：A-01、A-02 两项 P1 已通过真实组件/数据库诊断复现，现有单元及 SQL 测试未覆盖 |
| 是否存在阻断性问题 | **未确认 P0 安全/数据损失问题；存在进入 PR-4 前必须修复的 P1 功能门槛** |
| 是否适合继续 PR-4 | **当前不建议直接实施 PR-4**；应先修复并正式验证两项 P1 |
| 后续继续的条件 | 修复 A-01/A-02、补正式回归、重跑指定集合；接受并记录其余 P2/测试盲区及独立 Entry 基线问题的处理安排 |

本结论基于本轮代码、实际测试和可复现反例；不是为了证明前次实现报告正确。本轮只出具验收，不自动修复。
