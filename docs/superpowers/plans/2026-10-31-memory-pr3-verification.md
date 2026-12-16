# Khoj Memory PR-3 实现与验收报告

日期：2026-10-31（Asia/Shanghai）。代码留在当前工作树；没有 commit、push 或创建 PR。

## 1. 现状审查与修改清单

起始分支 `feature/bm25-hybrid-search`，HEAD `d9a7ac9c37862f6ce9ed9cf239510eee258ff64c`。暂存区为空。起始已有的模型、三个 provider utils、PR-0～PR-2 文件和测试全部保留。本次没有改动这些 provider、模型、迁移或旧 adapter 文件。

实际 UserMemory 主键为整数；`embeddings` 为不限定维数的 pgvector，`search_model` 为 SearchModelConfig 外键。已有五类 memory_type、三类 status、valid_from/valid_to/expires_at，以及多对多 TopicLink。PR-2 的两个冻结 dataclass 可直接消费。

| 状态 | 文件 | 作用 |
|---|---|---|
| 扩展既有文件 | `src/khoj/processor/memory/contracts.py` | 新增冻结的 MemoryHit、MemoryRetrievalResult，保持 PR-2 契约不变 |
| 扩展既有文件 | `src/khoj/processor/memory/config.py` | 独立候选配额、RRF 参数、查询长度及环境变量校验 |
| 新增 | `src/khoj/processor/memory/retrieval.py` | 独立异步入口、统一 ACL、结构化/Dense/兜底编排和二次授权 Hydration |
| 新增 | `src/khoj/processor/memory/bm25.py` | UserMemory.raw 参数化词法检索、索引可用性检查、明确异常 |
| 新增 | `src/khoj/processor/memory/rank_fusion.py` | 纯计算 Memory RRF、去重、来源排名与结构化保留配额 |
| 新增 | `src/khoj/database/management/commands/setup_memory_bm25_index.py` | 独立索引 check/dry-run/create、列/版本/定义检查、幂等创建 |
| 新增 | `tests/test_memory_retrieval.py` | 25 项：真实 ORM/pgvector、权限、有效性、编排、结构化相关性、Hydration |
| 新增 | `tests/test_memory_rank_fusion.py` | 7 项：确定性 RRF、UUID、来源、配额及参数校验 |
| 新增 | `tests/test_memory_bm25.py` | 25 项：安全降级、真实 SQL、索引管理、恶意 Topic、有效性、特殊字符 |
| 新增 | `docs/superpowers/plans/2026-10-31-memory-pr3.md` | 实施计划与设计决策 |
| 新增 | 本报告 | 实际验收证据、复现命令及边界 |

上述“既有”文件在任务开始时尚未被 Git 跟踪，因此 git status 仍显示为 untracked，不代表本次从零创建。工作树原有四个 tracked 修改文件列表未增加，HEAD 和暂存区未变化。

## 2. MemoryRetriever 设计

调用 `await MemoryRetriever(config).retrieve(user=..., agent=..., plan=..., routing_result=..., now=...)`。可注入固定时区时间，便于复现实验。整个批次经 `sync_to_async(thread_sensitive=True)` 在 ORM 线程顺序运行，无 ORM 并发。

1. **先规划范围。** 校验持久化用户和 Agent；从路由、未消歧指代、是否有主题及授权范围内是否存在无 TopicLink 的历史记忆，决定正常主题范围和兜底范围。仅查询元数据存在性，不检查检索结果数量后重规划。
2. **统一权限。** 所有通道使用 `authorized_memory_queryset`：当前 user、当前实际 Agent 规则、active 状态、带时区的 `[valid_from, valid_to)` 和 expires_at。NULL 时间不设限制。Agent 重新从数据库读取；默认 Khoj 和 None 复用既有跨 Agent 读取语义，非默认 Agent 限定其自身，用户之间完全隔离。
3. **Topic 二次验证。** 使用 EXISTS 校验当前用户、active Topic、Agent/scope_key、以及 Memory 与 Topic 的精确归属。伪造 Topic ID 和绕过模型验证插入的跨作用域关联都不能代替 Memory ACL。持久化默认 Agent 不允许伪装成自定义 scope。
4. **Structured。** 从 preferred_types 与已知 required_slots 选择 constraint、active_task、core_profile，相关主题内限额召回；可显式允许全局 constraint。无主题时不全局保留无关 profile/task。饮食/过敏 slots 对主题内和全局约束均应用轻量相关词规则，避免高 importance 的项目约束挤走食物过敏。按类型优先级、importance、updated_at、PK 稳定排序。寒暄不召回正文。
5. **Dense。** 最多使用 PR-2 的第一个非空 retrieval_query，否则使用原 query；每次调用只生成一个 embedding，主题与兜底共享。只比较当前 search_model，且用 vector_dims 及 CASE 保护 cosine 运算，防止优化器重排过滤条件时计算异维向量。候选仅拉 ID、距离。权限、Topic 和有效性过滤均在 LIMIT 前生效。
6. **BM25。** 使用独立 UserMemory 索引和 `raw ||| %s`、`pdb.score(id)`；文本作为 Value 参数绑定，不使用查询 DSL。清理 NUL，默认最多 4000 字符；结果配额限定在 0～100000。统一授权 queryset、Topic EXISTS 与状态/时间约束保留在同一 SQL 内，之后再按分数和 PK 排序截断。语法参考 [ParadeDB 官方 v2 API 说明](https://www.paradedb.com/blog/v2api)，本次另有实际 0.26.3 SQL 验证。
7. **有界 Fallback。** 路由明确需要、无主题或有未消歧指代时用授权全局范围；成功匹配主题但有无链接历史记忆时，只为这些旧记忆开放独立配额。默认 4 条，范围在候选查询前确定。无主题时复用已经执行的全局正常通道，不重复 SQL 或增加重复 RRF 票。Hybrid 优先复用 Dense embedding；Dense 不可用时仍执行预先确定的 BM25 兜底。它是同批次的预定通道，不是根据覆盖度触发的再次召回。
8. **融合与 Hydration。** 对 Dense、BM25、独立兜底列表按真实 memory_id 去重，以列表位置的 1-based rank 计算 `sum(1/(60+rank))`。每列表同一 ID 只投一票；原始距离/分数量纲不参与 RRF。先保留默认 2 个相关 Structured 候选，再从融合候选填满默认 final_top_k=10，不重复输出。相同分数按 PK 字符串稳定排序，兼容 UUID。融合后重新构造授权/有效性 queryset，一次批量读取完整 UserMemory，按融合顺序重排；删除、状态变化或越权候选被丢弃并记录 filtered_count，不放宽权限补齐。

`hits` 与 `memories` 一一对应；hits 保留融合分数和 source_ranks。结果还包含 requested_mode、actual_mode、degraded_sources、source_counts、fallback_used、filtered_count、latency。fallback_used 表示本批次预先启用/复用兜底能力，不保证一定产生候选。

模式与文档 `KHOJ_RETRIEVAL_MODE` 完全独立。vector 不运行正常 BM25，bm25 不调用 embedding，hybrid 独立运行两通道。严格 BM25 模式传播 MemoryBM25Unavailable；非严格模式标记降级，保留成功通道；两通道不可用时只保留合法 Structured 或返回空结果，不暗中改用子串搜索。SQL 通道使用事务 savepoint，失败不会污染调用方事务。实际 embedding 服务的 OpenAI APIError、requests 和 tenacity RetryError 也受安全降级处理。

配置为 `KHOJ_MEMORY_DENSE_TOP_K=20`、`BM25_TOP_K=20`、`STRUCTURED_TOP_K=4`、`STRUCTURED_RESERVED=2`、`FALLBACK_TOP_K=4`、`FINAL_TOP_K=10`、`RRF_K=60`、`RETRIEVAL_QUERY_CHARS=4000`，后七项同样以 `KHOJ_MEMORY_` 开头。上述配置必须为正的有界整数；standalone BM25 API 另允许 max_results=0。

## 3. BM25 索引报告

实际 PostgreSQL **15.19**，pgvector **0.8.7**，pg_search **0.26.3**。容器 `khoj-database-1`。只在 disposable `test_memory_pr01` 显式启用已安装的 pg_search 并创建 Memory 索引；未在用户业务库创建索引或修改记忆数据。

索引：`khoj_user_memory_bm25_v1`；表：`public.database_usermemory`；字段为 id、ICU 分词的 raw、user_id、agent_id、status、memory_type、valid_from、valid_to、expires_at。管理命令复用已有数据库目录数据类型、标识符引用与扩展兼容检查，不复用 Entry 检索业务或索引。

最终实际 `--check` 输出：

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

真实集成测试覆盖了索引创建、重复创建、原文/中文/特殊字符/超长输入、排序、用户/Agent/Topic/状态/时间过滤、Hybrid、缺少托管索引、恶意关联和缺失列检查。生命周期测试前后比较 Entry 的全部索引定义，确认 Memory 命令未改动 Entry 索引。服务启动不创建或重建索引，也不自动安装扩展。

普通部署管理入口（选定目标数据库环境后）：

```bash
uv run python src/khoj/manage.py setup_memory_bm25_index --dry-run
uv run python src/khoj/manage.py setup_memory_bm25_index --create
uv run python src/khoj/manage.py setup_memory_bm25_index --check
```

## 4. 实际测试与复现

本机临时 runner `/tmp/khoj-memory-pr3/run.py` 统一设置 POSTGRES_DB=memory_pr01、POSTGRES_HOST=127.0.0.1、POSTGRES_PORT=15432、USE_EMBEDDED_DB=false、HF_HUB_OFFLINE=1、TRANSFORMERS_OFFLINE=1、UV_NO_SYNC=1、UV_OFFLINE=1，实际执行 `uv run pytest`。pytest 使用既有 `--reuse-db` 连接 `test_memory_pr01`。常规调用开启 KHOJ_TEST_BM25=1；`full` 子命令关闭该标志。runner 只是本机验收辅助，不属于产品代码；也可用相同环境直接运行下列 pytest 文件。

| 实际命令/阶段 | 状态 | 结果 |
|---|---|---|
| `.venv/bin/python /tmp/khoj-memory-pr01/run_tests.py tests/test_memory_feature_flags.py tests/test_memory_topic_router.py` | PASS | 编码前 48 passed |
| 初始新增测试、BM25 模块缺失测试 | 预期 RED | 缺少 MemoryHit/模块而无法收集，记录于 `/tmp/khoj-memory-pr3/red.log` 和 `bm25-red.log` |
| 初次真实 BM25 执行 | 环境阻塞（已解决） | 测试库没有启用 pg_search，1 failed、30 passed、6 errors；仅在 disposable 测试库启用后通过 |
| 独立审查回归 | 预期 RED→GREEN | 复现并修复 Hybrid 兜底、provider 异常、结构化相关性、异常默认 scope、错误索引定义与缺失列检查 |
| `.venv/bin/python /tmp/khoj-memory-pr3/run.py -q tests/test_memory_retrieval.py tests/test_memory_rank_fusion.py tests/test_memory_bm25.py --junitxml=/tmp/khoj-memory-pr3/new-final.xml` | PASS | **57 passed**：25 retrieval、7 RRF、25 BM25，含 16 项真实扩展集成测试 |
| `.venv/bin/python /tmp/khoj-memory-pr3/run.py full -q tests/test_memory_retrieval.py tests/test_memory_rank_fusion.py tests/test_memory_bm25.py` | PASS / SKIP | **41 passed、16 skipped**，关闭真实扩展开关；基础测试不要求 pg_search，但仓库全局 fixture 仍要求 PostgreSQL/pgvector |
| 最终合并运行（下方完整命令） | PASS | **402 passed**，无 skip；4 个现有依赖弃用警告 |
| `timeout --signal=INT --kill-after=20s 180 .venv/bin/python /tmp/khoj-memory-pr3/run.py full -q --maxfail=1 --tb=short --junitxml=/tmp/khoj-memory-pr3/full.xml` | FAIL | **89 passed、3 skipped、1 failed**，首个已有 Entry BM25 问题后停止 |
| Ruff check、format --check（本次九个 Python 文件）和 `git diff --check` | PASS | All checks passed；9 files already formatted；无 whitespace error |

最终合并运行的完整实际命令：

```bash
.venv/bin/python /tmp/khoj-memory-pr3/run.py -q \
  tests/test_memory_retrieval.py tests/test_memory_rank_fusion.py tests/test_memory_bm25.py \
  tests/test_memory_feature_flags.py tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py \
  tests/test_memory_schema.py tests/test_memory_topic_index.py tests/test_memory_backfill.py \
  tests/test_memory_settings.py tests/test_rank_fusion.py tests/test_hybrid_retrieval.py \
  tests/test_hybrid_search.py tests/test_hybrid_chat.py \
  tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py \
  --junitxml=/tmp/khoj-memory-pr3/final.xml
```

其中原有 345 项：feature_flags 24、query_analyzer 33、topic_router 24、schema 9、topic_index 19、backfill 10、memory_settings 23、rank_fusion 19、hybrid_retrieval 11、hybrid_search 7、hybrid_chat 12、deepseek_provider 51、deepseek_structured_output 103。

**全仓库未通过的已有问题：** `tests/test_bm25_retriever.py::test_returns_existing_contract`，`src/khoj/database/adapters/__init__.py:2203` 在默认 `original_query=None` 时执行 `raw_query + original_query`，抛出 TypeError。已用 `git show HEAD:src/khoj/database/adapters/__init__.py` 确认该代码在任务开始的 HEAD 中已存在。本次遵守“不改文档 RAG”范围，不修复该既有问题。全仓库首个失败之后的其余测试为 **NOT RUN**，不能把定向回归通过表述为全仓库通过。

初期 sandbox 阻止数据库连接的尝试不计为产品失败；经批准在 sandbox 外运行本机 DB 测试。最终没有未解决的 Memory 测试环境阻塞。没有执行全仓库的在线 LLM/外部 embedding 服务验证；DeepSeek 回归测试验证本地行为，不能代表真实远端服务可用性。

## 5. 限制与 PR-4 契约

- 尚未实现 PR-4 Reranker、CoverageChecker、MemoryContextBuilder、冲突裁决或 Prompt 预算；PR-4 可直接消费 `MemoryRetrievalResult.hits`（memory_id、融合 score、source_ranks）和同序 `memories`，并检查 actual_mode/degraded_sources。
- Dense 仅比较当前 search_model；NULL/其他模型向量不混算，也不迁移 embedding。此类历史记忆仍可走 BM25 或合法 Structured；当前 search_model 下未分类且无 TopicLink 的记忆可走 Dense 兜底。数据库只记录模型配置 ID，不能识别同一配置被原位修改后的模型版本差异。
- Structured 的饮食相关性是小规模规则，不能覆盖所有约束领域；未知领域按类型和主题限额处理，不做语义事实推理。无主题时不主动全局预留 task/profile。
- 仅选一个 Dense 改写查询，不展开 PR-2 的多个查询；不把自然语言改写自动用作 BM25 DSL。不实现历史事实时段推理。
- 没有 pg_search 或兼容索引时，可使用 vector 模式；hybrid 非严格模式保留 vector，bm25 非严格模式仅保留合法 Structured 或返回空结果，并报告降级。严格模式抛出异常。用户业务库需另外显式创建 Memory 索引。
- 只对 PostgreSQL 15～18、pg_search 0.26.x 管理策略做兼容检查，真实运行验证版本为 PostgreSQL 15.19 / pg_search 0.26.3；其他组合没有声称实测。
- 独立审查报告的四项 Important 均已覆盖回归并修复，无遗留 minor。额外修正了索引定义比较和必要列预检；测试均先复现再修复。

## 6. 架构边界确认

1. 没有 Post-Retrieval Planning 或检索后 LLM 调用。
2. 没有覆盖度驱动的第二轮正式记忆检索。
3. 没有修改 Chat、WebSocket、Research/Image/Code 主链路；`KHOJ_MEMORY_PIPELINE=legacy` 保持原行为，topic 主链路仍未启用。
4. 没有修改 Entry RAG、旧 adapter、Entry 索引或旧记忆数据。
5. 没有修改 DeepSeek Provider；154 项 DeepSeek 定向回归通过。
6. 没有自动回填、生命周期更新、启动建索引、commit、push 或创建 PR。
