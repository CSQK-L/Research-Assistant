# PR-5 知识库与科研智能体页面

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d

目标是让研究者更容易辨认文档、阅读检索片段、选择助手并检查其配置。以当前未提交工作树为基准，起点 44 个跟踪文件修改、120 个未跟踪文件、0 暂存。临时目录 `/tmp/khoj-web-pr5.TuVcyo` 留有 status、names、stat、others、cached、start.diff、app、隔离 web 和 base。对照前十一份报告，优先核对 [PR-4](pr4_reference_panel_report.md)、[回归基线](pr4_regression_report.md)、[架构](frontend_architecture_audit.md)和 [API 清单](api_dependency_inventory.md)。当前 app 与 PR-4 最后隔离副本逐文件一致。下文路径相对 src/interface/web/app，行号按本轮工作树。

## Knowledge Library

[旧版](pr5_screenshots/before/knowledge-library.png)的三列固定高 FileCard 内各自滚动，目录只能通过悬停区分。现在沿用页面级 SidebarProvider、AppSidebar 与 WorkspaceShell。WorkspaceHeader 保留 Knowledge Library，WorkspaceContent 内为最大 1280px 的 [文档列表](pr5_screenshots/after/knowledge-desktop-light.png)。标题、上传、检索和列表沿同一边线排列，使用现有卡片、语义色和焦点环。

```mermaid
flowchart TD
    S[Search 原组件] --> W[WorkspaceShell / WorkspaceContent]
    W --> F[FileFilterComboBox]
    W --> U[UploadFiles]
    W --> L[FileCard 和 Pagination]
    W --> N[Note / focusNote]
    S -->|GET| A[content/computer 与 content/files]
    S -->|GET| B[search]
    L -->|原回调 GET / DELETE| C[content/file]
    U -->|uploadDataForIndexing| D[PATCH content]
    L -.展示.-> E[目录行与扩展名图标]
    N -.展示.-> G[空态和清空入口]
    L -.键盘.-> H[activatePage]
```

- Search:568 起。原 file: 建议、输入 ref、750ms 定时器、Enter 和 Find 共用 search:658。实际仅 q、client=web。未引入 n、t、r、mode 或重排。保留搜索中状态。空数组显示无匹配，非数组错误对象显示无法展示，Clear search 复用清空回调。原 fetch 没有检查 HTTP 状态，网络异常可能持续显示 Searching，无法区分返回空数组的错误响应。未改变异常处理。
- Note:237 与 focusNote:281 仍按 corpus-id 分开显示[同文档多个片段](pr5_screenshots/after/knowledge-search-results.png)。保留来源图标、URL、See content、Back 和局部滚动。正文为 React 文本，当前源码没有单独关键词高亮链。未引入 HTML、得分、论文数量或新元数据。
- FileCard:126 以 basename、目录、最多 100 字符摘要、扩展名和原 formatDateTime(updated_at) 排版。复用 common/iconUtils 的 getIconFromFilename，后缀只作提示。按钮和菜单显示完整目标，预览、删除和下载继续传原 file_name。保留原 React key={index}，它没有参与请求定位。容器不超过 44rem 时同一结构切换为[紧凑行](pr5_screenshots/after/knowledge-mobile.png)，操作常驻。
- fetchFiles:680 使用相对路径 api/content/files?page=，服务器从 0 开始，保留 toSorted、num_pages、页码更新和删除后当前页刷新。仅 UI 加一。activatePage:561 让可操作页码响应 Enter 和空格。未增加本地筛选、预取或第二组列表。
- UploadFiles:312 附近沿用 hidden input、FileList、拖放、warning、error 和 Escape 关闭逻辑。知识库和 Agent 上传都去掉了随机计时进度条，仅在原 uploading 为真时显示 Uploading files。common/chatFunctions.ts 的 uploadDataForIndexing 仍用 FileReader、Blob、FormData files 和 PATCH /api/content?client=web。聊天转换 POST /api/content/convert 与之分离。无新增成功提示或索引推断。
- fetchSpecificFile:707 通过 file_name 读取 raw_text。[Document text](pr5_screenshots/after/knowledge-file-preview.png) 是可滚动文本，原下载仍使用列表对象的 raw_text。handleDelete:749 使用 filename，保留成功、失败 Toast 和 isDeleting。原来没有二次确认，仍从[操作菜单](pr5_screenshots/after/mobile-delete.png)直接删除。移除嵌套按钮，菜单项继续触发原回调。部分特殊字符会破坏定位，见回归报告，禁止据此进行真实删除验收。

## Research Agents

[旧页](pr5_screenshots/before/agents-page.png)限制为 60vw 双列。新页保留创建入口、非订阅提示、个人和 Explore 两个原有分组，补充空列表文案。可用内容宽度从 40rem、62rem 起分别为两列、三列。沿用原品牌、主题及侧栏。[桌面](pr5_screenshots/after/agents-desktop-light.png) · [深色](pr5_screenshots/after/agents-desktop-dark.png) · [手机](pr5_screenshots/after/agents-mobile.png)

```mermaid
flowchart TD
    A[Agents 原页面] -->|SWR| R[agents / agents/options / content/computer]
    A -->|认证和配置| U[v1/user 与 settings]
    A -->|深链缺失时 GET| D[agents/slug]
    A --> W[WorkspaceShell / WorkspaceContent]
    W --> C[CreateAgentCard]
    W --> B[AgentCard]
    B -.library 展示属性.-> V[网格卡片与截行预览]
    H[首页 AgentCards] -->|默认外观| B
    C --> F[AgentModificationForm]
    B -->|editCard| F
    B --> P[只读详情]
    C -->|POST| E[agents]
    B -->|PATCH 或 POST| E
    B -->|DELETE| D
    B --> O[openChat / POST chat/sessions]
    F -->|文件上传| I[PATCH content]
```

图中虚线为局部展示变化。两页均未新增业务组件或独立展示组件。新增展示逻辑直接放在现有 JSX 和 CSS Modules 中。

- agents/page.tsx:171 起。保留 SWR key agents、mutate、creator 与 username 的比较、非本人且非 private 的分组规则。URL 的 agent 仍按 slug 匹配，列表未命中时取详情并判断 protected。未另行推断所有权或过滤后端结果，正式列表依赖服务端正确排除隐藏对象。
- components/agentCard/agentCard.tsx:199 起。可选 library 仅在 agents/page.tsx:364、399 传入。名称、图标颜色、三行 persona 预览、模型和能力徽章来自原对象。默认品牌仍需 isDefaultAgent 同时匹配 Khoj 和 khoj。首页 page.tsx:162 不传 library，保留悬停卡、选择和 showChatButton=false。共享徽章改用标准 TooltipContent 包装，解决原 asChild 在公开详情聚焦时触发的单子节点异常。管理按钮使用 PopoverTrigger asChild，原共享详情和焦点样式也随之改善。
- [详情](pr5_screenshots/after/agent-details.png)保留完整 persona、徽章和 Start Chatting。CreateAgentCard:65 和编辑对话框继续复用 AgentModificationForm:557，保留原四步、react-hook-form、EditAgentSchema、reset、校验、错误、禁用条件及提交回调。滚动内容与底部操作分开，窄屏采用两行标签。[创建](pr5_screenshots/after/agent-create-form.png) · [编辑](pr5_screenshots/after/agent-edit-form.png) · [移动端](pr5_screenshots/after/agent-mobile-edit.png)
- 当前表单直接使用 Select。默认模型由 selected_chat_model_config 匹配 id，提交 name，保留 tier 限制。[模型](pr5_screenshots/after/agent-model.png)、[工具](pr5_screenshots/after/agent-model-tools.png)沿用 options 返回的 input_tools 和 output_modes 键。隐私默认 private，public、private、protected 沿用原值。未增加 description、工具、模型、预设 persona 或自动写入。
- [文件选择](pr5_screenshots/after/agent-file-selection.png)保留 Command、搜索、Select All、Deselect All、完整路径数组和原上传回调。handleAgentFileChange:682 不改。未触碰 ChatSidebar、FilesMenu、conversation_id 或 modifyFileFilterForConversation。隐藏 Agent 仍走原会话配置链。
- 创建 POST 序列化原 values。onSubmit:254 按 editCard 选择方法，编辑带原 slug。删除仍检查 creator，保留原直接 DELETE 和刷新。openChat:118 以编码后的 agent_slug 创建会话并按 conversation_id 跳转，访客和失败分支不改。未引入新 key、表单折叠或新的持久化状态。

## 交付边界与判断

相对起点仅改 search/page.tsx、search/search.module.css、agents/page.tsx、agents/agents.module.css、components/agentCard/agentCard.tsx、components/agentCard/agentCard.module.css。新增本报告、[回归报告](pr5_regression_report.md)及 [4 张起点](pr5_screenshots/before/)和 [21 张结果](pr5_screenshots/after/)截图。测试脚本留在临时目录。旧模板、布局、auth.ts、chatFunctions.ts、引用适配器及选择 Hook、分享 filelink 保护、历史消息快照均未改动。

仅完成视觉重构。没有新增文献元数据、诊断、过滤系统、科研预设、后端接口、数据库操作、模型调用或依赖。已知历史文件定位、上传失败反馈、预览、无效深链和真实权限缺口限制验收。没有进入 PR-6。
