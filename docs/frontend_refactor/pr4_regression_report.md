# PR-4 回归报告

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · `120606a9c5d66b13998dc81eecf7ae788bf3849d`

## 环境与起点

WSL、Bun 1.4.3、VS Code Server Node 24.22.1、Next.js 15.5.18、Windows Node 24.13.1、Playwright 和 Edge 159.0.4402.55。本机临时目录 `/tmp/khoj-web-pr4.djl6bT` 下的脚本和日志供本机追溯。仓库交付物为[实现说明](pr4_reference_panel_report.md)、本报告、截图、实现与 Bun 测试。以下源码路径相对 src/interface/web。

- **源码确认 PASS**。起始 app 与 PR-3 隔离构建 app 逐文件无差异。43 个已修改跟踪文件、98 个未跟踪文件、0 个暂存。PR-3 静态数字取自[历史报告](pr3_regression_report.md)，没有重新构建起点。
- **浏览器模拟 PASS**。基于前次收集产物重新运行 baseline.cjs。首次及刷新后第一轮为 Alpha.md、Web study、print(42)，第二轮仅 Beta.md。见[原入口](pr4_screenshots/before/original-source-teaser.png)、[原抽屉](pr4_screenshots/before/original-source-sheet.png)、[原配置](pr4_screenshots/before/original-chat-sidebar.png)。
- 所有页面均来自隔离目录，采用独立上下文、禁用 Service Worker、workspace.invalid、route 与 routeWebSocket 拦截，外站阻断，合成账号、文件、会话和事件。剪贴板为测试替身。浏览器 PASS 只说明相应场景的界面和请求符合预期。

## 静态检查与构建

复制工作树 app、tests、components、hooks、lib、public、配置、声明、.env.production 和现有依赖到 after/web，设置 NEXT_TELEMETRY_DISABLED=1。串行执行以下命令。前两次构建用于定位交互问题，以下只计最后一次。

|静态检查|PR-3|PR-4|
|---|---|---|
|node_modules/.bin/tsc --noEmit --incremental false|PASS|PASS，退出 0|
|bun run lint --no-cache|212 条|PASS，退出 0，208 条|
|bun run build|74.547s|PASS，退出 0，28.172s（复用临时缓存，编译 13.7s）|
|静态导出普通文件 / 字节|232 / 16,271,501|PASS，231 / 16,271,194，减少 307 字节|
|共享 / 首页 / 聊天 / 分享 First Load JS|103 / 347 / 962 / 935 kB|103 / 347 / 965 / 937 kB|
|collectstatic|403|PASS，402|

按文件和诊断文本忽略行列偏移与原 lint 日志对比。仅来源文件减少 3 条远程 favicon img 和 1 条 Prettier。剩余 exhaustive-deps 31、no-img-element 3、alt-text 3、prettier 171。未关闭检查。Next 的路由首载为估算，聊天和分享共同引入分类、选择、守卫和详情展示。未做逐模块流量归因。保留原字体配置与 caniuse-lite 过期提示。

隔离后端副本排除旧 static 和 interface/built，将新 out 复制为 interface/built。使用原 .venv，USE_EMBEDDED_DB=false、POSTGRES_HOST 指向不存在的临时套接字目录、PYTHONPATH=src、HF_HUB_OFFLINE=1，运行 python src/khoj/manage.py collectstatic --noinput。原有 compiled 缺失和两条 Admin JS 重名警告仍在。check.py 对七页 Jinja 模板检查标题、OG、CSS、JS、Manifest、图标尺寸和本地资源与 out 字节一致性。首页、聊天、Agents、Automations、Settings、Search、分享依次通过 35、39、30、31、32、28、34 个本地 URL。没有启动 main、迁移、原树 export 或使用真实数据库。

## 纯函数与源码

|层级|结果|证据|
|---|---|---|
|纯函数测试|PASS|bun test tests/referenceAdapter.test.mjs，21 项、28 次断言。S01–04 文档、同名片段、旧格式，S05–09 网页单项、数组和缺字段，S10–12 代码、输出和文件对象身份，S13–16 空值、异常、协议和路径，S17–20 混合计数、稳定性、冻结输入和跨轮作用域，另测分组顺序|
|纯函数测试|PASS|compare.ts 从起始 referencePanel.tsx 原样抽取 constructAllReferences。文档、网页、代码分别为 2/4/1 和 2/5/1。文档与代码深比较相同，网页按旧字段比较描述、链接和顺序；将新 query 投影回旧 webpages.title 后一致。未声称新旧展示文本完全相同|
|源码确认|PASS|audit.cjs 用 TypeScript AST 对 chat/page、components/chatHistory/chatHistory、components/chatMessage/chatMessage 比较 26 个选定调用含参数、33 个 effect 依赖、29 个事件属性、原 key/ref 和权限条件。增加 sourcesHost ref 和来源子树 key，原项保留。15 个原函数逐字相同，包括 chat、handleTriggeredAbort、两处 handleRetryMessage、fetchMoreMessages、删除、滚动及正文文件事件代理|
|源码确认|PASS|ReferencePanel 自身的 UI effects、复制、分类、预览、下载与焦点回调单列。新 useSourceSelection 管理选中标识和断点。ChatMessage 增加公开正文 displayMarkdown、useFileContent 启用保护和 canRenderInline，未更改原 effect 依赖。新模块没有 fetch、SWR、WS 或持久化调用。按[接口清单](api_dependency_inventory.md)仍为 67 HTTP + 1 WS、50 路径模板。未逐项发起全部调用|

## 离线测试

**离线单元测试 PASS**。按[基线 T1/T2](baseline_test_report.md) 使用 --noconftest -c /dev/null -p no:cacheprovider，关闭嵌入库、无效数据库套接字、HF 离线、禁写 pyc、独立缓存。T1 的 Rank Fusion、Memory Rank Fusion、Memory Feature Flags 与 tests/intent 实测 113 passed（9.75s）。T2 按既有异步阻塞记录获准在沙箱外运行 Hybrid Search、DeepSeek 同步与异步 SDK 模拟、Structured Output，118 passed（2.68s），3 条既有 Pydantic 警告。未重训、建索引或调用计费模型。

## 来源归属和权限（浏览器模拟）

最初回放发现桌面按钮缺失点击处理，Sheet 正常。早期仅在 effect 内替换公开文件锚点，重渲染后锚点又出现。已补齐按钮回调并在 displayMarkdown 渲染前处理分享内容，保留 DOMPurify。首次将打印、主题和调整窗口的所有请求都归入来源动作，断言失败。后续拆出纯来源操作，另在起点产物复测相同环境操作，见下节。下表记录修正后的结果。

|场景|结果|操作及观察|
|---|---|---|
|R01–03、R08|PASS|[首轮](pr4_screenshots/after/sources-turn-1.png)只有 Alpha.md、Web study 和 Code execution。[第二轮](pr4_screenshots/after/sources-turn-2.png)只含 Beta.md，再点第一轮恢复 All。关闭后焦点回首轮按钮，Enter 打开，Escape 关闭|
|R04–07|PASS|第三轮 live 开始后所选首轮仍为 Alpha。未收到 metadata 时 Early.txt 在局部 Sheet，关闭再打开仍对应该条。补 turnId 后旧选择清除，重新选 Documents，第二个 references 将 Early 替换为 [Beta](pr4_screenshots/after/sources-streaming.png)，分类不变。另测旧字符串 Legacy.md 无 ID|
|R09–10、R16|PASS|刷新时面板关闭，重开 Alpha 正确。切至会话 2 后无旧选择，同名 Alpha 只有 Other conversation，不含 Evidence A|
|R11|PASS|54 条合成历史，按 n 切片。选末轮后滚动到顶触发 n=10 到 20，18 个有来源的回答，面板仍为 Beta。未断言像素锚点|
|R12–13|PASS|删除、Retry 都观察到 DELETE conversation/message 的 turn_id=b，原选择清除。重试随后只发一次 Compare estimates，最后仅第一轮有来源。模拟 history 未持久化删除|
|R14–15、R17|PASS|停止收到 interrupt_acknowledged，保留当前 Beta。fault 返回 error 控制帧，入口总数仍为 3，新回答无虚假来源；第二轮切 Web 有[空态](pr4_screenshots/after/sources-empty.png)。未单独回放已选回答所有来源变空|
|配置与输入|PASS|[配置](pr4_screenshots/after/settings-panel-preserved.png)中输入 Unsaved test settings。打开来源 Sheet 再关闭，配置 textarea 是同一 DOM 节点且内容一致，API 增量为空。另在输入框保留 keep me 与 1 个合成 TXT，切轮、分类、主题、左右布局操作后节点和内容保留|
|P01–05、P07–08|PASS|访客和登录非 owner 访问 [demo 分享](pr4_screenshots/after/shared-chat-sources.png)，history 均只有公开 n=10、20。正文存在而 a.file-link 为 0，无 content/file 或私有 history。私有会话夹具也有同名 Alpha。卡片未见 /demo/ 路径，恶意协议、标签、事件属性及文件名未产生 a、img、script 节点。独立真实同名库未配置|
|P06|PASS（模拟）|私有正文主动悬停触发一次 content/file，模拟 403，界面显示一次 Failed to fetch file content。真实授权 BLOCKED，401 和 404 NOT_RUN|
|P09–10|PASS|关闭分享 Sheet 后提交 fork test，观察到一次 fork，导航到私有 ID 2 后面板数量为 0。真实分享撤销未执行|
|复制与文件|PASS|Copy excerpt 实际写入测试剪贴板 Evidence A。合法网页链接 rel 为 noopener noreferrer。代码卡显示 sample.txt 及文本。完整下载字节、真实浏览器剪贴板权限 NOT_RUN|

## 网络与响应式（浏览器模拟）

sources.cjs 的纯来源操作窗口从上传转换结束开始，至切回第一轮后结束。打开、切轮、分类、展开输出、复制期间 API 与认证请求增量均为空。累计 WebSocket 连接 2、发送 1、history 9、sessions POST 0，前后相同。无文件读取、模型配置或 Agent 更新。配置覆盖与返回也无请求。未将发送、删除、重试、fork、分页或刷新本身的请求计为来源开销。

control.cjs 在 PR-4 起点不打开来源时，打印及主题菜单组合产生一次 n=20 和 /auth/logout.txt 的路由预取，最终版同样。调整高度与横跨移动断点，起点出现 history n=20、settings、content/computer、conversation/file-filters/1、agents/options、agents/conversation、v1/user、chat/sessions 各一次 GET。来源打开时同样 8 次，路径和数量均一致。这些非零请求与原分页观察器、移动布局切换时原组件重新挂载相符，未改动相关业务。没有把全部窗口操作宣称为零网络活动。

以下为 25 份长文件名片段、1 份网页和 1 份长代码的连续调整窗口采样，单位 px。正文为聊天列 clientWidth，含内边距。输入为 textarea。列表为 clientHeight / scrollHeight，代码为 clientWidth / scrollWidth。页面差为 documentElement.scrollWidth 减 innerWidth。

|视口|页面差|正文列|输入|面板|列表|代码|
|---|---:|---:|---:|---:|---:|---:|
|1920×1080|0|880|822|340|810 / 8023|289 / 3374|
|1440×900|0|844|786|340|630 / 8023|289 / 3374|
|1280×800|0|684|626|340|530 / 8023|289 / 3374|
|1024×768|0|768|710|384|566 / 6423|333 / 3374|
|769×1024|0|513|455|384|822 / 6423|333 / 3374|
|768×1024|0|512|454|384|822 / 6423|333 / 3374|
|767×1024|0|767|709|384|822 / 6423|333 / 3374|
|390×844|0|390|348|390|642 / 6423|339 / 3374|
|375×812|0|375|333|375|610 / 6423|324 / 3374|

PASS。宽屏保留至少 684px 正文列和 626px 输入。窄屏覆盖显示，回到 1440 时同一回答仍打开，列表高度 630 / 6923。切换容器可重置卡片展开和局部滚动位置。[浅色](pr4_screenshots/after/sources-desktop-light.png)、[深色](pr4_screenshots/after/sources-desktop-dark.png)、[手机](pr4_screenshots/after/sources-mobile.png)、[769px](pr4_screenshots/after/sources-narrow-layout.png)、[长内容](pr4_screenshots/after/sources-long-content.png)、[文档](pr4_screenshots/after/sources-document.png)、[网页](pr4_screenshots/after/sources-web.png)、[代码](pr4_screenshots/after/sources-code.png)。打印媒体下桌面来源不可见，打印页头及 KaTeX 可见、输入隐藏。移动 Sheet 打印遮罩仅源码确认。真机软键盘、读屏、完整对比度、PDF 分页和全部主题尺寸排列 NOT_RUN。

## PR-3 功能回放（浏览器模拟）

- PASS。flow.cjs 首页选择 Analyst，附加合成 TXT、PNG。四张快捷卡分别按 Enter 再点击，草稿长度 300、650、920、1124，保持焦点，无自动发送。编辑提交后单次 sessions POST，进入 ID 1。两轮拆帧、Research 模式、显式 /notes、停止、重试、异常后恢复、标题与历史切换、主题、分享及 fork 均已回放。侧栏和断点组合七次采样均为同一输入节点，累计 history 5、WS 连接 3、发送 7、创建 1。
- PASS。正文实测 16px / 28px，最大列宽 880px。Markdown 含列表、引用、附件、文件链接、2 个高亮块、1 个 Mermaid SVG、3 个 KaTeX（2 个独立公式）。375px 下长公式、表格和代码的可见宽 / 滚动宽分别 351 / 3240、349 / 1009、349 / 2553，overflow-x 为 auto。
- FAIL（历史问题）。稳定后 pre button 为 0，原代码复制无法点击，未修改其生命周期。来源片段复制单独通过。769px 左栏加原会话配置时输入仍为 155px。访客 /home 在阻断外部资源时的既有布局与脚本问题本轮 NOT_RUN。

## 工作树保护和验收

源码确认 PASS。起始清单 2,119 个普通文件。按相同路径重算，原文件只有[实现报告](pr4_reference_panel_report.md)所列 5 个目标文件内容变化。src/khoj 下 1,725 个文件含未跟踪文件、旧模板、缓存及已有构建产物，路径和 SHA-256 逐项一致，清单摘要 `c26eb0aacb72dff87c947fc4d5a17737507302db2793a0d6add5b6f37ce46ca1`。models 与 intend_model 共 102 项含忽略文件，及意图配置、数据、脚本、测试、九份旧报告、旧截图、品牌、LICENSE、.gitignore、package.json、bun.lock、next.config.mjs、auth.ts、chatFunctions.ts 均未改。未暂存、提交或切换分支。

**真实业务 BLOCKED**。缺少独立数据库、受控后端、两个授权测试身份、测试索引及模型环境。需另验同名文件权限与持久化、分享撤销、真实长历史滚动锚点、模型和 Agent 存储、RAG、意图、长期记忆和 DeepSeek。断网、退避重连、残帧、真实写入和完整 pytest 为 NOT_RUN。聊天没有可靠的引用级页码、DOI、检索得分，相关验收为 N/A。

**结论**。PR-4 展示、静态检查、离线测试及已测来源模拟通过。未发现新增来源请求、跨轮串用或未保存配置丢失。原有非来源代码复制失败及真实权限缺口仍在。可以有条件进入 PR-5 隔离开发，完整上线验收仍需受控环境复核。本轮未启动 PR-5。
