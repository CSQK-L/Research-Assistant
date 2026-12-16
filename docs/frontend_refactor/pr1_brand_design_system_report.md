# PR-1 品牌与设计系统

2026-12-14 · feature/intent-recognition-refactor · 120606a9c5d66b13998dc81eecf7ae788bf3849d。以 PR-0 四份清单和当前源码为准。W 指 src/interface/web，C 指 W/app/components，K 指 src/khoj。行号以阶段副本为准。

## 实现与边界

将个人科研工作空间的展示名集中至 W/app/common/brand.ts:3–41。pageMetadata 为七页提供标题、描述、关键词与图标。W/app/layout.tsx 的 head 直接输出相对站点根的 og:image，避免静态导出推断 localhost。未配置公开域名，抓取器若要求绝对路径需在确认部署地址后复核。动态会话标题和分享 slug 保留，AgentCard 仅改 pushState 的标题参数。

C/logo/BrandMark.tsx:9 使用无 ID 的四节点网络、currentColor、装饰模式和可访问名称。C/logo/khojLogo.tsx:3–9 沿用 className 与两个导出接口，9 处字标、3 处单标，三个功能图标保留。打印使用黑色。W/public/assets/brand 有独立 SVG、七档 ICO、PNG、1200×630 品牌图和留安全边距的 maskable 图。Manifest 路径、id、启动与显示配置未动，旧截图撤下，原件保留。登录移除仅用于 GIF 的轮播及其局部状态，Google、邮件、OTP、条款和隐私入口保留。旧模板沿用脚本、CSP、版本变量、导航和表单。

AgentAdapters 默认值见 K/database/adapters/__init__.py:675–676。只有原始 slug 为 khoj 且 name 为 Khoj 才映射，首页显式默认选项也使用品牌。ChatHistory 的隐藏名称遮罩不变。ChatSidebar 使用导入别名 isBrandAgent，原编辑状态不动。K/routers/api_chat.py:532–543 未返回 Agent slug，历史筛选保留原名。未改 persona、by、模型自述或用户数据。

## 主题

W/app/globals.css 两套 HSL 分量按 RGB 转 HSL 后保留两位，移除深色 popover 重复声明，显式指定深色主色。品牌强调色用于 ring。border-color 单独包装 hsl，radius 仍为 0.5rem，字体和 Tailwind safelist 保留。下表新值以 HEX 表示，旧值为 PR-0 分量。

|Token|新浅|新深|原浅 / 深|
|---|---|---|---|
|background|#F7F8FA|#111827|0 0% 100% / 0 0% 14%|
|foreground|#1F2937|#E5E7EB|224 71.4% 4.1% / 210 20% 98%|
|card-foreground|#1F2937|#E5E7EB|224 71.4% 4.1% / 210 20% 98%|
|popover-foreground|#1F2937|#E5E7EB|224 71.4% 4.1% / 60 9.1% 97.8%|
|secondary-foreground|#1F2937|#E5E7EB|220.9 39.3% 11% / 210 20% 98%|
|sidebar-foreground|#1F2937|#E5E7EB|240 5.3% 26.1% / 240 4.8% 95.9%|
|card|#FFFFFF|#1F2937|0 0% 100% / 0 0% 14%|
|popover|#FFFFFF|#1F2937|0 0% 100% / 20 14.3% 4.1%|
|frosted-background-color|#FFFFFF|#1F2937|20 13% 95% / 继承|
|primary|#24476A|#93B4D8|24.6 95% 53.1% / 继承|
|accent-foreground|#24476A|#93B4D8|220.9 39.3% 11% / 210 20% 98%|
|sidebar-primary|#24476A|#93B4D8|240 5.9% 10% / 224.3 76.3% 48%|
|sidebar-accent-foreground|#24476A|#93B4D8|240 5.9% 10% / 240 4.8% 95.9%|
|primary-foreground|#FFFFFF|#111827|60 9.1% 97.8% / 继承|
|destructive-foreground|#FFFFFF|#111827|210 20% 98% / 210 20% 98%|
|sidebar-primary-foreground|#FFFFFF|#111827|0 0% 98% / 0 0% 100%|
|sidebar-background|#F3F5F8|#172033|0 0% 98% / 240 5.9% 10%|
|accent|#E1EBF5|#293D55|220 14.3% 95.9% / 0 0% 9%|
|sidebar-accent|#E1EBF5|#293D55|240 4.8% 95.9% / 240 3.7% 15.9%|
|secondary|#F3F5F8|#1F2937|220 14.3% 95.9% / 0 0% 9%|
|muted|#F3F5F8|#1F2937|220 14.3% 95.9% / 0 0% 9%|
|muted-foreground|#526278|#B1BDCE|220 8.9% 46.1% / 217.9 10.6% 64.9%|
|destructive|#B91C1C|#FCA5A5|0 84.2% 60.2% / 0 62.8% 30.6%|
|border|#E2E8F0|#374151|220 13% 91% / 0 0% 9%|
|input|#E2E8F0|#374151|220 13% 91% / 0 0% 9%|
|sidebar-border|#E2E8F0|#374151|220 13% 91% / 240 3.7% 15.9%|
|ring|#527CA5|#7EA6CF|24.6 95% 53.1% / 20.5 90.2% 48.2%|
|sidebar-ring|#527CA5|#7EA6CF|217.2 91.2% 59.8% / 217.2 91.2% 59.8%|
|success|#15803D|#86EFAC|新增|

按 sRGB 相对亮度计算浅、深对比度（依次），辅助色为满足选中态对比度做了调整。按钮沿用 hover、focus-visible 和 disabled 规则，加载保留旋转，未实测透明度叠加和键盘交互。

```text
foreground background [13.81, 14.33]
muted-foreground accent [5.15, 5.83]
primary primary-foreground [9.61, 8.25]
primary background [9.05, 8.25]
sidebar-accent-foreground sidebar-accent [7.97, 5.16]
destructive destructive-foreground [6.47, 9.35]
ring background [4.13, 6.96]
```

## 品牌引用处理

|编号|原位置（PR-0）|处理状态|实际修改|保留原因|验证方式|
|---|---|---|---|---|---|
|B01|W/app/layout.tsx 8–44|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B02|W/app/agents/layout.tsx 5–29|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B03|W/app/automations/layout.tsx 7–31|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B04|W/app/chat/layout.tsx 6–30|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B05|W/app/search/layout.tsx 6–24|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B06|W/app/settings/layout.tsx 7–29|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B07|W/app/share/chat/layout.tsx 5–29|REPLACED|共享 pageMetadata 和本地图标|—|导出 HTML|
|B08|W/app/page.tsx 577、584|REPLACED|兼容字标或图标、更新默认标题|—|JSX 调用|
|B09|W/app/agents/page.tsx 287|REPLACED|兼容字标或图标|—|JSX 调用|
|B10|W/app/automations/page.tsx 1064|REPLACED|兼容字标或图标|—|JSX 调用|
|B11|W/app/chat/page.tsx 201、591、623–625|REPLACED|兼容字标或图标、更新默认标题|—|JSX 调用|
|B12|W/app/search/page.tsx 782|REPLACED|兼容字标或图标|—|JSX 调用|
|B13|W/app/settings/page.tsx 823|REPLACED|兼容字标或图标|—|JSX 调用|
|B14|W/app/share/chat/page.tsx 157、247|REPLACED|兼容字标或图标、更新默认标题|—|JSX 调用|
|B15|C/appSidebar/appSidebar.tsx 114–125|REPLACED|兼容字标或图标|—|JSX 调用|
|B16|C/loading/loading.tsx 15–46|REPLACED|兼容字标或图标、更新副标题|—|JSX 调用|
|B17|C/loginPrompt/loginPopup.tsx 31–39|REPLACED|登录标题与本地标志，移除演示轮播|—|源码差异|
|B18|C/loginPrompt/loginPrompt.tsx 265|REPLACED|登录标题与本地标志，移除演示轮播|—|源码差异|
|B19|C/loginPrompt/loginPrompt.tsx 380–404|REPLACED|登录标题与本地标志，移除演示轮播|—|源码差异|
|B20|C/loginPrompt/loginPrompt.tsx 513–514|RETAINED|未改 Terms、Privacy|法律入口|路径及引用核对|
|B21|C/navMenu/navMenu.tsx 64–79|RETAINED|未改 Docs、Releases、Teams|帮助及上游服务|路径及引用核对|
|B22|C/deprecationBanner.tsx 8–38|RETAINED|未改 Khoj Cloud 停用及导出提醒|运营和数据导出|路径及引用核对|
|B23|W/app/page.tsx 139、251、460、479–485|REPLACED|默认身份双字段判断，名称及图标按展示映射|原 slug 用于选择|纯函数断言及 JSX|
|B24|C/chatHistory/chatHistory.tsx 497–511、724–733|REPLACED|默认身份双字段判断，名称及图标按展示映射|隐藏分支沿用原遮罩，避免暴露名称|纯函数断言及 JSX|
|B25|C/chatHistory/chatHistory.tsx 565–568|REPLACED|打印图标与标题兜底|—|源码差异|
|B26|C/profileCard/profileCard.tsx 43|REPLACED|中性描述及文字色|—|源码差异|
|B27|C/chatInputArea/chatInputArea.tsx 186、325|REPLACED|登录提示|真实支持、来源及外部链接保留|源码差异|
|B28|C/agentCard/agentCard.tsx 243、344|REPLACED|pushState 标题|—|源码差异|
|B29|W/app/search/page.tsx 381、914–918|REPLACED|知识库提示和链接颜色|真实支持、来源及外部链接保留|源码差异|
|B30|W/app/automations/page.tsx 558、841|REPLACED|任务提示|真实支持、来源及外部链接保留|源码差异|
|B31|W/app/settings/page.tsx 251–256|REPLACED|兼容客户端介绍|真实支持、来源及外部链接保留|源码差异|
|B32|W/app/settings/page.tsx 299、310、1082|REPLACED|账户和集成提示|—|源码差异|
|B33|W/app/settings/page.tsx 390、414、440、480–481、513、655、760、799–806|REPLACED|断开提示|真实支持、来源及外部链接保留|源码差异|
|B34|W/app/settings/page.tsx 605|RETAINED|未改 khoj-conversations.zip|导出兼容性|路径及引用核对|
|B35|W/app/settings/page.tsx 728–729、848|REPLACED|记忆与称呼提示|—|源码差异|
|B36|W/app/settings/page.tsx 885–892、968|RETAINED|未改 Khoj Futurist、价格与订阅 URL|真实套餐和权益|路径及引用核对|
|B37|W/app/common/utils.ts 22–40|RETAINED|未改 ASCII 欢迎、源码与手册|上游源码入口|路径及引用核对|
|B38|K/interface/web/home/index.html 6–13、45–54|REPLACED|标题、图标、描述|真实支持、来源及外部链接保留|源码差异|
|B39|K/interface/web/home/index.html 19–31|RETAINED|未改 云服务停用通知|与 React 通知一致|路径及引用核对|
|B40|K/interface/web/home/index.html 61–65|REPLACED|本地品牌图|—|源码差异|
|B41|K/interface/web/home/index.html 296–353|RETAINED|未改 Khoj 平台下载、插件|真实客户端名称|路径及引用核对|
|B42|K/interface/web/home/index.html 402–434|REPLACED|明确上游来源|真实支持、来源及外部链接保留|源码差异|
|B43|K/interface/web/base_config.html 6–7|REPLACED|本地图标和标题|—|源码差异|
|B44|K/interface/web/utils.html 3–4、40–41|REPLACED|本地 SVG|真实支持、来源及外部链接保留|源码差异|
|B45|K/interface/web/content_source_github_input.html 9|RETAINED|未改 官方集成帮助|官方集成文档|路径及引用核对|
|B46|K/interface/web/error.html 6–7、32–36、132–145|REPLACED|本地图标、颜色及标题|真实支持、来源及外部链接保留|源码差异|
|B47|K/app/settings.py 259–274|DEFERRED|未改 Khoj Admin Panel 和深浅图标|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B48|K/interface/email/magic_link.html 7–34|DEFERRED|未改 欢迎、登录码、团队签名和 Logo|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B49|K/interface/email/welcome.html 7–77|DEFERRED|未改 欢迎、产品及社区链接|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B50|K/interface/email/feedback.html 4–20|DEFERRED|未改 标题、Logo、Khoj's Response|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B51|K/processor/conversation/prompts.py 7–16、32–40、86|DEFERRED|未改 默认身份、自述与无笔记提示|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B52|K/routers/helpers.py 189、2152、2202、2381|DEFERRED|未改 配置错误、订阅设置链接|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B53|K/configure.py 129–136|DEFERRED|未改 支持邮箱、GitHub、Discord|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B54|K/interface/email/task.html 6–24|DEFERRED|未改 Khoj AI、Logo、任务与反馈链接|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B55|K/routers/email.py 45–47、64–66、103–104、130|DEFERRED|未改 品牌主题与默认发件来源|后台、邮件或运行时逻辑超出范围|路径及引用核对|
|B56|C/allConversations/allConversations.tsx 749–761、788|RETAINED|未改 agent_name、灯泡及橙色兜底|无 Agent slug，筛选需真实字段|路径及引用核对|
|B57|W/public/khoj.webmanifest 2–12|REPLACED|名称、安装图标、主题，撤下旧截图|安装 id 及行为兼容|JSON 和图片头|
|B58|K/interface/web/home/index.html 161–185、363–395|RETAINED|未改 Powered by、Pricing 和套餐|第三方标识及实际套餐|路径及引用核对|

## 资产处理

REPLACED 对图片表示迁移使用处或撤下截图，不删除兼容文件。

|编号|原位置（PR-0）|处理状态|实际修改|保留原因|验证方式|
|---|---|---|---|---|---|
|S01|src/interface/web/public/agents.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S02|src/interface/web/public/assets/icons/khoj_lantern.ico|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S03|src/interface/web/public/assets/icons/khoj_lantern.svg|RETAINED|原件不动|Admin 共享|引用检查|
|S04|src/interface/web/public/assets/icons/khoj_lantern_1200x1200.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S05|src/interface/web/public/assets/icons/khoj_lantern_128x128.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S06|src/interface/web/public/assets/icons/khoj_lantern_128x128_dark.png|RETAINED|原件不动|Admin 共享|引用检查|
|S07|src/interface/web/public/assets/icons/khoj_lantern_256x256.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S08|src/interface/web/public/assets/icons/khoj_lantern_512x512.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S09|src/interface/web/public/assets/icons/khoj_lantern_logomarktype_1200x630.png|RETAINED|原件不动|外部消费未明|引用检查|
|S10|src/interface/web/public/assets/samples/desktop-browse-draw-sample.png|REPLACED|撤下 Manifest 引用|保留原件，兼容旧使用者|源码及收集|
|S11|src/interface/web/public/assets/samples/desktop-plain-chat-sample.png|RETAINED|原件不动|外部消费未明|引用检查|
|S12|src/interface/web/public/assets/samples/desktop-remember-plan-sample.png|REPLACED|撤下 Manifest 引用|保留原件，兼容旧使用者|源码及收集|
|S13|src/interface/web/public/assets/samples/phone-browse-draw-sample.png|REPLACED|撤下 Manifest 引用|保留原件，兼容旧使用者|源码及收集|
|S14|src/interface/web/public/assets/samples/phone-plain-chat-sample.png|RETAINED|原件不动|外部消费未明|引用检查|
|S15|src/interface/web/public/assets/samples/phone-remember-plan-sample.png|REPLACED|撤下 Manifest 引用|保留原件，兼容旧使用者|源码及收集|
|S16|src/interface/web/public/automation.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S17|src/interface/web/public/chat.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S18|src/interface/web/public/close.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S19|src/interface/web/public/copy-button-success.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S20|src/interface/web/public/copy-button.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S21|src/interface/web/public/khoj.webmanifest|REPLACED|更新显示字段和图标|保留身份|JSON 及收集|
|S22|src/interface/web/public/logo.svg|RETAINED|原件不动|外部消费未明|引用检查|
|S23|src/interface/web/public/send.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S24|src/interface/web/public/share.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S25|src/interface/web/public/thumbs-down.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S26|src/interface/web/public/thumbs-up.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S27|src/khoj/interface/web/assets/icons/agents.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S28|src/khoj/interface/web/assets/icons/automation.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S29|src/khoj/interface/web/assets/icons/chat.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S30|src/khoj/interface/web/assets/icons/github.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S31|src/khoj/interface/web/assets/icons/khoj-logo-sideways-200.png|RETAINED|原件不动|外部消费未明|引用检查|
|S32|src/khoj/interface/web/assets/icons/khoj-logo-sideways-500.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S33|src/khoj/interface/web/assets/icons/khoj-logo-sideways.svg|RETAINED|原件不动|外部消费未明|引用检查|
|S34|src/khoj/interface/web/assets/icons/khoj.svg|RETAINED|原件不动|外部消费未明|引用检查|
|S35|src/khoj/interface/web/assets/icons/logotype.svg|RETAINED|原件不动|外部消费未明|引用检查|
|S36|src/khoj/interface/web/assets/icons/search.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S37|src/khoj/interface/web/assets/icons/sync.svg|RETAINED|原件不动|功能图标及署名|引用检查|
|S38|src/khoj/interface/web/home/favicon.png|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|
|S39|src/khoj/interface/web/home/khoj_app_hero_image.avif|REPLACED|引用迁至 assets/brand|保留原件，兼容旧使用者|源码及收集|

## 阶段文件

以下为相对初始工作树的清单，brand.ts、BrandMark.tsx 与 assets/brand 下九项为新增，另新增本报告。

```text
src/interface/web/app/agents/layout.tsx
src/interface/web/app/agents/page.tsx
src/interface/web/app/automations/layout.tsx
src/interface/web/app/automations/page.tsx
src/interface/web/app/chat/layout.tsx
src/interface/web/app/chat/page.tsx
src/interface/web/app/components/agentCard/agentCard.tsx
src/interface/web/app/components/allConversations/allConversations.tsx
src/interface/web/app/components/appSidebar/appSidebar.tsx
src/interface/web/app/components/chatHistory/chatHistory.tsx
src/interface/web/app/components/chatInputArea/chatInputArea.tsx
src/interface/web/app/components/chatSidebar/chatSidebar.tsx
src/interface/web/app/components/loading/loading.tsx
src/interface/web/app/components/loginPrompt/loginPopup.tsx
src/interface/web/app/components/loginPrompt/loginPrompt.tsx
src/interface/web/app/components/logo/khojLogo.tsx
src/interface/web/app/components/profileCard/profileCard.tsx
src/interface/web/app/globals-print.css
src/interface/web/app/globals.css
src/interface/web/app/layout.tsx
src/interface/web/app/page.tsx
src/interface/web/app/search/layout.tsx
src/interface/web/app/search/page.tsx
src/interface/web/app/settings/layout.tsx
src/interface/web/app/settings/page.tsx
src/interface/web/app/share/chat/layout.tsx
src/interface/web/app/share/chat/page.tsx
src/interface/web/public/khoj.webmanifest
src/interface/web/tailwind.config.ts
src/khoj/interface/web/base_config.html
src/khoj/interface/web/error.html
src/khoj/interface/web/home/css/styles.css
src/khoj/interface/web/home/index.html
src/khoj/interface/web/utils.html
src/interface/web/app/common/brand.ts
src/interface/web/app/components/logo/BrandMark.tsx
src/interface/web/public/assets/brand/favicon.ico
src/interface/web/public/assets/brand/icon-1200.png
src/interface/web/public/assets/brand/icon-128.png
src/interface/web/public/assets/brand/icon-192.png
src/interface/web/public/assets/brand/icon-256.png
src/interface/web/public/assets/brand/icon-512.png
src/interface/web/public/assets/brand/logo.svg
src/interface/web/public/assets/brand/maskable.png
src/interface/web/public/assets/brand/og-image.png
```

## 验收

PASS 独立 tsc、lint（213 条，少一条 img）、获准联网的生产构建、静态导出（231 文件，16,257,856 字节）、隔离 collectstatic（402 文件）、七页 HTML 资源和图片头、五组冻结对象别名断言、SHA-256 保护清单。初次类型检查的命名冲突已修复，曾与构建并发发生 .next/types 消失，分开复测通过。沙箱 webpack 失败，原配置联网复测成功。

BLOCKED 浏览器、打印预览、社交抓取、安装和真实业务。仅展示实现和静态门槛通过，可继续低风险 PR-2。保留 AGPL-3.0-or-later、LICENSE、Palash Jain 等图标署名、Highlight.js 主题来源和上游源码入口。发布前核实修改版对应源码入口、服务条款主体及云停用通知，未虚构地址。

### 综合阶段补验

在 Windows 侧找到 Edge 后，使用保存的独立 PR-1 构建和模拟身份补验[桌面首页](pr1_screenshots/1-desktop.png)，标题和品牌显示 PASS。另用 HEAD 访客模板对照原有报错。其他截图基于 PR-2，详见[综合报告](pr1_pr2_regression_report.md)。
