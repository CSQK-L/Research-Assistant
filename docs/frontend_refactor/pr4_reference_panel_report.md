# PR-4 参考来源面板

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · `120606a9c5d66b13998dc81eecf7ae788bf3849d`

## 起点与目标

以当前 Research Assistant 工作树为准。起始有 43 个跟踪修改、98 个未跟踪文件，暂存为空。此前九份报告与现有代码交叉核对后，以 PR-3 的 880px 阅读区、页面级 SidebarProvider、WorkspaceShell 和现有 HSL 变量为基础。未变更品牌、导航、依赖或检索链。本机临时目录 `/tmp/khoj-web-pr4.djl6bT` 保存 status、stat、names、cached、others、start.diff、staged、起始 app 和 SHA-256 清单 base。以下路径相对 `src/interface/web/app`，C 表示其 components 目录。所有交互结论的测试层级见[回归报告](pr4_regression_report.md)。

## 组件与挂载

```mermaid
flowchart TD
  A[Chat / WorkspaceShell] --> B[ChatBodyData]
  B --> H[ChatHistory]
  B --> I[ChatInputArea]
  B --> S[ChatSidebar / ChatSidebarInternal]
  B --> P[新增 sourcesHost]
  U[SharedChat] --> H
  H --> M[ChatMessage]
  H --> K[新增 useSourceSelection]
  K -.sourceControl.-> M
  M --> T[TeaserReferencesSection]
  T --> R[ReferencePanel]
  R --> D[新增桌面 aside]
  D -.createPortal.-> P
  R --> F[原有 Sheet]
  D --> L[共用分类与卡片]
  F --> L
  classDef ui fill:#e1ebf5,color:#24476a
  class K,P,D,L ui
```

原组件在 TeaserReferencesSection 计数后，通过 SheetTrigger 放置图标、Popover 和 Sheet。文档详情曾渲染 Markdown，网页图标会请求外部 favicon，代码卡拿到了输出但没有独立展示 stdout 和 stderr。现在保留原组件入口、三种卡片职责、文件图标、生成文件 Blob 下载与 Markdown 清单复制。重写了卡面及预览交互，用单一语义按钮、图标和原生 title 提示替代嵌套悬浮卡，移动和桌面共用同一段内容。文档改为纯文本，保留换行，不再渲染片段中的图片或富文本。未改变回答正文的 DOMPurify 清洗、公式、代码复制和高亮。

## 数据流与字段

```mermaid
flowchart LR
  A[后端 references 未改] --> B[processMessageChunk 未改]
  B --> C[chat/page.tsx 写回当前 StreamMessage]
  E[history 或 share/history 未改] --> H[ChatHistory]
  C --> H
  H --> M[单条助手 ChatMessage]
  M --> N[纯函数 constructAllReferences]
  N --> T[预览和总数]
  N --> R[当前回答的来源列表]
  H --> K[局部选择标识]
  K -.控制显示.-> R
  Q[分类和展开状态] -.过滤展示.-> R
```

- 源码确认。`src/khoj/routers/helpers.py:1348–1357` 将 entry 投影为 compiled，同时返回 file、query、uri。`src/khoj/routers/api_chat.py:1282–1283` 返回 onlineContext 和 codeContext。`common/chatFunctions.ts:111–120,171–179` 返回三组数据并处理 metadata、结束标记。`chat/page.tsx` 的 lastMessage effect 每次解析后就写回当前对象，面板可以在结束前更新。未监听新事件。
- `C/chatMessage/chatMessage.tsx:81–149` 的 Context 只声明 file、compiled。新 `common/referenceAdapter.ts` 提取原 constructAllReferences，输入为 unknown 并做运行时检查。仅显示 basename，扩展名仅作提示，忽略 uri 和附件 file_type。旧字符串按首行标题、余行正文拆分。无名用 Document excerpt。旧 extractSnippet 对 md、org、markdown 无条件去首行会丢失单行内容和旧格式正文，现仅在多行首行匹配标题标记时移除标题。详情和复制针对片段，无法保证片段正文自身不含路径或敏感内容。
- 网页按查询分组顺序展开 answerBox 的 answer/source、knowledgeGraph 的 description/descriptionLink、单项或数组 webpages、organic 的 snippet/link。保留实际 title，webpages.query 单列，缺标题用域名或 Web source。没有可靠 URL 仍保留文本。peopleAlsoAsk 未单列。仅绝对 HTTP(S) 链接可点击，拒绝混入空白、反斜杠或用户信息的链接，使用 noopener noreferrer。
- 代码仅收有 results 的条目，保留 code、std_out、std_err、output_files 的 filename 和 b64_data。代码标签为 Code execution。输出按需展开，文件过滤异常项后仍引用原对象。保留文本与图片预览、手动下载，无执行入口。现有 renderCodeGenImageInline 把文件名插入正则，故在 ChatMessage:533 加 canRenderInline 防护。若同一回答含异常结构或不符合保守字符集的文件名，整组跳过正文内联替换，合格文件仍可在来源卡查看。带括号等合法特殊字符的文件也可能降级。
- 总数为三组长度之和，按原代码、文档、网页顺序展示，不按同名或 URL 合并。清单复制仍按文档、网页、代码排列。三个或五个预览位。无来源时隐藏入口，已打开时收到空集合则保留中性提示。All、Documents、Web、Code 仅过滤当前消息。长片段超过 180 字符可展开，代码和列表独立滚动。

## 消息身份与布局

`C/chatHistory/chatHistory.tsx:272,630,682` 在原有 history 与 incoming 映射中传递可选控制对象。`C/referencePanel/useSourceSelection.ts` 为页面局部 Hook。只注册 khoj 历史回答及原始 StreamMessage，检查私有历史 conversation_id。键由 private ID 或 shared slug、消息通道、turnId、创建时间组成。时间只用于区分记录，不推断完成状态。不使用数组位置或 ChatHistory 的 currentTurnId 回退。重复键和无 ID 使用 WeakMap 对象生命周期标识，默认 Sheet。对象替换、metadata 后补导致键变化、删除或重试移除时，旧选择失效。分页有稳定标识时可继续匹配。会话或配置开闭切换清空选择。没有复制历史、持久化或新增业务 Store。

`C/chatMessage/chatMessage.tsx:1127` 只把身份作为来源子树 key。原历史、输入区和消息 key/ref 保持。每次从当前消息派生内容，其他轮的流式更新不会夺取选择。原链路若已把残帧写入错误消息，展示层没有独立证据纠正，仍需真实断线测试。

`chat/page.tsx:73,163,196` 在配置栏旁提供空宿主。`C/referencePanel/referencePanel.tsx` 在至少 1280px、身份稳定且配置关闭时用 Portal 挂载 340px 非模态 aside。打开配置时清除来源。已有配置打开时从回答进入来源使用 Sheet 覆盖，不卸载配置。跨 768px 仍沿用 ChatSidebar 原有移动分支，不保证原配置组件跨分支保留草稿。窄屏、公开页及无宿主情况用受控 Sheet。关闭后尽量恢复焦点，分类有 aria-pressed，桌面面板内支持 Escape。换轮回 All。打印隐藏交互和遮罩，保留条目数。

## 权限与交付范围

分享页路由、fork 和认证未改。原 `C/chatMessage/fileLinksPlugin.ts` 为正文 filelink 写入 data-file-path，`useFileContent.ts` 在 hover 或预览启用后请求 content/file。原实现未区分分享者和查看者。现在 ChatMessage:448 的 displayMarkdown 在渲染前清洗公开正文并把该锚点替换为文本，两个 Hook 也要求有效私有 conversationId。私有正文仍走原失败处理。所有来源卡只使用消息快照，不做全文回查或远程图标加载。这项展示限制不能替代服务端授权，也不能移除公开历史载荷本身已含的信息。

本轮新增 common/referenceAdapter.ts、C/referencePanel/useSourceSelection.ts 及前端 tests/referenceAdapter.test.mjs。修改 chat/page.tsx、C/chatHistory/chatHistory.tsx、C/chatMessage/chatMessage.tsx、C/referencePanel/referencePanel.tsx、globals-print.css。另新增本报告、回归报告及 [前](pr4_screenshots/before/) [后](pr4_screenshots/after/) 截图。原 ChatSidebar、分享页面、auth.ts、chatFunctions.ts、所有后端文件和依赖配置保持。

完成按回答只读展示。未加入 DOI、页码、作者、年份、期刊、检索模式与分数、记忆命中、意图置信度、逐句证据或文献管理。来源不表示独立验证。历史代码复制、窄双栏、访客首页及真实环境缺口见回归报告。止于 PR-4。
