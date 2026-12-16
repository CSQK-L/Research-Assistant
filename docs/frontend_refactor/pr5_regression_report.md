# PR-5 回归测试报告

2026-12-14（Asia/Shanghai） · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d

**综合验收 FAIL**。前端改造、静态检查和主要模拟路径完成。重构前后均实测到含 & 或 # 的文件定位错误，影响读取和删除。根据删除目标验收条件，不能判定整体通过。没有真实删除或真实 Agent 写入。真实环境验证 BLOCKED。相关背景见[开发报告](pr5_knowledge_library_agents_report.md)。

## 环境和对照方法

WSL，Bun 1.4.3，VS Code Server Node 24.22.1，Next 15.5.18，Windows Node 24.13.1，Playwright 驱动 Edge 159.0.4402.55。PR-5 开始 44 跟踪修改、120 未跟踪、0 暂存。PR-4 的 /tmp/khoj-web-pr4.djl6bT/after/web/app 与起始 app 比较无差异，复用其导出和原 build、lint 日志。没有将历史 HEAD 当起点，也没有重建旧版。PR-4 的 1725 个后端文件是历史数字。

本轮临时证据目录 `/tmp/khoj-web-pr5.TuVcyo`。suite.cjs、extra.cjs、mobile.cjs 记录两版请求，baseline、beforeextra、before.mobile 对照 suite.log、extra.log、after.mobile。matrix.cjs、narrow.cjs、home.cjs 补测布局、键盘、首页和隐藏配置。flow.cjs 与 sources.cjs 复制自 PR-4，未改预期。独立浏览器上下文禁用 Service Worker，route 和 routeWebSocket 拦截，workspace.invalid 提供隔离静态资源与合成 JSON，阻断外站。合成响应不持久化。测试脚本和原始日志仅在本机临时目录，仓库保留报告和[前](pr5_screenshots/before/)[后](pr5_screenshots/after/)截图。

## 静态检查与资源

复制当前工作树及未跟踪 app、components、hooks、lib、tests、public、声明、工程配置、.env.production 和 node_modules 至临时 after/web。禁用遥测，串行运行。早期沙箱 webpack 失败，没有明确根因，授权后沿用原字体构建成功。下表为六文件全部修改后的结果。

|检查|PR-4 / 起点|本轮|
|---|---|---|
|node_modules/.bin/tsc --noEmit --incremental false|PASS|PASS，退出 0|
|bun run lint --no-cache|208 警告|PASS，退出 0，206 警告|
|bun run build|PASS，历史 28.172s|PASS，退出 0，45.919s，临时缓存，不作性能归因|
|静态导出文件 / 字节|231 / 16,271,194|PASS，231 / 16,262,291，减少 8,903|
|collectstatic|402|PASS，402|
|First Load JS 共享 / 首页 / Chat / Share|103 / 347 / 965 / 937 kB|PASS，103 / 347 / 965 / 937 kB|
|First Load JS Search / Agents|283 / 319 kB，PR-4 原始日志|PASS，281 / 317 kB|

路由大小是 Next 估算。Lint 忽略行列后对比文件和诊断文本，AgentCard 原订阅说明减少 2 条 prettier。剩余 prettier 169、exhaustive-deps 31、no-img-element 3、alt-text 3。无新增诊断，保留 next lint 弃用和浏览器数据过期提示。

隔离 src/khoj 副本排除原 static 和 interface/built。初次 rsync 保留缓存组属性失败，改用 -rt 复制源码，排除 __pycache__。复制 out 为隔离 interface/built。原 .venv 下 USE_EMBEDDED_DB=false、POSTGRES_HOST 指向不存在的套接字目录、PYTHONPATH=src、HF_HUB_OFFLINE=1、禁写 pyc，执行 python src/khoj/manage.py collectstatic --noinput。原 compiled 缺失与两项 admin JS 重名警告仍在。check.py 渲染七份 Jinja HTML，检查 title、OG、JS、CSS、favicon、manifest 图标、品牌资源 URL 与 out 字节。首页、Chat、Agents、Automations、Settings、Search、Share 依次检查 35、38、30、31、32、28、35 个本地 URL。实际品牌图形另见浏览器截图。未启动 main、迁移或运行原树 export。

## 知识库浏览器模拟

25 份文件，10/10/5 分页夹具。测试实际走第 0、1 页。以下 PASS 仅指指定观察项。

|编号|状态|观察|
|---|---|---|
|K01–05|PASS|初始 computer 一次，files?page=0 两次，原挂载和页码 effect 各一次。Next、Previous 依次追加 1、0 各一次。空列表显示上传引导。[分页](pr5_screenshots/after/knowledge-pagination.png)|
|K06–09|PASS|输入 study & data 后按 Enter，前后均一次 GET /api/search?q=study%20%26%20data&client=web。同名两片段、展开和返回可用。空数组有无匹配提示，500 错误对象有无法展示提示。769px 选 folder-b 后发送 q=file%3A%22folder-b%2FResearch.pdf%22%20 和 client=web，分页 Enter 请求 page=1|
|K10、K13|PASS|普通文件按完整 file_name 请求。folder-a/Research.pdf、folder-b/Research.pdf 单独读取和删除，目录均可辨认|
|K11|PASS|模拟 401、403、404，无内容返回或其他权限路径。原弹窗不能正确结束 Loading，错误写在底层列表|
|K12、K18 特殊字符|FAIL|A&B.md 的参数解析为 A 和额外键，Research#1.pdf 发出时只剩 Research。GET file_name 和 DELETE filename 都受影响，前后相同。Research Survey.pdf、文献综述.pdf、paper(2026).pdf 及两条不同目录路径保持|
|K14–16|PASS|单选 a.txt、多选 a.txt 与 b.txt，每次一个 PATCH /api/content?client=web。去除随机 boundary 后比对 multipart，字段均为 files，text/plain，字节分别为 Sample a.txt、Sample b.txt。手机 demo.md 为 text/markdown，内容 # Trial。不支持的 bad.zzz 无 PATCH，提示保留|
|K17|FAIL|模拟 400、403、413、429、500 均关闭并刷新 page=0，与基线相同。uploadDataForIndexing 未检查 response.ok，不能据此认定成功。无新增成功提示|
|K18 普通目标、K19–21|PASS|菜单 Escape 无 DELETE，没有独立确认框。正常目标单次删除并刷新当前页，模拟错误不刷新，保留 catch Toast。末页删空 NOT_RUN|
|K22|N/A|无新增本地筛选。原 file: 仍属于服务端查询|
|K23–26|PASS|明暗、折叠、375px 操作可达。恶意文件名和 raw_text 中 img onerror 只显示文本，未弹 alert。手机完成 folder-b 删除、下一页、上一页和 Markdown 上传|
|重复预览|FAIL|连续打开同一项第二次只显示 Loading。原代码清空全文后 selectedFile 未变，第二次无 GET。换另一文件恢复。两版一致|

HTTP 错误若恰好返回空数组，现有业务状态不能区分。网络拒绝或非 JSON 后搜索可能挂起，源码确认，NOT_RUN。相对 api/content/files 在带尾斜线部署下仍需联调。没有切换检索模式或修复旧 URL。建议独立修复文件参数编码并对目标逐项解码断言，之后再验证真实删除。

## Agent 浏览器模拟

|编号|状态|观察|
|---|---|---|
|A01–04|PASS|7 项与空列表分别回放，默认 Khoj/khoj 显示 Research Assistant，自定义名称、图标及颜色保留。长名称、长 persona、长模型名、部分缺 files 的夹具未撑宽页面|
|A05–07|PASS|owner 私有项有管理入口，其他人公开项和默认助手没有原管理菜单。访客看不到私有项，关闭初始登录提示后点创建再次出现 Sign in，无写入。会话接口返回 is_hidden=true 时配置显示 Hidden draft，首页列表未见 Session only。列表夹具按服务端契约排除隐藏项，未证明服务端过滤|
|A08|PASS|本人 a1 打开编辑，其他人详情及刷新可恢复。旧 TooltipContent asChild 聚焦触发 React.Children.only 导致公开详情失败，调整展示包装后不再复现|
|A09|FAIL|无效 slug 模拟 404，无弹窗，仍出现两次 Agent not found 未捕获错误，前后相同|
|A10–13|PASS|创建初始 private 和所选默认模型，取消无写入。有效输入一次 POST，成功后一次列表刷新，403 显示 Test denied，无刷新|
|A14–17|PASS|编辑只改 name，保留原配置，单次 PATCH。401、403 均有 Test denied，未额外重试。成功刷新一次|
|A18–22|PASS|手选第二模型、protected、notes、text、folder-b。手机编辑保留 folder-a 并加入 folder-b，原始路径均进入 files，隐私仍 private|
|A23–24|PASS|a1 菜单 Escape 无写入，删除仅一次 DELETE /api/agents/a1，随后刷新。无单独确认框|
|A25|FAIL|DELETE 500 仍触发列表刷新，既有回调不检查状态|
|A26–27|PASS|卡片单击一次 POST /api/chat/sessions?agent_slug=a1，后续 history 含 conversation_id=42。合成空历史可再重定向首页。新详情单次 agent_slug=a3，实测 /chat?conversationId=42，旧版此处因 Tooltip 崩溃未能发送|
|A28|N/A|没有新增本地 Agent 筛选|
|A29–32|PASS|编辑草稿 Draft 切换标签、主题及 769→767 后仍在。首页悬停卡和手机选择通过。375px 实际通过 Continue、隐私、文件选择及 Save 提交|

### 写入与网络对照

以下为两版实抓相同 JSON。创建请求未发送 slug、is_hidden，编辑只增加 slug。另一个未选工具的创建失败样本发送 files 空数组，未发 input_tools 和 output_modes，缺省字段保持缺省。

```json
[
  {"name":"Test agent","persona":"Review the sample","color":"green","icon":"Aperture","privacy_level":"protected","chat_model":"Model B","files":["folder-b/Research.pdf"],"input_tools":["notes"],"output_modes":["text"]},
  {"name":"Changed","persona":"Check assumptions, identify confounders and suggest sensitivity analyses.","color":"blue","icon":"Lightbulb","privacy_level":"private","chat_model":"Model A","files":["folder-a/Research.pdf"],"input_tools":["notes"],"output_modes":["text"],"slug":"a1"}
]
```

compare0、compare1 对比 31 行场景请求序列和写入体，剔除旧详情崩溃后无法执行的 a3 会话路径，逐行相同。ex0 与 ex1 另比取消、删除、卡片启动写入及失败创建。手机两版写入和 mobilefiles、mobileedit 序列相同。桌面 Agents 首屏 agents、v1/user、settings?detailed=true、agents/options、chat/sessions、content/computer 各一次。折叠再展开的采样窗口两页均无新增 API，跨移动断点观察到用户与会话 GET。未将刷新、分页、预取或组件重挂算作零网络。

## 响应式与主题

前端模拟 PASS。单位 px。页面差为 document.documentElement.scrollWidth 减 innerWidth，两页列表、检索结果、预览、编辑、模型、文件和保存步骤采样均为 0。文档列为列表内宽，卡片为首张卡标题容器内宽，不含两侧各 18px 内边距和边框。弹窗列为预览与编辑 clientWidth，文件区为已展开选择器时表单滚动视口 clientHeight / scrollHeight。

|视口|文档|卡片内宽|预览 / 编辑|form|文件区|
|---|---:|---:|---:|---:|---:|
|1920×1080|1198|351|766 / 766|718|573 / 656|
|1440×900|1102|319|766 / 766|718|573 / 656|
|1280×800|945|428|766 / 766|718|573 / 656|
|1024×768|705|307|766 / 766|718|544 / 656|
|769×1024|465|429|721 / 736|688|573 / 656|
|768×1024|464|428|720 / 735|687|573 / 656|
|767×1024|719|315|719 / 734|686|573 / 692|
|390×844|356|320|365 / 372|340|589 / 704|
|375×812|341|305|351 / 358|326|589 / 704|

所有实测预览与表单弹窗在视口内，Save 可见。首次预览 593 / 2088 局部滚动，其后同文件重复打开只测到加载框，另在手机切换不同文件验证文本。1440 收起侧栏后列表 1198、卡片内宽 351。769 创建另测宽 736、form 688。极端无空格长名称、persona 和模型名组合在 375 下页面差从 8295 降为 0。观察[浅色列表](pr5_screenshots/after/knowledge-desktop-light.png)、[深色列表](pr5_screenshots/after/knowledge-desktop-dark.png)、[手机选择](pr5_screenshots/after/agent-mobile-files.png)、[隐私](pr5_screenshots/after/mobile-privacy.png)和[工具](pr5_screenshots/after/agent-model-tools.png)。矩阵以切换根 dark 类采样，聊天另走真实主题菜单。未穷举所有主题排列，真机键盘、读屏、完整对比度审计 NOT_RUN。

## PR-3、PR-4 和安全边界

- 浏览器模拟 PASS。四项 ResearchPrompts 键盘和点击预填，草稿、TXT 与 PNG 保留。Analyst 提交单次会话创建，拆帧、/research、/notes、停止、Retry、异常恢复、历史切换、主题、分享与 fork 回放。窗口组合累计 history 5、WS 3、发送 7、创建 1。首页悬停 Sample，More suggestions 后保持 keep，手机选 Analyst 等菜单关闭后草稿仍为 draft，创建和发送均 0。
- 内容模拟 PASS。2 个高亮块、1 个 Mermaid、3 个 KaTeX、表格和列表。375px 长公式、表格、代码可见 / 滚动宽分别为 351/3240、349/1009、349/2553。历史 FAIL 仍有 pre button 为 0，代码块复制不可用。769px 双栏输入宽仍仅 155。
- 纯函数 PASS。bun test tests/referenceAdapter.test.mjs，21 pass，28 expect，0 fail，与起点一致。
- 来源模拟 PASS。首轮 Alpha.md、Web study、print(42)，第二轮 Beta.md，切回和刷新、换会话、无 ID、流中替换、删除、重试、加载历史通过。Copy excerpt 向测试剪贴板写 Evidence A。纯来源动作增量为空，前后 WS 2、发送 1、history 9、会话 POST 0。1280 以上含 1280 内嵌 340，较窄走 Sheet。配置打开时覆盖后原 textarea 和 Unsaved test settings 保留。
- 分享模拟 PASS。访客和非本人查看合成分享，filelink 无私有锚点，未请求私有 history 或 content/file。私有 403 模拟另测。以上均不能证明真实跨账户授权。

## 源码、离线验证与结论

- 源码确认 PASS。临时 audit.cjs 用 TypeScript AST 对起点与最终副本分别摘取 Search 75、Agents 34、AgentCard 112 个选定节点，含重叠函数和调用，非接口数量。比较 fetch、useSWR、mutate、表单、setValue、路由、回调闭包、key、ref、disabled、value 和 effect。差异为两个随机进度展示及其绑定、分页键盘处理、下载回调格式。清空复用原事件，人工核对 creator、editCard、slug、条件分组、文件定位、提交和上传时序。Agents 新传可选 library，未改业务依赖。按历史清单仍为 67 HTTP 方法路径组合加 1 WS、50 路径模板，没有遍历调用全部接口。
- 离线测试 PASS。沿用 PR-4 的 T1、T2 脚本，禁写 pyc、独立缓存、无效数据库套接字、HF 离线，pytest --noconftest -c /dev/null -p no:cacheprovider。T1 Rank Fusion、Memory Rank Fusion、Memory Feature Flags、tests/intent 实测 113 passed，9.70s。T2 按历史异步阻塞记录获准在沙箱外运行 Hybrid Search、DeepSeek 同步与异步模拟、Structured Output，118 passed，2.45s，3 条 Pydantic 警告。共 231 项。
- 指纹 PASS。起点 2180 个普通文件，旧文件仅目标 6 项变化。src/khoj 下 1763 项路径及 SHA-256 一致，清单摘要 0adee88891c9333cf2c196564746220648c7184859ea45389e70b8f29add34c8。含既有模板、缓存、构建产物、未跟踪文件。models 与 intend_model 共 102 项、意图数据及配置脚本、十一份报告、历史截图、PR-4 引用文件与测试、品牌、LICENSE、.gitignore、依赖及受保护公共模块保持。
- 真实业务 BLOCKED。缺独立后端、授权双账户、隔离数据库、测试索引和模型环境。真实同名权限、Agent 存储、解析切块、RAG、记忆、意图、DeepSeek、分享撤销和长历史锚点待验。完整 pytest、断网重连及残帧、访客 /home 阻断资源问题、真实外部服务 NOT_RUN。

未发现本轮新增的定位偏差、配置清空、重复写入或权限扩大。公开详情的局部渲染异常已消除。现存特殊文件名删除风险仍阻断完整验收，建议独立处理文件编码和错误反馈并复测后再放行 PR-6。本轮停止在 PR-5。
