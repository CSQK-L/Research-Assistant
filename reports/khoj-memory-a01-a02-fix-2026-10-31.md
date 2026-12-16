# Khoj Memory A-01 / A-02 修复报告

日期：2026-10-31（Asia/Shanghai）。基于本轮真实工作树及 PostgreSQL 测试结果。

## 1. 结论与边界

**A-01、A-02 均已修复，并通过对应真实 SQL 和跨组件回归；满足继续 PR-4 所需的这两项 P1 修复条件。** 本结论不等于 PR-0～PR-3 的所有验收问题已关闭。

- 新增正式回归用例 41 项（计入参数化展开），Retriever 测试由 25 项增至 66 项。
- 最终 Memory 核心测试 239 passed、1 deselected；文档 RAG 49 passed；DeepSeek 154 passed。
- 指定回归未发现新失败。Entry BM25 保持原基线：18 passed、5 failed、1 skipped，原因均为 B-01。
- 全项目 pytest 尝试使用 `--maxfail=1`，在相同 B-01 停止：89 passed、1 failed、3 skipped、1 deselected。因此不能声明全项目测试全部通过。
- `test_additive_migration_preserves_historical_memory` 本轮未执行（BLOCKED / 数据库安全约束）：它会回滚 0101 元数据 Schema，可能连带移除依赖这些列的现有 Memory BM25 索引。为遵守“不重建现有索引”，在核心与全项目测试中明确排除。其余 8 项 schema 测试已通过。

## 2. 初始状态与环境

已执行要求的 Git status、log、diff 和 cached diff。实际 HEAD 为 `d9a7ac9c37862f6ce9ed9cf239510eee258ff64c`，分支 `feature/bm25-hybrid-search`，暂存区为空。起始工作树已有四个 tracked 文件修改，Memory 实现与测试主要为未跟踪文件。

阅读了现有 `reports/khoj-memory-pr0-pr3-acceptance-2026-10-31.md`，核对其中 4.3、5、6、8、9 节与实际代码。修改前保存既有文件内容哈希及两个目标文件的完整快照；最终核对，既有文件只有下述两个发生变化，用户其他改动完整保留。

数据库复用验收报告已确认的 disposable `127.0.0.1:15432/test_memory_pr01`。本轮先只读确认 PostgreSQL 15.19、pgvector 0.8.7、pg_search 0.26.3，以及现有 `khoj_user_memory_bm25_v1` 索引 ready。使用仓库 `.venv/bin/python` 与现有离线测试 runner；外连仅允许本机测试 PostgreSQL，LLM 与 embedding 为 Mock。

未安装/卸载扩展，未重建现有索引，未执行业务库操作或正式 backfill apply。既有索引生命周期测试中的 create 调用只在索引已 ready 时执行幂等检查。没有提交、推送、创建 PR。

## 3. A-01 根因与最小修复

实际代码追踪确认：Analyzer 在现有 schema/evidence 校验后生成 `retrieval_queries=('继续刚才的工作', 'RRF')`，并写入 `explicit_entities=('RRF',)`；真实 Router 根据 `RRF` alias 选中 `FactTopic`。旧 Retriever 的 Dense 仅取第一个非空查询，BM25 固定使用 `plan.query`，上下文实体未进入正文召回。这不是 Topic、ACL、索引或 Provider 故障。

新增轻量 `select_memory_search_queries`，规则限定为：

1. 默认保留原来的首个非空语义查询和原始词法查询。
2. 只消费 Analyzer 已输出的、与 `explicit_entities` 拼出的实体查询完全一致的 `retrieval_queries` 项，不拼接全部查询，不消费任意替代自然语言。
3. 仅在实体提供原始输入缺少的信息、没有未消歧指代、Router 没有歧义路径时使用该线索。
4. BM25 使用精简实体关键词；Dense 将实体置于原语义句前，遵守既有字符上限，确保消歧线索不会被截断。
5. Topic ID/path 仍仅用于原有可信 scope，不能成为新查询证据；不读取其他用户记忆补证据。

本次反例的 Dense 输入为 `RRF\n继续刚才的工作`，BM25 输入为 `RRF`；明确输入 `RRF 参数` 的两种查询仍保留完整原文。无历史的 `继续之前的项目` 不会生成 RRF/BM25，保留未知主题和有界 fallback。

策略在正式候选检索前选择一次查询。Analyzer、Router 调用次数仍各一次；Dense 仅生成一次 embedding，已有预定 fallback 复用它。没有检索不足后的重规划、二次 LLM 或补召回循环。未修改 Analyzer Prompt、Provider、Router 或权限逻辑。

跨组件测试使用真实 Analyzer、Router、ORM、pgvector 和 BM25 SQL，仅 Mock 外部 LLM/embedding；目标为 unclassified，Structured 数量为 0，不会偶然通过结构化通道召回。测试还放入其他用户、其他 Agent 和 retracted 记忆，断言只返回合法目标。

## 4. A-02 根因与最小修复

PostgreSQL 原 `iregex` 的裸 `nut` 分支匹配 `minutes`。旧处理顺序本来就是类型/状态/权限过滤、文本相关性过滤、类型优先级和 importance 排序、最后 Top-K；错误出在相关性条件放行了无关项目约束。

现在中文“过敏、花生、坚果、饮食”等继续使用原匹配方式。英文使用 PostgreSQL 的 `\m` / `\M` 单词边界（不是 Python 的 `\b`）及受控合法词形：nut/nuts、peanut/peanuts、walnuts/hazelnuts 等复合食物名、allergy/allergies/allergic/allergen(s)、diet/diets/dietary、vegan(s)/veganism、lactose、gluten。

只读代码审查发现，初稿仅加边界会漏掉原来能命中的 walnuts、hazelnuts 等词。已先用真实 SQL 复现该兼容性问题，再明确保留这些完整食物词形，避免本次修复引入漏召回；没有将修复扩展为一般自然语言分类器。

`minutes` 和代码标识符中的偶然子串不再通过饮食相关性过滤，所以四条 importance=1.0 的项目时限不会占据默认四条 Structured 候选。importance=0.1 的过敏约束能进入 Structured，再通过原 RRF 保留进入最终结果。没有增加 Top-K、调整 importance 或加入 PR-4 Reranker。

正式跨组件测试覆盖全局和指定 Topic 两种范围，保持五条约束构造及默认配额，用固定向量和距离阈值确保过敏约束无法通过 Dense；最终确认其来源仅为 Structured。中文花生约束、英文食物词形、非饮食项目任务、去重、Structured 保留配额与最终截断均有覆盖。

## 5. 文件修改清单

| 文件 | 原因 | 修改范围 |
|---|---|---|
| `src/khoj/processor/memory/retrieval.py` | A-01、A-02 | 新增查询选择 helper 并在既有批次消费；收紧饮食相关英文正则 |
| `tests/test_memory_retrieval.py` | 正式回归 | 新增 41 项参数化用例及所需 imports；仅对该文件做格式整理 |
| `reports/khoj-memory-a01-a02-fix-2026-10-31.md` | 交付证据 | 新增本报告 |

`query_analyzer.py`：未修改。`topic_router.py`：未修改。`retrieval.py`：已修改。仅修改 Retriever 已足以解决现有 QueryPlan 信息未被消费的问题。

## 6. 测试证据

| 测试 | 修复前 | 最终修复后 | 说明 |
|---|---|---|---|
| A-01 指代 BM25 | FAIL | PASS | 真实 SQL；修复前结果为空，明确查询有结果 |
| A-01 Dense / Hybrid 查询消费 | FAIL | PASS | embedding 输入原先只有指代句，现在包含 RRF；单次 embedding |
| A-01 明确问题、无证据 | PASS | PASS | 未虚构实体，保留原文与 fallback |
| A-01 歧义/未消歧/任意替代查询保护 | 未执行 | 3 PASS | 不消费不确定替代查询 |
| A-02 默认配额 minutes 干扰 | FAIL（两种 scope） | PASS | 高 importance 干扰不挤掉低 importance 过敏约束 |
| A-02 中文和原指定英文词形 | PASS | PASS | nut/nuts/peanut/peanuts/tree nuts、中文花生规则保留 |
| A-02 复合食物词形 | 初稿出现 10 FAIL，已纠正 | PASS | walnuts/hazelnuts 端到端及六个正文正例 |
| Retriever 全文件 | 原 25 项；新增用例证实失败 | 66 PASS | A-01 10 项、A-02 31 项新增用例 |
| Memory 核心回归 | 本轮未跑完整修复前基线 | 239 PASS / 1 deselected | 含 BM25 25、Analyzer 33、Router 24、RRF 7 等 |
| 文档 RAG | 验收记录通过 | 49 PASS | rank_fusion / hybrid_retrieval / hybrid_search / hybrid_chat |
| DeepSeek | 验收记录通过 | 154 PASS | provider 51、structured_output 103 |
| Entry BM25 | 验收 18 PASS / 5 FAIL / 1 SKIP | 数量及原因一致 | 全部五个失败为 B-01 |
| 项目 pytest（首败停止） | 未执行 | 89 PASS / 1 FAIL / 3 SKIP | 在同一 B-01 停止，另排除迁移测试一项 |

A-01 首轮红灯为 3 failed、4 passed；修复后原七项全部通过。A-02 首轮红灯为 6 failed、15 passed；具体失败均为 minutes 或同机制英文子串误放行。最终核心回归包含所有新增用例，无跳过的 A-01 SQL 用例。

日志、JUnit 和起始快照：`/tmp/khoj-memory-p1/`，包括 `a01-red.xml`、`a01-green.xml`、`a02-red.xml`、`a02-forms-red.xml`、`memory-core.xml`、`rag-deepseek.xml`、`entry-bm25.xml`、`full.xml` 及对应日志。

可复现命令（现有 runner 固定连接隔离测试库并拦截外连）：

```bash
.venv/bin/python /tmp/khoj-memory-p1/run.py --real-bm25 -q \
  tests/test_memory_feature_flags.py tests/test_memory_schema.py \
  tests/test_memory_topic_index.py tests/test_memory_backfill.py \
  tests/test_memory_query_analyzer.py tests/test_memory_topic_router.py \
  tests/test_memory_retrieval.py tests/test_memory_rank_fusion.py \
  tests/test_memory_bm25.py tests/test_memory_settings.py \
  -k 'not test_additive_migration_preserves_historical_memory'

.venv/bin/python /tmp/khoj-memory-p1/run.py -q \
  tests/test_rank_fusion.py tests/test_hybrid_retrieval.py \
  tests/test_hybrid_search.py tests/test_hybrid_chat.py \
  tests/test_deepseek_provider.py tests/test_deepseek_structured_output.py

.venv/bin/python /tmp/khoj-memory-p1/run.py -q tests/test_bm25_retriever.py
```

Ruff check 与 format --check 对两个修改文件均通过。测试有四条原依赖弃用警告；只读 Django check 另有已有 compiled 静态目录缺失警告，无新业务告警。

B-01 失败用例为 `test_returns_existing_contract`、三种参数的 `test_parameterized_query_filters_before_limit`、`test_database_failure_is_not_silenced`，均在原 `src/khoj/database/adapters/__init__.py:2203` 的 `raw_query + original_query` 抛出 TypeError。

## 7. 未修改问题及架构确认

- A-03：未修改（显式路径下独立中文 alias 证据丢失）。
- A-04：未修改（Unicode alias SQL/Python 归一化差异）。
- A-05：未修改（已有实体得到上下文印证后仍保留指代）。
- A-06：未修改（父主题配额接受浮点数）。
- B-01：未修改，五个基线失败仍存在。

Entry BM25、文档 RRF、`KHOJ_RETRIEVAL_MODE`、DeepSeek Provider、Legacy Chat 注入、默认 `KHOJ_MEMORY_PIPELINE=legacy` 均未修改。保留 PR-0～PR-3 原有单轮 Analyzer → Router → Structured/Dense/BM25/Bounded Fallback → RRF → Hydration 架构，以及统一 User/Agent ACL、Topic scope、status、时间有效性过滤。不实现 PR-4/PR-5/PR-6 功能。
