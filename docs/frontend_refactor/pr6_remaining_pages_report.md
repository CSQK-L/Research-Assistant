# PR-6 剩余页面与组件

2026-12-14 至 15 日，feature/intent-recognition-refactor，120606a9c5d66b13998dc81eecf7ae788bf3849d。基准为 PR-6.0 准入后的 app。以下路径相对 src/interface/web/app。展示层共 8 个文件。另见[前置修复](pr6_preflight_fix_report.md)、[测试记录](pr6_regression_report.md)和[问题表](frontend_known_issues.md)。

## 设置

[桌面模型区](pr6_screenshots/after/settings-models.png) · [记忆编辑](pr6_screenshots/after/settings-memory.png) · [账户](pr6_screenshots/after/settings-account.png) · [移动](pr6_screenshots/after/settings-mobile.png)

settings/page.tsx 的 SettingsView、settings/settings.module.css 保留 SidebarProvider、AppSidebar、WorkspaceShell 和 Suspense。内容上限 76rem，容器达到 58rem 才分出 12.5rem 的粘性导航。窄屏换行，卡片按实际空间排列。#profile、#sources、#models、#clients、#account 和 #memory 都在同一页，保留 content、computer、notion、github、subscription 原锚点及隐藏条件。匿名模式隐藏 API 导航。账户区仍包含记忆管理，订阅仍依附原条件。

DropdownComponent 仍按 option.id 和 tier 判权。模型失败后选择值不回退的问题见 I07。文件清理、Notion 连接及断开、GitHub 隐藏卡片没有新增权限。保留 UserMemory、enable-memory 服务端禁用判断、以 memory.id 为 key 的编辑和删除，PUT 仍传 raw 和 memory_id。手机号、验证、改名、Token 显隐及复制、订阅操作、导出进度、账户确认框仍走原函数。API 表格按内容换行，删除入口以 destructive 样式区分。实际持久化未验证。

## 自动化

[列表](pr6_screenshots/after/automations-list.png) · [表单](pr6_screenshots/after/automation-form.png) · [移动抽屉](pr6_screenshots/after/mobile-form.png)

automations/page.tsx 与 automations/automations.module.css 中，个人卡片和现有模板沿用 AutomationsCard。任务标题可换行，菜单有 Task actions 名称，说明局部滚动，频率和时间保留文字。空列表保留 Create Automation 和模板。Dialog 与 Drawer 最高 92dvh。保留 SharedAutomationCard 预填、EditCard 表单、convertFrequencyToCron、城市和时区来源、按 ID 触发及删除。没有添加调度状态或推断任务成功。个人任务没有独立的删除确认步骤，失败隐藏问题仍在。

## 登录与分享

[登录](pr6_screenshots/after/login-dialog.png) · [公开对话](pr6_screenshots/after/shared-chat.png) · [移动公开对话](pr6_screenshots/after/shared-chat-mobile.png) · [打印媒体](pr6_screenshots/after/print-preview.png)

components/loginPrompt/loginPrompt.tsx 与 loginPopup.tsx 统一弹窗、抽屉、Logo 和表单宽度。Google 按钮内部图形由嵌套 button 改作非交互 div，外层回调及禁用条件不变。补上移动标题、邮箱、验证码和返回按钮名称。EmailSignInContext、GoogleSignIn、法律链接和认证跳转保留。首页、Agents、Automations、侧栏及分享使用者共享原认证条件。未新增认证方式。

share/chat/page.tsx 与 share/chat/sharedChat.module.css 采用 880px 阅读栏、公开标记、原题名及 owner 操作。初次移动截图发现固定历史高度挤出页头，改用剩余高度，最终 18 次测量 header.top 均为 0。仍由 ChatHistory 和 ChatMessage 渲染，保留公开 slug、fork、打印、PR-4 的文件链接降级和来源作用域。没有把公开文件名送回私有知识库。

## 一致性检查

沿用 BRAND、BrandMark、语义色、WorkspaceHeader、InlineLoading、Loading、Toast、Popover、Dialog 与 Sheet。局部调整任务加载提示、共享内容不可用提示和表单错误颜色。原本缺少 Toaster 的 Agents 仅在准入阶段补挂载。未替换全站公共组件，未修改后端访客模板、主题 Hook、共用侧栏或 PR-4 适配器。完整读屏、正常外链条件的访客页及真机测试没有完成。新增脚本和说明见 [tests/regression](../../src/interface/web/tests/regression/README.md)，本阶段未添加依赖。
