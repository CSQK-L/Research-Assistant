# PR-2 公共布局与导航

2026-12-14 · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d。W 指 src/interface/web，C 指 W/app/components。目标是在七页复用视觉布局，保留各页面原有业务和状态边界。

## 结构及职责

原来每页在 SidebarProvider 内并列组织 AppSidebar 和 SidebarInset，内联 header 与内容。现在仍由页面拥有 Provider，Chat 保留侧栏外的打印容器。C/workspace/WorkspaceShell.tsx:11–53 同文件导出三个无请求、无业务状态的组件。Shell 返回原 SidebarInset，Header 复用原 Trigger、竖分隔、移动链接或标题，children 容纳原有操作，Content 提供 min-w-0、min-h-0 和背景。Agents 和 Automations 内层 main 改为 div，外层 SidebarInset 已输出 main。未加全局宽度上限、全局溢出裁切或滚动层。

```mermaid
flowchart TD
 Root[RootLayout] --> Theme[ThemeProvider]
 Theme --> Page[七个页面各自的业务组件]
 Page --> Provider[各自 SidebarProvider]
 Page -.原有等待分支.-> Load[Loading]
 Load --> LP[独立 SidebarProvider]
 LP --> Side[AppSidebar]
 LP --> Shell[WorkspaceShell]
 LP --> Overlay[Loading 遮罩与 CircleNotch]
 Provider --> Side
 Provider --> Shell
 Side --> All[AllConversations]
 Side --> Footer[FooterMenu]
 Side --> Login[条件 LoginPrompt]
 Shell --> Inset[SidebarInset]
 Inset --> Banner[部分页面 DeprecationBanner]
 Inset --> Header[WorkspaceHeader]
 Header --> Trigger[SidebarTrigger]
 Inset --> Body[七页 WorkspaceContent]
 Body --> Chat[Home / Chat / SharedChat 各自 ChatBodyData]
 Body --> Others[Search / Agents / Automations / Settings 原内容]
 Chat --> Hist[Chat 与 SharedChat 的 ChatHistory]
 Chat --> Right[仅 Chat 的 ChatSidebar]
 Right --> Internal[ChatSidebarInternal]
```

图中共享节点表示复用定义。Loading 无 Content，部分页面经 Suspense 进入 Loading。Provider、Trigger、AppSidebar、AllConversations、FooterMenu、LoginPrompt、各页业务组件及右栏仍有原交互职责。没有新增 key、全局 Store 或第二套聊天组件。

## 导航

C/appSidebar/appSidebar.tsx:33–80、91–202。沿用真实顺序、a 链接及首页 Link。品牌区 4rem，展开显示字标、收起显示单标，主按钮沿用 openChat(data)，以 button 支持键盘激活。未登录跳转、POST sessions、401/403 和 location.href 沿用原逻辑。

|标签|href|高亮|
|---|---|---|
|Research Chat|/|/ 和 /chat|
|Research Agents|/agents|/agents|
|Automations|/automations|/automations|
|Knowledge Library|/search|/search|
|Settings|/settings|/settings|

C/workspace/navigation.ts:2–5 将 usePathname 结果去尾斜杠，精确相等时设 isActive 和 aria-current。公开分享不选中私人会话入口。没有新路由或额外请求。

C/allConversations/allConversations.tsx:691–719、925–1014 保留 SWR key、筛选、子集和全部历史列表、URL ID 判断及菜单，调整选中色、间距和 Recent Conversations 标签。C/navMenu/navMenu.tsx:54 起保留头像、账户、订阅、主题、版本、帮助和退出，仅调整高度和用户名截断。C/chatSidebar/chatSidebar.tsx:81–99、326、503–536 保留 300px 面板和移动 Sheet，仅调整打开态边框、背景和标题。原模型、隐藏 Agent、过滤和保存逻辑保留。

## 逐页适配和文件清单

以下七个文件、上述四个侧栏组件和 C/loading/loading.tsx 和 W/app/page.module.css 共 13 个阶段修改文件。新增 C/workspace/WorkspaceShell.tsx、C/workspace/navigation.ts。PR-1 同名文件按阶段分别统计。

|W/app 下的文件和 Provider 行号|处理与保留|
|---|---|
|agents/page.tsx:282|Research Agents，原独立提前返回、深链和弹窗|
|automations/page.tsx:1058|Automations，原登录和预填表单|
|search/page.tsx:777|Knowledge Library，保留 searchLayout、分页和文件查看|
|settings/page.tsx:817|Settings，保留配置等待、横幅、Suspense 与样式类|
|page.tsx:591|Research Chat，保留 q、v、访客弹窗、输入和会话创建|
|chat/page.tsx:583|保留打印隐藏、动态标题、菜单、右栏开关、输入与历史滚动，开关添加可访问名称|
|share/chat/page.tsx:241|保留 paramSlug、owner 条件、撤销、公开历史和 fork|
|components/loading/loading.tsx:19|独立壳、原遮罩位置及触发条件，增加 status，InlineLoading 保持|

## 响应式与验收

W/components/ui/sidebar.tsx:17–119 的 16rem、3rem、移动 18rem、Ctrl/Cmd+B 和 sidebar:state Cookie 不变。未增加状态恢复。hooks/use-mobile.tsx 采用小于 768，app/common/utils.ts:53–71 采用小于等于 768。公共标题页保留原 mobile 入参，用 md:hidden 和 md:block 在 768px 显示桌面标题。 Chat 和分享页含操作区的条件仍沿用页面判断。未更改影响上传或聊天分支的 Hook。

|首页视口|Edge 159 实测（模拟数据）|状态|
|---|---|---|
|375×812、767×1024|页头字标，点 Trigger 打开，Escape 关闭，侧栏 DOM 数依次 0、1、0|PASS|
|768×1024|一个桌面左栏，公共标题 Research Chat，正文保留原移动分支|PASS|
|769×1024|一个桌面左栏，初测横向多 36px，修复后为 0|PASS|
|1024×768、1280×800、1440×900|一个桌面左栏，无页面横向溢出|PASS|

首轮发现 768px 重复字标和 769px 首页超宽。在 W/app/page.module.css:8–21、65–99 使用 minmax(0, 1fr) 和局部 max-width，限制现有卡片宽度，未改建议内容或回调。修复后重建、收集、浏览器复测，七个宽度 scrollWidth 均未超过 innerWidth。

逐页检查原 AppSidebar Props、Hook 顺序、事件属性、等待和登录分支及 API 字符串，逐次 tsc 通过。PR-2 独立 tsc、Lint、生产构建、导出、静态收集、路径模拟 PASS。Ctrl+B 收起展开、键盘焦点、主题菜单和长标题截断有实测证据。Cmd+B、跨断点收起状态恢复、真实分页及授权操作仍待验收。详见[回归报告](pr1_pr2_regression_report.md)。
