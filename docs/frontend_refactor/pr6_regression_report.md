# PR-6 回归与证据

2026-12-14 至 15 日。feature/intent-recognition-refactor，120606a9c5d66b13998dc81eecf7ae788bf3849d。仓库 /home/agent/projects/khoj。起点 47 个已修改跟踪文件、147 个未跟踪文件、暂存 0。均按路径计数。开发以现有工作树为准，保留此前所有修改。已对照本目录 13 份历史报告和当前源码。[准入报告](pr6_preflight_fix_report.md)与[剩余页面](pr6_remaining_pages_report.md)分阶段记录。

## 环境与构建

D 为 /tmp/khoj-web-pr6.SrjcIK，保留起点差异、清单、指纹、base、p0、preflight、历史构建日志和测试输出。临时路径不保证长期存在。WSL、Bun 1.4.3、Node 24.22.1、Next 15.5.18、React 18、TypeScript 5.9、Windows Node 24.13.1、Playwright 1.62.1、Edge 159.0.4402.55。D/after/web 使用工作树副本、既有依赖链接与临时 webpack 缓存，禁用遥测。无原地 export。

|串行命令或验证|退出码|结果|
|---|---|---|
|node_modules/.bin/tsc --noEmit --incremental false|0|PASS|
|bun run lint --no-cache|0|PASS，206 条，Prettier 169、Hooks 31、img 3、alt 3，与 PR-5 相同|
|bun test tests/referenceAdapter.test.mjs|0|PASS，21 项、28 expect|
|bun run build|0|PASS，25.176 秒，编译 14.0 秒，静态导出 231 文件、16,270,081 字节|
|python src/khoj/manage.py collectstatic --noinput|0|PASS，402 文件|
|隔离 Jinja 和逐资源字节检查|0|PASS，首页、Chat、Agents、Automations、Settings、Search、Share 各 35、38、32、31、32、28 个本地 URL，含 title、OG、JS、CSS、Manifest、图标|
|T1 与 T2|0、0|PASS，113 + 118，T2 有 3 条 Pydantic 弃用警告|

首轮沙箱 webpack 失败退出 1，授权宿主按原字体方式重跑通过，未确证首次错误根因。Browserslist 数据过期。复制后端副本首次 rsync -a 保留组失败退出 23，改 -rt 后成功。D/release 下只复制后端副本，排除旧 built 和 static，导出副本放入 interface/built。collectstatic 报 compiled 不存在及两个 admin JS 重名，七页字节比对未受影响。PR-5 导出 16,262,291 字节，本轮多 7,790 字节。历史 45.919 秒与当前缓存、运行环境不同。

|First Load JS kB|共享|首页|Chat|Share|Search|Agents|Settings|Automations|
|---|---|---|---|---|---|---|---|---|
|PR-5 after/build|103|347|965|937|281|317|331|321|
|PR-6 after/build|103|346|966|939|280|316|331|320|

Chat 增 1、Share 增 2，涉及共享消息和登录展示，构建依赖位置和分块也有差异，未按模块归因。首载估算不代表实传流量。

离线检查使用原 .venv，USE_EMBEDDED_DB=false、POSTGRES_HOST 指向不存在的临时套接字、HF_HUB_OFFLINE=1、PYTHONDONTWRITEBYTECODE=1。collectstatic 用 PYTHONPATH=src，pytest 用 src:.，另设独立 MPLCONFIGDIR、XDG_CACHE_HOME、AWS_EC2_METADATA_DISABLED=true、OMP_NUM_THREADS=2。未启动 main，未执行迁移。按 PR-5 脚本运行以下子集，绕过全局 conftest 和项目 pytest 配置。T2 沙箱 90 秒超时，诊断栈在 test_hybrid_search.py:26 的 async_to_sync 等待，宿主相同命令离线通过。只覆盖模拟边界。

```sh
.venv/bin/python -m pytest --noconftest -c /dev/null -p no:cacheprovider -q --tb=short tests/test_rank_fusion.py tests/test_memory_rank_fusion.py tests/test_memory_feature_flags.py tests/intent
DJANGO_SETTINGS_MODULE=khoj.app.settings .venv/bin/python -m pytest --noconftest -c /dev/null -p no:cacheprovider -q --tb=short tests/test_hybrid_search.py tests/test_deepseek_provider.py::test_sync_sdk_parameters tests/test_deepseek_provider.py::test_async_sdk_parameters_and_text_chunks tests/test_deepseek_structured_output.py
```

## 浏览器模拟

[运行说明](../../src/interface/web/tests/regression/README.md)。workspace.invalid、路由拦截、独立上下文、禁用 Service Worker，外网阻断，时间地点均为夹具。旧脚本记录操作与日志，不把进程退出 0 当作每条断言通过。D/run.*、response.log、copy.final 为本轮重点复测。D/flow.log、session.log、sources.log、suite.log、extra.log、matrix.log、mobile.log、home.log、narrow.log 为历史脚本复跑。最后调整分享高度和设置卡片后复跑对应页面。历史脚本仍在临时目录，仓库内保留本轮新增用例。

|范围|结果|证据、限制|
|---|---|---|
|PR-6.0|PASS|identity 和 errors 退出 0。12 组文件名、两种路径、慢响应、重复预览、失败状态、Agent 上传及删除详见准入报告|
|S01–06|PASS|读取详细配置、account 路由加载、分组跳转无额外请求、三类模型均单次 POST id=2。未对真实语音 model_id 映射做后端验证|
|S07 / S08|PASS / FAIL|受限模型禁用。保存 403 后仍显示新模型，未证明持久化|
|S09–15|PASS|改名、来源展示、Notion 模拟连接断开、记忆开关 false、列表、PUT 和删除 42，保留 86|
|S16|PASS（数据）|403、404、409 均保留两项，延时检查未见成功提示。UserMemory 同步调用成功 toast，瞬时误报风险未排除|
|S17–19|PASS|空列表后创建、出现合成记录、精确撤销。非空初始化和真实 Token 未验证|
|S20|NOT_RUN|现有手机号函数未用手机号或真实短信测试|
|S21–24|PASS|resubscribe、cancel 各一次，11 条导出触发下载，offset 0、10 且 limit 10，未解包检查。取消删除无写入，确认模拟 DELETE /api/self 一次|
|S25–26|PASS（抽样）|切主题后输入仍为 Draft，移动端导航和卡片宽度检查。未逐个操作所有移动控件|
|A01、A03–12、A15|PASS|创建、取消、预填、编辑、触发、成功删除。默认 00 12 * * *，编辑 00 9 * * 1，timezone 为 Asia/Shanghai，目标 37。未真实调度|
|A02 / A13 / A19|NOT_RUN / N/A / N/A|未单测已登录空列表，个人任务直接删除，无单独取消步骤或会话入口|
|A14|FAIL|500 JSON 后服务保留、卡片消失，前后两版一致|
|A16–18、A20|PASS（抽样）|访客提示、创建 403/429/500 和 502 非 JSON 有失败反馈，移动保存可滚动到达。未覆盖全部错误体和长标题|
|P01–03、P05–07|PASS（模拟）|弹窗、合成邮箱、元数据和申请、校验各一次。401、403、429 均有提示。未测试所有非法邮箱|
|P04、P08|FAIL / BLOCKED|原始 302 重定向探针超时。单独提供已跳转 Response 的 UI 分支 PASS。真实 next、会话及 Cookie 未确认|
|P09|NOT_RUN|logout.txt 预取未当作退出登录|
|P10–19、P21–22|PASS（模拟主体）|访客、非 owner、owner，只有 owner 有撤销，公开 n=10/20，无私有 history 和 content/file。恶意标签和 URL、同名保护、fork 到 2、模拟撤销后刷新无正文。未测真实重定向和双账户|
|分享尾斜杠 / P20|FAIL / PASS（媒体样式）|同一静态页直接加载 demo/ 无历史请求，demo 可读。打印仅模拟 CSS print，未输出实体打印|
|PR-5|PASS（抽样）|分页、搜索、默认助手、深链、创建、编辑、401/403、启动会话。创建 protected、Model B、folder-b/Research.pdf，编辑 private、Model A、folder-a/Research.pdf。历史固定响应只证明请求，文件精确删除独立状态化验证|
|PR-4|PASS（抽样）|publictrue、publicfalse、turns、settings、stream、retry、delete、pages、legacy、sizes、private 完成。覆盖文档、网页、代码、缺字段、跨轮和跨会话、缺 turnId、空来源、复制、重试、分页、私有悬停拒绝。配置节点与未保存文本保持|
|PR-3|PASS（抽样）|四个科研提示、预填草稿、附件、Agent、会话、流片段、Research、/notes、停止、重试、删除、切换、历史、错误恢复、Markdown、Mermaid、KaTeX、表格、打印及分享。代码逐字比较 1/2/2/3/1 块通过。断线重连、跨会话晚帧 NOT_RUN|
|PR-1/2|PASS（工作区抽样）|品牌资源、导航、移动抽屉、历史改名、分享、删除和主题。/home 阻外链 FAIL，有 null.style，正常外链 NOT_RUN|

## 响应式及可访问性

ws.layout 测 375×812、390×844、767×1024、768×1024、769×1024、1024×768、1280×800、1440×900、1920×1080。7 页 × 9 尺寸 × 2 主题共 126 次 scrollWidth−innerWidth 为 0。375 下聊天、分享输入宽 333，设置输入宽 259。769 下正文 513，常规输入 455，左右配置同时开时仅 155，局部可用性 FAIL。来源面板桌面 340，1024 下 Sheet 384，375 下宽 375。移动自动化抽屉宽 373、高 734、内容高 2202，保存可滚到，测量时焦点不在抽屉内。Agent 375 表单宽 326，弹窗宽 358。使用 Escape、Enter、焦点与禁用状态抽样，启动 reduced-motion 模拟，未做完整键盘循环、WCAG 对比度、真机、读屏或全套长文本审计。截图见 [after](pr6_screenshots/after/) 和 [before](pr6_screenshots/before/)。

## 源码和网络差异

TypeScript AST 比较 base、preflight、after/web/app 共 59 个 TS/TSX 文件，末版按筛选器计 954 个节点（含嵌套）。核对 fetch、SWR、mutate、WebSocket、effect、回调、表单、路由、存储、key、ref、disabled 和条件。修复阶段变动见准入报告。视觉阶段筛选差异仅 Settings 的 6 个 href。人工复核 JSX、匿名导航条件、owner 条件、Cron 和表单。AST 无差异无法代替业务验证。

起点和改造版 settings.before/after 记录每次进入 GET /api/settings?detailed=true 和 GET /auth/token 各一次，模型每类一次，记忆 1 GET、1 PUT、4 DELETE 对应三次主动拒绝试验和一次成功。tasks.before/after 的创建、触发、编辑各一次，失败与成功删除分属独立用例。otp.before/after 访客错误分支每次各一次申请和验证。分享 owner 删除一次。文件列表原始初载两次保留，失败上传和 Agent 删除不再走成功刷新。PR-3 面板切换阶段连接、发送、会话创建计数保持 3、7、1。断点重挂载有原有读取，不能视为新增写入。Agent CRUD、WebSocket 等未逐帧做全量双版本抓包，未见新增业务写入证据。

## 接口复核

以下按当前调用点逐项对照 PR-0 并去重。App 路径以 page.tsx 目录或组件文件名缩写，CF 为 common/chatFunctions.ts，Auth 为 common/auth.ts，GH 为后端模板 content_source_github_input.html。数字为当前行号。模拟列“有”为至少观察过一次该契约，含拒绝请求，不承诺所有参数、返回和权限通过。真实全部 BLOCKED。GET /api/model/chat/options 只见未使用的 Hook，/api/ip 仅为 SWR key，ipapi.co 单独拦截，不计入。

方法及路径组合 68，路径模板 50，含一条 WS。共用参数 client=web 依原调用保持。组件缩写见 [PR-0](api_dependency_inventory.md)。

|ID|方法|路径|当前调用|参数摘要|变化|模拟|真实|
|---|---|---|---|---|---|---|---|
|A01|WS|`/api/chat/ws`|Chat506/527|q包|无|有|BLOCKED|
|A02|GET|`/api/chat/sessions`|All936|recent?|无|有|BLOCKED|
|A03|POST|`/api/chat/sessions`|CF266,Side40,Card126|agent_slug?|无|有|BLOCKED|
|A04|GET|`/api/chat/history`|History424|conversation_id,n|无|有|BLOCKED|
|A05|DELETE|`/api/chat/history`|All157|conversation_id|无|有|BLOCKED|
|A06|PATCH|`/api/chat/title`|All121|conversation_id,title|无|有|BLOCKED|
|A07|POST|`/api/chat/title`|CF345|conversation_id|无|有|BLOCKED|
|A08|DELETE|`/api/chat/conversation/message`|Chat565,Msg933|J{conversation_id,turn_id}|无|有|BLOCKED|
|A09|GET|`/api/chat/options`|Home564,Chat424,Share181|—|无|有|BLOCKED|
|A10|GET|`/api/chat/conversation/file-filters/{conversation_id}`|All191|P:conversation_id|无|有|BLOCKED|
|A11|POST|`/api/chat/conversation/file-filters/bulk`|CF241|J{conversation_id,filenames[]}|无|NOT_RUN|BLOCKED|
|A12|DELETE|`/api/chat/conversation/file-filters/bulk`|CF241|同上|无|NOT_RUN|BLOCKED|
|A13|POST|`/api/chat/share`|All138|conversation_id|无|有|BLOCKED|
|A14|GET|`/api/chat/share/history`|History426|public_conversation_slug,n|无|有|BLOCKED|
|A15|POST|`/api/chat/share/fork`|Share209|public_conversation_slug|无|有|BLOCKED|
|A16|DELETE|`/api/chat/share`|Share52|public_conversation_slug|无|有|BLOCKED|
|A17|POST|`/api/chat/feedback`|Msg214|J{uquery,kquery,sentiment}|无|NOT_RUN|BLOCKED|
|A18|POST|`/api/chat/speech`|Msg908|text|无|NOT_RUN|BLOCKED|
|A19|GET|`/api/chat/stats`|Set574|—|无|有|BLOCKED|
|A20|GET|`/api/chat/export`|Set592|offset,limit=10|无|有|BLOCKED|
|A21|GET|`/api/search`|Search665|q，另支持n,t,r,max_distance,dedupe,mode|失败收尾|有|BLOCKED|
|A22|GET|`/api/content/{content_source}`|Search595,All189,Agents191|P:computer|无|有|BLOCKED|
|A23|GET|`/api/content/files`|Search683|page，可选truncated|根相对|有|BLOCKED|
|A24|GET|`/api/content/file`|Search711,File23|file_name|编码及取消旧请求|有|BLOCKED|
|A25|DELETE|`/api/content/file`|Search760|filename|编码|有|BLOCKED|
|A26|PATCH|`/api/content`|CF461,Set750|M:files[]或t=notion|上传检查状态|有|BLOCKED|
|A27|POST|`/api/content/convert`|Input309|M:files[]|无|有|BLOCKED|
|A28|POST|`/api/content/notion`|Set636|J{token}|无|有|BLOCKED|
|A29|DELETE|`/api/content/source/{content_source}`|Set773|P:source|无|有|BLOCKED|
|A30|POST|`/api/content/github`|GH160|J{pat_token,repos}|无|NOT_RUN|BLOCKED|
|A31|GET|`/api/update`|GH185|t=github，force?|无|NOT_RUN|BLOCKED|
|A32|POST|`/api/transcribe`|Input347/373|M:file音频|无|NOT_RUN|BLOCKED|
|A33|GET|`/api/agents`|Home227,Agents46|—|无|有|BLOCKED|
|A34|GET|`/api/agents/{agent_slug}`|Agents238|P:agent_slug|捕获异常|有|BLOCKED|
|A35|GET|`/api/agents/options`|Agents196,CS329|—|无|有|BLOCKED|
|A36|GET|`/api/agents/conversation`|CS336|conversation_id|无|有|BLOCKED|
|A37|POST|`/api/agents`|Agents97,Card256,CS142|J:ModifyAgentBody|无|有|BLOCKED|
|A38|PATCH|`/api/agents`|Card256|J:ModifyAgentBody含slug|无|有|BLOCKED|
|A39|DELETE|`/api/agents/{agent_slug}`|Card423|P:agent_slug|检查状态|有|BLOCKED|
|A40|POST|`/api/agents/hidden`|CS464|conversation_id及J:ModifyHiddenAgentBody|无|NOT_RUN|BLOCKED|
|A41|PATCH|`/api/agents/hidden`|CS465|J:ModifyHiddenAgentBody含slug|无|NOT_RUN|BLOCKED|
|A42|GET|`/api/automation`|Auto80|—|无|有|BLOCKED|
|A43|POST|`/api/automation`|Auto521|q,crontime,subject?,位置|无|有|BLOCKED|
|A44|PUT|`/api/automation`|Auto521|automation_id,q,subject,crontime,位置|无|有|BLOCKED|
|A45|DELETE|`/api/automation`|Auto243|automation_id|无|有|BLOCKED|
|A46|POST|`/api/automation/trigger`|Auto251|automation_id|无|有|BLOCKED|
|A47|GET|`/api/v1/user`|Auth22|—|无|有|BLOCKED|
|A48|GET|`/api/settings`|Auth94|detailed:boolean|无|有|BLOCKED|
|A49|PATCH|`/api/user/name`|Set495|name|无|有|BLOCKED|
|A50|PATCH|`/api/user/memory`|Set726|enable_memory:boolean|无|有|BLOCKED|
|A51|GET|`/api/memories`|Set669|—|无|有|BLOCKED|
|A52|PUT|`/api/memories/{memory_id}`|Set702|P:memory_id及J{raw,memory_id}|无|有|BLOCKED|
|A53|DELETE|`/api/memories/{memory_id}`|Set685|P:memory_id|无|有|BLOCKED|
|A54|POST|`/api/model/chat`|Set547/1188|id|无|有|BLOCKED|
|A55|POST|`/api/model/paint`|Set547/1222|id|无|有|BLOCKED|
|A56|POST|`/api/model/voice`|Set547/1256|id|无|有|BLOCKED|
|A57|POST|`/api/phone`|Set383|phone_number|无|NOT_RUN|BLOCKED|
|A58|POST|`/api/phone/verify`|Set403|code|无|NOT_RUN|BLOCKED|
|A59|DELETE|`/api/phone`|Set427|—|无|NOT_RUN|BLOCKED|
|A60|PATCH|`/api/subscription`|Set453|operation=cancel或resubscribe|无|有|BLOCKED|
|A61|DELETE|`/api/self`|Set1428|—|无|有|BLOCKED|
|A62|GET|`/auth/oauth/metadata`|Login44|—|无|有|BLOCKED|
|A63|POST|`/auth/magic`|Login217|J{email}|无|有|BLOCKED|
|A64|GET|`/auth/magic`|Login177|email,code|无|有|BLOCKED|
|A65|POST|`/auth/token`|Set178|token_name?|无|有|BLOCKED|
|A66|GET|`/auth/token`|Set216|—|无|有|BLOCKED|
|A67|DELETE|`/auth/token`|Set205|token|无|有|BLOCKED|
|A68|GET|`/auth/logout`|Footer167|—|无|NOT_RUN|BLOCKED|

## 受保护范围与验收

对同一 find 路径集合计算 SHA-256 并按相对路径比较，起点 2,207 个文件。src/khoj 含未跟踪、模板、缓存和旧构建共 1,763 个，新增、删除、修改均为 0。models 97 个、intend_model 5 个、意图脚本与数据、配置、13 份旧报告和旧截图、LICENSE、.gitignore、package.json、bun.lock、next.config.mjs、品牌资源、auth.ts、PR-4 模块及原测试无差异。chatFunctions.ts 的独立差异仅 uploadDataForIndexing 检查 HTTP。未创建迁移或新增依赖。

本轮相对起点变更 14 个 app 文件（6 个修复、8 个展示），新增 3 个浏览器脚本、1 份说明、5 份报告、27 张浏览器截图。新旧文件清单分开比对。真实验证缺少独立数据库、受控后端、双账号、测试索引、真实模型及安全任务环境。无真实账户写入。模拟 FAIL、已知缺陷 FAIL、完整上线 BLOCKED。详见[已知问题](frontend_known_issues.md)。
