# PR-0 前后端 API 与数据契约

审查日期 2026-12-13（Asia/Shanghai） · 分支 `feature/intent-recognition-refactor` · HEAD `120606a9c5d66b13998dc81eecf7ae788bf3849d`

证据来自本地工作树（含未跟踪的意图原型）与本轮隔离检查。**源码确认**为默认标记，**运行确认**限于实际执行的步骤，**合理推断**标示可能影响，**待确认**表示缺少运行证据。建议均未实施。路径从仓库根开始，`W/` 代表 `src/interface/web/`，`K/` 代表 `src/khoj/`，`C/` 代表 `src/interface/web/app/components/`。行号按当前工作树。

**结论**　已定位 68 个 Web 调用契约（67 个 HTTP 方法与路径组合，1 个 WS，合计 50 个不同路径模板）。聊天由 WebSocket 驱动，已有按消息展示的来源数据。可实现侧面板，但文档搜索分数、模型证据和记忆命中均不可从现有聊天引用直接还原。

## 调用边界与统计

审查 W/app、components、hooks、lib 和 K/interface/web 中的 fetch、SWR、动态字符串、表单、WebSocket、EventSource、XMLHttpRequest、axios、API 及认证链接，沿 Hook 与回调核对 `K/configure.py:331–356` 的挂载及路由装饰器、处理函数。下表每个方法和规范化后端路径一行，复用、查询参数、相同模板的参数值不再计数。包含旧 GitHub 模板两项、条件挂载、退出链接。排除纯后端接口、孤立 Hook、OAuth 回调、外站、页面和静态资源。**待确认** 浏览器实际触发次数和各环境启用项。

- `W/app/common/auth.ts:15–31,93–112` 以 SWR、window.fetch 取 JSON，组件还有本地 fetcher；未发现统一 Axios 拦截器、Web Chat 的 EventSource 或自设 Bearer。相对 URL 用浏览器同源凭证。`K/configure.py:98–175,406` 读取 session 用户及可选 Bearer，授予 authenticated/premium。表中“需”是 requires，不能替代对象权限校验；“无显式”也可能按身份过滤。认证路由仅非匿名挂载，订阅与电话依赖 billing、Twilio。GitHub 模板另取 CSRF Cookie 发 X-CSRFToken。
- 开发 rewrites 见 `W/next.config.mjs:3–22`，生产同源。`W/app/common/utils.ts:13–18,44–50` 只用 `/api/ip` 作 SWR key，实际访问 `https://ipapi.co/json`。`W/app/common/auth.ts:106` 定义 GET `/api/model/chat/options`（`K/routers/api_model.py:22`），未见 useChatModelOptions 被调用，实际 ModelSelector 读 detailed 配置。`LoginPrompt:76–104` 拼 Google 授权 URL，redirect_uri 来自 metadata，回调 `K/routers/auth.py:222–306`；Notion 回调 `K/routers/notion.py:33`。另有图片 blob、Google 身份脚本和来源 favicon 请求，不计业务 API。
- 后端位置均相对 `K/routers/`，数字为装饰器起行。调用位置的数字为行号。Home、Chat、Share、Search、Agents、Set、Auto 分别为 `W/app/` 下根、chat、share/chat、search、agents、settings、automations 的 page.tsx。Auth、CF 为 `W/app/common/auth.ts`、`chatFunctions.ts`。GH 为 `K/interface/web/content_source_github_input.html`。
- Side、All、History、Msg、Input、CS、Card、Footer、Login 分别为 C 下 appSidebar、allConversations、chatHistory、chatMessage、chatInputArea、chatSidebar、agentCard、navMenu、loginPrompt 目录的同名 .tsx。File 为 `C/chatMessage/useFileContent.ts`。P 为路径，J 为 JSON，M 为 FormData，其余为 query，? 表示可选，— 表示无专用参数，省略部分通用 `client=web`。响应列按成功路径概括，字段名保留原大小写。

## 映射表与保护清单

|编号|接口路径|方法|调用位置|后端文件、行、符号|请求参数|响应|认证|用途|风险|
|---|---|---|---|---|---|---|---|---|---|
|A01|`/api/chat/ws`|WS|Chat496|api_chat.py:1484 chat_ws|q包|分隔流及控制帧|需|对话|高|
|A02|`/api/chat/sessions`|GET|All936|api_chat.py:505 chat_sessions|recent?|Session[]|需|会话列表|高|
|A03|`/api/chat/sessions`|POST|CF266、Side39、Card123|api_chat.py:556 create_chat_session|agent_slug?|{conversation_id}|需|建会话|高|
|A04|`/api/chat/history`|GET|History413|api_chat.py:236 chat_history|conversation_id,n|{status,response:历史}|需|分页|高|
|A05|`/api/chat/history`|DELETE|All157|api_chat.py:379 clear_chat_history|conversation_id|{status,message}|需|清会话|高|
|A06|`/api/chat/title`|PATCH|All121|api_chat.py:607 set_conversation_title|conversation_id,title|{status,success}|需|改名|高|
|A07|`/api/chat/title`|POST|CF345|api_chat.py:637 generate_chat_title|conversation_id|{status,title}|需|自动标题|高|
|A08|`/api/chat/conversation/message`|DELETE|Chat555、Msg916|api_chat.py:662 delete_message|J{conversation_id,turn_id}|{status}或404|需|删轮、重试|高|
|A09|`/api/chat/options`|GET|Home549、Chat414、Share174|api_chat.py:586 chat_options|—|命令→说明|无显式|工具菜单|中|
|A10|`/api/chat/conversation/file-filters/{conversation_id}`|GET|All191|api_chat.py:131 get_file_filter|P:conversation_id|文件名数组|需|过滤|高|
|A11|`/api/chat/conversation/file-filters/bulk`|POST|CF241|api_chat.py:156 add_files_filter|J{conversation_id,filenames[]}|文件名数组|需|加过滤|高|
|A12|`/api/chat/conversation/file-filters/bulk`|DELETE|CF241|api_chat.py:147 remove_files_filter|同上|文件名数组|需|减过滤|高|
|A13|`/api/chat/share`|POST|All138|api_chat.py:442 duplicate_chat_history_public_conversation|conversation_id|{status,url}|需|公开副本|高|
|A14|`/api/chat/share/history`|GET|History415|api_chat.py:301 get_shared_chat|public_conversation_slug,n|{status,response:历史}|无显式|读分享|高|
|A15|`/api/chat/share/fork`|POST|Share202|api_chat.py:401 fork_public_conversation|public_conversation_slug|{status,next_url,conversation_id}|需|fork|高|
|A16|`/api/chat/share`|DELETE|Share47|api_chat.py:478 delete_public_conversation|public_conversation_slug|301跳转|需|取消分享|高|
|A17|`/api/chat/feedback`|POST|Msg215|api_chat.py:191 sendfeedback|J{uquery,kquery,sentiment}|空值|需|反馈|中|
|A18|`/api/chat/speech`|POST|Msg891|api_chat.py:198 text_to_speech|text|audio/mpeg|需|朗读|中|
|A19|`/api/chat/stats`|GET|Set568|api_chat.py:108 chat_stats|—|{num_conversations}|需|导出计数|中|
|A20|`/api/chat/export`|GET|Set586|api_chat.py:117 export_conversation|offset,limit=10|会话数组|需|分批导出|高|
|A21|`/api/search`|GET|Search661|api.py:48 search|q，另支持n,t,r,max_distance,dedupe,mode|SearchResponse[]或503|需|搜索|高|
|A22|`/api/content/{content_source}`|GET|Search591、All189、Agents185|api_content.py:409 get_content_source|P:computer|文件名数组|需|来源清单|中|
|A23|`/api/content/files`|GET|Search680|api_content.py:308 get_all_files|page，可选truncated|{files,num_pages}|需|文件分页|高|
|A24|`/api/content/file`|GET|Search707、File23|api_content.py:346 get_file_object|file_name|含raw_text的对象|需|全文|高|
|A25|`/api/content/file`|DELETE|Search750|api_content.py:235 delete_content_files|filename|{status}|需|删除文件|高|
|A26|`/api/content`|PATCH|CF461、Set744|api_content.py:97 patch_content|M:files[]或t=notion|逗号连接的文件名文本|需|索引、同步|高|
|A27|`/api/content/convert`|POST|Input310|api_content.py:465 convert_documents|M:files[]|FileAttachment[]|需|聊天转文本|高|
|A28|`/api/content/notion`|POST|Set630|api_content.py:201 set_content_notion|J{token}|{status}|需|Notion|高|
|A29|`/api/content/source/{content_source}`|DELETE|Set767|api_content.py:428 delete_content_source|P:source|{status}|需|断开来源|高|
|A30|`/api/content/github`|POST|GH160|api_content.py:171 set_content_github|J{pat_token,repos}|{status}|需|保存GitHub|高|
|A31|`/api/update`|GET|GH185|api.py:87 update|t=github，force?|{status,message}|需|重载索引|高|
|A32|`/api/transcribe`|POST|Input348、Input374|api.py:115 transcribe|M:file音频|{text}或错误|需|转录|高|
|A33|`/api/agents`|GET|Home215、Agents42|api_agents.py:52 all_agents|—|Agent[]|无显式|可见列表|中|
|A34|`/api/agents/{agent_slug}`|GET|Agents232|api_agents.py:193 get_agent|P:agent_slug|Agent|无显式|深链|中|
|A35|`/api/agents/options`|GET|Agents190、CS327|api_agents.py:163 get_agent_configuration_options|—|{input_tools,output_modes}|无显式|选项|中|
|A36|`/api/agents/conversation`|GET|CS334|api_agents.py:106 get_agent_by_conversation|conversation_id|会话Agent信息|需|当前配置|高|
|A37|`/api/agents`|POST|Agents95、Card258、CS142|api_agents.py:366 create_agent|J:ModifyAgentBody|Agent数据|需|创建|高|
|A38|`/api/agents`|PATCH|Card258|api_agents.py:435 update_agent|J:ModifyAgentBody含slug|Agent数据|需|编辑|高|
|A39|`/api/agents/{agent_slug}`|DELETE|Card395|api_agents.py:231 delete_agent|P:agent_slug|{message}|需|删除|高|
|A40|`/api/agents/hidden`|POST|CS463|api_agents.py:303 create_hidden_agent|conversation_id及J:ModifyHiddenAgentBody|隐藏Agent|需|绑定会话|高|
|A41|`/api/agents/hidden`|PATCH|CS462|api_agents.py:254 update_hidden_agent|J:ModifyHiddenAgentBody含slug|隐藏Agent数据|需|改会话配置|高|
|A42|`/api/automation`|GET|Auto78|api_automation.py:25 get_automations|—|任务数组|需|列表|中|
|A43|`/api/automation`|POST|Auto518|api_automation.py:51 post_automation|q,crontime,subject?,位置|任务对象或错误文本|需|创建|高|
|A44|`/api/automation`|PUT|Auto518|api_automation.py:149 edit_job|automation_id,q,subject,crontime,位置|任务对象或错误文本|需|更新|高|
|A45|`/api/automation`|DELETE|Auto241|api_automation.py:37 delete_automation|automation_id|任务对象或204|需|删除|高|
|A46|`/api/automation/trigger`|POST|Auto249|api_automation.py:124 trigger_manual_job|automation_id|文本|需|手动执行|高|
|A47|`/api/v1/user`|GET|Auth22|api.py:255 user_info|—|UserProfile|需|当前身份|高|
|A48|`/api/settings`|GET|Auth94|api.py:182 get_settings|detailed:boolean|UserConfig|需|配置|高|
|A49|`/api/user/name`|PATCH|Set489|api.py:193 set_user_name|name|{status}|需|改名|中|
|A50|`/api/user/memory`|PATCH|Set720|api.py:225 set_user_memory_enabled|enable_memory:boolean|{status,enable_memory}|需|记忆总开关|高|
|A51|`/api/memories`|GET|Set663|api_memories.py:18 get_memories|—|{id,raw,created_at}[]|需|我的记忆|高|
|A52|`/api/memories/{memory_id}`|PUT|Set696|api_memories.py:71 update_memory|P:memory_id及J{raw,memory_id}|{id,raw}|需|改记忆|高|
|A53|`/api/memories/{memory_id}`|DELETE|Set679|api_memories.py:43 delete_memory|P:memory_id|204|需|删记忆|高|
|A54|`/api/model/chat`|POST|Set541、Set1173|api_model.py:59 update_chat_model|id|{status}|需|聊天模型|高|
|A55|`/api/model/paint`|POST|Set541、Set1207|api_model.py:130 update_paint_model|id|{status}|需|绘图模型|高|
|A56|`/api/model/voice`|POST|Set541、Set1241|api_model.py:95 update_voice_model|id|202及status|需|语音模型|高|
|A57|`/api/phone`|POST|Set377|api_phone.py:16 update_phone_number|phone_number|{status}|需|发验证码|高|
|A58|`/api/phone/verify`|POST|Set397|api_phone.py:62 verify_mobile_otp|code|{status}|需|核验|高|
|A59|`/api/phone`|DELETE|Set421|api_phone.py:42 delete_phone_number|—|{status}|需|解绑|高|
|A60|`/api/subscription`|PATCH|Set447|api_subscription.py:123 update_subscription|operation=cancel或resubscribe|{success,message?}|需|订阅|高|
|A61|`/api/self`|DELETE|Set1413|api.py:40 delete_self|—|{status}|需|注销账号|高|
|A62|`/auth/oauth/metadata`|GET|Login51|auth.py:315 oauth_metadata|—|google配置|无显式|OAuth入口|高|
|A63|`/auth/magic`|POST|Login221|auth.py:88 login_magic_link|J{email}|200空|无显式|申请邮件码|高|
|A64|`/auth/magic`|GET|Login181|auth.py:123 sign_in_with_magic_link|email,code|跳转或401/403/429|无显式|验证码|高|
|A65|`/auth/token`|POST|Set172|auth.py:148 generate_token|token_name?|{token,name}|需|发令牌|高|
|A66|`/auth/token`|GET|Set210|auth.py:162 get_tokens|—|令牌列表|需|查看|高|
|A67|`/auth/token`|DELETE|Set199|auth.py:170 delete_token|token|空值，见 K/database/adapters/__init__.py:176–178|需|撤销|高|
|A68|`/auth/logout`|GET|Footer167|auth.py:309 logout|—|跳转/|无显式|退出|高|

### 除聊天流以外的兼容约束

各行“高”均应在对应 PR 做契约回归。尤其是 A01–A08、A10–A16 的会话与轮次，A21–A32 的文件和检索，A36–A46 的配置与任务写入，以及 A47–A68 的身份、记忆、计费与令牌。前端提交时应保留下列类型差异。

|相关调用|类型与条件|后端证据|
|---|---|---|
|A08、A11–A12、A17|conversation_id、turn_id、uquery、kquery、sentiment 均为字符串，filenames 为字符串数组|K/routers/helpers.py:2026–2038、K/utils/rawconfig.py:45–48|
|A20–A21|offset 为非负整数，limit 为 1–100；q 字符串，n 为 1–1000 默认 5，t 为 SearchType，r、dedupe 为布尔，max_distance 为可选浮点|K/routers/api_chat.py:117–128、K/routers/api.py:48–60|
|GitHub 配置（A30）|repos 每项含字符串 name、owner 与可选 branch|K/utils/rawconfig.py:50–58|
|A54–A56|三个 id 均按查询字符串接收，chat、paint 转整数主键，voice 按 model_id 匹配|K/routers/api_model.py:59–72、95–108、130–143|

1. 会话标识从 sessions 返回的字符串 `conversation_id` 转 URL `conversationId`。Session 含 slug、agent_name/icon/color/is_hidden、created、updated，实际键为 `agent_name`、`agent_icon`、`agent_color`、`agent_is_hidden`。history 返回 response.chat、agent、slug、conversation_id、is_owner，n 正取末尾，负数排除末尾。分享只传 public_conversation_slug；公开副本可有不同 Agent 元数据。改名截去首尾空白并限 200 字。DELETE history 参数在后端可选，UI 必须保留目标 ID。反馈和语音可能触发外部服务。
2. `K/routers/api_content.py:308–343,346–377,465–541,544–627` 文件列表从 page=0，每页 10，默认截取 raw_text 前 1000 字符，含 file_name、updated_at。全文另取 {id,file_name,raw_text}。检索页 `Search680` 使用无前导斜杠的 `api/content/files`，/search/ 可能解析到 /search/api/...。Search707、750 及 All121 拼入未编码文件名或标题，有 &、# 时需测试。`CF281–341,361–475` 建 Blob，多次 append 同名 files，由浏览器生成 boundary。convert 是临时提取，PATCH content 才走索引，另有后端 PUT 强制路径，未计作 Web 调用。`CF461–475` 未先检查 response.ok 就记录文件名，失败后可能显示成功，需比对重新查询结果。
3. `K/routers/api_agents.py:30–50,52–104,106–161,254–365` 的 ModifyAgentBody 使用字符串 name、persona、privacy_level、icon、color、chat_model，另有 files、input_tools、output_modes 字符串数组和可选 slug、is_hidden。隐藏配置用 slug、persona、chat_model、input_tools、output_modes 子集。`CS445–482` 默认会话 POST 隐藏 Agent，已有隐藏配置 PATCH 后刷新，正式 Agent 编辑走独立表单。保留友好模型名和设置接口 id 的区别。模型、私有 Agent、会话所有权由后端判定；不得仅靠前端隐藏。
4. `K/routers/api_automation.py:51–121,149–243` 的 q、subject、crontime、automation_id 和可选 city/region/country/timezone 是字符串查询参数，创建会附加 /automated_task、规范 cron 并创建会话。Auto518–540 对响应读 JSON，但 400 可为文本。不得对真实任务试触发。`K/routers/api_memories.py:18–106` 使用整数 memory_id，PUT 读取 raw，前端额外传 memory_id。更新仅回 id/raw，不保证 created_at；403/404/409 分别需要检查权限、存在性、并发更新。
5. `K/routers/auth.py:88–145,177–219` 邮件流程写 session，保留 OTP 401、403、429 分支，Google POST 回调有 CSRF 校验。`K/routers/helpers.py:2926–2996` 设置含 enable_memory、server_memory_mode、模型选项；`W/app/common/auth.ts:114–124` 的订阅判断不可替代服务端限制。`Set531–551` 根据 tier 预判。API 错误可能是 Forbidden detail、status/error、空 204、重定向或文本，不能统一无条件解析 JSON。凭据、邮件码和用户文件不得写到追踪日志。

## 聊天请求与流

证据：

- 文件：src/interface/web/app/chat/page.tsx
- 符号：Chat、chat、handleTriggeredAbort
- 行号：254–337、348–411、431–537
- 说明：同一 host 选择 ws/wss，路径 `/api/chat/ws?client=web`。消息入队后发送 JSON 字符串，原始消息帧按分隔符循环消费，控制 JSON 单独处理。

证据：

- 文件：src/khoj/routers/api_chat.py
- 符号：chat_ws、process_chat_request、event_generator、chat
- 行号：675–701、842–898、1484–1578、1587–1757
- 说明：需认证与允许的 Origin，连接配额区分试用与订阅，执行限流与图片校验。WS 始终流式，HTTP 另按 stream 选择返回形式。

`K/utils/rawconfig.py:80–103` 定义 ChatRequestBody。Web 发 `q:string`、`conversation_id:string`、`stream:true`，可选 city、region、country、country_code、timezone 字符串，`images:string[]` 是 encodeURIComponent 处理的图片数据，`files` 为 {name:string,content:string,file_type:string,size:int}[]。后端另支持 n:int=7、d:float、title、turn_id、create_new=false 和 stream 默认 false。聊天请求未带 mode、置信度、Agent 对象、模型名或结构化工具列表。输入 `Input182–215` 根据 chatOptionsData 前缀判断是否加 /research；中断时提前返回，保护 trim、命令和图像处理顺序。

后端另有 POST `/api/chat`（不计 68 项）。stream=true 返回 text/plain 分隔流；false 时 `K/routers/helpers.py:2797–2868` 由 MessageProcessor 和 read_chat_stream 聚合为 {response,references,usage,images,files,mermaidjsDiagram}。`CF37–81,135–165` 的 JSON 兼容分支是对单个 chunk 的解析，主聊天没有直接消费上述普通 HTTP 接口的调用。

服务端在 `api_chat.py:689–728` 创建或沿用 turn_id，解码 q 和图片，图片转 WebP 后尝试上传，失败可回退数据 URL。临时测试应使用专用素材。带文本的 interrupt 进入父队列，可追加到原问题、交给子任务；随后若又收到普通新请求，服务端会取消未完成任务（788–805、1562–1577）。空 interrupt 和连接断开使用不同内部哨兵。**待确认** 两条路径竞态下的历史保存与重发次数。

### 全部事件、控制与错误

定义 `K/processor/conversation/utils.py:485–497`。发送列相对 `K/routers/api_chat.py`。接收列 CF 为 processMessageChunk。常规非正文事件编码为 `{type,data}`；正文可为裸字符串。每个逻辑事件后有字面 `␃🔚␗`，可单独成帧。process_chat_request:1611–1719 对正文及思考做缓冲，阈值 0.1 秒或长度 512，不能把一帧视为一个模型 Token。

|事件或控制|发送/处理行|payload|前端行|状态变更|呈现|风险|
|---|---|---|---|---|---|---|
|metadata|956|{conversationId,turnId}|CF118–120|取 turnId|删除、重试关联|高|
|status|1019、1115、1385|工具选择、检索进展或失败文本|CF96–99|push trainOfThought|进展列表|中|
|thought|1421、1658–1685|字符串增量|CF100–110|合并 Thinking 段|折叠过程|中|
|references|1275–1286|{inferredQueries,context,onlineContext,codeContext}|CF111–117、Chat386–397|存在的分组替换回当前消息，未读取此处 inferredQueries|来源卡片|高|
|generated_assets|1323–1328、1362–1367|images[] 或 mermaidjsDiagram，客户端还接受 files|CF121–134|写 generated*|生成资产|中|
|start_llm_response|887、1427|空串|CF166–167|仅日志|无独立视图|中|
|message|865–866、889、1431、1691–1719|裸文本或可解析响应|CF37–81、135–165|累加 rawResponse，部分图像/画图对象另处理|ChatMessage|高|
|end_llm_response|891、1469、1653–1657|空串|CF168–169|服务端先刷缓冲，前端仅日志|仍可有后续事件|高|
|usage|895、1474|可选 usage 统计|CF83–179 无对应分支|无|未展示|低|
|end_response|897、1476|空串|CF170–178、Chat399–404|写三组引用、completed，清查询与图片，尝试生成标题|完成|高|
|END_EVENT|877、1690、1704 附近|分隔符|Chat371–378|bufferRef 切片留尾|无|高|
|interrupt|Chat440–445 发，服务端 788–808、1526–1543|{type:"interrupt",query:string}，空值为停止；枚举也用于内部取消|Chat448–460|本地标完成，有文本时进入新查询|停止/改问|高|
|interrupt_acknowledged / interrupt_message_acknowledged|1534–1542|独立 {type}|Chat354–361|清 processQuerySignal|无|高|
|error 控制|1548、1559、1723 附近|独立 {error}，非 ChatEvent|Chat362–366|记日志、清信号|未见此分支标完成|高|

`Chat235–337` 共享连接，空闲十分钟断开，最多重连十次，指数退避加抖动，上限 20 秒；onClose/onError 标记最后一条完成并重置，非主动异常有 Toast。断连路径和 server error 控制帧清理不同。`Chat543–571` 按 turn_id 删除旧轮，不等待 DELETE 成功便重发原始 query，不保证附件重放。**合理推断** 删除失败、迟到帧、断线残余、单独 error 都可能使视图与历史不同步。保护 bufferRef、completed 守卫、控制帧优先级、turnId、分页与清理顺序。建议契约回放覆盖分隔符跨帧、同帧多事件、空事件、错误、打断后重问及刷新。

## 来源生命周期与 PR-4 边界

证据：

- 文件：src/khoj/routers/helpers.py
- 符号：search_documents、execute_search、agenerate_chat_response
- 行号：1247–1359、1448–1550、1927–1961
- 说明：检索候选先排序和去重，再投影成引用。research 分支可清空传给最终生成的原始来源集合，改用收集的摘要。

1. 候选来自 Dense、BM25 或两者。`K/search_type/text_search.py:162–220,286–305` 形成 SearchResponse，`entry=hit.raw`，`additional.compiled=hit.compiled`。聊天按推断 query 检索，r=True、dedupe=False 后总体按 compiled 去重。`helpers.py:1348–1357` 的引用 `compiled` 实际取 `item["entry"]`，不等同于 additional.compiled。
2. `api_chat.py:1053–1062,1275–1286,1387–1407` 合并研究片段，发送去重网页结果，生成另传 online_results；`helpers.py:1930–1955` 研究摘要及 `K/processor/conversation/utils.py:844–859` 的上下文预算可改变模型实际看到的内容。返回的参考集合不能证明某句回答由某条材料支持。
3. `Chat379–403` 写最后一条未完成 StreamMessage，`History624–689` 将其投影成用户和助手两条。`api_chat.py:1444–1468` 正常收尾保存；`K/processor/conversation/utils.py:544–585` 的 save_to_conversation_log 记录 turnId、context、onlineContext、codeContext。`api_chat.py:236–376` 从 conversation_log 恢复私有或分享历史。中断可保存部分上下文（808–831、982–994），旧轮字段可能缺失。
4. `C/chatMessage/chatMessage.tsx:81–171,935–943,1115–1123` → `C/referencePanel/referencePanel.tsx:388–491,561–736`。提取 notes、online、code，空集合不显示；移动 3、桌面 5 个预览槽，代码优先，再文档和网页，Sheet 提供详情及复制。旧字符串回退首行作标题。`extractSnippet:46–55` 对 org/md/markdown 去首行并清洗，不能视为逐字原文。

|字段|支持情况|实际字段|来源证据|面板直接展示|
|---|---|---|---|---|
|来源 ID|聊天无统一 ID|搜索 corpus_id；非纯向量另有 additional.entry_id|rawconfig.py:65–70；text_search.py:298–305|否，不能借用另一查询 ID|
|文件名|有|context[].file|helpers.py:1353|可取 basename，避免暴露路径|
|文件类型|无专用引用字段|附件 file_type 与来源不同|rawconfig.py:80–84；Context 见下|仅按扩展名提示|
|文档片段|有|context[].compiled|helpers.py:1352|可清洗显示，非整篇|
|网页标题|部分|organic[].title、answerBox.title、knowledgeGraph.title|K/database/models/__init__.py:65–104|缺失时用域名或查询|
|网页 URL|部分|organic[].link、webpages.link、descriptionLink 等|referencePanel.tsx:414–461|校验 HTTP(S)，source 不保证可导航|
|PDF 页码|无|无结构化 page|K/database/models/__init__.py:24–40|否，行号不等于页码|
|检索分数|仅搜索|score、cross_score、additional.bm25_score/rrf_score|text_search.py:174–181,250–262,298–305|聊天否|
|检索排名|仅部分搜索|additional.dense_rank/bm25_rank|text_search.py:298–305|无聊天排名或统一最终排名|
|检索模式|请求可选，聊天无|GET search 的 mode|K/routers/api.py:48–84|无实际执行模式字段|
|归属消息|有，需容错|turnId、conversationId、chat 项|api_chat.py:956；History624–689|按会话和轮次关联|
|文献作者|无|无专用字段|Context、OnlineContext|否|
|DOI|无|无专用字段|同上|否|
|文件链接与检索词|可选|uri、query|K/database/models/__init__.py:24–40；helpers.py:1349–1356|需适配，uri 可能是 file://|

`onlineContext` 以查询分组，webpages 可能为单项或数组，peopleAlsoAsk 已声明但当前归一化未单列。`codeContext` 为代码和 results（std_out、std_err、output_files[].filename/b64_data 等），应和文献区分。`C/chatMessage/fileLinksPlugin.ts:16–43` 另处理 filelink://，`useFileContent.ts:10–34` 按已授权路径读 raw_text。正文链接不提供引用级事实核验。

**建议**　适配层从选中的助手消息取三组数据，以会话或公开 slug、turnId、角色为键，缺 ID 使用该消息生命周期内稳定的本地键，切轮、删除、fork 时清选中项。可保留网页点击、片段、按权限预览个人文件和现有复制。公开视图不得按别人的文件名回查登录者私库。精确定位 PDF、持久来源 ID、可信作者/DOI、逐句映射、真实执行模式和记忆证据均需另立后端契约。

## 自定义后端兼容性

|模块|当前实现|主链路|前端关联|可获取数据|需后端扩展|风险|
|---|---|---|---|---|---|---|
|文档 RAG|vector/bm25/hybrid、RRF 与可选重排|选中文档工具时|Search661、CF111|搜索结果与引用投影不同|实际模式、聊天分数及排名需扩展|高|
|意图|显式命令和默认模型选工具；本地另有候选 MLP|仅前两项有接入证据|Input206、Home429、工具菜单|部分 Selected Tools 进度，不含完整执行轨迹|MLP 接入、拒识与置信度需另做|高|
|记忆|legacy 和 topic，可关闭|在工具选择前读取|Set663–729、UserMemory|配置与本人可管理列表，无逐轮命中|来源与命中需扩展|高|
|DeepSeek|独立枚举，走 OpenAI 兼容文本分支|选择对应配置才生效|设置、CS、ModelSelector|友好模型选项及正常流|基础聊天无需，诊断另议|高|

- `K/search_type/retrieval_config.py:12–19` 显式 mode 优先，否则 KHOJ_RETRIEVAL_MODE 默认 vector。`K/search_type/hybrid_search.py:42–100` 两路可降级，`rank_fusion.py:10–46` 按 entry_id 合并、权重除以 k+rank。`helpers.py:1476–1550` 即使词法也要嵌入以提供余弦距离。score 是距离；可选交叉距离、BM25 和 RRF 各有语义。Search 未提供模式选择，`Search82–95,229–290,868–872` 读 entry 和 additional 等。`K/utils/rawconfig.py:11–14` 及 `K/utils/helpers.py:87–88` 的别名生成使顶层 corpus_id、cross_score 序列化别名为 corpus-id、cross-score，additional 字典保留下划线。模式不能靠分值反推。
- `K/routers/helpers.py:256–278,363 起` 和 `api_chat.py:941,996–1029` 对 /notes、/general、/online、/webpage、/image、/automated_task、/diagram、/code、/research 和条件 /operator 做前缀判断；Default 调 aget_data_sources_and_output_format，ValueError 回退 General+Text，Research 独占。前端依赖命令字符串，无须直接导入 ConversationCommand。`K/processor/intent/encoder.py:13–28` 冻结编码器，`model.py:12–23` 和 `classifier.py:1–48` 为未跟踪候选分类原型。未找到三层漏斗、在线阈值拒识转 LLM 或聊天调用该分类器。历史 intent 或图像 intentType 不代表 MLP 输出。
- `api_chat.py:977–979` 调 `K/processor/memory/service.py:23–66`，先验开关。`config.py:134–139` 默认 KHOJ_MEMORY_PIPELINE=legacy，近期与相关记忆按 id 去重；topic 路径依次分析、路由、召回、规则重排、覆盖检查和构造 MemoryPrompt，KHOJ_MEMORY_RETRIEVAL_MODE 独立默认 vector。非严格数据库异常可降级空上下文。`processor/conversation/utils.py:817–859` 注入上下文，`routers/helpers.py:1016–1023` 有写事件入口。管理列表不能解释此次召回。
- `K/database/models/__init__.py:226`、`K/routers/helpers.py:1941–1978` 和 `K/processor/conversation/openai/gpt.py:48–53,155` 证实 DeepSeek 分支；文本集成明确限制直接 tool calling。不得据此认定所有工具及视觉路径可用。

**运行确认与限制**　见[基线测试](baseline_test_report.md)。本轮只覆盖离线单测、模拟链路和直接解析，未接真实账号、WebSocket、pg_search、记忆库或供应商。上述契约适合作为后续回归断言，未证明生产部署已启用相应能力。
