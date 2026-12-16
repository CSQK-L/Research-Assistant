# PR-3 回归记录

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · `120606a9c5d66b13998dc81eecf7ae788bf3849d`

## 环境和比较口径

WSL、Bun 1.4.3、VS Code Server Node 24.22.1、Next 15.5.18，使用原 node_modules 和 .venv。浏览器为 Windows Node 24.13.1、已有 Playwright 与 Edge 159.0.4402.55。PR-2 数字来自[综合回归](pr1_pr2_regression_report.md)，本轮起点为 37 个跟踪修改和 62 个未跟踪文件，暂存为空。当前 app 与 PR-2 最终隔离构建源码 diff -qr 无差异，复用该构建重新截图和回放。未用 HEAD 替换工作树。

本机临时目录 `/tmp/khoj-web-pr3.HsNt2r` 中 base 为起始 app，before、after 分别为隔离环境。probe.cjs、flow.cjs、render.cjs、extra.cjs 和日志仅供本机追溯。截图和以下记录为仓库交付物。PASS 仅表示对应层级实际通过，FAIL 为已测失败，BLOCKED 为环境受限，NOT_RUN 为未执行，N/A 为无对应能力。

## 静态检查、构建和资源

|检查|PR-2|PR-3 实测|
|---|---|---|
|TypeScript|PASS|PASS，node_modules/.bin/tsc --noEmit --incremental false，退出 0|
|Lint|213 警告|PASS，bun run lint --no-cache，退出 0，212 警告|
|生产构建与静态导出|PASS|PASS，联网重试 bun run build 退出 0，墙钟 74.547s，Next 编译 54s|
|out 普通文件数 / 字节|231 / 16,260,896|232 / 16,271,501，增加 10,605 字节，约 0.065%|
|collectstatic|402|PASS，403 个文件|
|First Load JS 共享、首页、聊天、分享|103、343、963、935 kB|103、347、962、935 kB|

复制现有 app（含未跟踪文件）、components、hooks、lib、public、环境及工程配置、声明和依赖。类型检查、Lint、build 依次执行，临时 PATH 和 NEXT_TELEMETRY_DISABLED=1。首次沙箱内构建 22.778s 后报 webpack errors，日志未给出具体模块。授权联网后使用原 Google Fonts 配置通过。首页路由 Size 从约 9.7 kB 量级增加至 13.2 kB，与新增四个图标和模板相符，未做模块归因测量。首载为 Next 估算，非真实传输或延迟。

按文件、规则及诊断内容去除行列偏移后，仅 ChatMessage 的 extractMermaidBlocks 返回类型换行消除一条 prettier/prettier。现有 Hooks 31、img 6、alt 3、Prettier 172。未关闭规则。仍有 next lint 弃用、caniuse-lite 过期提示。

在临时后端副本将 out 复制为新的 interface/built，设置 USE_EMBEDDED_DB=false、POSTGRES_HOST 指向不存在的临时套接字目录、PYTHONPATH=src、HF_HUB_OFFLINE=1。执行原虚拟环境 python src/khoj/manage.py collectstatic --noinput。仍提示 compiled 缺失及两个 Admin JS 重名。未启动 main、迁移或原树 export。Jinja 按 web、built 渲染，逐一比对 HTML 标题、OG、CSS、JS、图片、Favicon、Manifest 与 out 字节，核对 PNG 和 ICO 尺寸。首页、聊天、Agents、Automations、Settings、Search、分享依次检查 36、38、30、31、32、28、35 个本地 URL，均 PASS。

## 浏览器模拟

独立无头上下文，禁用 Service Worker。在 workspace.invalid 上用 route 加载临时 HTML 和收集的资源，拦截 API、外站和 routeWebSocket，身份、会话、附件和流均为合成数据，剪贴板使用测试替身。下表只评价模拟行为。首次 flow 的两个定位超时分别为代码复制和登录弹窗后的背景按钮。后续独立复测分别记录如下。

|场景|状态|操作及证据|
|---|---|---|
|H01–H02|PASS|[首页](pr3_screenshots/after/home1440.png)显示品牌、Sam 问候、输入和四个标题与说明|
|H03–H05、H08|PASS|375px 空草稿填入 Paper Analysis，0 POST、0 WS。桌面 My draft 加 Shift+Enter 后，四项各键盘和点击激活一次，逐项草稿长度 300、650、920、1124，原文和每段模板各保留一次，焦点回到 textarea。期间 API 增量为空、连接和发送为 0|
|H06–H07、H09、C01–C02、C15|PASS|选择 Analyst，上传测试 TXT 与 PNG。一次 POST convert 的 multipart 字段为 files。[预填后](pr3_screenshots/after/draft.png)文件和图片各 1，主动编辑后只 POST 一次 sessions，agent_slug=analyst，进入 ID 1。首帧 q 含编辑文本，conversation_id 为字符串 1，stream=true，images 为编码数据，files 有 1 项。未触发索引|
|H10–H11|PASS|/?q=auto 产生 1 次建会话及 1 次 auto 提问。/?v=app 模拟 Forbidden，出现[登录弹窗](pr3_screenshots/after/guest.png)，无创建和 WS。初次按可访问角色定位背景按钮超时，关闭弹窗后复测 Attach files disabled=true|
|H12|PASS|下表两页九个尺寸。375px 展开 More suggestions 和 Show All 后横向差仍为 0|
|C03–C04|PASS|同一 ID 分帧 Synthetic 和 answer 合并，第二轮后 2 条回答。真实 status 结构驱动[活动展示](pr3_screenshots/after/stream.png)，未测真实模型|
|C05–C06|PASS|pause 未发结束帧，点击停止捕获 type=interrupt、query 为空，回放 interrupt_acknowledged，控制台确认接收，随后能继续发问|
|C07|PASS|两版输入 /notes baseline，点击 Retry 后均先观察到 DELETE conversation/message，conversation_id=1、turn_id=t1，再收到同 q 的单次 WS 重发，仅留 1 条合并回答。保留原来不等待删除成功的时序|
|C08–C09|PASS|模拟 history 记录 n=10、20，刷新保留标题 Study 1 和 Ridge regression，点击会话 2 后 Second study only 1 次、旧标题正文 0 次。短历史重复请求不代表真实长分页已验|
|C10–C13|PASS|前后两版单独测试，左右栏切换前后均 2 次 history、1 个 WS、0 次发送和创建，草稿 stable 保留。PR-3 组合测试再切主题、769 和 375、两侧移动抽屉，7 次采样中输入节点保持相同，keep me 和原回答在场，累计历史/连接/发送/创建保持 5/3/7/1|
|C14|PASS（控制帧）|模拟 error 控制帧，记录 Synthetic failure，停止按钮消失，再问 recovery 收到新合并回答。断网、退避重连和残帧 NOT_RUN|
|C16|PASS|键入 / 选 notes 得到 /notes 加空格。Research 开启后 one 发 /research one，显式 /notes two 原样发出。另用 TypeScript 抽取实际 onInsert 与 onSendMessage 做函数模拟，追加、去重、单发及命令优先级通过|

### 内容与分享

|项目|状态|证据|
|---|---|---|
|Markdown 与清洗|PASS|[多级标题、列表、引用、行内代码与附件](pr3_screenshots/after/markdown.png)。长段落 400 次重复、长 URL 和文件链接，DOM 有 1 个 a.file-link、1 个 Mermaid SVG。合成危险链接和事件属性清洗后 a[onclick] 与 javascript 链接均 0。未验证真实文件读取|
|公式、表格、长代码|PASS|行内反斜杠圆括号、独立反斜杠方括号和双美元共 3 个 KaTeX，2 个 display。Python、C++ 有 2 个 hljs 代码块。375px 下长公式、九列表格、长代码可见宽/滚动宽为 351/3240、349/1009、349/2553px，均为 auto 横滚。历史 viewport 从 [PR-2 的 3304px](pr3_screenshots/before/table375.png) 缩到 [375px](pr3_screenshots/after/table375.png)|
|代码复制|FAIL，历史问题|相同夹具在两版均记录到 2 次 codeCopyButton 插入，但稳定后 pre button 为 0，无法完成点击与原文核对。单独用 print(42) 复测两版也均插入 1、剩余 0。ChatMessage.tsx:612–635 直接向高亮节点插入按钮，原回调会 trim 并剥离部分前缀。消失原因未定，本轮未改渲染生命周期或复制回调|
|打印|PASS（媒体模拟）|[打印](pr3_screenshots/after/print.png)中 print-only-header 和公式可见、输入框不可见。PDF 分页及超长公式跨纸张 NOT_RUN|
|引用|PASS|首轮抽屉为 [Alpha.md、Web study 和代码](pr3_screenshots/after/source0.png)，第二轮仅 [Beta.md](pr3_screenshots/after/source1.png)，刷新后首轮仍对应 Alpha。无来源普通回答未见计数。未验证真实权限或分享文件回查|
|分享与写入|PASS（模拟）|[访客分享](pr3_screenshots/after/share.png)只请求 demo 公开历史，无私有 history、自动弹窗或 Unshare。模拟 owner 登录后显示 Unshare，发送触发一次 fork，ID 2 收到 fork test。两版均模拟 PATCH 标题 Pilot、POST share 返回 demo、DELETE history ID 1 后回首页。未执行真实写入或撤销分享|

### 响应式及主题

下列数值为 documentElement.scrollWidth 减 innerWidth，单位 px。两页均先加载 1440px，再依次改变宽度并返回桌面。暗色单独采样，未穷举所有组合。

|页面|375×812|390×844|767×1024|768×1024|769×1024|1024×768|1280×800|1440×900|1920×1080|
|---|---|---|---|---|---|---|---|---|---|
|首页 PASS|0|0|0|0|0|0|0|0|0|
|聊天 PASS|0|0|0|0|0|0|0|0|0|

[浅色桌面聊天](pr3_screenshots/after/chat1440.png)、[深色首页](pr3_screenshots/after/home-dark.png)、[深色聊天](pr3_screenshots/after/chat-dark.png)、[手机首页](pr3_screenshots/after/home375.png)、[手机聊天](pr3_screenshots/after/chat375.png)、[配置](pr3_screenshots/after/options.png)、[移动导航](pr3_screenshots/after/mobile-nav.png)、[移动配置](pr3_screenshots/after/mobile-options.png)。[769px 双栏](pr3_screenshots/after/both769.png)时 textarea 仅宽 155px，工具栏折行，建议收起一侧阅读。原 768px 两套判断保持。实测 1440×900 聊天文档高度从 918 降到 900px。窄屏首页允许纵向滚动。未做完整对比度、读屏、浏览器缩放和真机软键盘审查。

## 源码和离线验证

- PASS 源码审查。相对起始副本，TypeScript AST 对比五个修改的 TSX，规范化打印后比较 19 个选定函数体、42 处调用表达式（含参数）、49 个按序 effect 依赖、64 个原事件属性、88 个 key/ref/禁用或传递属性、9 个路径片段、12 处相关条件。除依赖顺序外按多重集比较，再核对 JSX 与回放时序。原项一致。新增卡片 key、onClick、输入框 onInsert、问候文本与展示头单独审查。无新增业务请求。[A01–A68](api_dependency_inventory.md) 仍为 67 HTTP、1 WS、50 路径模板。此为差异审查，未逐一调用 68 项。
- PASS 后端保护。开始及结束对比 src/khoj 下全部 1,597 个普通文件，含未跟踪源码、既有模板、缓存及产物。路径集合一致，逐文件 SHA-256 一致，清单摘要 `6100a575570c9b4932b46b93ce50364e6572b364c22d7c71cce8671e577af9bf`。起始 2,201 项清单仅 10 个目标前端文件变化。七份报告、旧截图、品牌、.gitignore、LICENSE、package.json、bun.lock、next.config.mjs、auth.ts、chatFunctions.ts 均一致。另对 data/intent、配置、文档、脚本和测试的 75 项清单复核一致。限制为 models 和拼作 intend_model 的目录中部分忽略文件未纳入起始清单，后补 102 项指纹，两目录无晚于起点的 mtime 或 ctime，不能替代完整起始哈希。
- PASS 离线单测。按[原 T1/T2](baseline_test_report.md) 的节点及 --noconftest -c /dev/null -p no:cacheprovider，关闭嵌入库，指向无效套接字，HF 离线。T1 的 Rank Fusion、Memory Rank Fusion、Memory Feature Flags 和 tests/intent 113 passed（9.53s），原型测试仅临时合成夹具。T2 沙箱内超时 124，获准在沙箱外相同隔离设置下重跑 Hybrid Search、DeepSeek 同步/异步 SDK 和 Structured Output，118 passed（2.67s，3 条既有 Pydantic 警告）。
- BLOCKED 真实业务。无受控后端、授权测试身份、独立索引和模型环境。真实认证、持久化、长历史分页锚点、语音转写、真实上传与索引、模型切换、检索、在线意图、记忆和 DeepSeek 端到端未确认。NOT_RUN 完整 pytest、重训、付费服务、访客 /home、真实删除及分享。N/A 聊天引用中的结构化 DOI、页码和检索分数。

## 验收

展示实现与静态检查通过，已测范围未确认新增业务缺陷。浏览器模拟部分通过，代码复制为两版可复现的失败。原访客 /home 离线问题沿用前次记录。仅建议有条件进入 PR-4 隔离开发。完整验收前需单独处理复制按钮，使用专用用户和测试库复测跨轮引用、断线恢复、长历史、附件及分享隔离。本轮未启动下一阶段。
