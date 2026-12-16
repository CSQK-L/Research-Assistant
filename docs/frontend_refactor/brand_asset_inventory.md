# PR-0 品牌展示、资产与保留项

审查日期 2026-12-13（Asia/Shanghai） · 分支 `feature/intent-recognition-refactor` · HEAD `120606a9c5d66b13998dc81eecf7ae788bf3849d`

证据来自本地工作树（含未跟踪的意图原型）与本轮隔离检查。**源码确认**为默认标记，**运行确认**限于实际执行的步骤，**合理推断**标示可能影响，**待确认**表示缺少运行证据。建议均未实施。路径从仓库根开始，`W/` 代表 `src/interface/web/`，`K/` 代表 `src/khoj/`，`C/` 代表 `src/interface/web/app/components/`。行号按当前工作树。

**结论**　建议先收敛 React 双 Logo、七套元数据、安装素材和手写访客模板，再处理帮助、通知与邮件。默认 Agent、消息角色、授权域名和法律通知必须单独评估。PR-0 没有替换资源。

## 方法与计数边界

在 W、K/interface/web、K/interface/email、K/routers/web_client.py 按 khoj、lantern、favicon、wordmark、webmanifest、logo、brand 搜索，扩展到配置、默认 Agent、提示和邮件发送。排除 node_modules、.next、out、built、compiled、static 的复制件与锁文件噪声。按扩展名枚举并读 SVG 结构、PNG/ICO 头、Manifest、CSS、组件引用及 Jinja 继承，另查看访客 favicon、老横标和暗色灯笼的实际图像。构建后用导出 HTML 验证标题及本地资源路径。

**58 组引用**为 B 表人工按“源文件内同一展示用途”归并的代码位置，含条件、间接、运营、待核项。同一行的多条提示、不同布局尺寸、重复渲染不累加。**39 份本地文件**为 S 表按路径去重的 38 个图形文件及一份 Manifest，含非品牌功能图标，不计入 B 表数字。B 表不是字符串命中次数或待删除数。Logo 的调用次数另列。

## 展示、推广和运行时引用

|编号|文件路径|行号或符号|资源或文本|展示位置|引用关系|分类|需改|建议|风险|
|---|---|---|---|---|---|---|---|---|---|
|B01|W/app/layout.tsx|8–44|Khoj AI - Ask Anything、说明、keywords、OG|全站|RootLayout metadata|品牌|是|统一站名和域名|中|
|B02|W/app/agents/layout.tsx|5–29|Khoj AI - Agents、图标、OG|Agent 页|Child layout|品牌|是|共享元数据|低|
|B03|W/app/automations/layout.tsx|7–31|Khoj Automations 标题和介绍、OG|任务页|metadata|品牌|是|共享元数据|低|
|B04|W/app/chat/layout.tsx|6–30|Khoj AI - Chat、OG|聊天|metadata|品牌|是|共享元数据|中|
|B05|W/app/search/layout.tsx|6–24|Khoj AI - Search、说明、OG|知识库|metadata|品牌|是|同步描述|低|
|B06|W/app/settings/layout.tsx|7–29|Khoj AI - Settings、说明、OG|设置|metadata|品牌|是|同步描述|低|
|B07|W/app/share/chat/layout.tsx|5–29|Ask Anything、OG 指向 app.khoj.dev/chat|公开链接卡片|metadata|品牌|是|用通用分享元数据，勿嵌私有内容|高|
|B08|W/app/page.tsx|577、584|横标、Khoj AI - Your Second Brain|首页移动头、标签|Home|品牌|是|同步客户端标题|低|
|B09|W/app/agents/page.tsx|287|横标|移动头|Agents|品牌|是|统一组件|低|
|B10|W/app/automations/page.tsx|1064|横标|移动头|Automations|品牌|是|统一组件|低|
|B11|W/app/chat/page.tsx|201、591、623–625|横标和默认标题|聊天头、标签|Chat|品牌|是|保留会话标题拼接|中|
|B12|W/app/search/page.tsx|782|横标|移动头|Search|品牌|是|统一组件|低|
|B13|W/app/settings/page.tsx|823|横标|移动头|SettingsView|品牌|是|统一组件|低|
|B14|W/app/share/chat/page.tsx|157、247|横标和默认标题|分享头部|SharedChat|品牌|是|保留 slug、owner|中|
|B15|C/appSidebar/appSidebar.tsx|114–125|横标/灯笼|主侧栏|open 分支、Link /|品牌|是|保留折叠与首页链接|中|
|B16|C/loading/loading.tsx|15–46|横标、Ask Anything|加载头|Loading|品牌|是|替换文字和图标，保留旋转状态|低|
|B17|C/loginPrompt/loginPopup.tsx|31–39|灯笼、Welcome to Khoj|首页访客卡|PopUpContent|品牌|是|登录行为不变|中|
|B18|C/loginPrompt/loginPrompt.tsx|265|Get started with Khoj|邮件登录|EmailSignInContext|品牌|是|改标题|低|
|B19|C/loginPrompt/loginPrompt.tsx|380–404|三个远程演示 GIF|非移动登录轮播|MainSignInContext|推广|是|自有示例或隐藏轮播|中|
|B20|C/loginPrompt/loginPrompt.tsx|513–514|Terms、Privacy|登录底部|官方站链接|法律|核对|保留入口并核对适用主体|高|
|B21|C/navMenu/navMenu.tsx|64–79|Docs、Releases、Teams|账户菜单|FooterMenu|推广|部分|保留帮助与溯源，迁移 Teams|中|
|B22|C/deprecationBanner.tsx|8–38|Khoj Cloud 停用及导出提醒|首页、聊天、分享、设置|billing_enabled 与关闭键|运营通知|核对|先核对导出与公告义务|高|
|B23|W/app/page.tsx|139、251、460、479–485|默认名称、橙色灯泡|Agent 选择器|agents API 与 fallback|品牌|是|按默认身份映射显示名|高|
|B24|C/chatHistory/chatHistory.tsx|497–511、724–733|隐藏 Agent 名 Khoj、icon 和 persona|聊天底部资料|历史 agent → AgentProfileCard|品牌|是|别名，仅替换默认显示|高|
|B25|C/chatHistory/chatHistory.tsx|565–568|灯笼、Conversation with Khoj|打印头|print-logo|品牌|是|验证打印样式|低|
|B26|C/profileCard/profileCard.tsx|43|A Khoj agent|资料空描述|AgentProfileCard|品牌|是|中性描述|低|
|B27|C/chatInputArea/chatInputArea.tsx|186、325|登录与转换失败联系文案|提示|onSendMessage、extractTextFromFiles|品牌|是|支持渠道可配置|中|
|B28|C/agentCard/agentCard.tsx|243、344|Khoj AI - Agent(s)|history 标题参数|pushState|待核|建议|同步标题，浏览器未必显示|低|
|B29|W/app/search/page.tsx|381、914–918|Khoj knowledge base、文档帮助|上传和空状态|Search|品牌|是|更新说明和文档目标|低|
|B30|W/app/automations/page.tsx|558、841|错误联系、What do you want Khoj to do|任务表单|Automations|品牌|是|只换提示|低|
|B31|W/app/settings/page.tsx|251–256|客户端安装文案|连接应用|Desktop、Obsidian、Emacs|推广|是|移到兼容客户端说明|低|
|B32|W/app/settings/page.tsx|299、310、1082|Khoj 账户和 Notion 集成提示|密钥管理|toast、placeholder|品牌|是|保留字段语义|中|
|B33|W/app/settings/page.tsx|390、414、440、480–481、513、655、760、799–806|支持邮箱、断开提示|设置错误与提示|请求回调|品牌|是|统一帮助入口|中|
|B34|W/app/settings/page.tsx|605|khoj-conversations.zip|导出文件名|saveAs|品牌|建议|确认自动化依赖|中|
|B35|W/app/settings/page.tsx|728–729、848|记忆开关及称呼提示|个人设置|toast、表单|品牌|是|保留开关含义|中|
|B36|W/app/settings/page.tsx|885–892、968|Khoj Futurist、价格与订阅 URL|订阅|UserConfig|推广|核对|不改变付款路径与权益|高|
|B37|W/app/common/utils.ts|22–40|ASCII 欢迎、源码与手册|控制台|welcomeConsole|推广|建议|保留可发现的许可与源码入口|中|
|B38|K/interface/web/home/index.html|6–13、45–54|Khoj AI、图标、官网、Docs、GitHub|访客头部|home_page|品牌|是|改标题和顶部，留应用入口|中|
|B39|K/interface/web/home/index.html|19–31|云服务停用通知|访客横幅|独立脚本|运营通知|核对|与 React 同步审查|高|
|B40|K/interface/web/home/index.html|61–65|Khoj AI in action|访客主图|hero-image|品牌|是|更换素材及 alt|低|
|B41|K/interface/web/home/index.html|296–353|Khoj 平台下载、插件|下载区|外站及商店|推广|是|按实际支持隐藏或迁移|中|
|B42|K/interface/web/home/index.html|402–434|社交、stars、Made by Khoj、About、条款|页脚|外链|推广/署名|部分|分离推广、来源署名和条款|高|
|B43|K/interface/web/base_config.html|6–7|Khoj、远程灯笼 favicon|旧配置页|GitHub 模板 extends|品牌|是|更新 title 与图标|中|
|B44|K/interface/web/utils.html|3–4、40–41|横标、GitHub 与帮助|旧导航|base_config 导入|品牌|是|保留导航和溯源|中|
|B45|K/interface/web/content_source_github_input.html|9|官方集成帮助|GitHub 表单|文档链接|推广|核对|确认兼容后迁移|中|
|B46|K/interface/web/error.html|6–7、32–36、132–145|标题、CSS 灯笼、邮件和 issue|服务错误页|server_error_page|品牌|是|故障页优先本地素材|中|
|B47|K/app/settings.py|259–274|Khoj Admin Panel 和深浅图标|Django 管理界面|UNFOLD|品牌|另审|单独界定后台范围|中|
|B48|K/interface/email/magic_link.html|7–34|欢迎、登录码、团队签名和 Logo|登录邮件|邮件模板|品牌|另审|保留验证码模板变量|高|
|B49|K/interface/email/welcome.html|7–77|欢迎、产品及社区链接|欢迎邮件|邮件模板|推广|另审|确认发送方与权益|中|
|B50|K/interface/email/feedback.html|4–20|标题、Logo、Khoj's Response|反馈邮件|邮件模板|品牌|另审|确认收件范围|中|
|B51|K/processor/conversation/prompts.py|7–16、32–40、86|默认身份、自述与无笔记提示|模型或运行时文案|personality 等|运行时|否|另提后端评估，不改模型行为|高|
|B52|K/routers/helpers.py|189、2152、2202、2381|配置错误、订阅设置链接|服务端错误|模型校验、限流|运行时|否|后续只评估文案|高|
|B53|K/configure.py|129–136|支持邮箱、GitHub、Discord|认证数据库异常|HTTPException|运行时|否|另审，保留状态码|高|
|B54|K/interface/email/task.html|6–24|Khoj AI、Logo、任务与反馈链接|任务通知|邮件模板|品牌|另审|保留任务上下文|中|
|B55|K/routers/email.py|45–47、64–66、103–104、130|品牌主题与默认发件来源|邮件信封|发送函数|运行时|否|区分显示名和实际投递配置|高|
|B56|C/allConversations/allConversations.tsx|749–761、788|agent_name、灯泡及橙色兜底|历史筛选|sessions|运行时|部分|只映射标签，筛选沿用原值|高|
|B57|W/public/khoj.webmanifest|2–12|Khoj AI、short_name、描述、站点 id|安装入口|根 layout|品牌|部分|替换显示字段，另审安装标识|高|
|B58|K/interface/web/home/index.html|161–185、363–395|Powered by、Pricing 和套餐|访客落地页|内联图形及营销段落|推广|核对|分离第三方标识与营销|中|

### Logo 的声明和完整调用点

证据：

- 文件：src/interface/web/app/components/logo/khojLogo.tsx
- 符号：KhojLogoType、KhojLogo
- 行号：1–86、88–130
- 说明：两个内联 SVG 分别使用 442×200 与 200×200 视图。字标叠加 fill-zinc-950 和 dark:fill-zinc-300；单标在传入 className 时会替代默认 classes。包含 #FFCC09 和 #FBA719 色值。两个图形均使用 clip0_45_75，多个实例同屏时需验证裁剪范围。

|组件|直接 JSX 挂载行|上游或触发条件|
|---|---|---|
|KhojLogoType，9 处|B08–B14 七个 page 各 1 处，另 C/appSidebar/appSidebar.tsx:117、C/loading/loading.tsx:28|页面移动头、侧栏展开、加载移动头|
|KhojLogo，3 处|C/appSidebar/appSidebar.tsx:123、C/loginPrompt/loginPopup.tsx:34、C/chatHistory/chatHistory.tsx:565|侧栏折叠、非移动欢迎卡、打印|
|KhojSearchLogo、KhojAutomationLogo、KhojAgentLogo|同文件 132、167、214 定义；AppSidebar:73、68、63 注册，:175 附近 item.icon 渲染|功能导航图标，不能只凭组件名字替换|

AppSidebar 由首页:569、chat:578、agents:280、automations:1057、search:775、settings:815、share/chat:235 及 Loading:21 引入。Loading 的上游为首页:564、chat:573/628、settings:811/833、share/chat:226/273、C/excalidraw/excalidraw.tsx:20。InlineLoading 只有 CircleNotch。LoginPopup 经首页:320，LoginPrompt 另由 AppSidebar:132、FooterMenu、输入区及页面唤起。打印路径来自 chat:156、share/chat:121 的 ChatHistory。以上为调用关系，不代表每次同时可见。

首页 `W/app/page.tsx:230–244` 随时间及称呼选问候，未发现固定品牌欢迎图，访客卡另见 B17。`W/app/search/page.tsx:537,914–918` 空态是提示与帮助，未定位独立品牌空图。未发现单独的 About 或注册 Web 页，访客 About 为外站链接。`C/referencePanel/referencePanel.tsx:289–324` 的网站 favicon 是来源站点图标。`C/chatMessage/chatMessage.tsx:528`、`W/app/common/chatFunctions.ts:204–218` 的 Base64 图来自输出文件。未发现本范围内独立品牌 CSS mask 或硬编码 Base64 Logo。CSS 背景例外见 B46。

## 静态资产、安装和分享

S 表的尺寸来自文件头或有效 SVG viewBox，二进制用文件名及引用位置定位。图标名包含版本或尺寸时仍以真实头部为准。

|编号|路径|规格或符号|展示及引用关系|分类|需改|建议|风险|
|---|---|---|---|---|---|---|---|
|S01|src/interface/web/public/agents.svg|viewBox 0 0 80 80|功能图标，保留出处|功能/第三方|否|保留|低|
|S02|src/interface/web/public/assets/icons/khoj_lantern.ico|ICO 16,24,32,48,64,72,96,128,256|七个 layout 的 icons.icon|品牌静态|是|按原规格替换或迁移引用|中|
|S03|src/interface/web/public/assets/icons/khoj_lantern.svg|viewBox 0 0 200 200|K/app/settings.py:272 后台 favicon|品牌静态|是|按原规格替换或迁移引用|中|
|S04|src/interface/web/public/assets/icons/khoj_lantern_1200x1200.png|1200×1200|Manifest icons|品牌静态|是|按原规格替换或迁移引用|中|
|S05|src/interface/web/public/assets/icons/khoj_lantern_128x128.png|128×128|Manifest 和管理浅色|品牌静态|是|按原规格替换或迁移引用|中|
|S06|src/interface/web/public/assets/icons/khoj_lantern_128x128_dark.png|128×128|管理深色 settings.py:265|品牌静态|是|按原规格替换或迁移引用|中|
|S07|src/interface/web/public/assets/icons/khoj_lantern_256x256.png|256×256|Manifest、Apple touch|品牌静态|是|按原规格替换或迁移引用|中|
|S08|src/interface/web/public/assets/icons/khoj_lantern_512x512.png|512×512|Manifest any 和 maskable 两项|品牌静态|是|按原规格替换或迁移引用|中|
|S09|src/interface/web/public/assets/icons/khoj_lantern_logomarktype_1200x630.png|1200×630|根 OG 用同名远程图，本地待核|待确认|暂否|核消费者后处理|中|
|S10|src/interface/web/public/assets/samples/desktop-browse-draw-sample.png|1260×742|Manifest screenshots|品牌静态|是|按原规格替换或迁移引用|中|
|S11|src/interface/web/public/assets/samples/desktop-plain-chat-sample.png|3260×1840|旧聊天截图，未见 Manifest 引用|待确认|暂否|核消费者后处理|中|
|S12|src/interface/web/public/assets/samples/desktop-remember-plan-sample.png|1260×742|Manifest screenshots|品牌静态|是|按原规格替换或迁移引用|中|
|S13|src/interface/web/public/assets/samples/phone-browse-draw-sample.png|419×900|Manifest screenshots|品牌静态|是|按原规格替换或迁移引用|中|
|S14|src/interface/web/public/assets/samples/phone-plain-chat-sample.png|790×1700|旧聊天截图，未见 Manifest 引用|待确认|暂否|核消费者后处理|中|
|S15|src/interface/web/public/assets/samples/phone-remember-plan-sample.png|419×900|Manifest screenshots|品牌静态|是|按原规格替换或迁移引用|中|
|S16|src/interface/web/public/automation.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S17|src/interface/web/public/chat.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S18|src/interface/web/public/close.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S19|src/interface/web/public/copy-button-success.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S20|src/interface/web/public/copy-button.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S21|src/interface/web/public/khoj.webmanifest|.webmanifest|W/app/layout.tsx:16|安装配置|部分|见 B57|高|
|S22|src/interface/web/public/logo.svg|viewBox 0 0 442 198|与横标形状重复，未见直接引用|待确认|暂否|核消费者后处理|中|
|S23|src/interface/web/public/send.svg|viewBox -4.08 -4.08 32.16 32.16|功能图标，保留出处|功能/第三方|否|保留|低|
|S24|src/interface/web/public/share.svg|viewBox -0.5 0 25 25|功能图标，保留出处|功能/第三方|否|保留|低|
|S25|src/interface/web/public/thumbs-down.svg|viewBox -7.5 0 32 32|功能图标，保留出处|功能/第三方|否|保留|低|
|S26|src/interface/web/public/thumbs-up.svg|viewBox -7.5 0 32 32|功能图标，保留出处|功能/第三方|否|保留|低|
|S27|src/khoj/interface/web/assets/icons/agents.svg|viewBox 0 0 56 56|功能图标，保留出处|功能/第三方|否|保留|低|
|S28|src/khoj/interface/web/assets/icons/automation.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S29|src/khoj/interface/web/assets/icons/chat.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S30|src/khoj/interface/web/assets/icons/github.svg|SVG|功能图标，保留出处|功能/第三方|否|保留|低|
|S31|src/khoj/interface/web/assets/icons/khoj-logo-sideways-200.png|200×89|旧横标，未见直接引用|待确认|暂否|核消费者后处理|中|
|S32|src/khoj/interface/web/assets/icons/khoj-logo-sideways-500.png|500×223|K/interface/web/utils.html:4|品牌静态|是|按原规格替换或迁移引用|中|
|S33|src/khoj/interface/web/assets/icons/khoj-logo-sideways.svg|viewBox 0 0 442 200|旧横标 SVG，待核|待确认|暂否|核消费者后处理|中|
|S34|src/khoj/interface/web/assets/icons/khoj.svg|viewBox 0 0 200 200|旧图标 SVG，待核|待确认|暂否|核消费者后处理|中|
|S35|src/khoj/interface/web/assets/icons/logotype.svg|viewBox 0 0 942.19 656.92|旧字标路径，待核|待确认|暂否|核消费者后处理|中|
|S36|src/khoj/interface/web/assets/icons/search.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S37|src/khoj/interface/web/assets/icons/sync.svg|viewBox 0 0 24 24|功能图标，保留出处|功能/第三方|否|保留|低|
|S38|src/khoj/interface/web/home/favicon.png|203×203|home/index.html:13、46|品牌静态|是|按原规格替换或迁移引用|中|
|S39|src/khoj/interface/web/home/khoj_app_hero_image.avif|.avif|home/index.html:65|品牌静态|是|按原规格替换或迁移引用|中|

- `W/public/khoj.webmanifest:1–75` 使用 standalone、start_url 和 scope 为 /，theme/background 为白色。512 的两个用途指向同一文件。安装标识为旧绝对域名，直接变更可能产生新安装身份。四张截图均是仓库示例，不能充当本轮视觉测试记录。
- `W/app/layout.tsx:19–43` 的 OG 远程图为 assets.khoj.dev 下 khoj_hero.png、khoj_lantern_256x256.png、khoj_lantern_logomarktype_1200x630.png。子布局分别覆盖，search 只列 256。`B19` 的远程 GIF 位于同域 sign_in_demos，分别为 research_mode.gif、custom_agents.gif、docment_questions.gif（按源码拼写）。邮件另引 khoj_logo.png 和官网横标。**合理推断** 只改本地图无法纠正外部卡片和演示。
- W/public 经 out 复制到 built 或 compiled，再由 collectstatic 收集。S22 与 React 字标使用相似路径，旧导航另用 S32。`K/interface/web/home/favicon.png` 实图是黄色灯笼，S06 是浅色轮廓的暗底版，S31 为带字横标。旧版 SVG、两张 plain-chat 与本地 OG 候选可能还有仓库外消费，不能判定可删。S01、S27 等有独立作者来源。
- **运行确认**　临时导出七页均含 Khoj AI 标题，首页与分享初始标题为 Ask Anything 后缀，客户端标题逻辑另见 B08/B14。Manifest 所指图像均存在。未测桌面安装、客户端标题优先级、社交抓取或外站可达性。

## 从默认 Agent 到助手界面

证据：

- 文件：src/khoj/database/adapters/__init__.py
- 符号：AgentAdapters.DEFAULT_AGENT_NAME、DEFAULT_AGENT_SLUG、create_default_agent
- 行号：675–676、787–826
- 说明：以名称 Khoj 查库，创建或更新时写 slug khoj、默认 personality 与模型。`K/database/models/__init__.py:331–332` 的默认样式为 ORANGE 和 LIGHTBULB。

`K/routers/api_agents.py:52–104` 返回名称、图标、颜色、persona、模型与 slug 并将默认项置顶。`K/routers/api_chat.py:256–277,318–354,532–543` 负责私有/分享历史和会话摘要，私有隐藏 Agent 的分享可能映射到默认项。界面展示经 B23、B24、B56；未见每条 AI 消息都固定展示灯笼的依据。`C/chatSidebar/chatSidebar.tsx:349,379–383` 根据 name/slug/is_hidden 决定配置分支，`K/database/models/memory.py:15`、`K/processor/memory/retrieval.py:105`、`lifecycle.py:98` 按默认名称确定作用域。不得改数据库标识或全局替换用户自定义 Agent、旧聊天文本、模型回复。建议将默认和隐藏助手映射为展示别名，保留原始对象用于判断及回传。

## 保留清单与许可

|分类|证据|边界|
|---|---|---|
|内部组件与 CSS|C/logo/khojLogo.tsx、C/chatMessage/chatMessage.module.css:77–139|可保留名称，渐进迁移引用|
|Python 包|K/routers/web_client.py:9–12|保留 khoj 导入及命名空间|
|API 和协议|C/chatHistory/chatHistory.tsx:587、672；W/app/common/auth.ts:82–86|保留 by=khoj、khoj_version、khoj_cloud_subscription_url 等|
|环境与安全|K/app/settings.py:29–48；K/configure.py:406；W/app/common/layoutHelper.tsx:5–11|保留 KHOJ_*、session、Cookie、CSP、OAuth 与域名验证|
|存储及身份|C/deprecationBanner.tsx:8–22；K/interface/web/.well-known/assetlinks.json|保留关闭键、数据库名称与 slug、应用关联和 Manifest id，变更须另审|
|资源依赖|W/app/chat/layout.tsx:46、share/chat/layout.tsx:44；K/interface/web/home/index.html:11|Excalidraw 外链、共享设计 CSS 可能直接影响功能，迁移前做可用性测试|
|不确定项|S09、S11、S14、S22、旧 SVG|查外部消费及安装缓存，先留兼容文件|

证据：

- 文件：pyproject.toml、LICENSE
- 符号：license、GNU AGPL 第 4、5、6、13 节
- 行号：pyproject.toml 第 9 行，LICENSE 第 1–6、91–99、183–224、226 起、540–551 行
- 说明：项目声明 `AGPL-3.0-or-later`，仓库附 AGPL v3 正文。可对照 [SPDX 收录的 AGPL v3 条文](https://spdx.org/licenses/AGPL-3.0-only.html)，具体适用版本仍以项目声明为准。

保留 LICENSE、版权、无担保及适用通知。分发修改版时按适用条款标明变更与日期、保留许可并提供相应源码；交互界面的适当法律通知需同时核对第 5(d) 条原界面例外。修改版若供远程网络交互，第 13 条要求向所有相应用户显著提供免费获取该版本对应源码的机会。仅保留上游仓库链接可能无法覆盖本地修改。建议独立设置许可和对应源码入口，包含可复现部署版本的相关材料。保留 W/public/agents.svg:2–4 与旧 assets/icons/agents.svg 的 Palash Jain / Noun Project / CC BY 3.0 署名、globals.css:44–53 的主题来源及第三方声明。条款、隐私、署名和产品营销分开审核。本清单是工程交接，实际分发条件、商标及对外声明由发布方复核。

## PR-1 建议改动顺序与限制

1. 建议新增 `W/app/common/brand.ts` 和 `C/logo/BrandMark.tsx`，将显示名、短名、域名、帮助、支持、默认图标、OG、主题映射收敛。先保持原组件导出以保护 B08–B17 和打印。
2. 修改 B01–B14 的 layout/page，B15–B21 所列组件，B23–B37 中确认可改的显示层。同步 `W/app/globals.css`、`W/tailwind.config.ts`、`W/app/globals-print.css`。先处理原站链接和 B22/B39 通知的产品归属，再决定迁移或隐藏。
3. 更新 S02–S08、S10/S12/S13/S15、S21、S32、S38/S39 的已引用素材，B38–B46 手写入口及旧导航。管理后台共享 S03/S05/S06，先核对影响。邮件与后端配置 B47–B55 另审。不要批量移除第三方图标。
4. 重新构建核查首屏、移动、暗色、加载、打印、访客、分享、安装与旧连接。**已知限制**　无浏览器截图，未读取用户数据库、投递邮件、下载演示资源或扫描外部缓存。运行配置、文案实际触发率和候选旧资源是否零消费均待确认。
