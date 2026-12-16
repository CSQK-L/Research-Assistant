# Khoj Memory PR-5 / PR-6 联合交付报告

任务开始：2026-10-31；交付完成：2026-11-01，Asia/Shanghai。文件沿用任务开始日期命名。报告针对本轮真实工作树；没有提交、推送或创建远端 PR。

## 1. 开发顺序与结论

先完成 PR-3/PR-4 与 A-01/A-02 前置验收（155 PASS），再实现 PR-5。PR-5 阶段门槛 **544 PASS、1 deselected** 后，才开始 PR-6；独立阶段报告见 `reports/khoj-memory-pr5-2026-10-31.md`。

PR-5 完成显式 Legacy/Topic 分发、单批 MemoryService 和实际 Prompt 注入。PR-6 完成严格来源验证、保守事实生命周期、原位 PUT，以及对话/事件同事务、可恢复且有限重试的数据库 outbox。自动硬删除全部拒绝；不可靠的更正/撤销保留为待确认提案。这是本次明确采用的安全策略，不声称已实现通用语义冲突解决或确认 UI。

最终指定联合测试结果以 `/tmp/khoj-pr56/joint.xml`、`joint.log` 为准；具体数量由报告末尾的最终校验记录给出。全项目仍受历史 B-01 阻挡，不能声称全项目全绿。

## 2. 工作树保护与范围

起始/最终 HEAD 均为 `d9a7ac9c37862f6ce9ed9cf239510eee258ff64c`，分支 `feature/bm25-hybrid-search`，暂存区为空。已执行 Git status/log/diff/cached diff；未 pull/reset/clean、提交、推送、创建 PR。为复用尚未提交的 PR-0～PR-4，在原工作树实施。

`/tmp/khoj-pr56/before.json` 保存了 Memory、数据库、routers、conversation、tests 中既有 Python 文件的哈希。除了下列授权文件，其余快照文件无变化、无删除；原有 DeepSeek/OpenAI/Google/Anthropic 改动保留。`main.py` 通过 Git diff 单独核对，仅增加既有调度器的 outbox job。

没有修改 PR-1 UserMemory 列定义、MemoryQueryAnalyzer/Router、PR-3 检索/RRF/BM25 SQL、PR-4 数据契约/评分/Builder、文档 Entry RAG 或 Provider 客户端。数据库新 Schema 只有 `0102` 的 MemoryWriteEvent 表。A-03～A-06 和 B-01 均未修复。

## 3. 文件清单

| 类型 | 路径 | 职责 |
|---|---|---|
| 新增 | src/khoj/processor/memory/service.py | 唯一 Chat 读取分发与 PR-2～PR-4 编排 |
| 新增 | src/khoj/processor/memory/prompt.py | 不暴露 raw 的显式列表兼容载体 |
| 新增 | src/khoj/processor/memory/extraction.py | 严格 Fact/Batch、来源证据、Provider 选择/JSON 校验 |
| 新增 | src/khoj/processor/memory/lifecycle.py | 范围内去重、更正/待确认、事务性原位 PUT |
| 新增 | src/khoj/processor/memory/write_events.py | 原子持久化、稳定事件、lease/fencing、重试与恢复 |
| 修改 | src/khoj/processor/memory/README.md | 当前接口、信任/预算/生命周期/部署限制 |
| 修改 | src/khoj/database/models/memory.py | MemoryWriteEvent 模型 |
| 修改 | src/khoj/database/models/__init__.py | 导出新模型；保留原有 UserMemory 元数据 |
| 新增 | src/khoj/database/migrations/0102_memory_write_events.py | additive outbox 迁移 |
| 修改 | src/khoj/database/adapters/__init__.py | save_conversation 委托原子持久化；Entry 代码保持原样 |
| 修改 | src/khoj/processor/conversation/utils.py | 已预算文本的最终注入、保存完成状态/自动化标记 |
| 修改 | src/khoj/routers/api_chat.py | 共享读取分发、await 正常保存、自动化标记传递 |
| 修改 | src/khoj/routers/api_memories.py | PUT 原位更新，删除前创建模式移除 |
| 修改 | src/khoj/routers/helpers.py | 禁止旧字符串 create/delete 执行；稳定来源事件兼容入口；自动化请求标记 |
| 修改 | src/khoj/main.py | 复用 APScheduler，30 秒恢复轮询 |
| 新增 | src/khoj/database/management/commands/process_memory_events.py | 初始化配置模型后执行有界恢复批次 |
| 修改 | src/khoj/database/management/commands/manage_memories.py | 历史抽取改为稳定 Turn 入队，取消模型字符串删除 |
| 新增 | tests/test_memory_chat_integration.py | 分发、实际路由/工具 Prompt、范围/中断/回滚 |
| 新增 | tests/test_memory_extraction.py | 类型、来源、极值、DeepSeek/模型能力、本地有效期 |
| 新增 | tests/test_memory_lifecycle.py | 去重、保守更正、否定、主题、乱序、事务和多事实 |
| 新增 | tests/test_memory_write_events.py | 原子性、重放、并发、隐私开关、租约/恢复、自动化 |
| 新增 | tests/test_memory_api_update.py | PUT 身份/关联、embedding 与数据库失败回滚、真实 API |
| 新增 | docs/superpowers/plans/2026-10-31-memory-pr56.md | 顺序计划/完成记录 |
| 新增 | reports/khoj-memory-pr5-2026-10-31.md | PR-5 独立阶段验收 |
| 新增 | reports/khoj-memory-pr6-2026-10-31.md | 本联合报告 |

## 4. PR-5：读取链路

### 分发与旧路径

`event_generator` 是 POST、Streaming 和 WebSocket 的共享业务入口。原 pull/search 位置改为 `retrieve_chat_memories`。用户关闭 Memory 时返回普通空列表，不加载/执行新旧召回。默认或显式 Legacy 保留原适配器参数、配额、时间窗口、顺序、权限及 ID 去重；不调用 MemoryService 或新 Analyzer。

Topic 只执行一次 Analyzer → Router → Retriever → Reranker → Coverage → Builder。PR-3 内预先规划的 bounded fallback 仍是原有单批检索的一部分，没有 Coverage 触发的新检索。宽松模式数据库故障返回 `degraded_sources=('topic_database',)` 的空上下文；严格模式抛错；均不回退再跑 Legacy。

配置每次请求读取，运行时切回 Legacy 会重新使用原适配器，不需要删表。旧 PR-0 的 provisional legacy-only guard 不参与新分发，Topic 的正式入口是 MemoryService。

### Prompt 预算与工具

`MemoryPrompt` 是空列表载体，仅附带不可变 MemoryContext。它不包含 ORM 对象，因此下游不能通过遍历重新读取 raw。普通 Legacy 列表仍走原格式。

所有实际消费记忆的 Research/Image/Code/Diagram 路径原样传递载体到公共 ChatML 构造函数；Operator 当前参数为 TODO、不消费记忆，未强行接入。

公共构造器一次注入完整 `rendered_text`，角色是 user，正文仍是 PR-4 的不可信历史 JSON 数据。调用时按当前模型 encoder、Memory 配置上限、整个 Prompt 剩余额度再次计数。放不下则整段省略，不截断半句，不重拼 raw，不重复注入。服务 Coverage 表示 PR-4 所选文本的证据；不同工具调用可能因自己的 Prompt 空间不足而整体省略该文本。

PR-4 初次计数默认是明确的 UTF-8 字节估算；实际调用用 Khoj 当前模型 encoder 再校验。如果该 encoder 本身是未知模型的 fallback，仍不能宣称真实模型 Token 的数学上限保证。测试使用确定性计数器及实际消息构造/Mock Provider 边界验证预算，没有声称运行了真实 DeepSeek Tokenizer。

### 入口覆盖

真实 POST、非流式、流式、WebSocket；新建/恢复会话；自定义 Agent；真实 WS interrupt；默认/显式 Legacy、关闭 Memory、Topic 单次编排、合法 PR-3 用户/Agent 召回、严格/宽松故障；Research/Image/Code/Diagram 实际 Provider 消息边界均有测试。配置回滚单独验证同一运行时由 Topic 切回 Legacy。

## 5. PR-6：事实提取与 DeepSeek

### 严格契约

`ExtractedMemoryFact` 复用现有 MemoryType Literal，Pydantic `strict=True, extra='forbid'`：

- fact/evidence_text 各 1～1000 字符，不允许空白事实。
- 每批最多 20 条；每条最多 3 个 TopicPath、深度最多 3；调用已有路径规范化。
- source_turn_id 必须是当前已保存 Turn 的稳定 ID，最多 200 字符。
- is_explicit_user_fact 必须为 bool 且为真。
- operation_hint 仅 create/correct/retract，不存在任意 Memory/User/Agent ID 指令。
- confidence 有限且在 [0,1]。
- 时间必须带时区，valid_to/expires_at 必须晚于给定 valid_from；只接受证据中明确出现的 ISO 时间戳及有效期语言，日期不能授权臆造的时分。

模型只提供提案。服务器从持久化会话重新读取一对同 Turn 的 you/khoj 消息，核对用户归属、完整非空回复、原始文字 digest、当前 Agent 逻辑作用域及访问权。source_turn_id 不能因模型返回字符串就被接受。

模型只接收当前 user 消息作为事实来源，不发送助手/工具/网页结果。证据必须是原文中完整独立的断言片段，fact 与 evidence 必须经过有限规范化后相等；保留否定。对引号、假设、第三方或混合歧义来源采取保守拒绝。不能截取 `Translate: "I am a doctor"` 的内部片段当成用户职业。

### Provider 与错误策略

模型经已有 `AgentAdapters.aget_agent_chat_model` 和 `ConversationAdapters.aget_default_chat_model` 选择，支持 Agent=None/缺模型的正常回退。使用已有 `send_message_to_model` 分发，未新建 API Client、未硬编码固定 DeepSeek 模型。

OpenAI-compatible 能力判断复用 `get_structured_output_support`。DeepSeek OBJECT 输出请求 JSON Object，但仍执行本地 FactBatch 校验；当前能力策略返回 NONE 的 Reasoner 情况会在外调前永久拒绝，不假定支持 Schema/工具。没有可用模型也永久失败，不删除/写入任何事实。

非法/空 JSON、Schema/来源失败是永久失败；Provider 超时、网络/临时数据库异常进入有限重试。调用方 30 秒超时；已在飞线程/请求不能被撤回，但结果不能绕过 lease、设置和事务校验落库。已有 Provider 自身 transport retries 保留，事件层最多三次并不等同于最多三次 HTTP 请求。

## 6. PR-6：去重、更正、撤销与 Topic Index

当前有效候选限定同一 User 与精确逻辑 Agent scope：默认范围包含 NULL 与真实默认 Agent FK，绝不扩展到其他自定义 Agent。以现有 raw/content_hash 全作用域查询精确重复；规范化/有限 `Memory/记忆功能/记忆系统` 近义比较最多 200 条当前候选，不能保证通用语义去重。

只有服务器本地识别的同属性个人预算/RAG 更正，且新用户证据含明确调整/升级/不再等更正语言，才允许对一条同范围当前候选建立 supersedes。旧条目标为 superseded 并设置 valid_to；原文、来源、链接和历史保留。新条目绑定实际 source_conversation/turn。

来源事件顺序与之后的手工编辑阻止旧事件覆盖较新状态。不同 User/自定义 Agent 的相同事实不会互相覆盖。显式旧 RAG → 混合 RAG 与否定“不再使用旧 RAG”均有回归。

常见过敏正/负冲突、无法可靠定位的更正、撤销提案保留在事件 proposals 中，状态 skipped、last_error_code 为 conflict_pending_confirmation。模型将过敏矛盾标为 create 也不能绕过本地检查。自动硬删除没有许可路径，任意 delete/target ID 字段均被 Schema 拒绝；用户手动 DELETE 继续原 User 所有权语义。

过期事实不进入新的当前记忆。成功的新事实在同一事务中创建/链接受限 Topic 路径。TopicLink 失败会回滚事实和主题变更；不会留下半更新。精确重复的旧记忆不会因本次去重自动重写其历史来源或执行全面元数据回填。

## 7. PR-6：PUT 原位更新

API 仍先确认原记忆归属，随后调用 `update_memory_in_place`。用户 Memory 关闭时拒绝内容写入。外部 embedding 在事务外用当前 SearchModel 对应配置生成，检查非空有限向量。

短事务锁 User/目标 Memory，再检查当前设置与 optimistic updated_at revision。更新原行的 raw、embeddings、search_model、content_hash、index_version、updated_at；ID/User/Agent/source/supersedes 和已有合法 TopicLink 均保留。没有删除再创建或临时原文替换。PostgreSQL 原 BM25 索引随正常行更新事务维护，没有重建索引。

embedding 或数据库异常时，原行完整保留。真实 PUT 路由及故障注入均已测试。

## 8. PR-6：持久化事件与恢复

正常 Chat 的保存从未等待的 `create_task` 改为 await，完成标志在保存成功后才发送。`persist_turn` 将消息 append 与 Event get_or_create 放在同一个 PostgreSQL 事务内，先锁 User/会话以避免丢失并发 append。

幂等键为 `(user, conversation, turn_id, event_type)` 的数据库 unique constraint，不在重试时生成新事件身份。完成 Turn 的相同重放不重复 append/建事件；冲突重放拒绝；原先在 Memory 关闭时保存的完整 Turn，不会在开启后因自动重放补建事件。

Event 字段：user、agent、scope_key、conversation、turn_id、event_type、source_digest、status、attempt_count、next_retry_at、lease_token、lease_until、last_error_code、validated proposals 及时间戳。

状态为 pending/processing/succeeded/retryable/failed/skipped。claim 使用 select_for_update(skip_locked=True)；180 秒 lease 和随机 token 给每次处理独立 fence。失去 token 的旧 worker 不能提交；未完成 lease 过期可恢复；耗尽三次的过期 processing 会失败终止。临时错误按 30/60 秒延迟重试，确定无效输出不无限重试。

最终事务同时落事实/Topic 与终态，重复已完成事件不重复产生副作用。对话已保存、进程在模型前崩溃时，事件仍在；模型后/事务中崩溃，数据库回滚并可在 lease 后恢复；事务成功后重放则看到终态。

用户开关在建事件、提取前、每次 embedding 前及写入事务内重查。关闭后已有待处理事件跳过，不发送来源；关闭不意味着删除旧记忆。Agent 访问被撤销、会话 Agent 逻辑作用域变化或原文被编辑时失败关闭，不把旧来源换到新 scope。

空回复、中断/partial streaming、工具中间态不自动建事件。scheduler 给历史未带前缀的作业也补 `/automated_task`，Chat 剥离前缀后仍保存 automation marker，避免自动化文本冒充用户事实。

复用现有 APScheduler leader/JobStore，每 30 秒处理有界批次，单实例 max_instances=1；数据库 fence 仍保护跨进程并发。恢复命令 `process_memory_events --limit 10` 先 initialize_server 再处理。历史 manage_memories 的抽取分支只把有稳定 ID 的完整持久化 Turn 入队；无可靠 ID 的历史数据跳过，其原显式手动批量删除命令不受模型驱动。

## 9. 测试、审查与证据

所有通常测试均使用 Mock LLM/HTTP Provider。沿用 `.venv`、离线 runner 与 disposable `127.0.0.1:15432/test_memory_pr01`；除这个测试 PostgreSQL 以外的 socket 被 runner 阻止。没有真实 DeepSeek 调用、真实业务数据库迁移、扩展安装/卸载或索引重建。

先写失败测试，再实现各组件。两次独立只读审查，PR-5 未发现阻断读取问题；PR-6 找到来源语境、恢复初始化、未知属性更正三项，均转为 RED→GREEN 回归。补充反例发现并修复了禁用后 embedding、乱序覆盖、自动化标记、窗口外精确重复、撤销、默认 Agent FK、过敏否定和时间规则问题。

最后两项测试曾存在缺 import 和 stale ORM fixture 问题，已校准：临时还原旧逻辑时确认为“没有抛出无效区间错误”和“Agent 切换后仍调用模型”的真实两项失败，随后 finally 恢复修复。记录在 calibrated-red.log；最终通过以 joint.xml 为准，中间失败日志不作为通过证据。

数据库只读检查：migration leaf=0102，无冲突；makemigrations --check 无模型漂移；现有 `khoj_user_memory_bm25_v1` ready。仅有原 compiled 静态目录缺失警告。首次生成迁移时沙箱 history 检查警告，在获准的测试库一致性检查中已解决。

### 实际命令

```bash
# 前置验收
.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q \
  tests/test_memory_retrieval.py tests/test_memory_reranker.py \
  tests/test_memory_coverage.py tests/test_memory_context_builder.py \
  tests/test_memory_feature_flags.py --tb=short \
  --junitxml=/tmp/khoj-pr56/preflight.xml > /tmp/khoj-pr56/preflight.log 2>&1

# PR-5 阶段门槛：详见 pr5-gate.log/xml；之后才开始 PR-6
# 最终联合验收（包含所有指定适用文件）
.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q \
  tests/test_memory_extraction.py tests/test_memory_lifecycle.py \
  tests/test_memory_write_events.py tests/test_memory_api_update.py \
  tests/test_memory_chat_integration.py tests/test_memory_feature_flags.py \
  tests/test_memory_schema.py tests/test_memory_topic_index.py \
  tests/test_memory_backfill.py tests/test_memory_query_analyzer.py \
  tests/test_memory_topic_router.py tests/test_memory_retrieval.py \
  tests/test_memory_rank_fusion.py tests/test_memory_bm25.py \
  tests/test_memory_reranker.py tests/test_memory_coverage.py \
  tests/test_memory_context_builder.py tests/test_memory_settings.py \
  tests/test_rank_fusion.py tests/test_hybrid_retrieval.py \
  tests/test_hybrid_search.py tests/test_hybrid_chat.py \
  tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py \
  -k 'not test_additive_migration_preserves_historical_memory' --tb=short \
  --junitxml=/tmp/khoj-pr56/joint.xml > /tmp/khoj-pr56/joint.log 2>&1

# Entry B-01 基线核对
.venv/bin/python /tmp/khoj-memory-p1/run.py -q tests/test_bm25_retriever.py \
  --tb=short --junitxml=/tmp/khoj-pr56/entry-bm25.xml \
  > /tmp/khoj-pr56/entry-bm25.log 2>&1

# 全项目首败检查
.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q --maxfail=1 --tb=short \
  -k 'not test_additive_migration_preserves_historical_memory' \
  --junitxml=/tmp/khoj-pr56/full.xml > /tmp/khoj-pr56/full.log 2>&1

# 只读数据库/模型/既有索引检查
.venv/bin/python /tmp/khoj-memory-acceptance/run.py inspect \
  > /tmp/khoj-pr56/db-check.log 2>&1

git diff --check
```

Ruff check 实际覆盖本次 21 个 Python 文件；format --check 覆盖新增模块/测试、事件模型与迁移等 13 个文件。没有为了格式化改动 Entry/RAG 代码；大适配器保留其他既有格式。

## 10. 已知问题与 PR-7 边界

- **本次新增阻断缺陷**：最终指定范围未发现未关闭项；不能推断未跑完的全项目其他测试均通过。
- **本次修复**：本报告列出的读取接入、来源/写入/恢复/PUT/时序问题与回归反例。
- **历史未修改**：A-03～A-06；B-01 的五个 Entry BM25 基线失败。
- **外部/测试环境限制**：全项目在 B-01 首败停止；排除 `test_additive_migration_preserves_historical_memory`，因为它会回滚现有 Memory BM25 依赖元数据/索引；不能把排除当通过。no-extension 与在线模型场景按原测试条件 SKIP。未调用真实收费接口，未验证真实端点可用性。
- **后续 PR-7**：真实模型事实质量/原子性/混合语境召回率、语义去重/复杂冲突、pending-confirmation UI、队列/延迟与模型 Tokenizer 兼容性评测。

本版有意保守：复杂改写、隐含主体、混合问句/引文或未明示的自然语言时间可能被拒绝；最多 200 条语义候选不能保证所有历史近义去重。未实现通用事实蕴含或删除确认界面。

Legacy 回滚保持原查询/输出，不理解新 status/validity 过滤，可能读取历史 superseded 行；Topic 模式才有 PR-3 有效性过滤。不能同时声称“Legacy 查询完全不变”和“具备同等新生命周期语义”。旧数据/索引不因回滚而被删除。

部署需先应用 `0102`，再启动升级后的 server/worker。仅在隔离测试库应用过；**未对业务库执行迁移**。恢复命令使用配置的真实 Provider，不是 dry-run，本轮仅以 Mock 初始化/Provider 验证其行为。

## 11. 最终回答

1. PR-5 完成：是，默认 Legacy 保留，Topic 真正进入 Chat/主要工具。
2. PR-6 完成：是，在严格来源、保守更正/拒绝自动硬删除的边界内。
3. Legacy 仍可用：是，配置回滚无需删 Schema；新生命周期过滤差异见上文。
4. Topic 能真正进入 Chat：是，真实 POST/stream/WS 和实际模型消息边界已验。
5. 对话能可靠地产生经验证更新：是，对合格完整 Turn 使用同事务 outbox 与 fenced worker；歧义/无效/禁用来源不强行写入。
6. DeepSeek 参与提取：在当前 capability 支持范围内可以；JSON Object 本地验证，当前不支持的 Reasoner 情况失败关闭。真实 API 未调用。
7. 失败时旧记忆是否丢失/污染：指定故障注入中没有；事务与严格校验避免半写、任意删除或无来源事实。
8. 跨 User/Agent 权限：当前已测试路径未发现新增越权；写入精确 scope，来源/权限变更失败关闭，模型不能提供身份/删除 ID。不是对所有未来代码路径的形式化证明。
9. PR-7 条件：具备隔离评测的代码/接口条件；生产部署/真实模型质量与确认体验仍需相应评测，不声称生产验证完成。


## 12. 最终校验记录

| 范围 | 实际结果 | 状态 |
|---|---|---|
| 前置 PR-3/PR-4/A01/A02/默认开关 | 155 passed | PASS |
| PR-5 独立门槛（写入开发前） | 544 passed、1 deselected | PASS（限定范围） |
| PR-5 最终集成文件 | 39 passed | PASS |
| PR-6 Extraction / Lifecycle / Events / PUT | 34 / 18 / 20 / 5，共77 passed | PASS |
| PR-0～PR-4 Memory 核心 | 304 passed | PASS |
| 文档 RAG | 49 passed | PASS |
| DeepSeek Provider/Structured Output | 154 passed | PASS |
| 最终指定联合回归 | **623 passed、1 deselected** | **PASS（限定范围）** |
| Entry BM25 基线 | 18 passed、5 failed、1 skipped | FAIL，均既有B-01 |
| 全项目首败检查 | 89 passed、1 failed、3 skipped、1 deselected | FAIL，B-01首败停止 |
| 迁移回滚测试 | 未运行 | BLOCKED / 明确排除，不计通过 |
| Migration drift/graph/既有Memory索引检查 | 无漂移、无冲突、0102 leaf、索引ready | PASS |
| Ruff lint / format | 21文件 / 13文件通过 | PASS |
| git diff --check | 无错误 | PASS |

B-01仍在 `EntryAdapters.search_with_bm25` 的 `raw_query + original_query`，当 original_query=None 时抛 TypeError。五个用例是 test_returns_existing_contract、三种参数的 test_parameterized_query_filters_before_limit、test_database_failure_is_not_silenced。已逐字节核对整个 EntryAdapters 与 HEAD 相同，没有修复/重排或格式修改该类。

SKIP：Entry 单文件的 no-extension 场景要求普通无 pg_search 部署；全项目另有两个在线模型模块 collection skipped。最终联合回归没有跳过任何新增 PR-5/PR-6 用例，四条依赖弃用警告是原有 Starlette/httpx/Pydantic 警告。

最终快照覆盖范围内仅授权的数据库、router、conversation文件发生变化，无既有文件删除、无旧测试修改；main.py只增加调度job，Memory README更新接口说明。原有未提交Provider文件保持原哈希。Git HEAD/分支/空暂存区不变。
