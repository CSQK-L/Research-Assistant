# PR-0 前端架构审查

审查日期 2026-12-13（Asia/Shanghai） · 分支 `feature/intent-recognition-refactor` · HEAD `120606a9c5d66b13998dc81eecf7ae788bf3849d`

证据来自本地工作树（含未跟踪的意图原型）与本轮隔离检查。**源码确认**为默认标记，**运行确认**限于实际执行的步骤，**合理推断**标示可能影响，**待确认**表示缺少运行证据。建议均未实施。路径从仓库根开始，`W/` 代表 `src/interface/web/`，`K/` 代表 `src/khoj/`，`C/` 代表 `src/interface/web/app/components/`。行号按当前工作树。

**结论**　个人科研助手可从品牌和语义色开始渐进改造。Web 生产入口依赖 Next 静态导出、FastAPI 路由、Jinja2 和 Django 静态收集四个环节。七页各自创建侧栏，聊天页还持有连接和流状态。先保持页面生命周期，后提取公共布局。范围覆盖主 Web、配套模板和被调用的后端，未审计移动或桌面客户端内部实现。

## 项目快照

运行确认。根目录 `/home/agent/projects/khoj`。`git branch -a` 显示当前分支、本地 `master`、`feature/bm25-hybrid-search`、`use-structured-index-to-improve-kb-retrieval`，未见本轮科研前端专用分支。已有远程引用如 `upstream/improve-agents-pane-on-home-screen`、`upstream/regenerate-edit-messages-on-web-app`，未拉取或合并。最近五次提交为 `120606a9` 意图预标注工具和记忆文档、`d9a7ac9c` BM25/Hybrid 与 DeepSeek、`ae229ca8` 聊天导出、`4d7ac85a` 遥测 IP、`1e30154d` Notion 日志。具体功能以本地调用点为准，见[接口审查](api_dependency_inventory.md)。

开始时 `.gitignore` 已有 5 行新增，24 个未跟踪文件为 `configs/intent/mlp_prototype.yaml`、`docs/intent_recognition/` 训练报告及六张图、`scripts/intent/` 八个脚本、`K/processor/intent/` 五个 Python 文件、`tests/intent/` 三个测试。均保留。无暂存变动。PR-0 只增加四份 Markdown。

|环境或包|声明或来源|运行确认|
|---|---|---|
|操作系统|/etc/os-release、uname|Ubuntu 24.04.5 LTS x86_64|
|Python、uv|python3、.venv/bin/python、uv|均为 Python 3.12.3，裸 python 不在 PATH，uv 0.13.1|
|Bun、Node.js|Bun 管理 W/bun.lock|1.4.3，裸 node 不在 PATH，VS Code Server 自带 v24.22.1，仅用于临时检查|
|Next.js|15.5.18|锁定及安装 15.5.18|
|React|^18.3.1|锁定及安装 18.3.1|
|TypeScript|^5.9.2|锁定及安装 5.9.3|
|Tailwind CSS|^3.4.17|锁定及安装 3.4.19|

`W/package.json`、`bun.lock` 和各包 package.json 交叉核对。`components.json` 为 shadcn/ui default、slate、CSS variables、RSC 开启。已有 Radix UI、vaul、cmdk、CVA、framer-motion、Phosphor 和 lucide-react。TS 配置 strict、noEmit、bundler、ES2017、`@/*` 指向 Web 根，含 .next/out 类型。无须引入另一套 UI。

## 目录与职责

|相对路径|维护边界|
|---|---|
|W/app/|App Router，page/layout、globals.css、globals-print.css、fonts.ts，含 17 份局部 module.css|
|W/app/common/、W/app/components/|认证、聊天工具函数、模型选择、图标与业务组件|
|W/components/ui/、W/components/trainOfThoughtVideoPlayer/|通用控件、思考过程帧播放，区别于 app/components|
|W/hooks/use-mobile.tsx、W/lib/utils.ts|断点 Hook、类名合并|
|W/public/|导出时复制图标、样例、Manifest|
|W/node_modules/、W/.next/、W/next-env.d.ts、W/out/|依赖、缓存及生成类型、生成声明、构建目录，不直接改|
|K/interface/web/、K/interface/email/|手写模板及其 assets、home 和邮件，另有 .well-known|
|K/interface/built/、K/interface/compiled/、K/static/|导出复制、PyPI 目标、collectstatic 结果。开始时 compiled 不存在|
|K/routers/web_client.py、K/configure.py、K/main.py|页面路由、认证与中间件、应用启动及静态挂载|

```mermaid
flowchart TD
  R["RootLayout · metadata / fonts / CSP"] --> T["ThemeProvider → useIsDarkMode"]
  T --> P["7 个 client page，部分经 ChildLayout"]
  P --> S["各自 SidebarProvider + SidebarInset"]
  S --> A[AppSidebar]
  A --> H["AllConversations → SWR sessions"]
  A --> F["FooterMenu / LoginPrompt"]
  P --> B["Home / Chat / SharedChat"]
  P --> X["Search / Agents / SettingsView / Automations"]
  B --> I[ChatInputArea]
  B --> Y["ChatHistory / ChatSidebar 按页面挂载"]
  P --> U["auth.ts → SWR / fetch"]
  Y --> U
  X --> U
  B --> Z["Chat → react-use-websocket"]
  U --> K["FastAPI /api 与 /auth"]
  Z --> K
  K --> D["Django ORM / 检索 / 记忆 / 模型"]
```

证据：

- 文件：src/interface/web/app/layout.tsx
- 符号：RootLayout、metadata
- 行号：8–77
- 说明：无 client 指令，静态构建阶段定义文档头、字体、预置 dark 脚本与 CSP，body 仅以 ThemeProvider 包裹 children。子布局如 `W/app/share/chat/layout.tsx` 还设置 Excalidraw 资源地址。

七个 page 首行均为 `"use client"`，可预渲染外壳，交互依赖 hydration。全局无统一业务 Store 的调用证据。`W/app/common/auth.ts:15–31,93–124` 的 useAuthenticatedData、useUserConfig 通过 SWR 按 URL 缓存，不在聚焦时刷新。fetcher 直接读 JSON、catch 后警告，Forbidden 映射为无用户。订阅函数涵盖 subscribed/trial/unsubscribed，部分 UI 单独判断 is_active，服务端再验权限。局部状态以 useState、useRef、effect 为主。SidebarContext 限于该 Provider 子树，主题 Hook 各有本地副本。`W/app/common/utils.ts:13–18,44–50` 的 /api/ip 仅是缓存键，实际位置请求发往 ipapi.co。跨页状态另依赖查询串与 localStorage。

## 路由和导航

后端列均指 `K/routers/web_client.py`。前七行有 page.tsx 并已导出。登录列描述后端页面守卫，业务 API 另验身份。`authenticated` 可由配置的匿名模式提供。

|页面|实际请求路径|前端源文件|后端符号及行|登录|主要组件|行为|阶段|
|---|---|---|---|---|---|---|---|
|首页|/、/?v=app、/?q=…|W/app/page.tsx|index 21–28，index_post 31–34|GET 条件，POST 是|Home、AgentCards|非匿名访客无 v 转 /home，q 可触发提问|3|
|聊天|/chat?conversationId=…|W/app/chat/page.tsx|chat_page 61–64|是|Chat、ChatHistory|缺 ID 在客户端转 /|3|
|知识库|/search|W/app/search/page.tsx|search_page 55–58|是|Search、Note|本地查询与文件管理|5|
|智能体|/agents?agent=…|W/app/agents/page.tsx|agents_page 78–80|页面否|Agents、AgentCard|按 slug 恢复弹窗，写需登录|5|
|自动化|/automations|W/app/automations/page.tsx|automations_config_page 124–128|页面否|Automations|subject、query、crontime 可预填，任务 API 需登录|6|
|设置|/settings、/settings#account|W/app/settings/page.tsx|config_page 83–86|是|SettingsView|模型、内容、订阅、记忆、账户|6|
|公开分享|/share/chat/{public_conversation_slug}|W/app/share/chat/page.tsx|view_public_conversation 119–121|阅读否|SharedChat|固定 share/chat/index.html，pathname 最后一段取 slug，继续需 fork|4/6|
|访客首页|/home|K/interface/web/home/index.html|home_page 37–43|否|HTML、script.js|已登录转 /，/home/{file_path:path} 单独供资源|1/6|
|登录入口|/login?next=…|C/loginPrompt/loginPrompt.tsx|login_page 67–75|否|LoginPrompt|已登录转安全目标，否则转 /?v=app 并可能携带 next|6|
|GitHub 配置|/settings/content/github|K/interface/web/content_source_github_input.html|github_config_page 89–116|是|base_config、utils|旧 Jinja 表单，设置卡片有 hidden 类|6|
|服务错误|/server/error|K/interface/web/error.html|server_error_page 136–138|否|HTML|独立故障提示|1/6|

另有 `/.well-known/assetlinks.json`（131–133，文件）和 Next 生成的 404、`/_not-found`（构建标记），不计业务页。未见独立注册、About、第二个公开聊天 page 或自定义 app/error.tsx。Google 与邮件从登录流程进入。`K/routers/helpers.py:235–253` 的 get_next_url 取 next 的路径，`C/appSidebar/appSidebar.tsx:33` 用 redirect，且未带查询串。**合理推断** 登录后可能丢失目标会话。保留上述路径、参数大小写、尾斜杠及受保护路由的服务端重定向，补测分享末尾 / 和刷新。

### 核心文件索引

共 31 个不同 React 组件符号，按下表逐行统计，复用页面不重复算，排除 Hook、纯函数和仅被间接调用的 UI 原语。三项评价依次为关联度、风险、PR 编号。

|文件及证据行|核心符号|职责|上游|下游|关键状态|关联/风险/PR|
|---|---|---|---|---|---|---|
|src/interface/web/app/layout.tsx:46|RootLayout|全局文档、CSP|App Router|fonts、ThemeProvider|无|高/高/1|
|src/interface/web/app/page.tsx:518|Home|首页与预置提问|/|ChatBodyData、AppSidebar|上传、用户配置|高/高/3|
|src/interface/web/app/chat/page.tsx:200|Chat|收发与重试|/chat|useWebSocket、ChatBodyData|messages、bufferRef|高/高/3|
|src/interface/web/app/share/chat/page.tsx:154|SharedChat|看分享并派生会话|slug 路由|ChatHistory、fork|paramSlug、owner|高/高/6|
|src/interface/web/app/search/page.tsx:566|Search|搜索、分页及预览|/search|FileCard、Note、content|查询/文件|高/高/5|
|src/interface/web/app/agents/page.tsx:166|Agents|列表与深链|/agents|AgentCard、options|agentSlug、表单|高/高/5|
|src/interface/web/app/automations/page.tsx:990|Automations|任务列表与编辑|/automations|automation、LoginPrompt|任务、选中项|中/高/6|
|src/interface/web/app/settings/page.tsx:334|SettingsView|模型、账号、导出|/settings|useUserConfig、UserMemory|用户、模型、记忆|高/高/6|
|src/interface/web/app/components/providers/themeProvider.tsx:5|ThemeProvider|启动主题副作用|RootLayout|useIsDarkMode|Hook 本地值|高/中/1|
|src/interface/web/app/components/appSidebar/appSidebar.tsx:90|AppSidebar|主导航与新建|七页、Loading|AllConversations、FooterMenu|登录提示|高/高/2|
|src/interface/web/components/ui/sidebar.tsx:45|SidebarProvider|折叠和快捷键|页面与 Loading|useIsMobile、SidebarContext|open、openMobile|高/高/2|
|src/interface/web/app/components/navMenu/navMenu.tsx:54|FooterMenu|账户与切换主题|AppSidebar|auth、logout|darkMode|高/中/2|
|src/interface/web/app/components/allConversations/allConversations.tsx:925|AllConversations|会话列表|AppSidebar|SWR、SessionsAndFiles|sessions|高/高/2|
|src/interface/web/app/components/allConversations/allConversations.tsx:493|ChatSessionActionMenu|分享、改名、删除|ChatSession、Chat|title/share/history|弹窗、标题|中/高/2|
|src/interface/web/app/components/allConversations/allConversations.tsx:187|FilesMenu|文件过滤|ChatSidebarInternal|modifyFileFilterForConversation|文件选择|中/高/5|
|src/interface/web/app/components/chatInputArea/chatInputArea.tsx:90|ChatInputArea|输入、录音、附件|首页/聊天/分享|convert、transcribe、sendMessage|message、研究开关|高/高/3|
|src/interface/web/app/components/chatHistory/chatHistory.tsx:266|ChatHistory|分页、滚动与历史合流|聊天/分享|ChatMessage、history|data、currentTurnId|高/高/3|
|src/interface/web/app/components/chatMessage/chatMessage.tsx:439|ChatMessage|两种角色、公式、代码与操作|ChatHistory|markdownIt、KaTeX、DOMPurify、引用|渲染 HTML、音频|高/高/3|
|src/interface/web/app/components/chatMessage/chatMessage.tsx:360|TrainOfThought|状态文本与思考|历史思考组|md、DOMPurify|展示|中/中/3|
|src/interface/web/app/components/referencePanel/referencePanel.tsx:561|TeaserReferencesSection|来源计数|ChatMessage|ReferencePanel|派生|高/中/4|
|src/interface/web/app/components/referencePanel/referencePanel.tsx:602|ReferencePanel|来源抽屉|TeaserReferencesSection|Sheet、三类卡片|预览数、复制|高/高/4|
|src/interface/web/app/components/chatSidebar/chatSidebar.tsx:79|ChatSidebar|会话配置|ChatBodyData|ChatSidebarInternal、FilesMenu|开闭/编辑|高/高/2|
|src/interface/web/app/common/modelSelector.tsx:33|ModelSelector|会话模型选择|ChatSidebarInternal|useUserConfig|selectedModel|中/高/3|
|src/interface/web/app/components/agentCard/agentCard.tsx:193|AgentCard|Agent 展示与修改|首页、Agents|AgentModificationForm、sessions|弹窗、校验|高/高/5|
|src/interface/web/app/search/page.tsx:124|FileCard|文件预览与操作|Search|父级文件回调|展示/展开|高/高/5|
|src/interface/web/app/components/userMemory/userMemory.tsx:19|UserMemory|管理单条记忆|SettingsView|onDelete、onUpdate|编辑文本|中/高/6|
|src/interface/web/app/components/loginPrompt/loginPrompt.tsx:50|LoginPrompt|登录流程|侧栏/各页|EmailSignInContext、GoogleSignIn|OTP、显示状态|高/高/6|
|src/interface/web/app/components/loginPrompt/loginPopup.tsx:13|LoginPopup|访客入口|首页|PopUpContent、KhojLogo|父级控制|高/中/1|
|src/interface/web/app/components/logo/khojLogo.tsx:1|KhojLogoType|横向字标|七页、Loading、侧栏|inline SVG|无|高/低/1|
|src/interface/web/app/components/logo/khojLogo.tsx:88|KhojLogo|灯笼|侧栏、登录、打印|inline SVG|无|高/低/1|
|src/interface/web/app/components/loading/loading.tsx:15|Loading|加载壳|首页/聊天等|SidebarProvider、AppSidebar|宽度|中/中/2|

另需保护 `W/app/common/chatFunctions.ts` 的 processMessageChunk（83–180）、modifyFileFilterForConversation（224–263）、createNewConversation（264–279）、packageFilesForUpload（281–342）、generateNewTitle（344–359）及 uploadDataForIndexing（361 起）。调用方分别为 Chat、FilesMenu、首页、ChatInputArea、Chat、Search/AgentCard。数据通过回调或对象更新，均高关联高风险，分属 PR-3、PR-5。Markdown 核心在 `C/chatMessage/chatMessage.tsx:67–79`，插件在同目录 fileLinksPlugin.ts、imageValidationPlugin.ts，数学与高亮不各自形成页面组件。

### 侧栏的业务边界

- `C/appSidebar/appSidebar.tsx:32–80,90–192` 定义 Home、Agents、Automations、Search、Settings，普通 a 跨页，Logo 用 Link。usePathname 识别分享页以抑制自动登录弹窗，菜单 map 未见按路径设 active。openChat 查用户后 POST sessions 并以 location.href 跳转。七页及 Loading 重复组合壳，旧模板 `K/interface/web/utils.html:2–42` 另写导航。
- `C/allConversations/allConversations.tsx:120–178,691–720,925–1006` 登录后 SWR 取列表，URL 中 conversationId 决定高亮，按链接切换。操作菜单改名、分享、删除，删除当前项回首页，其他项 mutate。文件选择还按会话维护，不能只留菜单外观。`C/navMenu/navMenu.tsx:54–174` 负责头像、版本、订阅、帮助、主题、登录/退出。
- `W/components/ui/sidebar.tsx:17–22,45–119,168–189` 默认展开，桌面 16rem/图标 3rem，移动 Sheet 18rem 独立 openMobile。Ctrl/Cmd+B 和 Trigger 切换。写七天 sidebar:state，未见页面读回传 defaultOpen。PR-2 复用 Provider、Trigger、菜单与 SWR key，仅抽 header、容器和图标插槽，保留登录边界。勿把右侧模型/Agent/文件控件当成空置区域。

## 主题、样式与设计变量

证据：

- 文件：src/interface/web/app/globals.css
- 符号：:root、.dark
- 行号：6–31、169–206、344–358
- 说明：下表取同一作用域最后生效的定义。使用示例相对 W，含 Tailwind 类的静态匹配。仅映射项未找到直接消费类。

|变量|浅色|深色|使用示例|语义|复用建议|
|---|---|---|---|---|---|
|--background|0 0% 100%|0 0% 14%|components/ui/input-otp.tsx:45|画布|复用名称，校验双主题|
|--foreground|224 71.4% 4.1%|210 20% 98%|components/ui/input-otp.tsx:53|正文|复用名称，校验双主题|
|--card|0 0% 100%|0 0% 14%|components/ui/card.tsx:9|卡面|复用名称，校验双主题|
|--card-foreground|224 71.4% 4.1%|210 20% 98%|components/ui/card.tsx:9|卡片字|复用名称，校验双主题|
|--popover|0 0% 100%|20 14.3% 4.1%|components/ui/tooltip.tsx:22|浮层|复用名称，校验双主题|
|--popover-foreground|224 71.4% 4.1%|60 9.1% 97.8%|components/ui/tooltip.tsx:22|浮层字|复用名称，校验双主题|
|--primary|24.6 95% 53.1%|继承|components/ui/progress.tsx:23|主操作|复用名称，校验双主题|
|--primary-foreground|60 9.1% 97.8%|继承|components/ui/checkbox.tsx:16|主操作字|复用名称，校验双主题|
|--secondary|220 14.3% 95.9%|0 0% 9%|components/ui/sheet.tsx:66|次操作|复用名称，校验双主题|
|--secondary-foreground|220.9 39.3% 11%|210 20% 98%|components/ui/checkbox.tsx:16|次操作字|复用名称，校验双主题|
|--muted|220 14.3% 95.9%|0 0% 9%|components/ui/skeleton.tsx:4|弱背景|复用名称，校验双主题|
|--muted-foreground|220 8.9% 46.1%|217.9 10.6% 64.9%|components/ui/sheet.tsx:106|弱文本|复用名称，校验双主题|
|--accent|220 14.3% 95.9%|0 0% 9%|components/ui/toggle.tsx:10|悬停|复用名称，校验双主题|
|--accent-foreground|220.9 39.3% 11%|210 20% 98%|components/ui/toggle.tsx:10|悬停字|复用名称，校验双主题|
|--destructive|0 84.2% 60.2%|0 62.8% 30.6%|components/ui/toast.tsx:34|危险操作|复用名称，校验双主题|
|--destructive-foreground|210 20% 98%|210 20% 98%|components/ui/toast.tsx:34|危险字|复用名称，校验双主题|
|--border|220 13% 91%|0 0% 9%|components/ui/scroll-area.tsx:41|边界|复用名称，校验双主题|
|--input|220 13% 91%|0 0% 9%|components/ui/input-otp.tsx:44|输入框|复用名称，校验双主题|
|--ring|24.6 95% 53.1%|20.5 90.2% 48.2%|components/ui/input-otp.tsx:45|焦点|复用名称，校验双主题|
|--radius|0.5rem|继承|components/ui/sidebar.tsx:241|基础圆角|保留|
|--font-family|var(--font-noto-sans), var(--font-noto-sans-arabic), sans-serif !important|var(--font-noto-sans), var(--font-noto-sans-arabic), sans-serif !important|app/globals.css:385|字栈|保留|
|--frosted-background-color|20 13% 95%|继承|app/components/chatMessage/chatMessage.module.css:199|毛玻璃|复用名称，校验双主题|
|--border-color|#e2e2e2|继承|app/chat/chat.module.css:20|旧边界|并入 border 先改消费语法|
|--sidebar-background|0 0% 98%|240 5.9% 10%|components/ui/sidebar.tsx:134|侧栏|复用名称，校验双主题|
|--sidebar-foreground|240 5.3% 26.1%|240 4.8% 95.9%|components/ui/sidebar.tsx:174|侧栏字|复用名称，校验双主题|
|--sidebar-primary|240 5.9% 10%|224.3 76.3% 48%|仅定义或映射|侧栏主色|复用名称，校验双主题|
|--sidebar-primary-foreground|0 0% 98%|0 0% 100%|仅定义或映射|侧栏主字|复用名称，校验双主题|
|--sidebar-accent|240 4.8% 95.9%|240 3.7% 15.9%|components/ui/sidebar.tsx:447|侧栏高亮|复用名称，校验双主题|
|--sidebar-accent-foreground|240 5.9% 10%|240 4.8% 95.9%|components/ui/sidebar.tsx:447|高亮字|复用名称，校验双主题|
|--sidebar-border|220 13% 91%|240 3.7% 15.9%|components/ui/sidebar.tsx:241|侧栏边框|复用名称，校验双主题|
|--sidebar-ring|217.2 91.2% 59.8%|217.2 91.2% 59.8%|components/ui/sidebar.tsx:332|侧栏焦点|复用名称，校验双主题|

`W/tailwind.config.ts:4–117` 以 class 启用深色，使用 `hsl(var(--…))`，radius 由原值和减 2/4px 派生。动态 Agent 色有 safelist。`W/app/fonts.ts:1–13` 以 next/font/google 加载 Noto Sans 和 Arabic，swap。`W/app/layout.tsx:57–69` 先看本地主题再看系统。`W/app/common/utils.ts:92–125` 初始化后写回 theme，`C/providers/themeProvider.tsx:5–8` 不共享 setter，各使用者可能不同步。深色 popover 有重复声明，primary 未单独覆写。`W/hooks/use-mobile.tsx:3–12` 用 <768，utils.ts:53–70 与 chat.module.css:104 用 ≤768，恰在 768px 可能出现两套判断。container 2xl 为 1400px，不等于全局断点。

`app/**/*.tsx` 字面子串抽样有 rounded-lg 63、rounded-xl 12、shadow-sm 25、text-sm 66、text-xs 20、bg-white 5 次，包含前缀匹配，并非运行节点数。`C/chatInputArea/chatInputArea.tsx:583,716,739,749,769` 重复橙色按钮和圆角，`W/app/search/page.tsx:137,249,517` 固定卡高、橙字和 200px，`W/app/page.tsx:104` 宽 600px，`W/app/chat/page.tsx:73` 桌面 4/6。`C/chatMessage/chatMessage.module.css:167,261–383` 灰色及打印覆盖，globals.css:44–157 为高亮专色。未见 app TSX 高频 inline backgroundColor、style.color 或 Tailwind [#…]；color 属性多为 Agent 数据，内联定位见 ChatMessage:1029。勿全量替换语法高亮、打印黑白及用户 Agent 颜色。

**建议**　先在 globals.css 两套变量中把 #24476A、#527CA5、#F7F8FA、#FFFFFF、#1F2937、#64748B、#E2E8F0 分别转成适用的 HSL 分量，对应 primary、accent 候选、background、card、foreground、muted-foreground、border。单独校验 accent 前景和悬停背景、ring、input、sidebar、焦点与禁用态。禁止把 HEX 填入 hsl 包装。旧 border-color 是完整 HEX。用现有 button/card/sidebar、CVA 统一字号、阴影和间距，再迁移输入框和页面壳，双主题逐屏复核。

## 聊天链路与消息展示

```mermaid
flowchart TD
  H["Home.ChatBodyData → createNewConversation"] --> L["localStorage + /chat?conversationId"]
  S["SharedChat → share/fork"] --> L
  L --> B["ChatBodyData 读取消息、图片、文件"]
  I["ChatInputArea.onSendMessage"] --> B
  B --> Q["Chat.queryToProcess → StreamMessage 数组"]
  Q --> W["chat() → useWebSocket"]
  W --> G["chat_ws → process_chat_request → event_generator"]
  G --> E["lastMessage → bufferRef → processMessageChunk"]
  E --> Q2["末条未完成 StreamMessage"]
  Q2 --> C[ChatHistory]
  A["history 或 share/history"] --> C
  C --> M["ChatMessage / TrainOfThought"]
  M --> D["markdown-it / hljs / DOMPurify / KaTeX"]
  M --> R["constructAllReferences → TeaserReferencesSection → ReferencePanel"]
  B --> T["ChatSidebar → 模型、工具和文件过滤"]
```

证据：

- 文件：src/interface/web/app/chat/page.tsx
- 符号：ChatBodyData、Chat、chat、handleRetryMessage
- 行号：60–194、254–411、431–571
- 说明：查询、URL 和消息列表之间通过 effect 协作。接收循环总写最后一条未完成消息，重试先发起删除再重发。断开后重连不等于补齐丢失的帧。

1. `C/chatInputArea/chatInputArea.tsx:90–115,182–222,245–325,702,741,771` 保存 message，校验登录，处理图片和已转换文件，识别命令再决定是否补 /research。首页 `W/app/page.tsx:174–287,429,543–546` 创建会话并暂存 message、images、uploadedFiles，分享页 `W/app/share/chat/page.tsx:190–215` 先 fork。全局键无会话前缀，多标签并发需验证。
2. 聊天子组件读 ID、消费本地值或输入，父组件生成空流记录，等位置加载结束后发 q、conversation_id、stream、可选位置/图片/附件。Agent 来自创建 slug 或会话配置，未逐条发送模型。停止和有新输入时的中断分支不同。事件、协议、历史及字段的逐项证据见[接口清单](api_dependency_inventory.md)。
3. `C/chatHistory/chatHistory.tsx:284,354–380,406–462,515–543,580–721` 用观察器增大 n（每次 10），切换 ID 清分页与 data，恢复标题、Agent、owner 和历史 chat；新流拆成 you/khoj，另有 pending 占位。`turnId` 缺失可退到 currentTurnId，旧记录需防串轮。列表页间硬导航通常重建 Chat，若改为常驻容器应显式隔离 socket、残帧、滚动和未完成消息。
4. `C/chatMessage/chatMessage.tsx:67–79,439–596,609–725,935–943,1115–1229` 由同一组件区分角色。markdown-it 处理标题、列表、表格和链接，hljs 插件高亮，文件/图片插件后做 DOMPurify，DOM 挂载后处理代码复制、文件链接和 KaTeX。公式使用 `\(…\)`、`\[…\]`、`$$…$$`，未配置单美元。另处理 Mermaid、生成图片与文件、语音、剪贴板、反馈和重试。状态分组及帧播放由 ChatHistory:68–265 负责。Loading 是页面壳，InlineLoading 用旋转图标。
5. 引用跟随单条回答，文档、网页、代码由 `C/referencePanel/referencePanel.tsx:388–491,561–735` 归一化并以计数、预览和 Sheet 呈现。已具备抽屉，与 ChatSidebar 的会话配置用途不同。可以先抽卡面、气泡和工具栏，在保留 ref、HTML 清洗与 effect 顺序下测试。流协议、文件委托、历史分页与删除重试保持原位，待契约测试覆盖后再拆。

## 构建与部署

证据：

- 文件：src/interface/web/next.config.mjs
- 符号：isProd、nextConfig
- 行号：3–45
- 说明：按 NEXT_PUBLIC_ENV 分支。development/production 文件首行分别设置环境，只有生产分支 output=export，trailingSlash 与 skipTrailingSlashRedirect 同开，配置 distDir 为 out。运行确认生产仍生成 .next 中间数据和 out 静态树。

```mermaid
flowchart LR
  W["src/interface/web · app + public"] --> N["bun run build · next build"]
  N --> O["out/ 静态导出"]
  O --> B["K/interface/built/ 本地或 Docker"]
  O --> P["K/interface/compiled/ PyPI"]
  B --> J["Jinja2Templates"]
  P --> J
  V["K/interface/web/ 手写模板"] --> J
  J --> F["FastAPI 页面 /chat 等"]
  B --> D["Django collectstatic"]
  P --> D
  V --> D
  D --> A["K/static/"]
  A --> X["/static/* 和重写后的 /_next/*"]
  F --> U[浏览器]
  X --> U
```

|命令，均在 W/|作用及前提|输出|副作用|
|---|---|---|---|
|bun install|Bun 安装，CI 可用 --frozen-lockfile|node_modules|可改锁及触发 prepare/husky，本轮未执行|
|bun dev|next dev，后端另起 42110|localhost:3000、开发缓存|占端口、写缓存|
|bun run build|next build，生产环境、依赖、可下载字体|.next 与 out|改写产物和生成声明|
|bun run export|build、cp -r out/ ../../khoj/interface/built、collectstatic|built 与 K/static|依赖根 .venv，目标已存在时会嵌套 out|
|bun run collectstatic|激活 .venv 调 manage.py|K/static|写静态目录|
|bun run ciexport / pypiciexport|CI 用 uv，后者 mkdir 后 cp -r out/.|built 或 compiled，再收集|可能更新环境及产物|
|bun run lint|next lint，.eslintrc.json|诊断|默认有缓存，可传 --no-cache|
|bun run typecheck|无该脚本，改用已装 node_modules/.bin/tsc --noEmit --incremental false|诊断|不写 tsbuildinfo|

`W/package.json:5–18` 还有 watch、windowswatch、windowsexport、start。start 是 next start，生产导出由后端提供。`W/README.md` 的本地 proxy 指向 42110，实际另含 /auth、/static。WS 以页面 host 构造，开发代理升级、后端 Origin 白名单及 CSP 需联测。`K/main.py:50–89,204–207` 初始化迁移与静态收集，CORS 带凭据及配置域、客户端来源。`K/configure.py:360–365` 将 /_next 映射到 /static/_next。`W/image-loader.ts:1–18` 本地路径加 /static 前缀，远程 HTTP 原样保留。`K/app/settings.py:228–235` 依次收集 web、email、built、compiled，`K/routers/web_client.py:15–17` 查模板优先 web、built、compiled。`K/utils/constants.py:5–9` 定位目录。home 有独立静态路由。

`Dockerfile:45–57`、`prod.Dockerfile:44–57` 冻结安装、构建、复制 out 并收集，`.github/workflows/pypi.yml:55–56` 走 pypiciexport。未见根 Makefile。修改 W 源码后在干净隔离目标 build，检查 out 下七页，再将 **out 内容**复制到同一层目标并 collectstatic，检查模板、Manifest、chunk 及缓存版本；手写 home 与邮件另随后端发布。现有 built 和 built/out 同时存在，不能用重复 export 保证更新，不手改或清理用户产物。外部 OG、字体和演示图需单独核实可用性。

## 风险与后续分期

下列为合理推断。概率、影响按代码耦合及失效后果评估，未计算线上发生率。

|编号|风险|涉及模块|概率|影响|触发条件|预防与验收|PR|
|---|---|---|---|---|---|---|---|
|R01|默认 Agent 或记忆失配|adapters、chatSidebar|High|High|全局替换 Khoj|仅显示别名，回读旧会话与记忆|1|
|R02|暗色不可读|globals、logo|High|Medium|混写 HEX/HSL、继承主色|两主题检查文本、禁用与焦点|1|
|R03|流中断或重复提问|Chat、Home|Medium|High|壳重挂载、effect 重放|固定 key 与挂载范围，首问仅一次|2/3|
|R04|会话高亮、分页丢失|AllConversations|High|High|改 Link、共享 provider|A/B 切换、前后退、刷新测试|2|
|R05|帧错位或卡住|Chat、chatFunctions|Medium|High|拆包、控制错误或迟到帧|回放跨帧、取消、错误、重试|3|
|R06|工具误选|ChatInputArea|Medium|High|快捷项覆盖斜杠命令|对照最终 q 与工具日志|3|
|R07|跨轮、分享泄露|ReferencePanel|High|High|全局最近引用、私有文件预取|按轮绑定，公开页只读快照|4|
|R08|误删或上传假成功|Search、chatFunctions|High|High|混淆 filename/file_name，忽略 HTTP 状态|独立测试文件、失败回读|5|
|R09|刷新 404|Next、web_client|Medium|High|改路径或 slug|静态树、匿名及深链逐一测|2/6|
|R10|旧模板配新脚本|export|High|High|已有 built 重复复制|干净目标，核对 chunk 与根 HTML|1–6|
|R11|回跳、权限退化|LoginPrompt、settings|Medium|High|改 next、隐藏守卫|访客/普通/订阅/分享矩阵|2/6|
|R12|误报后端生效|RAG、记忆、Provider|Medium|High|用内容推断命中|受控数据、实际分支与降级日志|3–6|
|R13|遗漏许可入口|LICENSE、页脚|Medium|High|连同营销一起删除|保留通知及对应源码入口，发布前审查|1/6|
|R14|边界宽度布局冲突|两种 mobile Hook|High|Medium|正好 768px|767/768/769 三点复测|2|

### 建议实施顺序

下列新增文件名仅为建议，现有文件按上表路径定位。每轮复跑[基线](baseline_test_report.md)，并对照[品牌清单](brand_asset_inventory.md)。

|阶段和前置|修改现有文件|建议新增|保持不变|重点风险与验收|
|---|---|---|---|---|
|1 品牌与设计系统，先确定名称、素材及法律入口|W/app/layout.tsx、六个子 layout、globals.css、tailwind.config.ts、C/logo/khojLogo.tsx、W/public/khoj.webmanifest 和品牌清单所列模板|W/app/common/brand.ts、C/logo/BrandMark.tsx|默认 slug、内部名称、存储键、权限、法律文本|R01/02/10/13，七页、打印、登录、分享、OG 与安装图标双主题核对|
|2 公共布局，依赖主题|C/appSidebar、allConversations、navMenu、loading、chatSidebar 下主组件，W/components/ui/sidebar.tsx 和七页壳|C/workspace/WorkspaceShell.tsx|URL、SWR、provider 实例范围、快捷键、聊天状态|R03/04/09/14，桌面折叠、移动抽屉、会话恢复，右侧配置仍可达|
|3 首页与聊天，依赖稳定壳|W/app/page.tsx、chat/page.tsx、C/suggestions/suggestionsData.ts、chatInputArea、chatHistory、chatMessage|C/suggestions/ResearchPrompts.tsx、C/chatMessage/MessageActions.tsx|chatFunctions、WS、消毒、附件、显式命令|R03/05/06，文献比较和实验设计先预填可编辑文本，单发、取消、重试及渲染回归|
|4 参考来源，依赖稳定消息键|C/referencePanel/referencePanel.tsx、chatMessage、chatHistory、W/app/chat/page.tsx|W/app/common/referenceAdapter.ts、C/referencePanel/SourcePane.tsx|事件、历史结构、分享权限|R07，三种来源复用，切轮/刷新/无来源/缺 ID，移动端沿用 Sheet，无伪页码|
|5 知识库与 Agent，依赖布局、来源约定|W/app/search/page.tsx、agents/page.tsx、C/agentCard/agentCard.tsx、allConversations 的 FilesMenu|C/knowledge/FileList.tsx|上传编码、选择过滤、所有权、模型限制|R08/12，转文本与建索引分开，分页、错误、私有 Agent、特殊文件名验证|
|6 其余页，依赖前五轮|W/app/settings、automations、share/chat 下 page，C/loginPrompt、userMemory、K/interface/web/error.html|W/tests/workspace.spec.ts（选定测试框架后）|会话、OTP、订阅、任务 cron、导出及撤销分享|R09–13，全矩阵回归，验证版本升级、旧链接与统计对照|

**已知限制**　隔离构建和模板检查不含真实服务器、浏览器、付费服务或生产授权。当前运行中的检索模式、数据迁移状态、WS 重连表现、主题对比度和历史内容分布待确认。
