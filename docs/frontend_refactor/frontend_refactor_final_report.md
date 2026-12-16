# Research Assistant 前端重构结项

2026-12-15 · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d。PR-0 至 PR-5 的历史结果取自本目录既有报告，PR-6 以含未提交内容的工作树为起点。未创建提交、推送或部署。

**视觉实现 PASS，前端隔离验收 FAIL，完整上线 BLOCKED。** 文件定位风险已有精确回归。自动化删除失败误隐藏和模型失败后选项失真需要独立正确性修复。分享尾斜杠、真实认证和账户隔离仍须验证。[问题与复现](frontend_known_issues.md) · [测试明细及接口表](pr6_regression_report.md) · [截图](pr6_screenshots/after/)

## 从通用助手到科研工作空间

|阶段|实际成果|
|---|---|
|PR-0|梳理路由、品牌资产、聊天流、API、构建和风险，建立基线|
|PR-1|Research Assistant 名称、BrandMark、元数据、Manifest、学术蓝 HSL 语义色、深浅主题与打印。内部 khoj 标识保留|
|PR-2|页面级 SidebarProvider、AppSidebar 和 WorkspaceShell，复用历史会话和移动抽屉|
|PR-3|科研首页四组 ResearchPrompts、草稿预填、附件和 ChatInputArea，聊天排版、Markdown、KaTeX、Mermaid、表格和打印|
|PR-4|按消息选择来源，桌面侧栏与窄屏 Sheet，文档、网页、代码、旧引用适配及公开文件保护|
|PR-5|知识库分页、查询、预览、上传展示，科研智能体卡片与原有创建编辑表单。特殊文件名错址导致历史综合 FAIL|
|PR-6.0|编码、重复预览及过期响应、错误反馈、Agent 深链和删除、代码复制生命周期。详见[准入](pr6_preflight_fix_report.md)|
|PR-6.1–6.6|设置分组、模型及记忆卡片、账户和数据管理、任务列表及表单、登录提示和分享阅读区、状态审查、浏览器模拟、隔离构建及回归。[实现说明](pr6_remaining_pages_report.md)|

## 当前组件与数据流

```mermaid
flowchart TD
  Root["Next App Router · app/layout.tsx"] --> Pages["页面级 SidebarProvider"]
  Pages --> Sidebar["AppSidebar / AllConversations"]
  Pages --> Shell["WorkspaceShell · WorkspaceHeader · WorkspaceContent"]
  Shell --> Home["首页 · ResearchPrompts"]
  Shell --> Chat["/chat"]
  Shell --> Share["/share/chat · SharedChat"]
  Shell --> Search["/search · Knowledge Library"]
  Shell --> Agents["/agents · AgentCard"]
  Shell --> Settings["/settings · SettingsView"]
  Shell --> Tasks["/automations · AutomationsCard / EditCard"]
  Home --> Input["ChatInputArea"]
  Chat --> Input
  Share --> Input
  Chat --> History["ChatHistory"]
  Share --> History
  History --> Message["ChatMessage"]
  Message --> References["referenceAdapter / ReferencePanel"]
  Chat --> WS["WebSocket · processMessageChunk"]
  Share --> Public["公开 history / fork"]
  Settings --> Memory["UserMemory / ApiKeyCard"]
  Sidebar --> Auth["auth.ts / SWR"]
  Home --> Login["LoginPopup / LoginPrompt"]
  Tasks --> Login
  Agents --> Login
  Search --> HTTP["原 HTTP 接口"]
  Agents --> HTTP
  Settings --> HTTP
  Tasks --> HTTP
  Public --> HTTP
  Auth --> HTTP
```

图示组件复用与调用关系，路由由各页面自行挂载。访客 /home 为独立后端静态模板。保留 /api/chat/ws?client=web、bufferRef、queryToProcess、StreamMessage、turnId 和引用作用域。聊天、检索、Agent、自动化、设置与分享未增加接口。原身份、模型 ID、权限、订阅和 Cron 逻辑保持。仅 PR-6.0 的授权分支改变失败处理与 URL 编码。src/khoj 的零修改仅针对 PR-6，历史品牌模板差异仍保留。

## 工程演进

|版本|Lint 警告|共享 / 首页 / Chat / Share 首载估算 kB|
|---|---|---|
|PR-0|214|103 / 358 / 977 / 949|
|PR-1|213|103 / 343 / 962 / 934|
|PR-2|213|103 / 343 / 963 / 935|
|PR-3|212|103 / 347 / 962 / 935|
|PR-4|208|103 / 347 / 965 / 937|
|PR-5|206|103 / 347 / 965 / 937|
|PR-6|206|103 / 346 / 966 / 939|

最终 tsc、Lint、Next 导出、collectstatic 和七页本地资产校验通过。21 项前端适配器测试和 231 项离线 Python 通过。七页 126 个布局观测未见页面横向溢出，769px 双栏仍挤压输入。浏览器回放使用合成数据。真实邮件、数据库、索引、付费模型、跨用户访问及任务执行没有验证。

## 发布前操作说明

1. 先处理 I06、I07，核查 I08、I11，验证 I12、I13。用独立环境校验数据库目标、迁移方案、备份与回滚，确认现有进程管理和维护窗口。不能从本轮模拟推断线上服务需要或已经停止。
2. 已检查 src/interface/web/package.json。正式构建入口是从该目录执行 `bun run export`，内部运行 `bun run build`、创建 ../../khoj/interface/built、用 cp -r out/. 合并覆盖同名资源，再运行 bun run collectstatic。旧文件可能残留。发布应在独立发布目录完成并核对 HTML、哈希资源、缓存与版本切换。该流程会写后端目录，本轮没有执行。
3. pyproject 与 .venv/bin/khoj 提供 CLI，utils/cli.py 包含 --anonymous-mode。项目根目录的 `.venv/bin/khoj --anonymous-mode` 为已有匿名启动方式，仅适用于安全的本地独立环境。main.py:51–58 启动路径会执行 migrate 与 collectstatic。匿名参数不能证明数据库隔离。未确认当前真实服务管理方式、数据库目标或是否需要重启，未启动或重启服务。
4. 保留 LICENSE、原有版权、AGPL-3.0 声明和条款、隐私链接。品牌改名未改变项目许可证。发布时由维护者核查对应源码提供和已有声明。

## 分级验收

视觉实现 PASS，静态检查 PASS，模拟功能 FAIL，已知缺陷 FAIL，后端零修改 PASS，真实业务 BLOCKED，完整上线 BLOCKED。继续发布前应复用[回归脚本](../../src/interface/web/tests/regression/README.md)，按问题表复验失败用例并完成真实链路。
