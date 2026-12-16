# PR-6.0 准入记录

2026-12-14，feature/intent-recognition-refactor，120606a9c5d66b13998dc81eecf7ae788bf3849d。比较对象为含 PR-1 至 PR-5 的起始工作树。证据目录 /tmp/khoj-web-pr6.SrjcIK，临时日志可能被清理。以下均为 Edge 159 隔离夹具结果。

**P0 PASS，允许进入视觉阶段。** PR-5 综合验收 FAIL 仍为历史事实。起点 app 与 PR-5 临时导出对应源码逐文件一致。red2 与 green 分别回放该导出与仅改 URL 后的生产构建。旧测试观察发出请求，新测试要求服务精确命中后才改变集合。单测脚本见 tests/regression/identity.cjs。

|起始现象|修复和复验|
|---|---|
|A&B.md 解析成 A 加额外键，Research#1.pdf 成 Research，A+B.md 成 A B.md，literal%20name.pdf 成 literal name.pdf|search/page.tsx 的 fetchSpecificFile、handleDelete 只对值编码一次。GET file_name、DELETE filename 的 URL 反解均等于原文，单键、无 fragment，每次仅一条 DELETE。另测空格、中文、括号、百分号、问号、等号和两个目录的 Research.pdf，12 组全部通过，A、A.md、B.md、Research 保留|
|/search/ 多出 /search/api/content/files|fetchFiles 改根相对路径，带斜杠与不带斜杠均加载，原分页和首次重复读取保留|
|HTTP 失败仍标记已上传|common/chatFunctions.ts 仅 uploadDataForIndexing 在上传成功回调前检查 ok。search/page.tsx 每次新上传清理上次错误。err.red 与 err2 复测 400、403、413、429、500 非 JSON、网络断开与随后 200。错误可见且失败不刷新，成功关闭。知识库与 Agent 都用同一回调，Agent 不再收到 HTTP 失败文件名。仅知识库跑了此矩阵|
|重开只有 Loading，读取异常无正文提示|关闭清选择，null 表示加载，effect 清理时 abort 并忽略旧结果。重复打开、401、403、404、500、断网显示符合预期。慢响应竞态另测|
|搜索网络拒绝、500 和 200 非 JSON 后无正确错误状态|使用原不可展示分支，finally 结束等待。保留 q、client、750ms、Enter 和 file:|
|无效深链产生未处理拒绝，删除 500 仍刷新|agents/page.tsx 保持 protected 检查并捕获错误，components/agentCard/agentCard.tsx 仅成功刷新，agents/layout.tsx 挂载现有 Toaster。403、404、断网深链无错误弹窗或未捕获异常，删除 500 只有一次写入并提示失败|
|历史消息稳定后 pre button 为 0|components/chatMessage/chatMessage.tsx 以 displayMarkdown 记忆正文节点，避免无关重渲染覆盖增强 DOM，修复按钮类选择器，复用渲染根并保留文本原样。content.before 与 content.after 记录 0 → 2，点击首块得到 Ridge 示例。保留 DOMPurify 和流解析|

一次调用只有一批 FormData 和一次 PATCH。2xx 表示批次被接受，非 2xx 表示该请求失败，网络中断无法确定服务端是否落盘。无逐文件索引结果，不能断言整批索引成功。无新增重试、回滚或跨批合并。真实存储 BLOCKED。

准入时 SHA-256 清单仅上述六文件变化。auth.ts、引用适配器和后端未变。769px 双栏、访客模板、真实权限及代码块更多场景仍需独立核对，不以准入替代发布验收。

## 12 月 15 日最终复验

release 副本上 identity 与 errors 均退出 0。errors 在两次预览间人为延迟旧响应 1.4 秒，第二份正文未被覆盖。另测 Agent 编辑表单 PATCH 500，出现失败提示。上传请求核对 multipart 字段 files 及合成内容。网络中断和非 JSON 错误均未进入成功回调。成功响应为文本。错误检查只涉及 chatFunctions.ts:466–467 两行，与起点做函数级 diff 后无其他差异。

复制测试最初把带前导斜杠的路径传给已添加斜杠的 go，导致错误导航。修正测试路径后，单块、刷新后双块、深色双块、流式追加后 3 块和公开单块逐字相等，包括缩进、美元符号与换行。代码复制不再是历史 FAIL。未改业务 WebSocket、Markdown 清洗、文件访问条件。
