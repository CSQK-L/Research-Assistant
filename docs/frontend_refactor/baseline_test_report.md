# PR-0 检查、功能与性能基线

审查日期 2026-12-13（Asia/Shanghai） · 分支 `feature/intent-recognition-refactor` · HEAD `120606a9c5d66b13998dc81eecf7ae788bf3849d`

证据来自本地工作树（含未跟踪的意图原型）与本轮隔离检查。**源码确认**为默认标记，**运行确认**限于实际执行的步骤，**合理推断**标示可能影响，**待确认**表示缺少运行证据。建议均未实施。路径从仓库根开始，`W/` 代表 `src/interface/web/`，`K/` 代表 `src/khoj/`，`C/` 代表 `src/interface/web/app/components/`。行号按当前工作树。

**验收结论**　四份审查材料覆盖架构、品牌、接口及复测清单。类型、Lint、获准联网的生产构建与静态导出通过，Lint 有 214 条警告。两组 pytest 分别通过 113 和 118 项，合计 231 项，另做了前端事件解析及模板资源检查。无浏览器、隔离业务库或授权的真实模型链路结果。**可有条件进入 PR-1 的品牌和主题准备，完整回归基线尚未建立。** 本次到 PR-0 为止。

## 环境与隔离措施

- 运行确认。Ubuntu 24.04.5 LTS，x86_64，Intel Core Ultra 5 225H，14 个可见逻辑 CPU，约 15 GiB 内存。Python 3.12.3、uv 0.13.1、Bun 1.4.3、Next 15.5.18、React 18.3.1、TypeScript 5.9.3、Tailwind 3.4.19。裸 node 不在 PATH，检查时仅在子进程前置 VS Code Server 已有 Node v24.22.1。未安装依赖或更改锁文件。
- `git ls-files` 核对前端 out/.next/node_modules 和 built/compiled 无跟踪文件，但原 out 约 17 MiB、.next 761 MiB、built 33 MiB，且 built/out 已存在。沙箱 ps 可见范围有限，不能据此断定宿主无使用者。新建独占 `D=/tmp/khoj-web-pr0`，从 W 复制 app、components、hooks、lib、public、依赖及配置、.env.development、.env.production、生成声明和 .next/types 到 D/web，不带原 out 或 webpack 缓存。后端只复制 git ls-files 列出的 K 文件到 D/src/khoj。临时日志和副本未作为项目交付物。
- `W/package.json:5–18` 的 export 串联 build、cp、collectstatic，直接运行有覆盖风险；`K/main.py:50–58` 导入时 migrate 和 collectstatic，未启动该入口。仅在隔离副本调用 manage.py collectstatic，关闭嵌入数据库，指定不存在的临时数据库套接字目录。未连接用户库、创建迁移、变更账号、上传私有文档或调用真实模型。
- pytest 仅执行可隔离的现有测试。`pytest.ini` 默认 --reuse-db，`tests/conftest.py:40–53` 全局获取 db；选取不需要该 fixture 的文件或节点，禁用项目 conftest 和缓存。`tests/test_hybrid_chat.py:18–25` 及完整集成套件需要测试库与模型环境，未对当前真实实例执行。

证据：

- 文件：src/interface/web/package.json、src/interface/web/next.config.mjs、src/interface/web/app/fonts.ts
- 符号：scripts.build、scripts.export、nextConfig、noto_sans、noto_sans_arabic
- 行号：5–18、3–28、1–13
- 说明：生产 export 由 next build 触发，下载 Google 字体依赖网络。下表将失败尝试和最终验证分开。

## 执行记录

命令中的 D 指上述临时目录。检查在 D/web 或仓库根执行，退出码按子命令记录。PASS 表示实际达到所列预期，FAIL 表示已运行失败，BLOCKED 表示受环境或依赖限制，NOT_RUN 表示未执行，N/A 表示当前没有对应功能或脚本。— 表示没有可用退出码。

|检查|实际命令或操作|结果|退出码|现象及是否已有|
|---|---|---|---|---|
|类型|D/web 下 node_modules/.bin/tsc --noEmit --incremental false|PASS|0|无诊断，使用现有声明；构建另验类型|
|typecheck 脚本|package.json scripts 检索|N/A|—|无 bun run typecheck|
|Lint|bun run lint --no-cache|PASS|0|已有 214 条警告，next lint 弃用提示|
|冷缓存隔离构建|timeout 180 bun run build，阻止外部请求|FAIL|1|16.400 秒，webpack errors，字体网络前提未满足|
|构建诊断|node node_modules/next/dist/bin/next build --debug；另以 NODE_OPTIONS 加载临时 console.error 观察脚本再跑 bun run build|FAIL|各 1|同一离线故障，详见下文|
|生产构建与 Next 静态导出|批准 Google Fonts 联网后 timeout 180 bun run build|PASS|0|57.208 秒，七个业务页面已导出，警告同下|
|原树完整 export 脚本|未执行 bun run export|NOT_RUN|—|避免写现有 built 和 static，单独验证各阶段|
|干净目标复制及静态收集|cp -r D/web/out D/src/khoj/interface/built，再于 D 用原虚拟环境 python src/khoj/manage.py collectstatic --noinput|PASS|0|393 个文件，1 个目录、2 个重名提示|
|Jinja 和本地资源检查|临时 Python 只读脚本，逐页 render 后核对路径|PASS|0|七页及 Manifest 图片路径断言通过|
|Web 现有单元和组件套件|搜索 test/spec 文件及 package scripts|N/A|—|W 内未发现对应测试或脚本|
|事件函数检查|D/web 下 bun -e 直接导入 processMessageChunk 运行合成断言|PASS|0|仅单函数，无网络、无 React 挂载|
|Python 纯单测和原型|下方 T1|PASS|0|113 passed in 10.74s，含已有未跟踪测试|
|沙箱异步测试初试、定位|T2 先加 -k 'not event_generator'，后用 faulthandler 和 timeout 100 重跑全组|BLOCKED|143、124|初试发 INT 后工作线程仍等待，限定该进程 TERM；诊断超时|
|检索、模型、工具选择模拟测试|获准在沙箱外限时执行 T2|PASS|0|118 passed，3 warnings in 1.91s|
|数据库及 pg_search 集成|未执行全套 pytest、test_hybrid_chat、test_bm25_index_integration|BLOCKED|—|无确认隔离的 PostgreSQL、向量及 BM25 索引环境|
|浏览器与真实用户链路|未运行浏览器、未连接用户服务|BLOCKED|—|见功能与视觉矩阵|

### 可复核命令与断言

以下为本轮组合命令的等效展开。T1 和 T2 在项目根执行，Python 路径指已有 .venv。T2 使用 Django settings 载入模型类型，SDK 测试走 httpx.MockTransport，未跑创建真实记录的注册测试。

```bash
D=/tmp/khoj-web-pr0
export PYTHONPATH=src:. PYTHONDONTWRITEBYTECODE=1 HF_HUB_OFFLINE=1
export MPLCONFIGDIR=$D/mpl XDG_CACHE_HOME=$D/cache OMP_NUM_THREADS=2
# T1
.venv/bin/python -m pytest --noconftest -c /dev/null -p no:cacheprovider -q --tb=short \
  tests/test_rank_fusion.py tests/test_memory_rank_fusion.py \
  tests/test_memory_feature_flags.py tests/intent
# T2
export DJANGO_SETTINGS_MODULE=khoj.app.settings AWS_EC2_METADATA_DISABLED=true
timeout 90 .venv/bin/python -m pytest --noconftest -c /dev/null -p no:cacheprovider -q --tb=short \
  tests/test_hybrid_search.py \
  tests/test_deepseek_provider.py::test_sync_sdk_parameters \
  tests/test_deepseek_provider.py::test_async_sdk_parameters_and_text_chunks \
  tests/test_deepseek_structured_output.py
```

Web 命令前置 `export PATH="$(dirname $HOME/.vscode-server/bin/*/node):$PATH" NEXT_TELEMETRY_DISABLED=1`。离线测试强制 http_proxy、https_proxy 指向 127.0.0.1:1，编译子进程诊断为 `connect EPERM 127.0.0.1:1`，两种字体各重试三次，`app/fonts.ts` 报 `Failed to fetch Noto Sans from Google Fonts` 和 `Failed to fetch Noto Sans Arabic from Google Fonts`，最终 `Build failed because of webpack errors`。这是离线环境限制；通过网络许可后使用原源码、原依赖和原 next.config 构建。没有修改字体定义、生成替身或关闭检查。正式验证的收集阶段设 `PYTHONPATH=src USE_EMBEDDED_DB=false POSTGRES_HOST=/tmp/khoj-web-pr0/no-db HF_HUB_OFFLINE=1`。

前端事件检查以 `{rawResponse:"",trainOfThought:[],completed:false}` 初始化，依次送 metadata(c1,t1)、status(s)、thought(a)、thought(b)、references（pr0.md 与分组 q）、generated_assets（本地占位值）、start_llm_response、裸 A、裸 B、end_llm_response、usage、end_response。每轮回传三组 context，断言完成前保持未完成，末尾文本 AB、turnId=t1、notes 文件名、网页分组、图片占位和合并后的思考段均正确。未经过 bufferRef、socket 或真实模型。证据位置 `W/app/common/chatFunctions.ts:83–180`。

### 已有警告与风险

- 生产构建另提示 caniuse-lite 数据已过 9 个月，Lint 提示 next lint 将在 Next 16 移除。两次报告的同一批 214 条不重复相加。分布为 react-hooks/exhaustive-deps 31、@next/next/no-img-element 7、jsx-a11y/alt-text 3、prettier/prettier 173。优先验证 Chat 对 conversationId、interruptMessage、images、uploadedFiles 和 chat 的闭包依赖，避免机械补依赖造成重复发送。图片替代文本与加载、格式化分别处理。
- Django staticfiles.W004 提示 interface/compiled 不存在；admin/js/inlines.js 与 admin/js/admin/RelatedObjectLookups.js 各有重复目标，收集取先遇到者。未确认对后台行为的影响，发布前核对来源。T2 的 Pydantic class-based config 弃用一次、min_items 弃用两次。沙箱堆栈停在 `tests/test_hybrid_search.py:26` 的 async_to_sync、asgiref 执行器和事件循环，宿主重跑正常，未断定具体系统调用根因。
- 下表按文件列全量警告行列（W 为根），没有修改现有代码。规则简称依次对应上述四类。

<details>
<summary>214 条 Lint 定位</summary>

|文件|Hook 依赖|img|alt|Prettier|
|---|---|---|---|---|
|app/agents/page.tsx|90:8, 199:8|—|—|—|
|app/automations/page.tsx|1050:8|—|—|—|
|app/chat/page.tsx|80:8, 118:8, 145:8, 411:8, 461:8, 480:8, 490:8|—|—|—|
|app/common/iconUtils.tsx|—|—|172:9, 202:16, 275:20|—|
|app/common/modelSelector.tsx|68:8|—|—|—|
|app/components/agentCard/agentCard.tsx|238:8, 595:8, 602:8|—|—|771:59, 772:44|
|app/components/chatHistory/chatHistory.tsx|373:8, 394:8|—|—|—|
|app/components/chatInputArea/chatInputArea.tsx|142:8, 152:8, 419:8|562:33|—|—|
|app/components/chatMessage/chatMessage.tsx|499:8, 597:8|—|—|417:50|
|app/components/chatSidebar/chatSidebar.tsx|398:8|—|—|—|
|app/components/deprecationBanner.tsx|—|—|—|29:83, 33:24, 34:17, 42:21|
|app/components/excalidraw/excalidrawWrapper.tsx|115:8|—|—|—|
|app/components/loginPrompt/loginPrompt.tsx|74:8|419:45|—|—|
|app/components/referencePanel/referencePanel.tsx|—|195:33, 323:45, 362:37, 538:22|—|682:28|
|app/components/userMemory/userMemory.tsx|—|—|—|50:28, 78:28|
|app/page.tsx|287:8|—|—|—|
|app/search/page.tsx|332:8, 489:8, 508:8, 738:8|—|—|—|
|app/settings/page.tsx|—|—|—|10:9, 45:18, 663:42, 664:47, 668:27, 672:39, 680:25, 682:47, 683:41, 685:27, 689:39, 697:25, 699:21, 703:47, 705:38, 709:27, 713:39, 721:25, 723:47, 732:27, 736:39, 739:7, 870:45, 871:1, 872:53, 873:1, 874:1, 875:49, 876:1, 877:1, 878:1, 879:61, 880:1, 881:1, 882:61, 883:1, 884:65, 885:1, 887:65, 888:1, 889:65, 890:1, 891:65, 892:1, 893:1, 894:65, 895:1, 896:65, 897:1, 898:1, 899:57, 900:1, 901:1, 902:1, 903:1, 904:65, 905:1, 906:65, 907:1, 908:69, 909:1, 910:73, 911:1, 912:73, 913:1, 914:65, 915:61, 916:1, 917:1, 918:61, 919:61, 920:1, 921:1, 922:1, 923:1, 924:73, 925:1, 926:73, 927:1, 928:1, 929:61, 930:1, 931:1, 932:49, 933:53, 934:1, 935:57, 936:1, 937:1, 938:61, 939:1, 940:61, 941:1, 942:1, 943:61, 944:1, 945:53, 946:1, 947:61, 948:1, 949:1, 950:1, 951:1, 952:69, 953:1, 954:1, 955:65, 956:69, 957:1, 958:65, 959:1, 960:1, 961:32, 964:1, 965:65, 966:1, 967:69, 968:1, 969:1, 970:73, 971:1, 972:65, 973:1, 974:1, 975:69, 976:1, 977:1, 978:65, 979:1, 980:1, 981:49, 982:1, 1327:90, 1328:71, 1333:99, 1338:60, 1347:78, 1354:83, 1355:83, 1359:110|
|app/share/chat/page.tsx|92:8, 223:8|—|—|—|
|components/trainOfThoughtVideoPlayer/trainOfThoughtVideoPlayer.tsx|—|106:21|—|—|
|components/ui/switch.tsx|—|—|—|1:13, 3:31, 4:59, 6:33, 9:1, 10:1, 12:1, 13:5, 14:1, 15:7, 16:1, 17:1, 18:1, 19:3, 20:1, 21:1, 22:1, 23:1, 24:1, 25:1, 26:3, 27:55, 29:18|

</details>

## 功能基线

**65 条独立验收场景**。PASS 6、FAIL 0、BLOCKED 54、NOT_RUN 2、N/A 3。仅此表按场景统计，前述命令、构建尝试、视觉矩阵及 pytest 参数化断言不再相加。所有 PASS 明示测试层级。失败的离线构建尝试单独见执行记录。A 页面导航，B 聊天，C 内容渲染，D 知识库引用，E 账户与其他业务，F 自定义后端。

|编号|操作与输入|预期及待补验证|状态|条件|
|---|---|---|---|---|
|A01|首页加载 / 与 /home|访客分流、登录用户看到输入框|BLOCKED|B|
|A02|/chat?conversationId=测试ID|加载对应历史，无 ID 返回 /|BLOCKED|U|
|A03|打开 /search 与 /search/|分页请求到正确路径、可切分类|BLOCKED|U|
|A04|打开 /agents?agent=测试slug|可见列表与目标卡|BLOCKED|U|
|A05|打开 /automations|访客受限，登录后展示任务|BLOCKED|U|
|A06|打开 /settings#account|配置按权限加载|BLOCKED|U|
|A07|点击主导航和 Logo|目标正确，焦点可达|BLOCKED|B|
|A08|折叠、切页、刷新|保留目标 ID，记录侧栏是否恢复|BLOCKED|U|
|A09|前进后退|URL、选中会话和正文一致|BLOCKED|U|
|A10|切换 767/768/769 与 Ctrl/Cmd+B|无双侧栏，移动可关|BLOCKED|B|
|B01|侧栏新建|只创建一个会话并带回 ID|BLOCKED|U|
|B02|提交普通文本 PR0-A|用户消息只出现一次，服务端收到原文|BLOCKED|M|
|B03|Web 主聊天非流式 HTTP|当前 Chat 仅发送 WS 流|N/A|X|
|B04|发送问题观察逐块回答|增量直至 end_response，按钮恢复|BLOCKED|M|
|B05|连续两轮 PR0-A、PR0-B|同会话不同 turnId，顺序正确|BLOCKED|M|
|B06|生成中停止与插入新问题|收到对应 ack，旧答不污染后续|BLOCKED|M|
|B07|点击末条 Retry|按 turn_id 处理旧轮，新问题只发一次|BLOCKED|M|
|B08|加载超过十条的历史|逐页回读，滚动锚点稳定|BLOCKED|U|
|B09|两个测试会话互切|历史、文件过滤及新流独立|BLOCKED|U|
|B10|重命名含 & 和 # 的标题|回读保持文本且不影响其他会话|BLOCKED|U|
|B11|删除本轮专用测试会话|列表刷新，当前项回首页|BLOCKED|U|
|B12|模拟网络断开、错误 JSON、限流|显示可恢复错误，按钮不悬挂，不重复提交|BLOCKED|M|
|B13|解析合成 status、thought、metadata、references、assets、正文、结束事件|AB、t1、来源、合并思考、完成状态断言通过|PASS|P|
|B14|测试分享、访客阅读、登录 fork、撤销|只读快照与新会话隔离，撤销生效|BLOCKED|U|
|C01|Markdown 一级及二级标题|层级正确|BLOCKED|B|
|C02|有序与无序列表|编号、缩进正常|BLOCKED|B|
|C03|Markdown 宽表格|列完整，可局部滚动|BLOCKED|B|
|C04|行内公式 \\(x^2\\)|行内 KaTeX，复制原文|BLOCKED|B|
|C05|独立公式 $$x^2$$ 与反斜杠方括号|块级排版无溢出|BLOCKED|B|
|C06|围栏代码与复制|保留换行，按钮不重复|BLOCKED|B|
|C07|python 代码高亮|双色主题可读|BLOCKED|B|
|C08|一万字中英混排|长回答可滚动且不丢末段|BLOCKED|B|
|C09|长 URL|链接可聚焦，不撑破整页|BLOCKED|B|
|C10|测试图片预览和消息回放|缩略图、放大及关闭有效|BLOCKED|U|
|C11|测试文件附件转文本|convert 后文件名、大小和内容关联到本轮|BLOCKED|U|
|C12|Mermaid、消息复制、反馈|图可见，复制与反馈指向本轮，模拟发送|BLOCKED|M|
|D01|索引自制 PR0.pdf|PATCH files，重新读取确认已索引|BLOCKED|D|
|D02|索引 PR0.md|重复字段与 MIME 正确，测试词可查|BLOCKED|D|
|D03|搜索唯一测试词 PR0-ALPHA|本人文件命中，其他账户不可见|BLOCKED|D|
|D04|文件列表翻页|files 与 num_pages 一致，全文独立加载|BLOCKED|D|
|D05|查看结果与全文|heading、来源及 raw_text 对应|BLOCKED|D|
|D06|打开聊天来源 Sheet|文件、网页、代码分组正确|BLOCKED|M|
|D07|展开 Markdown 片段|展示清洗后的文本，核对首行处理|BLOCKED|M|
|D08|两轮分别引用 PDF、MD，再刷新|引用始终属于原轮，分享不回查私库|BLOCKED|M|
|D09|删除本轮上传文件|仅指定测试文档消失，重新搜索无结果|BLOCKED|D|
|D10|展示结构化 PDF 页码、作者及 DOI|现有引用无专用字段|N/A|X|
|E01|切换测试用户免费聊天模型|设置与会话配置优先级可复核|BLOCKED|U|
|E02|选择专用测试 Agent|sessions 传 slug，配置按权限显示|BLOCKED|U|
|E03|更改测试账户称呼并刷新|修改只影响该账户|BLOCKED|U|
|E04|切换深浅色并刷新|html.dark、theme 和控件同步|BLOCKED|B|
|E05|预填自动化及检查编辑弹窗|subject、query、crontime 无损，不触发真实任务|BLOCKED|U|
|E06|正常测试登录和退出|身份、头像及受保护页同步|BLOCKED|U|
|E07|测试失效 OTP 和会话过期|区分 401/403/429，无循环跳转|BLOCKED|U|
|E08|普通与订阅权限对照|模型门槛和私有 Agent 权限生效|BLOCKED|U|
|E09|调用真实邮件、短信、计费、自动执行或注销|未授权真实副作用，仅建议隔离模拟|NOT_RUN|N|
|F01|模拟 Dense 与 BM25 分支|test_hybrid_search 覆盖重叠、空集、降级|PASS|P|
|F02|真实索引运行 vector/bm25/hybrid|结合日志确认实际分支、融合及授权|BLOCKED|D|
|F03|本地意图原型单测|冻结编码、训练和数据检查通过|PASS|P|
|F04|在线三层 MLP 漏斗与置信度展示|当前聊天链路未接入|N/A|X|
|F05|现有选择器的普通输入、/default、/general|模拟 SDK，验证 planner 调用次数及保存|PASS|P|
|F06|从输入框提交 /notes、/research、/general|显式工具不被快捷入口改写|BLOCKED|M|
|F07|两条 RRF 和记忆配置测试组|文档、记忆融合规则和配置隔离断言通过|PASS|P|
|F08|记忆开关与 legacy/topic 多轮聊天|关闭不读写，开启后按配置与 Agent 隔离|BLOCKED|M|
|F09|模拟 DeepSeek 文本及结构化选择|请求参数、错误分支、流式与普通 SDK 断言通过|PASS|P|
|F10|真实 DeepSeek 端到端|需单独授权及限额，确认实际 provider|NOT_RUN|N|

### 未运行原因与复测方式

|条件|缺口及执行方法|
|---|---|
|B|无可用浏览器与自动化。部署隔离静态站后用浏览器执行本行，记录 DOM、控制台和截图。渲染可使用内容固定的测试消息。|
|U|另需独立后端与正常登录的专用用户。用测试会话、测试 Agent 按行复测，保留权限和认证，不触及真实数据。|
|D|另需可丢弃测试库、pgvector、pg_search 及可用测试嵌入。先跑项目检索集成用例，再用唯一测试文件、隔离账号做 UI 对照。|
|M|需要上述浏览器、测试用户及可控模型或事件回放服务。用两个不同检索词做多轮，对照收发、turnId、日志及历史。涉及索引时同时满足 D。|
|P|已按限定粒度执行，仍需对应端到端测试。|
|N|没有真实外部调用或高副作用授权，优先仿真服务；若专项联调另约定测试环境、预算和数据范围。|
|X|该 Web 入口或结构化字段不存在，不以模拟替代。|

证据：

- 文件：tests/test_deepseek_structured_output.py
- 符号：test_event_generator_reaches_answer_after_real_selection
- 行号：458–507
- 说明：T2 覆盖三种输入，选择器和事件发生器参与，模型传输、保存、账户与记忆开关等依赖被替换。不能据此推断浏览器、在线 MLP 或真实模型通过。

后端复核应先记录用户授权范围、KHOJ_RETRIEVAL_MODE、KHOJ_MEMORY_PIPELINE 和 KHOJ_MEMORY_RETRIEVAL_MODE，分辨请求模式与实际降级。`K/search_type/hybrid_search.py:60–99` 有分路耗时和计数，`K/processor/memory/service.py:44–66` 有降级处理。未读取生产日志或聊天原文。以脱敏测试记录核对工具选择、上下文与命中，缺失证据就保留待确认。聊天能回答不构成各模块成功证据。

## 视觉与性能

运行确认。检查 chromium、google-chrome、firefox、playwright、.venv/bin/playwright、浏览器缓存与本地可执行文件，未找到可用组合。无截图。仓库自带 Preview 不算基线。下列每格需覆盖浅/深主题、展开/折叠或移动抽屉，聊天另加长文本和来源。登录用 /login 跳转到弹窗。

|页面|375×812|768×1024|1024×768|1440×900|
|---|---|---|---|---|
|首页|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|聊天|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|知识库|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|Agent|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|设置|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|自动化|BLOCKED|BLOCKED|BLOCKED|BLOCKED|
|登录|BLOCKED|BLOCKED|BLOCKED|BLOCKED|

**合理推断**　重点检查边界断点冲突、长表格和 URL 横向滚动，输入区与 Sheet 遮挡，Loading 重新创建侧栏导致的跳动，深色边框和语法高亮对比、卡片间距。均未通过截图确认。后续截图仅使用合成数据，不含账号、历史、密钥和文件路径。

### 生产产物与资源

运行确认。环境同上，Next production export、单次成功，之前有离线失败形成的缓存，依赖已存在，非严格冷构建。联网仅用于构建字体，未控制带宽，未启后端模型、未跑浏览器。总墙钟 57.208 秒，Next 报编译 43 秒，静态生成 10/10、导出 2/2 为内部进度。out 递归普通文件 222 个、16,224,028 字节，未压缩；First Load JS 共享 103 kB。只有一次成功，无中位数或波动估计。

|路由|Next Size|First Load JS|模板中本地资源路径数|
|---|---|---|---|
|/|9.75 kB|358 kB|35|
|/agents|6.53 kB|334 kB|30|
|/automations|19.2 kB|336 kB|31|
|/chat|22.8 kB|977 kB|39|
|/search|15.1 kB|298 kB|27|
|/settings|59.3 kB|346 kB|32|
|/share/chat|2.32 kB|949 kB|34|
|/_not-found（生成）|1 kB|104 kB|未计|

Jinja2 FileSystemLoader 按 web、built、compiled 顺序 render 七个 index.html，按页去重 href/src 中 /_next/ 和 /static/ 路径，去 query 后依 `K/configure.py:361–365` 映射到临时 static，并逐一检查文件存在；Manifest 的 icons 与 screenshots 同检，未发现缺失。未抓取外部资源。该计数不等于浏览器请求数。聊天与分享首载 JS 较大，后续先采样确认开销再决定拆分。

**BLOCKED**　实际页面加载、控制台错误、请求数、传输与缓存、长答及流式帧表现、首个可见内容延迟均未测。后续固定浏览器版本、硬件、后端模式、测试模型与网络，对短问 PR0-A 和固定长文分别冷/热缓存至少三次，报告中位数和范围。分别记请求发送、后端模型首内容、浏览器首正文帧、首次绘制、end_response；状态帧不算正文。模型首 Token 需同一请求关联的后端计时，跨机器未同步时不能直接相减。端到端总时长不能归因为前端。

## 进入下一轮的条件

- 审查文档与静态基线已建立。构建依赖可用字体网络及正确的 Node 环境，重复导出用干净目标。原树没有执行 export。
- 下一轮先建立受控浏览器及专用测试会话，补 A、B、D、E 的关键路径，再比对品牌切换。涉及协议、检索和记忆时补 F。PR-1 至 PR-6 的风险编号、验收条件见[架构审查](frontend_architecture_audit.md)。
- **限制**　未运行全部 pytest、真实 DB/模型、浏览器截图、Docker 或 PyPI 部署。此结论不构成上线批准。
