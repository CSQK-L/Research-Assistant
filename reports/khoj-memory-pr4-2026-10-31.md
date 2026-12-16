# Khoj Memory PR-4 实现与验证报告

日期：2026-10-31，Asia/Shanghai。结论基于本轮真实代码、独立审查和实际测试输出。

## 1. 结论与工作树保护

PR-4 的规则 MemoryReranker、带证据的 CoverageChecker 和受声明计数器预算限制的 MemoryContextBuilder 已实现，具备开展 PR-5 接入工作的接口条件。**没有接入 Chat；默认 UTF-8 字节计数明确属于估算，不能据此宣称严格满足任意模型的真实 Token 上限。** 注入实际模型计数器时，完整 `rendered_text` 按该计数器限制预算。

开始执行了 `git status --short --branch`、`git log -1 --format='%h %H %s'`、`git diff --name-status` 和 `git diff --cached --name-status`。HEAD 始终为 `d9a7ac9c37862f6ce9ed9cf239510eee258ff64c`，分支 `feature/bm25-hybrid-search`，暂存区为空。原先四个 tracked 文件修改及 PR-0～PR-3 的未跟踪文件都保留，没有 pull/reset/提交/推送/创建远端 PR。

在原工作目录实现，因为必需的 PR-0～PR-3 实现尚未提交，另建 HEAD 工作树会缺少前置代码。实现前保存了 src/tests/docs/reports 中既有文件的 SHA-256，最终核对既有文件仅 Memory `contracts.py`、`config.py`、`README.md` 三个发生变化，没有既有文件消失。证据：`/tmp/khoj-pr4/before.json`、`preservation.json`。

## 2. 前置检查

实际契约：

- `MemoryQueryPlan` 包含 query、required_slots、preferred_types、token_budget、task_kind、explicit_entities、retrieval_queries、time_start/end 等。
- `TopicRoutingResult` 包含已授权 selected_topic_ids、parent_topic_ids、paths、fallback、歧义和降级信息。
- `MemoryRetrievalResult` 包含 `hits` 与已授权 Hydration 后的 `memories`，以及 degraded_sources 等。
- `MemoryHit.memory_id` 对应 `UserMemory.pk`；融合分数在 `score`，源排名在 `source_ranks`，不另造 fused_score 字段。
- PR-1 已有类型、状态、importance/confidence、valid_from/to、expires_at、updated_at 和 supersedes 关系。
- PR-3 已做 User/Agent ACL、Topic scope、active 状态和时间过滤；PR-4 只取 hits 与已 Hydration 正文的 ID 交集，不引入授权查询或重新 Hydration。deferred raw 不会触发懒加载，直接跳过。
- PR-3 未携带 TopicLink。PR-4 接收可选、由可信调用方事先授权的 `topic_ids_by_memory`，与可信 Router ID 取交集。缺失映射时不猜 Topic，也不排除旧记忆。
- Khoj 已有 `get_encoder`/`count_tokens`；`get_encoder` 可能回退到 GPT-4o，不能假定它是 DeepSeek 等模型的真实 Tokenizer。PR-4 支持注入实际聊天模型计数器，没有自动加载或下载 Tokenizer。
- 默认 `KHOJ_MEMORY_PIPELINE=legacy`、既有 retrieval/reranker 配置选择器和 Chat 分发保持原样。

代码检查确认 A-01 查询选择与 A-02 PostgreSQL 单词边界修复及回归用例存在；本轮重新执行 A-01/A-02：**41 PASS、25 deselected**，才开始编码。最初沙箱无法连接本机测试 PostgreSQL，产生 41 个 setup ERROR；使用获准的隔离库连接重跑后通过。这些环境错误没有计作业务用例失败或通过。

## 3. 文件清单

| 类型 | 文件 | 职责 |
|---|---|---|
| 新增 | src/khoj/processor/memory/reranker.py | 规则评分、候选 ID 交集、去重、主题多样性、显式冲突元数据 |
| 新增 | src/khoj/processor/memory/coverage.py | 中英文受限证据规则、内容/主体/主题范围检查、三态 Coverage |
| 新增 | src/khoj/processor/memory/context_builder.py | 完整数据文本预算、候选选择、最终 Coverage、低信任 JSON 包装 |
| 修改 | src/khoj/processor/memory/contracts.py | 新增 RankedMemory、MemoryRerankResult、SlotCoverage、CoverageReport、MemoryContext；原契约兼容保留 |
| 修改 | src/khoj/processor/memory/config.py | 集中权重、半衰期、上下文与处理上限及数值校验 |
| 修改 | src/khoj/processor/memory/README.md | PR-5 调用示例、信任边界、Token 与规则限制 |
| 新增 | tests/test_memory_reranker.py | 17 项测试（含参数化） |
| 新增 | tests/test_memory_coverage.py | 29 项测试（含参数化） |
| 新增 | tests/test_memory_context_builder.py | 19 项测试（含参数化） |
| 新增 | docs/superpowers/plans/2026-10-31-memory-pr4.md | 实现计划和接口决策 |
| 新增 | reports/khoj-memory-pr4-2026-10-31.md | 本报告 |

没有修改 Schema、检索器、Analyzer、Router、Memory BM25 SQL、RRF、Entry RAG、Provider、Chat/WS 或原有测试文件。

## 4. Memory Reranker

评分特征统一限制为有限值，importance/confidence 限于 [0,1]；NaN、Infinity、非法负分安全降为零。融合相关性使用正有限 RRF 分数除以候选最大值；无可用分数时回退排名，不相加原始 BM25 分数和向量距离。

默认基础分数：

```text
1.0 * retrieval_relevance
+ 2.0 * content_relevance
+ 4.0 * slot_relevance
+ 0.6 * topic_relevance
+ 0.5 * type_relevance
+ 0.3 * temporal_relevance
+ 0.1 * importance
+ 0.1 * confidence
```

内容相关性使用 query/explicit_entities 与正文的英文整词及中文 bigram 交集。Slot 相关性来自可识别证据，遇到不确定信息仍保留证据线索，但 Coverage 不声称确定。类型优先级结合 task_kind/preferred_types；任务继续偏向 active_task/episodic，推荐偏向相关约束/资料，不设全局固定类型优先级。

importance、confidence、类型和时间奖励需先存在正文、槽位或授权 Topic 相关性。因此高 importance 的 `Project build must finish in 30 minutes.` 不会单靠 importance 压过花生过敏证据。相关性回归包含此反例。

Active Task 和 Episodic 的时间奖励分别采用 30/90 天半衰期，资料不因年代久远而衰减。沿用 PR-3 的状态/有效期过滤，PR-4 不将已明确失效的记忆重新带回。注入相同 aware `now` 可复现排序；缺省使用当前 UTC 时间。时间是排序信号，不能据保存时间自行断言事实当前仍真。

Topic 直接匹配得 1，父主题得 0.5；贪心选择时扣除 `0.4 * 已选同主题条数` 的软惩罚，没有硬性配额封锁关键约束。权重/半衰期集中于 MemoryConfig，可由调用方配置。

相同 ID 仅一次；相同空白规范化、casefold 后正文去重。所有评分组成、最终分数及原 MemoryHit/source_ranks 保留在不可变快照中。平分按原排名、ID 稳定排序。显式仍有效的 supersedes 关系两端都保留冲突 ID，不在数据库写冲突状态，也不认定哪条绝对正确；未实现一般事实矛盾抽取。

## 5. CoverageChecker

- **covered**：规则在本轮实际检查的内容中找到相应证据，绑定真实 Memory ID 和匹配理由。类型本身不构成证据。
- **missing**：本轮检查范围没有可识别证据，只是本轮缺失，不代表用户历史从未提供。
- **unknown**：未知/不支持的语义、穷尽性要求、问句/假设/第三方描述、显式冲突或不确定事实，不能可靠认定覆盖。

支持有限的过敏、饮食、预算、进度、待办、偏好和资料规则；通用 constraints 复用具体约束子规则。预算/项目进度/待办结合计划实体或可信 Topic 匹配；没有实体时有限使用查询中的非通用英文词作相关性过滤，不调用 Analyzer/Router 或生成新的检索计划。

`project_changes`、`completed_work`、`facts`、`comparison_criteria` 等没有可靠判定规则时返回 unknown；summarization 不凭一次召回宣称穷尽覆盖。每个 covered 均有证据 ID；重复证据 ID 去重。Builder 最后只用真正选中的完整文本重新检查一次，已排除的 Memory 不会继续留在最终 Slot 证据中。冲突元数据即使另一端不适合预算也保留，因此不会因丢一条就变成确定结论。

规则不是通用语义蕴含器；隐含主语、复杂否定、多人物关系、中文隐式项目范围和改写表达仍可能无法正确判定，保守返回 unknown 或 missing，不保证语义完备。

## 6. MemoryContextBuilder

有效预算为 `min(plan.token_budget, config.context_token_budget, 可选 prompt_token_budget)`。新环境上限：

- `KHOJ_MEMORY_CONTEXT_TOKEN_BUDGET=2048`
- `KHOJ_MEMORY_CONTEXT_MAX_MEMORY_CHARS=16000`
- `KHOJ_MEMORY_POSTPROCESS_MAX_CANDIDATES=100`

计划预算/剩余 Prompt 预算可为零，负数、非整数或非法计数器返回值抛出 ValueError。配置上限必须是正的有界整数。处理次数和单条文本大小有界，超长文本整条跳过，不进行无界截断/摘要循环。

选择先满足尚未覆盖的 required_slots，再优先相关约束，剩余按重排顺序填入。整条跳过无法装入的长记忆，继续考虑后面的短记忆；不会把截断的半句伪装成完整事实。原数据库文本和模型实例不修改。

每次试装都序列化**完整 JSON 数据包装**并计数，包括 trust 标识、Memory ID、type、source_ranks、Topic/冲突 ID 与 content。最终 `rendered_text` 就是被计数的文本；`memories` 是所选完整文本快照，没有 `UserMemory.raw` 引用。PR-5 必须用 `rendered_text`，不能重新从 ORM 原文拼 Prompt。

本轮精确预算测试注入 `len`，标为 `test-character-counter`，验证恰好预算/差一单位/中英文/Emoji/来源包装/零预算等；这是确定性测试计数器，不声称是模型 Tokenizer。默认使用 `utf8-byte-estimate`，`token_count_is_estimate=True`。字节估算对 byte-based Tokenizer 较保守，但不能保证所有模型 Token 上限。

PR-5 可复用当前聊天 encoder 与 count_tokens，或注入相应 tokenizer 的计数函数；tiktoken 对历史内容宜使用 `encode(text, disallowed_special=())`，避免正文中的特殊 token 字样抛错或被当成控制 token。未知模型的 get_encoder 回退必须标为估算。PR-5 还需预留消息角色包装和其余 Prompt，传入剩余预算；本次未重构 Provider 上下文窗口管理。

记忆正文通过 JSON 字符串转义，换行、引号、Markdown、伪 JSON/角色/分隔符保持为 content 数据，且整个包装明确标为不可信历史数据。PR-4 不创建高权限消息；纯文本包装不能彻底消除 Prompt Injection，PR-5 必须保留正确消息角色和信任边界。

日志只有候选/选择/丢弃/覆盖/Token 计数与重排延迟，不记录正文、完整 Prompt 或密钥。

## 7. TDD 与独立审查

先写三组测试，再观察缺少 reranker/coverage/context_builder 模块导致的失败，之后实现。首轮 51 PASS、1 FAIL 来自进度用例误用 constraint 测试类型；修正测试数据为 unclassified，保留类型边界。

独立只读审查发现三项问题，均接受并完成一轮集中修复：

1. 问句/第三方描述错误覆盖：新增中英文问句、第三方 vegan/allergy 反例；先失败，再增加保守断言/主体检查。
2. OtherProject 的进度/预算覆盖 Khoj：新增带/不带 explicit_entities 的范围反例；先失败，再增加实体/Topic 范围检查。
3. 冗余预算约束挤掉花生过敏证据：先用旧优先级确认失败；完整来源包装下 310 字符预算，ID 1+3 共 309 字符且可覆盖两个槽位。改为新槽位优先后通过。

审查断言/范围反例的 9 项先失败；候选选择的校准反例单独 RED，再 GREEN。最终 65 个新增用例全在核心回归通过。另有 deferred ORM 字段不触发查询、无 Django/Provider 依赖的子进程导入与空管线测试。跨组件测试使用实际 UserMemory 实例、PR-3 契约和真实后处理，断言零 SQL、无额外 Retriever 调用、预算/最终 Coverage/ID/原文一致；离线 runner 还禁止测试库以外的 socket 连接。

审查认可的限制继续保留：Topic 映射依赖可信授权调用方；缺省计数为明确估算；规则无法处理全部语义。若调用方违反前两项，可能错误关联主题或夸大真实模型预算保证；README 明确要求 PR-5 处理。没有遗留审查 minor 项。

## 8. 实际测试结果

使用已有 `.venv` 和离线 runner，复用本机 disposable PostgreSQL 测试库 `127.0.0.1:15432/test_memory_pr01`；LLM/embedding 使用既有测试 Mock，真实 BM25 回归启用 pg_search。没有安装扩展或重建索引。

| 测试 | 结果 | 状态 |
|---|---|---|
| A-01/A-02 前置检查 | 41 passed、25 deselected | PASS |
| PR-4 新增（核心 XML 按文件统计） | Reranker 17、Coverage 29、Builder 19，共 65 passed | PASS |
| PR-0～PR-4 核心 | 304 passed、1 deselected | PASS（限定范围） |
| 文档 RAG + DeepSeek | 203 passed | PASS |
| Entry BM25 基线 | 18 passed、5 failed、1 skipped | FAIL，均既有 B-01 |
| 全项目 pytest 首败停止 | 89 passed、1 failed、3 skipped、1 deselected | FAIL，停在 B-01 |
| Ruff check / format --check | 8 个本轮 Python 文件通过 | PASS |
| git diff --check | 无错误 | PASS |
| 回滚迁移测试 | 未运行 | BLOCKED / 明确排除，避免回滚现有 BM25 索引依赖 |

核心中排除 `test_additive_migration_preserves_historical_memory`，它会回滚 0101 元数据字段并可能移除现有 Memory BM25 索引；其他 8 项 Schema 测试通过。本轮没有声称该迁移测试通过。

Entry 的 SKIP 是 no-extension 场景，当前测试库有 pg_search；全项目另有两个 online actor/director 模块 collection skipped。四个警告为既有 Starlette/httpx 和 Pydantic 弃用警告。

B-01 五项失败：

- `test_returns_existing_contract`
- `test_parameterized_query_filters_before_limit[你好 BM25]`
- `test_parameterized_query_filters_before_limit["quoted" C++ : ()]`
- `test_parameterized_query_filters_before_limit[x'; DROP TABLE database_entry; --]`
- `test_database_failure_is_not_silenced`

均在原 `src/khoj/database/adapters/__init__.py:2203` 的 `raw_query + original_query` 产生 TypeError，与历史报告一致。没有新失败，也不能宣称全项目全绿。

实际命令：

```bash
.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q \
  tests/test_memory_retrieval.py -k 'a01 or a02' --tb=short \
  > /tmp/khoj-pr4-prerequisites.log 2>&1

.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q \
  tests/test_memory_reranker.py tests/test_memory_coverage.py \
  tests/test_memory_context_builder.py tests/test_memory_feature_flags.py \
  tests/test_memory_schema.py tests/test_memory_topic_index.py \
  tests/test_memory_backfill.py tests/test_memory_query_analyzer.py \
  tests/test_memory_topic_router.py tests/test_memory_retrieval.py \
  tests/test_memory_rank_fusion.py tests/test_memory_bm25.py tests/test_memory_settings.py \
  -k 'not test_additive_migration_preserves_historical_memory' --tb=short \
  --junitxml=/tmp/khoj-pr4/core.xml > /tmp/khoj-pr4/core.log 2>&1

.venv/bin/python /tmp/khoj-memory-p1/run.py -q \
  tests/test_rank_fusion.py tests/test_hybrid_retrieval.py \
  tests/test_hybrid_search.py tests/test_hybrid_chat.py \
  tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py \
  --tb=short --junitxml=/tmp/khoj-pr4/rag-deepseek.xml \
  > /tmp/khoj-pr4/rag-deepseek.log 2>&1

.venv/bin/python /tmp/khoj-memory-p1/run.py -q tests/test_bm25_retriever.py \
  --tb=short --junitxml=/tmp/khoj-pr4/entry-bm25.xml \
  > /tmp/khoj-pr4/entry-bm25.log 2>&1

.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q --maxfail=1 --tb=short \
  -k 'not test_additive_migration_preserves_historical_memory' \
  --junitxml=/tmp/khoj-pr4/full.xml > /tmp/khoj-pr4/full.log 2>&1

.venv/bin/ruff check src/khoj/processor/memory/contracts.py \
  src/khoj/processor/memory/config.py src/khoj/processor/memory/reranker.py \
  src/khoj/processor/memory/coverage.py src/khoj/processor/memory/context_builder.py \
  tests/test_memory_reranker.py tests/test_memory_coverage.py tests/test_memory_context_builder.py

.venv/bin/ruff format --check src/khoj/processor/memory/contracts.py \
  src/khoj/processor/memory/config.py src/khoj/processor/memory/reranker.py \
  src/khoj/processor/memory/coverage.py src/khoj/processor/memory/context_builder.py \
  tests/test_memory_reranker.py tests/test_memory_coverage.py tests/test_memory_context_builder.py

git diff --check
```

初始失败、审查 RED/GREEN 与 JUnit 保存在 `/tmp/khoj-pr4/`；最终通过证据以 `core.xml/core.log` 为准，`review-green.log/new.xml` 是修复过程中预算用例尚未校准的中间失败，不是最终通过记录。完整过程命令另见日志和 `/tmp/khoj-pr4/progress.md`。

## 9. 未实现事项与 PR-5 接口

PR-5 需连接：

```text
MemoryReranker.rerank(plan, retrieved, routing, now=..., topic_ids_by_memory=...)
CoverageChecker.check(plan, ranked.memories)  # 可检查候选 Coverage
MemoryContextBuilder(...实际模型计数器...).build(plan, ranked, prompt_token_budget=...)
MemoryContext.rendered_text + slot_evidence + degraded_sources
```

需由 PR-5 解决正式 Chat feature dispatch、Tokenizer 的真实模型兼容性、剩余 Prompt/消息开销、低信任消息角色，以及可选 TopicLink 授权元数据供给。当前规则不处理复杂语义重排、语义去重、一般冲突抽取、穷尽证明或 LLM 压缩。

A-03～A-06 的 P2 问题和 B-01 均未修复。没有第二轮正式 Memory Retrieval，没有 Post-Retrieval Planning，没有新 Query、embedding、Router/Analyzer/LLM 请求，没有长期记忆写入。

## 10. 最终回答

1. PR-4 完成：是，在上述规则与估算计数边界内。
2. 规则 Memory Reranker：是。
3. 带 Memory ID 证据的 CoverageChecker：是。
4. 预算受控 MemoryContextBuilder：是，完整实际文本受声明计数器约束；缺省估算不能代替真实模型 Token 上限证明。
5. 新增 LLM 请求：无。
6. 第二轮 Memory Retrieval：无。
7. 原 RAG/DeepSeek/Legacy 行为：保持，相关指定回归通过；B-01 基线失败仍在。
8. 进入 PR-5 条件：具备接口条件；PR-5 接入和真实模型总 Prompt 预算验证尚未实施。
