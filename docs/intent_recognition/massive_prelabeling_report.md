# MASSIVE 1.1 预标注开发报告

## Khoj 原有架构

调查分支为 `feature/bm25-hybrid-search`。工作区已有路由、记忆等未提交改动。以下调查基于实际工作区源码。本次开发保留了这些改动以及前一阶段的 `intend_model/analyze_massive.py`，没有切换分支、提交或推送。

- 聊天入口先解析斜杠命令。默认路由由 `aget_data_sources_and_output_format()` 接收 Query、历史、用户、代理、图片、附件及相关记忆等上下文，调用快速模型获取结构化结果，并校验启用的工具。返回 `{"sources": list[ConversationCommand], "output": ConversationCommand}`。无有效来源或结果解析失败时使用 `general` 和 `text`。 [命令解析](../../src/khoj/routers/helpers.py#L256) · [选择函数](../../src/khoj/routers/helpers.py#L363) · [聊天调用](../../src/khoj/routers/api_chat.py#L996)
- 当前供模型选择的信息来源有 `general`、`notes`、`online`、`webpage`、`code`、`operator`，受代理权限、用户索引状态及功能启用状态约束。输出形式有 `text`、`image`、`diagram`。枚举另外包含 `default`、`automated_task`、`research` 和研究工具命令 `view_file`、`list_files`、`regex_search_files`、`semantic_search_files`、`search_web`、`read_webpage`、`run_code`、`operate_computer`。 [命令枚举](../../src/khoj/utils/helpers.py#L415) · [信息来源](../../src/khoj/utils/helpers.py#L481) · [输出形式](../../src/khoj/utils/helpers.py#L687)
- 聊天链路提前识别 `/automated_task` 前缀用于定时任务运行标记和限流，调度创建有专门的自动化接口及辅助函数。Research 有独立研究分支，显式 `/research` 可进入该分支，当前模型来源和输出选项没有 Research。Operator 可来自显式命令或模型选择，启用并选中时调用 `operate_environment()`。 [定时任务前缀](../../src/khoj/routers/api_chat.py#L935) · [自动化辅助函数](../../src/khoj/routers/helpers.py#L2628) · [自动化 API](../../src/khoj/routers/api_automation.py#L106) · [研究分支](../../src/khoj/routers/api_chat.py#L1034) · [Operator 分支](../../src/khoj/routers/api_chat.py#L1237)
- 本次的 11 类是离线单标签体系。它在同一标签空间表达来源、输出和专项任务。运行时可组合多来源与一个输出，枚举还有内部状态与工具命令。配置添加 `other` 表示轻量分类器拒识，省去 `default`、`text` 和研究子工具。分类器未来接入仍需定义回退和命令组合规则，本次代码没有接入聊天主链路。
- 项目已有 PyYAML 6 和 pytest，`intend_model` 已有源数据和统计脚本，未找到独立的 Khoj 意图训练标签配置或既有预标注实现。直接使用 `intend_model/data/raw/1.1/data/{en-US,zh-CN}.jsonl`，没有移动原文件。官方定义的原始 ID 指向同一 SLURP 样本，两份实际数据的 ID、意图和划分逐组相符。 [本地数据源说明](massive_prelabeling.md) · [MASSIVE 官方格式](https://github.com/alexa/massive#accessing-and-processing-the-data)

## 文件变更

| 状态 | 路径 | 职责 |
|---|---|---|
| 修改 | `.gitignore` | 忽略原始数据与默认生成目录，防止大文件被误加入 Git |
| 新增 | `data/intent/mappings/labels.json` | 11 类标签、固定 ID 和版本 |
| 新增 | `data/intent/mappings/massive_intents.json` | 60 个显式原始意图及来源、署名和许可 |
| 新增 | `data/intent/mappings/massive_to_khoj.yaml` | 60 条显式规则、原因、候选或目标、抽样配置 |
| 新增 | `scripts/intent/__init__.py` | 离线处理模块包入口 |
| 新增 | `scripts/intent/schemas.py` | 原始记录、预标注结构、状态及 CSV 列 |
| 新增 | `scripts/intent/mapping_loader.py` | 安全加载与重复键、标签和规则校验 |
| 新增 | `scripts/intent/massive_data.py` | 读取及验证 JSONL，记录分组与输入哈希 |
| 新增 | `scripts/intent/prepare_massive.py` | CLI、预标注与确定性分组抽样 |
| 新增 | `scripts/intent/massive_export.py` | JSONL、CSV、暂存发布和审核文件保护 |
| 新增 | `scripts/intent/massive_report.py` | 统计、候选标签频次及完整性检查 |
| 新增 | `tests/intent/test_mapping_loader.py` | 配置和映射的离线测试 |
| 新增 | `tests/intent/test_prepare_massive.py` | 输入、分组、导出、重跑和端到端离线测试 |
| 新增 | `docs/intent_recognition/labeling_guidelines.md` | 11 类标注规范和审核字段规则 |
| 新增 | `docs/intent_recognition/massive_prelabeling.md` | CLI 用法、输入输出和保护规则 |
| 新增 | `docs/intent_recognition/massive_prelabeling_report.md` | 本报告 |
| 本地生成 | `data/intent/annotations/auto_labeled.jsonl` | Direct 候选 |
| 本地生成 | `data/intent/annotations/needs_review.jsonl` | Review 候选 |
| 本地生成 | `data/intent/annotations/sampled_other.jsonl` | 保留的 Other 候选 |
| 本地生成 | `data/intent/annotations/excluded_samples.jsonl` | 排除记录及原因 |
| 本地生成 | `data/intent/annotations/review/train_review.csv` | 训练集人工审核队列 |
| 本地生成 | `data/intent/annotations/review/dev_review.csv` | 验证集人工审核队列 |
| 本地生成 | `data/intent/annotations/review/test_review.csv` | 测试集人工审核队列 |
| 本地生成 | `data/intent/reports/massive_prelabel_report.json` | 完整机器可读报告和产物哈希 |

## 标签映射和处理流程

11 个固定标签 ID 依次为 0 `general`、1 `notes`、2 `online`、3 `webpage`、4 `code`、5 `image`、6 `diagram`、7 `automated_task`、8 `research`、9 `operator`、10 `other`。程序从标签 JSON 读取 ID，从 MASSIVE 官方字符串清单和映射键集合验证 60/60 覆盖率。正式配置为 6 条 Direct、22 条 Review、32 条 Sample Other、0 条 Discard。安全 YAML 加载会拒绝重复键和 Python 对象构造。

| 策略 | 处理 |
|---|---|
| Direct | 生成建议和单一候选，状态为 `auto_labeled`。训练每类抽查至多 40 组 |
| Review | 保留候选列表，建议留空，状态为 `needs_review` |
| Sample Other | 建议 `other`。训练每类至多 20 组，默认随机种子 42。未抽中的训练记录存入排除文件，Dev 和 Test 中保留全部 |
| Discard | 生成带原因的排除审计记录。端到端测试覆盖此规则，正式映射未使用 |

读取 `utt` 作为模型文本并保留 `annot_utt` 作为参考。每条记录按语言与原始 ID 生成样本 ID，按原始 ID 生成跨语言组。解析错误、重复样本、未知意图、同组划分或意图冲突都在正式写文件前报错。抽样候选按组稳定排序，训练只抽原始 Train，两个语言使用同一入选决定。Dev 和 Test 审核文件独立，Test 无训练用途。每条有效输入进入四个互斥 JSONL 之一，CSV 是审核视图。报告记录输入和生成文件的哈希，重复运行默认拒绝覆盖现有结果，显式覆盖时仍保护有编辑的审核文件。

## 真实数据处理结果

正式执行使用本地 MASSIVE 1.1 的 `en-US` 与 `zh-CN`。配置和映射版本均为 1.0，种子为 42。独立核对 dry-run 与正式统计一致，并逐条对照四个 JSONL 的样本 ID、原文、原始划分和意图。核验了两份处理前后的源文件 SHA-256、七个生成文件的哈希、双语审核记录相邻和两类训练配额。

| 语言 | Train | Dev | Test | 合计 |
|---|---:|---:|---:|---:|
| en-US | 11,514 | 2,033 | 2,974 | 16,521 |
| zh-CN | 11,514 | 2,033 | 2,974 | 16,521 |
| 合计 | 23,028 | 4,066 | 5,948 | 33,042 |

| 策略 | 原始类别 | 输入条数 | 保留条数 | 排除条数 |
|---|---:|---:|---:|---:|
| Direct | 6 | 4,462 | 4,462 | 0 |
| Review | 22 | 13,380 | 13,380 | 0 |
| Sample Other | 32 | 15,200 | 5,876 | 9,324 |
| Discard | 0 | 0 | 0 | 0 |
| 合计 | 60 | 33,042 | 23,718 | 9,324 |

四个文件的数量守恒为 4,462 + 13,380 + 5,876 + 9,324 = 33,042。输入有 16,521 个双语组，发现 0 条非法记录、0 个缺失翻译组、0 个跨划分组、0 个重复样本 ID、0 个双语抽样决定不一致组、0 条待抽样状态、0 条自动填写最终标签或标记人工通过的记录。两份输入文件的原始内容均保持一致。

Direct 建议标签为 `general` 1,026 条、`online` 3,436 条。Other 保留候选为 5,876 条。13,380 条 Review 记录的候选频次为 `general` 9,896、`other` 8,296、`online` 6,328、`automated_task` 2,808、`code` 810。每条 Review 可以贡献多个候选频次，这些统计属于候选清单。当前缺少候选正样本的标签为 `notes`、`webpage`、`image`、`diagram`、`research`、`operator`。

| 审核队列 | 记录 |
|---|---:|
| Train | 11,040 |
| Dev | 4,066 |
| Test | 5,948 |
| 总计 | 21,054 |
| 双语组 | 10,527 |

每种语言各有 10,527 条待审核。总队列包括 1,798 条 Direct（其中 Train 抽查 450 条）、13,380 条 Review 和 5,876 条 Other。

## 测试结果

- 配置加载和校验 22 项，自动预标注、分组、CSV、保护和端到端 24 项，共 46 项通过、0 项失败。测试使用人工构造的小型中英文 fixture，覆盖四种策略，不加载模型、数据库或网络。
- 独立审查逐项对照了 60 条正式映射。回归测试复现并修复了无标签记录绕过字段和 ID 校验、空行和非标准 JSON 常量被接受、覆盖检查期间的人工保存被误认作基准，以及自定义输出目录仍复用默认报告路径的问题。
- 旧路径问题通过使用现有 MASSIVE 数据目录解决。离线测试运行通过 `-c /dev/null -p no:django --noconftest` 避开项目根目录的数据库 fixture 与 Django 选项。
- 仓库测试命令 `.venv/bin/python -m pytest -xq --tb=short` 在既有 `tests/evals/memory/test_eval_adapters.py::test_locomo_loader` 的 fixture 初始化遇到 PostgreSQL `OperationalError`，共 1 项错误、2 项跳过，其余全量测试因 `-x` 未执行。新增模块的离线测试独立通过。
- 真实数据分别执行了配置检查、dry-run 和正式处理，产物与报告一致。测试和实际运行指令见下节。

## 使用说明

在仓库根目录执行，默认输入为 `intend_model/data/raw/1.1/data`。

```bash
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --validate-config
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --dry-run
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --input-dir intend_model/data/raw/1.1/data

uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --seed 123 \
    --output-dir data/intent/annotations/seed-123 --report-dir data/intent/reports/seed-123

uv --no-cache run --no-sync python scripts/intent/prepare_massive.py \
    --max-other-train-groups 10 --direct-review-groups 25 \
    --output-dir data/intent/annotations/quota-10-25 --report-dir data/intent/reports/quota-10-25

uv --no-cache run --no-sync python -m pytest -q -c /dev/null --rootdir=. -p no:django --noconftest tests/intent
```

默认批次已存在。如需重跑，指定新的输出目录即可，报告默认写入新目录下的 `reports/`。完整参数见 [使用文档](massive_prelabeling.md)。

## 人工审核衔接

优先审核训练集的全部 Review 和 Other，以及 Direct 的抽查记录。随后分别审核 Dev 和 Test。保持 Test 独立并留到评估。只填写 `final_label`、`reviewed`、`annotation_reason` 和 `reviewer`，保留文本、ID、原始划分、候选及预标注状态。未审核保留 `reviewed=false` 和空最终标签。人工确认与改标均填写最终标签并设置 `reviewed=true`，改标记录理由。人工排除保留空最终标签并用 `exclude:` 原因记录。 [标注规范](labeling_guidelines.md)

## 60 个原始类别的实际条数

| MASSIVE 意图 | 策略 | Train | Dev | Test | 总条数 |
|---|---|---:|---:|---:|---:|
| `alarm_query` | `sample_other` | 260 | 38 | 68 | 366 |
| `alarm_remove` | `sample_other` | 156 | 28 | 42 | 226 |
| `alarm_set` | `review` | 364 | 62 | 82 | 508 |
| `audio_volume_down` | `sample_other` | 104 | 16 | 22 | 142 |
| `audio_volume_mute` | `sample_other` | 220 | 30 | 64 | 314 |
| `audio_volume_other` | `sample_other` | 36 | 0 | 12 | 48 |
| `audio_volume_up` | `sample_other` | 220 | 24 | 26 | 270 |
| `calendar_query` | `sample_other` | 1,132 | 204 | 252 | 1,588 |
| `calendar_remove` | `sample_other` | 624 | 94 | 134 | 852 |
| `calendar_set` | `review` | 1,620 | 262 | 418 | 2,300 |
| `cooking_query` | `review` | 8 | 4 | 0 | 12 |
| `cooking_recipe` | `review` | 414 | 82 | 144 | 640 |
| `datetime_convert` | `review` | 104 | 18 | 30 | 152 |
| `datetime_query` | `review` | 700 | 128 | 176 | 1,004 |
| `email_addcontact` | `sample_other` | 108 | 10 | 24 | 142 |
| `email_query` | `sample_other` | 836 | 146 | 238 | 1,220 |
| `email_querycontact` | `sample_other` | 254 | 32 | 52 | 338 |
| `email_sendemail` | `sample_other` | 708 | 126 | 228 | 1,062 |
| `general_greet` | `direct` | 50 | 4 | 2 | 56 |
| `general_joke` | `direct` | 144 | 30 | 38 | 212 |
| `general_quirky` | `review` | 1,110 | 210 | 338 | 1,658 |
| `iot_cleaning` | `sample_other` | 186 | 38 | 52 | 276 |
| `iot_coffee` | `sample_other` | 248 | 28 | 72 | 348 |
| `iot_hue_lightchange` | `sample_other` | 250 | 44 | 72 | 366 |
| `iot_hue_lightdim` | `sample_other` | 152 | 34 | 42 | 228 |
| `iot_hue_lightoff` | `sample_other` | 306 | 34 | 86 | 426 |
| `iot_hue_lighton` | `sample_other` | 44 | 10 | 6 | 60 |
| `iot_hue_lightup` | `sample_other` | 152 | 24 | 54 | 230 |
| `iot_wemo_off` | `sample_other` | 104 | 10 | 36 | 150 |
| `iot_wemo_on` | `sample_other` | 96 | 14 | 20 | 130 |
| `lists_createoradd` | `sample_other` | 354 | 50 | 78 | 482 |
| `lists_query` | `sample_other` | 396 | 100 | 102 | 598 |
| `lists_remove` | `sample_other` | 328 | 74 | 104 | 506 |
| `music_dislikeness` | `review` | 28 | 4 | 8 | 40 |
| `music_likeness` | `review` | 226 | 32 | 72 | 330 |
| `music_query` | `review` | 308 | 60 | 70 | 438 |
| `music_settings` | `sample_other` | 102 | 16 | 12 | 130 |
| `news_query` | `direct` | 1,006 | 164 | 248 | 1,418 |
| `play_audiobook` | `sample_other` | 300 | 70 | 82 | 452 |
| `play_game` | `sample_other` | 224 | 44 | 70 | 338 |
| `play_music` | `sample_other` | 1,278 | 246 | 352 | 1,876 |
| `play_podcasts` | `sample_other` | 386 | 68 | 126 | 580 |
| `play_radio` | `sample_other` | 566 | 92 | 144 | 802 |
| `qa_currency` | `review` | 284 | 64 | 78 | 426 |
| `qa_definition` | `direct` | 534 | 110 | 114 | 758 |
| `qa_factoid` | `review` | 1,088 | 180 | 282 | 1,550 |
| `qa_maths` | `review` | 156 | 26 | 50 | 232 |
| `qa_stock` | `review` | 304 | 48 | 52 | 404 |
| `recommendation_events` | `review` | 380 | 52 | 86 | 518 |
| `recommendation_locations` | `review` | 346 | 62 | 62 | 470 |
| `recommendation_movies` | `review` | 140 | 24 | 40 | 204 |
| `social_post` | `review` | 566 | 100 | 162 | 828 |
| `social_query` | `review` | 216 | 36 | 50 | 302 |
| `takeaway_order` | `sample_other` | 270 | 40 | 44 | 354 |
| `takeaway_query` | `review` | 244 | 48 | 70 | 362 |
| `transport_query` | `review` | 454 | 72 | 102 | 628 |
| `transport_taxi` | `sample_other` | 200 | 54 | 46 | 300 |
| `transport_ticket` | `review` | 254 | 50 | 70 | 374 |
| `transport_traffic` | `direct` | 234 | 44 | 30 | 308 |
| `weather_query` | `direct` | 1,146 | 252 | 312 | 1,710 |

按语言和划分交叉细分的统计以机器可读报告的 `original_intents` 为准。
