# PR-5 阶段验收

2026-10-31，Asia/Shanghai。先完成并验收 PR-5，随后才开始 PR-6。

新增 `processor/memory/service.py`（唯一读取编排/legacy-topic 分发）、`prompt.py`（显式 list 兼容载体）、`tests/test_memory_chat_integration.py`；修改 `routers/api_chat.py` 的共享 event_generator 记忆入口、`processor/conversation/utils.py` 的公共 Prompt 构造函数。

默认 legacy 保留原 pull/search 参数、顺序和 ID 去重。关闭 Memory 时跳过所有召回。topic 依次执行一次 Analyzer/Router/Retriever，再经 PR-4 重排和 Coverage/Builder；数据库失败在宽松模式明确返回降级空上下文，严格模式抛错，均不回退再检索 Legacy。

载体保持下游 relevant_memories 参数及 Legacy 普通列表，topic 载体本身为空列表、不暴露 raw；所有已检查工具均原样传递给公共 Prompt 构造器。构造器将完整 rendered_text 一次注入 user 角色，使用当前模型 encoder、配置上限及总 Prompt 剩余额度再次检查；放不下时整段舍弃，不截断事实、不重拼 raw。初次 Builder 默认 UTF8 字节计数明确为估算，真实模型计数器的 fallback 限制仍需注意。

POST、Streaming、WebSocket 共用 event_generator。37 项新增测试覆盖真实三种入口、新建/恢复会话、自定义 Agent、真实 WS 中断（只保存空的部分消息）、默认/显式 Legacy、禁用、单批编排、实际 PR3 ACL、严格/宽松失败，以及 Research/Image/Code/Diagram 的实际 Mock Provider 消息边界。Operator 当前代码声明不消费 Memory，没有强行接入。

门槛命令使用 `/tmp/khoj-memory-p1/run.py --real-bm25 -q`，包括新增文件、全部 PR0–4 适用文件、文档 RAG 四个文件和 DeepSeek 两个文件，排除会回滚现有 BM25 依赖的 `test_additive_migration_preserves_historical_memory`。

结果：**544 passed、1 deselected**；日志/JUnit：`/tmp/khoj-pr56/pr5-gate.log`、`pr5-gate.xml`。新增文件单独阶段先后12、23、36项通过，最终加入真实服务 ACL 用例后共37项，均在门槛中执行。独立只读审查未发现阻断读取缺陷；补充了审查提出的新建/中断/Agent 覆盖。

运行时修改配置为 legacy 可回到原读取；不需要删除 Topic 表。未修改文档 RAG、Provider 或 A03–A06/B01，未提交/推送。旧自动写入在 topic 载体中无法获取 raw 候选的过渡问题，作为 PR-6 明确交接：PR-6 必须替换为持久化事件与服务端授权候选，不能声称阶段5已有可靠新写入。

最终联合复验（PR-6 完成后）：本文件覆盖扩展到39项（增加自动化标记与同运行时回滚），全部通过；最终总计623项通过，详见PR-6联合报告。
