# PR-3 科研首页与聊天页面

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · HEAD `120606a9c5d66b13998dc81eecf7ae788bf3849d`

## 起点和范围

以正在使用的 Research Assistant 工作树为基线。已读 PR-0 四份清单、PR-1 设计系统、PR-2 工作区及综合回归七份报告。PR-0 中的橙色主色、重复页头和旧行号已经过时。以 PR-2 的 WorkspaceShell、页面级 SidebarProvider、双字段 Agent 别名及 HSL 色板为准。PR-2 隔离副本的 app 目录与本轮开始时逐文件一致。

开始时有 37 个跟踪文件修改、62 个未跟踪文件，未暂存。PR-0 前有 .gitignore 改动及 24 个意图相关文件。其余包括 PR-0 四份报告、PR-1/2 修改的 31 个前端文件和 5 个后端展示文件、13 个新增前端文件、3 份报告和 18 张截图。按文件计数，跨阶段重复修改只计一次。已在临时目录保存 git 清单、app 副本及 SHA-256，以下只列相对这个起点的差异。

## 展示结构

实线表示挂载关系，虚线表示传入的内容。蓝色节点是纯展示，白底节点沿用业务或交互职责。Home 与 Chat 分别持有 Provider，图中合并画出相同结构。

```mermaid
flowchart TD
  P[Home 或 Chat] --> S[各自 SidebarProvider]
  S --> L[AppSidebar]
  S --> W[WorkspaceShell]
  W --> D[DeprecationBanner]
  W --> H[WorkspaceHeader]
  W --> C[WorkspaceContent]
  C --> A[首页 ChatBodyData]
  A --> B[BrandMark 与欢迎语]
  A --> G[AgentCards 或移动菜单]
  A --> I[ChatInputArea]
  A --> O[More suggestions 原有建议]
  A -.仅首页传入 DraftPrompts.-> R[ResearchPrompts]
  I --> R
  C --> T[聊天 ChatBodyData]
  T --> I
  T --> X[ChatSidebar]
  T --> Y[ChatHistory]
  Y --> Q[TrainOfThoughtComponent]
  Y --> M[ChatMessage]
  Y -.answerHeader.-> M
  M --> F[TeaserReferencesSection 与 ReferencePanel]
  M --> J[Markdown 与原有操作栏]
  U[SharedChat 原有 ChatBodyData] --> I
  U --> Y
  classDef visual fill:#e1ebf5,color:#24476a,stroke:#527ca5
  class W,C,B,R visual
```

## 首页与草稿

以下行号相对 `src/interface/web/app/`，C 代表其 components 子目录。

- `page.tsx:236–247,317–452` 使用 48px BrandMark、28–32px 科研标题和副标题。将随机通用问句收敛成带时间和称呼的短问候，避免连续两个问题。保留读取用户、Loading、LoginPopup、横幅和 Agent 的分支。Agent 选择仍在输入区上方。原有建议收在原生 More suggestions 下，二级建议仍直接提交。移动菜单 Trigger 使用 asChild，避免双层按钮。
- `page.module.css` 将首页限制到 800px，网格允许缩至零。卡片按可用宽度排为两列或单列，窄屏向下滚动。没有修改两套移动端 Hook，也保留首页的两个互斥输入分支。跨越 768px 时首页原有分支会替换输入实例，未新增草稿持久化。
- 新增 `C/suggestions/ResearchPrompts.tsx:4–78`。四项静态数据只有唯一标题、说明、图标和模板文本。Paper Analysis 区分主张与证据，Literature Review 区分可核实来源，Code Analysis 分析实现与复杂度，Academic Writing 保留技术含义。原生 type=button 经现有 Button 呈现，支持键盘、焦点环和减少动效。
- `C/chatInputArea/chatInputArea.tsx:87,813–827` 只由首页传入可选展示组件。onInsert 用函数式 setMessage 读取当前草稿，空白字符串直接填入，有内容用两个换行分隔，已包含整段模板时保留原文，随后聚焦 textarea。只含空格的草稿也保留。未借用原有覆盖式 prefillMessage、首页提交状态或 q 参数。无新 effect、存储、文件处理、工具值或网络调用。

## 输入区与会话

`C/chatInputArea/chatInputArea.tsx:546–827` 与同名 CSS Module 将原单行网格改为单列。语义卡片、12px 圆角、focus-within 外环、16px 多行输入、局部滚动和可换行工具栏共用于首页、聊天及分享。既有工具经斜杠菜单选择，未新增选择器。Research Mode 读原布尔值显示按下状态，保留自定义 Agent 色。附件、录音、停止、发送与移除按钮补充可访问名称，移除入口无需悬停。长文件名截断，预览、转换进度、失败对话框和删除回调沿用。

`onSendMessage:183`、键盘处理 :661、语音转写、FormData 和图片编码保持。聊天文件 POST /api/content/convert 与索引 PATCH /api/content 分离。未改变空消息、录音、登录、IME、生成中改问和显式命令判断。已有键盘条件未见独立 isComposing 判断，需真机复核。

`page.tsx:269` 创建会话后仍经 localStorage 和 conversationId 交接。`chat/page.tsx:78,156–202,261,379–410,438–575` 保留 queryToProcess、StreamMessage、useWebSocket、bufferRef、processMessageChunk 和重试。正文与输入区共用 880px 上限及内边距。页面壳占可用视口，历史区使用剩余高度，右侧 300px 面板打开时正文自然收窄。动态标题、分享、打印和菜单保持。没有新增随视觉状态改变的 key。

## 消息和阅读

- `C/chatHistory/chatHistory.tsx:199–221,495–505,552–722` 在历史和流式回答传入同一展示头。默认使用 isDefaultAgent 和 BrandMark，自定义使用原图标与颜色，名称复用 constructAgentName 的隐藏遮罩及 agentLabel。标注的是会话 Agent，未推测逐轮模型。底部原资料入口保留。活动区仅展示已有事件，保留折叠及加载条件。
- `C/chatMessage/chatMessage.tsx:825–843,945–981,1112–1240` 用户消息右对齐，短句自适应、长句可换行，保留附件。AI 回答去掉阴影与左侧色条，使用文档排版。时间及操作栏可换行，移动端沿用原显示条件。复制、朗读、反馈、删除和 Retry 保留原闭包、权限条件与 turnId。
- `C/chatMessage/chatMessage.module.css:1–190,248–298` 正文 16px、行高 1.75，标题 26/22/18px。列表、引文、行内代码、链接和表格统一间距及层次。长代码保持缩进，表格和 KaTeX 显示公式在屏幕上独立横滚。历史视口通过局部 CSS 约束 Radix 测量表格。打印保留专用页头、隐藏操作及新回答头。未改 markdown-it、Highlight.js 主题和署名、DOMPurify、KaTeX 分隔符、Mermaid、文件与图片插件。复制按钮只增加名称及样式。
- 引用组件和 ChatSidebar 文件均未改。来源仍从当前消息的 context、onlineContext、codeContext 构造，零来源返回 null。原 Sheet 和右侧配置用途分离。未增加来源适配层、推断页码、检索诊断或研究模式。

## 文件与结论

新增 1 个源码文件 ResearchPrompts.tsx。修改 10 个文件，分别为 page.tsx、page.module.css、chat/page.tsx、chat/chat.module.css，以及 C 下 chatInputArea、chatHistory、chatMessage 各自的同名 .tsx 和 .module.css。额外局部 CSS 用于输入网格、历史视口和阅读区高度。另新增本报告、[回归记录](pr3_regression_report.md) 和 [前](pr3_screenshots/before/)、[后](pr3_screenshots/after/) 33 张截图。

展示实现完成，仍有历史代码复制失败、极窄双栏阅读空间和真实环境验证缺口。未更改全局主题、分享页源码、访客 /home、公共布局、依赖、后端或原构建产物。未实施 PR-4。
