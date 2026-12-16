# PR-1 与 PR-2 回归记录

2026-12-14 · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d。W 为 src/interface/web，K 为 src/khoj，C 为 W/app/components。范围限视觉层。参见[品牌与设计系统](pr1_brand_design_system_report.md)、[公共布局与导航](pr2_workspace_navigation_report.md)。

## 基线及执行环境

Ubuntu / WSL，系统已有 Bun 1.4.3、VS Code Server Node 24.22.1（仅子进程 PATH）、Next 15.5.18、React 18.3.1、TypeScript 5.9.3、Tailwind 3.4.19 和仓库 .venv。未安装依赖。Linux 常用目录未找到可用浏览器。后续经授权通过 WSL 调用 Windows 侧 Node、Playwright 1.62.1 与 Edge 159.0.4402.55。PR-0 无实测截图，本轮未取得修改前浏览器基线。

从工作树分阶段复制源文件、配置、.env.production、声明和已有依赖到 mktemp 创建的 /tmp/khoj-web-ui-refactor.51rwy0 下 1/web、2/web。第二份依赖使用第一份临时依赖的硬链接。临时目录仅为本机审计记录。NEXT_TELEMETRY_DISABLED=1。执行 node_modules/.bin/tsc --noEmit --incremental false、bun run lint --no-cache 和 bun run build。首次沙箱构建报 webpack errors，沿用 PR-0 所需 Google Fonts 联网权限重试，未替换字体。初次 ChatSidebar 布尔状态与函数同名、并发构建期间生成类型被清除均已处理。PR-2 修正断点后重新执行检查和构建。

|检查|PR-0|PR-1|PR-2 最终|
|---|---|---|---|
|TypeScript|PASS|PASS|PASS|
|Lint|PASS 214 警告|PASS 213|PASS 213|
|生产构建与静态导出|PASS|PASS|PASS|
|out 文件 / 字节|222 / 16,224,028|231 / 16,257,856|231 / 16,260,896|
|collectstatic|PASS 393|PASS 402|PASS 402|
|七页模板与本地资源|PASS|PASS|PASS|
|共享 First Load JS|103 kB|103 kB|103 kB|

将每份 out 复制为干净的 K/interface/built，在临时源码副本内设 PYTHONPATH=src、USE_EMBEDDED_DB=false、POSTGRES_HOST 指向不存在的临时套接字目录、HF_HUB_OFFLINE=1，用原虚拟环境执行 python src/khoj/manage.py collectstatic --noinput。未运行原树 export、main、迁移或数据库服务。Jinja 按 web、built 查找渲染七页，逐个检查 /_next/、/static/ 的 src、href 和图片 metadata，文件内容与 out 相同。两阶段 Manifest 非品牌字段一致，PNG 头、声明尺寸、ICO 七档、OG 1200×630 和旧模板品牌引用有效。检查源 HSL 分量和编译 CSS 变量，详见品牌报告。

Lint 规则按文件与 PR-0 行段对照。Hooks 31、alt 3、Prettier 173 不变，img 从 7 到 6，减少 C/loginPrompt/loginPrompt.tsx 原 419 行。next lint 弃用、caniuse-lite 过期、staticfiles.W004 缺 compiled 及 Admin 两个重名 JS 均为已有提示。

|页面|PR-0 首载 kB|PR-1|PR-2|PR-2 本地路径去重数|
|---|---|---|---|---|
|/|358|343|343|35|
|/agents|334|319|319|30|
|/automations|336|321|321|31|
|/chat|977|962|963|38|
|/search|298|283|283|28|
|/settings|346|331|332|32|
|/share/chat|949|934|935|35|

Next 编译分别报告 54s、36.9s，缓存与联网条件不一致。PR-0 的 57.208s 是整体构建耗时，不直接比较。首载估算来自 Next，未测真实传输、首帧延迟或线上性能。

## 源码与契约

PASS 对照 [API 表](api_dependency_inventory.md) A01–A68（67 HTTP、1 WS、50 模板）。按 git diff 及 TypeScript AST 逐文件对比 26 份修改的 TSX 与 HEAD，所选 91 个调用表达式（含 fetch、useSWR、useWebSocket、存储、mutate、openChat 和发送）以及 78 个 effect 依赖位置一致。调用数与契约数口径不同。JSX 事件差异为 AgentCard 标题参数、Settings 两个密钥 Toast 文案、移除登录宣传轮播的鼠标移入移出。新模块无业务调用。未更改 GitHub 表单及脚本、auth.ts、chatFunctions.ts 或 next.config.mjs。

W/app/chat/page.tsx:261、379–409、438–464、503、524 保留连接、分隔及控制帧。C/appSidebar/appSidebar.tsx:33–51、162 保留单次创建，C/allConversations/allConversations.tsx:691、936 保留 URL 选中、SWR key 和操作菜单。分享页原 slug、owner、fork 与登录排除条件保留。源码无业务契约变更，未逐个请求 68 项接口。

## 离线回归

- PASS 按 [PR-0 测试报告](baseline_test_report.md) T1、T2 使用 --noconftest -c /dev/null -p no:cacheprovider。T1 的 RRF、记忆与意图原型 113 passed（9.72s）。T2 的 Hybrid Search、DeepSeek SDK 和结构化模拟 118 passed（3.12s，3 条已有 Pydantic 弃用警告）。T2 依据 PR-0 异步阻塞记录获准在沙箱外限时执行，关闭嵌入数据库并指向无效套接字。
- PASS Bun 调用 processMessageChunk（W/app/common/chatFunctions.ts:83–180），合成 metadata、status、thought、references、generated_assets、start/end、AB、usage，断言 turnId、思考合并、引用、图片和结束状态。另测五种 Agent 身份、16 个路径含尾斜杠与非匹配路径、Logo SSR 与公共页头入参。

## 浏览器与模拟业务

通过获准的 Windows Node 无头浏览器脚本，临时独立 profile、禁止 Service Worker、Playwright route 和 routeWebSocket 拦截，页面指向保留测试域名 workspace.invalid。HTML 和静态文件由隔离副本提供，身份、会话、文件列表、模型选项和聊天流均为合成数据。公开分享以访客身份访问，外部网络资源被阻断。手写模板使用原 HTML 文件，不模拟真实后端上下文。截图均为实际浏览器视口，见 [PR-1](pr1_screenshots/) 和 [PR-2](pr2_screenshots/)，仅限本轮测试数据。

|场景|状态|证据和限制|
|---|---|---|
|A01–A06 七页与分享基础加载|PASS|七页桌面标签、导航与主区域加载，分享用 /share/chat/demo，标题随模拟会话变化。未覆盖全部深链与权限|
|A07–A10 导航子集|PASS|点击 Knowledge Library、Ctrl+B 收起和恢复、Tab 后按钮匹配 focus-visible、移动 Trigger 和 Escape、当前项及历史刷新。未测前进后退与 Cmd+B|
|断点|PASS|首页 375×812、767/768/769×1024、1024×768、1280×800、1440×900 最终均无页面横向溢出。初测 769 多 36px、768 重复字标，修复并重建后复测。其余页面未跑全尺寸矩阵|
|B01 新会话|PASS|一次按钮操作记录一次 POST /api/chat/sessions，跳至 /chat?conversationId=1|
|B04、B06 模拟流|PASS|UI probe 发出 stream=true，分帧返回 Synthetic 和 answer，页面出现合并文本。第二问点击停止，捕获 type=interrupt、query 为空，脚本返回 interrupt_acknowledged。未验证服务端取消与持久化|
|B08–B09 历史子集|PASS|14 条模拟会话、长标题截断，切至 ID 2，刷新保留 URL。模拟历史内容固定，不证明跨会话数据隔离。第一次直接中断缺失的 /chat.txt 请求导致浏览器错误，改为 HTTP 404 后 Next 回退至 /chat 成功。未改应用路由|
|B10–B11、B14 写入|NOT_RUN|改名、删除、分享写入、撤销、fork 未执行。分享访客只读页正常显示，无选中私有导航或自动登录弹窗|
|E04 与账户展示|PASS|FooterMenu 点 Dark Mode 后 theme=dark，聊天等页呈深色。延迟 options 检查 Loading，模拟访客进入登录弹窗。没有执行真实认证|
|打印、错误页|PASS|打印媒体模拟显示黑色标志、助手别名和合成回答，服务错误页标题为新品牌。未输出 PDF|
|访客 /home 离线展示|FAIL|禁用远程设计 CSS 和字体后导航与通知重叠，捕获 Cannot read properties of null (reading 'style')。单独回放 HEAD 的首页 HTML 和 CSS 复现相同 JS 错误。K/interface/web/home/index.html:24–45 的通知脚本在 navbar 标记前执行，有时序风险。保留回调和状态键，需独立验证线上外链及通知布局|
|D04–D06、E01–E03、E05–E08 完整场景|BLOCKED|只检查了空知识库、配置面板、登录和设置外观。缺少独立账号、库、文档和权限数据。模型切换、来源抽屉、OTP、真实登录、订阅边界及写入未验|
|其他真实业务|BLOCKED|无隔离后端或受控模型环境，未连接生产数据。完整 pytest、外部邮件、短信、计费、真实模型、索引重建与训练 NOT_RUN|

## 工作树与结论

项目根 /home/agent/projects/khoj。开始时 .gitignore 已增 5 行，暂存为空，28 个未跟踪文件（24 项意图识别相关和四份 PR-0 报告）。已记录 git status、diff、cached 和未跟踪清单。阶段后复核 diff --stat、--name-only、--cached --name-only、--check 及新增文件。保护清单包含原未跟踪文件、.gitignore、LICENSE、前端关键文件和 K 下除 interface/web 外的受版本控制文件。296 项中 266 项位于 K。初始 SHA-256 清单摘要为 4da04fbb068437db5a41397fa723201f7795a7ae826988a3fc1c981fde43764a，逐项复核 PASS。

K/routers、database、processor、search_type、utils、app、configure.py、main.py 本轮业务改动为 0。K 下仅改 interface/web 的 base_config.html、error.html、utils.html、home/index.html、home/css/styles.css。前端新增 13、修改 31，另有三份报告和 18 张截图。未提交、切分支、暂存、覆盖原构建或修改依赖。

**验收结论**　PR-1、PR-2 展示实现完成，静态与隔离构建 PASS，核心浏览器模拟场景 PASS，访客页在阻断外部资源条件下 FAIL。真实业务 BLOCKED。可有条件进入 PR-3 的隔离开发，尚不满足完整回归或上线验收。优先复核访客入口、真实登录和权限、部署环境下历史切换、会话写入与分享隔离。本轮未开始 PR-3。
