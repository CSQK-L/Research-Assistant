# Khoj 意图识别 PR-2 / PR-3 原型训练报告

2026-12-12 · `feature/intent-recognition-refactor` · `prototype_v1`

**冻结 E5 后，两个分类器都能在现有四类数据上完成学习。** 固定分组划分后，MLP-128 三个种子的内部验证 Macro-F1 为 **86.50% ± 0.06 个百分点**，逻辑回归为 **86.23%**。验证集同时用于选轮次，0.27 个百分点的差距不足以确认非线性分类头有稳定优势。当前最值得投入的是复核标签边界、补足缺失类和建立独立评测集。

**适用范围只有 general、online、automated_task、other。** 本次没有测量独立测试性能，没有设定生产拒识阈值，也没有接入聊天链路。

## 1. 代码与环境调查

初始 Git 工作区干净，未切分支、提交或推送。已有 [路由函数](../../src/khoj/routers/helpers.py#L363) 结合历史、工具权限、用户索引等上下文选择来源与输出。新模块只读取单句，无法替代这些检查。[通用模型加载器](../../src/khoj/utils/helpers.py#L163) 可读本地目录或下载模型，[RAG 编码器](../../src/khoj/processor/embeddings.py) 依赖数据库配置并支持远端服务。新模块独立实例化 Sentence Transformers，避免改动原有检索、记忆、数据库和路由。

数据在 `data/intent/`，上一阶段脚本在 `scripts/intent/`，预标注说明在 [massive_prelabeling.md](massive_prelabeling.md)。复用 `mapping_loader.load_label_config`、`massive_data.sha256_file` 和 `schemas.REVIEW_COLUMNS`。[labels.json](../../data/intent/mappings/labels.json) v1.0 是全局 ID 的唯一来源。[MASSIVE 规则](../../data/intent/mappings/massive_to_khoj.yaml) 仅用于理解来源。本次没有重做预标注。

检查了 `pyproject.toml`、`uv.lock`、实际安装包和本地接口。使用 Python 3.12.3、Torch 2.6.0、Sentence Transformers 3.4.1、Transformers 4.53.3、NumPy 1.26.4、scikit-learn 1.7.0、safetensors 0.5.3、Pillow 12.2.0、PyYAML 6.0.2、psutil 7.0.0、pytest 9.1.1 及已有 SciPy。Pillow 直接绘制 PNG。无新增依赖、升级或锁文件变更。

## 2. 数据来源、审核和泄漏检查

唯一输入为 `data/intent/annotations/review/train_review.csv`，SHA-256 为 `7924cc449ddb891e8b069a5922fbf75db4b99f3058130abba5e18b4e4073c08f`。该文件按 GB18030 解码，原始划分全部为 train。仓库中没有现成的正式训练 JSONL。训练 XLSX 的最终标签为空，预标注 JSONL 没有可直接使用的已审核训练标签。没有使用 dev 或 test 做训练、选择或评估。数据来自 MASSIVE 1.1，Amazon Science，FitzGerald 等人，CC BY 4.0，见[来源说明](massive_prelabeling.md)。

CSV 中 11,040 条 `reviewed` 均为 FALSE，审核人与理由均为空。按逐行标记可用数为 0。**数据负责人在本次任务中明确确认整份训练 CSV 的 final_label 已经人工审核**。本次将确认绑定到上面的文件摘要，保留全部原始字段。没有根据建议标签填充任何记录。批准范围外的样本进入实验的数量为 0。此确认无法替代后续逐条审核记录，文件变化后需要重新审核。

| 全局 ID → 内部索引 | 类别 | 原始 | 合法 | 英文 | 中文 | 内训 EN / ZH | 内验 EN / ZH |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 → 0 | general | 1,595 | 1,593 | 796 | 797 | 634 / 635 | 162 / 162 |
| 2 → 1 | online | 4,600 | 4,595 | 2,301 | 2,294 | 1,842 / 1,837 | 459 / 457 |
| 7 → 2 | automated_task | 1,972 | 1,970 | 986 | 984 | 787 / 786 | 199 / 198 |
| 10 → 3 | other | 2,873 | 2,869 | 1,437 | 1,432 | 1,148 / 1,145 | 289 / 287 |
| | 合计 | 11,040 | 11,027 | 5,520 | 5,507 | 4,411 / 4,403 | 1,109 / 1,104 |

- 原始中英文各 5,520 条，5,520 个双语组。全部来自 MASSIVE。重复 ID、空文本、缺最终标签、非法标签均为 0。CSV 没有原始标签 ID 列，导出时按正式配置查出 ID，载入特征时再次核对。
- 完全相同文本的额外出现次数为 163。划分前隔离 6 种跨标签冲突文本涉及的全部 13 条中文记录，未修改标签。其余重复文本同组保留。与预标注原文按 ID 对照有两处差异，一处零宽字符变为 `??`，一处「我妈」变为「我吗」。按获准 CSV 保留，建议回溯核验。异常检测标出 `massive:zh-CN:492`。
- 有样本的类别中最大与最小之比为 2.88，未触发本次审计的 10 倍告警。没有已覆盖类别低于 20 条。**notes、webpage、code、image、diagram、research、operator 各为 0 条**，没有相应输出或评估能力。默认要求每类至少有两个独立组且两侧都有样本。本次显式启用 `--allow-subset`，仅按支持度建立实验索引。
- 先合并 group_id、MASSIVE 原始编号、template_id、parent_id 和重复文本的传递关系。分组键还合并 NFKC、大小写和标点空白差异，输入编码时保留原文。所有样本有分组依据。用种子 42 的 GroupShuffleSplit 在 128 个候选中按验证比例及各类各语言比例偏差最小选择，要求两侧覆盖四类。没有使用模型结果挑选划分。
- 内训 8,814 条、4,292 个合并组，内验 2,213 条、1,074 个合并组，占 20.07%。样本 ID、原始组、合并组和相同文本的跨集交集均为 0。未标明同源关系的语义改写仍可能漏检。不同训练种子不改变划分。清单摘要为 `3dd02d5fa65eaffc0bafa8620d0dcad33ad93a34b3913a942617a0df0da49ce4`。

## 3. 冻结编码器与缓存

选用 [intfloat/multilingual-e5-small](https://huggingface.co/intfloat/multilingual-e5-small)，支持双语和 CPU，输出 384 维。实际下载与加载的提交为 `614241f622f53c4eeff9890bdc4f31cfecc418b3`。设置 eval、requires_grad_(False) 和 inference_mode，117,653,760 / 117,653,760 个参数冻结。只传原始 text，统一补一次 `query: `，最长 256 token，L2 归一化，Float32。没有把来源、语言、MASSIVE 意图、标签或分组键传给模型。

单独提取进程使用 CPU 4 线程，批量 32，初始化 1.484 秒，编码 29.372 秒，375.43 条/秒，摊销 2.664 毫秒/条。训练和验证矩阵分别为 8,814 × 384 和 2,213 × 384，文件分别为 13,538,432 和 3,399,296 字节。标签为一维 Int64 内部索引。样本 ID 顺序、标签、形状、有限值、非零与单位范数均已检查。

复用前核对源文件、划分清单、JSONL、标签配置和六个缓存文件的 SHA-256，以及 ID 序列、编码器版本、维度、前缀、长度、归一化和数据类型。再次执行实际命中缓存。源数据变化时要求重新审核划分，特征文件损坏或编码参数不同则重新生成。无法确认提交的模型不会自动命中旧缓存。

## 4. 训练与保存

MLP 为 Linear(384, 128) → ReLU → Dropout(0.2) → Linear(128, 4)，输出 logits。实际参数量 (384 + 1) × 128 + (128 + 1) × 4 = 49,796。十一类网络的 50,699 个参数由单测核对。CPU、批量 64、普通交叉熵、AdamW、学习率 0.001、weight decay 0.0001，最多 50 轮。加权选项仅使用内训频数，本轮未开启。Python、NumPy、Torch 和 DataLoader 使用相应模型种子。

验证 Macro-F1 严格提升时写入 safetensors，连续 5 轮未提升停止，回载最佳权重后评估。默认种子 42 的最佳模型 SHA-256 为 `269e9bc0a4cbf68e574a8e4be892a5854ae7d7fff6a41b5e502dc00d6333c063`。线性对照使用 LogisticRegression，C = 1，max_iter = 1000，seed = 42，仅保存系数和截距到 NPZ，禁用 pickle。两个分类器共用特征、标签顺序、内部验证集和评估代码。

## 5. 实验结果

下表均为**内部验证百分比**。P 和 R 取四类宏平均。标准差为三个训练种子的总体标准差，单位为百分点，不代表不同数据划分的波动。

| 模型 | 种子 | 参数量 | 最佳轮 / 停止轮 | Accuracy | Macro-P | Macro-R | Macro-F1 | Weighted-F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 逻辑回归 | 42 | 1,540 | — | 87.48 | 87.51 | 85.20 | 86.23 | 87.36 |
| MLP-128 | 42 | 49,796 | 20 / 25 | 87.66 | 87.03 | 86.18 | 86.59 | 87.66 |
| MLP-128 | 52 | 49,796 | 18 / 23 | 87.44 | 86.13 | 86.82 | 86.45 | 87.48 |
| MLP-128 | 62 | 49,796 | 12 / 17 | 87.62 | 86.88 | 86.08 | 86.45 | 87.56 |
| MLP-128 均值 ± 标准差 | 全部 | | | 87.57 ± 0.10 | 86.68 ± 0.39 | 86.36 ± 0.33 | 86.50 ± 0.06 | 87.57 ± 0.07 |
| MLP-64 | 42 | 24,900 | 24 / 29 | 87.84 | 87.85 | 85.77 | 86.72 | 87.75 |
| MLP-256 | 42 | 99,588 | 15 / 20 | 87.71 | 87.07 | 86.20 | 86.62 | 87.66 |

各类的 Precision / Recall / F1 以百分比列出，列头括号为有效样本数。

| 模型 / 种子 | general (324) | online (916) | automated_task (397) | other (576) |
|---|---:|---:|---:|---:|
| 逻辑回归 / 42 | 81.49 / 70.68 / 75.70 | 86.54 / 92.69 / 89.51 | 95.04 / 91.69 / 93.33 | 86.97 / 85.76 / 86.36 |
| MLP-128 / 42 | 76.80 / 75.62 / 76.21 | 88.54 / 91.05 / 89.77 | 96.05 / 91.94 / 93.95 | 86.71 / 86.11 / 86.41 |
| MLP-128 / 52 | 75.38 / 77.47 / 76.41 | 91.34 / 87.55 / 89.41 | 93.23 / 93.70 / 93.47 | 84.58 / 88.54 / 86.51 |
| MLP-128 / 62 | 78.21 / 75.31 / 76.73 | 88.14 / 91.70 / 89.89 | 92.95 / 92.95 / 92.95 | 88.20 / 84.38 / 86.25 |
| MLP-64 / 42 | 80.82 / 72.84 / 76.62 | 86.75 / 92.90 / 89.72 | 95.80 / 91.94 / 93.83 | 88.01 / 85.42 / 86.70 |
| MLP-256 / 42 | 78.64 / 75.00 / 76.78 | 88.19 / 91.27 / 89.70 | 93.89 / 92.95 / 93.42 | 87.57 / 85.59 / 86.57 |

| 模型 / 种子 | 英文 Accuracy / Macro-F1 (%) | 中文 Accuracy / Macro-F1 (%) |
|---|---:|---:|
| 逻辑回归 / 42 | 87.83 / 86.73 | 87.14 / 85.71 |
| MLP-128 / 42 | 88.10 / 87.27 | 87.23 / 85.89 |
| MLP-128 / 52 | 87.92 / 87.06 | 86.96 / 85.83 |
| MLP-128 / 62 | 87.92 / 86.85 | 87.32 / 86.05 |
| MLP-64 / 42 | 88.37 / 87.40 | 87.32 / 86.02 |
| MLP-256 / 42 | 88.19 / 87.22 | 87.23 / 86.01 |

种子 42 的 MLP-128 和逻辑回归共同错了 242 条。另有 35 条仅逻辑回归出错，31 条仅 MLP 出错。宽度 64 的单次表现略高，尚无跨种子的宽度对比依据。

默认 MLP 首轮至第 20 轮训练损失从 1.2291 降至 0.3636，验证损失从 1.0741 降至 0.3811。第 25 轮两者仍降至 0.3492 和 0.3757，验证 Macro-F1 已从 0.8659 回落至 0.8637。没有明显发散，后期分类收益停滞，有继续拟合训练集的风险。按选定指标保留第 20 轮。

![验证 Macro-F1 曲线](prototype_v1/macro_f1_curve.png)

[训练损失](prototype_v1/train_loss.png) · [验证损失](prototype_v1/validation_loss.png) · [准确率曲线](prototype_v1/accuracy_curve.png)

## 6. 混淆、错误和置信度

下文采用预先指定的 MLP-128、种子 42。2,213 条中正确 1,940 条，错误 273 条。每行是真实类别，列为预测。单元格显示英文 / 中文数量。

| 真实类别 | general | online | automated_task | other |
|---|---:|---:|---:|---:|
| general | 126 / 119 | 22 / 23 | 2 / 3 | 12 / 17 |
| online | 24 / 23 | 415 / 419 | 2 / 0 | 18 / 15 |
| automated_task | 2 / 4 | 6 / 6 | 185 / 180 | 6 / 8 |
| other | 10 / 11 | 25 / 26 | 3 / 5 | 251 / 245 |

![行归一化混淆矩阵](prototype_v1/confusion_matrix_normalized.png)

[计数混淆矩阵](prototype_v1/confusion_matrix.png)

- general 与 online 双向错分 92 条，约占全部错误的三分之一。general 支持度最低，尤其容易被识别为 online。online 与 other 双向错分 84 条。other 错入 general、online、automated_task 分别为 21、51、8 条，反向分别为 29、33、14 条。
- 英文 1,109 条，中文 1,104 条，各类支持度差异至多两条。中文 Macro-F1 低约 1.38 个百分点。两种语言各有 162 条 general，中文多错 7 条，其中转入 other 的数量为 17 对 12。不能仅据此将差距归因于语言或模型。
- general/code、notes/online、online/webpage、online/research、image/diagram 以及 other 与未覆盖类别的边界无法评估。不能将缺失类别的混淆计作零。
- 真实 other 内训样本中 social_post 占 454/2,293，还有交通购票、音乐偏好等语音助手场景。现有支持度不能说明覆盖了真实 Khoj 的未知、上下文依赖、多目标和权限受限请求。

以下均取自 `models/intent/prototype_v1/seed_42/misclassified_samples.jsonl`。分数为未校准的最大 Softmax 概率。

| 原文 | 标注 → 预测 | 分数 | 复核重点 |
|---|---|---:|---|
| who will win this presidential election | general → online | 0.992 | 时效性事实、推测与稳定知识的边界 |
| 打篮球是什么感觉 | online → general | 0.908 | 体验描述是否需要检索 |
| 火车订票 | online → other | 0.961 | 查票信息与代办购票的区别 |
| 我需要你把 c. s. t. 早上九点转换成 e. s. t. 时间 | general → automated_task | 0.797 | 有时间词，缺少创建任务的要求 |
| 确认闹钟时间 | other → automated_task | 0.933 | 设备查询与创建定时任务 |
| tell me the best player of basketball of this week | other → online | 0.997 | 当前信息查询与语境不明确的边界 |

时间词、闹钟等可能形成捷径，当前错误样本不能证明模型依赖某一关键词。建议补充保留相同词汇、只改变目标动作的双语对照。上述疑点没有用于更改验证标签或删除样本。

### 选择性分类探索

仅当预测非 other 且最大概率达到阈值时计入覆盖。覆盖率以全部验证样本为分母，选择性准确率仅在覆盖子集计算，风险为其补数。无覆盖时准确率和风险为 null。

| 阈值 | 覆盖率 % | 拒识率 % | 选择性准确率 % | 选择性风险 % | 真实 other 被接受数 |
|---:|---:|---:|---:|---:|---:|
| 0.50 | 71.85 | 28.15 | 89.12 | 10.88 | 69 |
| 0.60 | 66.74 | 33.26 | 91.60 | 8.40 | 50 |
| 0.70 | 61.95 | 38.05 | 93.14 | 6.86 | 41 |
| 0.80 | 54.36 | 45.64 | 94.93 | 5.07 | 29 |
| 0.85 | 48.67 | 51.33 | 95.82 | 4.18 | 21 |
| 0.90 | 41.39 | 58.61 | 97.16 | 2.84 | 10 |
| 0.95 | 29.78 | 70.22 | 98.18 | 1.82 | 3 |

即使 0.95 仍有高置信度误接收，且只覆盖不到三成。四类子集的分数不能推断新增七类后的风险。没有执行 Temperature Scaling 或生产阈值选择。

## 7. 独立 CPU 推理

Intel Core Ultra 5 225H，WSL Ubuntu，Torch 4 线程，使用本地已缓存的 E5 和默认 MLP 权重。新 Python 进程在依赖导入后开始计时，未清空 OS 文件缓存，不含网络下载。冷启动单次加载 E5 1,074.02 ms，MLP 含校验 1.76 ms，构造总计 1,075.89 ms。首个请求编码 27.02 ms，分类头 0.148 ms，完整 27.22 ms。从构造到首个结果约 1.10 秒。

打乱验证文本使用种子 42，预热 10 次，逐条调用 200 次。总耗时从调用 predict 前到返回，含两阶段和结果组装。分类头时间包括张量转换和 Softmax。

| 热启动，毫秒 | Mean | P50 | P95 | P99 |
|---|---:|---:|---:|---:|
| E5 | 7.548 | 7.175 | 10.261 | 12.373 |
| MLP | 0.090 | 0.075 | 0.169 | 0.356 |
| 完整分类 | 7.673 | 7.332 | 10.380 | 12.480 |

另取 256 条按 32 条批量编码，吞吐量 386.91 条/秒。加载前后进程 RSS 从 659.25 MiB 上升至 938.92 MiB，增量 279.68 MiB，未测峰值。E5 权重 470,641,600 字节，分类头权重 199,520 字节。完整耗时主要来自编码阶段。没有测量 Khoj 聊天端到端延迟或 LLM 调用成本。

## 8. 文件变更与本地产物

除 `.gitignore` 外均为新增。下列脚本在 `scripts/intent/`，运行时模块在 `src/khoj/processor/intent/`。

| 文件 | 职责 |
|---|---|
| `.gitignore` | 忽略内部划分、缓存、模型和逐条预测 |
| `configs/intent/mlp_prototype.yaml` | 默认模型及训练参数 |
| `src/khoj/processor/intent/__init__.py` | 独立包入口 |
| `encoder.py` | 冻结模型、文本前缀、版本和向量检查 |
| `model.py` | 网络及安全权重、配置加载 |
| `classifier.py` | 单条和批量候选预测、分段计时 |
| `prepare_training_data.py` | 审核、质量统计、分组划分、清单 |
| `generate_embeddings.py` | 特征生成、缓存与对齐校验 |
| `train_mlp.py` | 可复现训练、验证和早停 |
| `train_logistic_regression.py` | 线性基线及参数导出 |
| `evaluate_model.py` | 回载评估、实验清单、分语言指标、阈值探索、错误导出 |
| `plots.py` | 无界面绘制曲线和混淆矩阵 |
| `predict_intent.py` | 单条命令行预测 |
| `benchmark_intent.py` | CPU 延迟、吞吐量和内存基准 |
| `tests/intent/test_training_data.py` | 最终标签、冲突隔离、来源分组和复现 |
| `tests/intent/test_encoder.py` | 离线替身、向量检查、顺序和缓存 |
| `tests/intent/test_training.py` | 网络、训练与回载、线性对照、评估、推理与基准 |
| `docs/intent_recognition/prototype_training_report.md` | 本报告和可运行说明 |
| `docs/intent_recognition/prototype_v1/train_loss.png` | 默认模型训练损失 |
| `docs/intent_recognition/prototype_v1/validation_loss.png` | 默认模型内部验证损失 |
| `docs/intent_recognition/prototype_v1/accuracy_curve.png` | 训练与验证准确率 |
| `docs/intent_recognition/prototype_v1/macro_f1_curve.png` | 验证宏 F1 及最佳轮次 |
| `docs/intent_recognition/prototype_v1/confusion_matrix.png` | 错分计数 |
| `docs/intent_recognition/prototype_v1/confusion_matrix_normalized.png` | 按真实类别归一化的矩阵 |

本地生成文件不纳入 Git。保留审核 CSV、划分和特征目录以便训练及复评。单独预测只需要 MLP 实验目录和对应 E5 快照。

- `data/intent/processed/prototype_v1/` 下有 quality_report.json、train.jsonl、validation.jsonl、split_manifest.json。
- `data/intent/embeddings/prototype_v1/` 下有 train 与 validation 的 embeddings.npy、labels.npy、sample_ids.json 及共享 embedding_manifest.json。
- `models/intent/prototype_v1/seed_{42,52,62}/`、`models/intent/mlp_{64,256}/seed_42/` 和 `models/intent/logistic_baseline/` 分别保存权重、模型与训练配置、编码配置、实验标签、manifest.json、metrics.json、混淆矩阵 JSON 和两张 PNG、misclassified_samples.jsonl。MLP 另有 training_history.json 和四张曲线图，默认种子 42 另有 benchmark.json。`models/intent/recheck_42/` 为独立复评导出。

## 9. 验证

从仓库根目录执行。常规意图测试使用人工小样本和本地替身，关闭仓库全局 Django 数据库夹具。

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 HF_HUB_OFFLINE=1 \
  .venv/bin/python -m pytest -q -c /dev/null --rootdir=. -p no:django --noconftest tests/intent --tb=short

PGCONNECT_TIMEOUT=4 HF_HUB_OFFLINE=1 \
  .venv/bin/python -m pytest -q --maxfail=1 --tb=short
```

- 意图测试 **63 项，63 通过，0 失败**。新增 Python 文件通过 Ruff 检查与格式化校验，七个 CLI 的 --help 正常。测试暴露的源数据变更未阻止缓存复用、文件批准模式下空 final_label 可回退到 ID 两个问题均已修复。
- 项目全量测试在 `tests/evals/memory/test_eval_adapters.py::test_locomo_loader` 初始化数据库时中断。沙箱外复试也无法连接 localhost:5432，PostgreSQL 超时，1 个 setup error、2 个跳过，其余未执行。WSL 无可用 Docker 接口。没有为测试修改数据库或项目设置。
- 第二次实际划分的两份 JSONL 与清单逐字节一致。重训 MLP-128 / 42 后权重、指标及错误文件逐字节一致。MLP 和逻辑回归的独立回载评估均复现 metrics.json。未触碰保留的测试集。
- 逐一核对六组实验的特征清单、权重哈希、混淆矩阵、错误总数和 PNG 完整性。取前 16 条内部验证文本用真实 E5 验证，单条和批量的预测类别全部一致，最大概率绝对差为 6.56 × 10⁻⁷。重新编码与缓存的向量分量最大绝对差为 5.96 × 10⁻⁸。

## 10. 运行方法

以下 Bash 命令使用仓库现有虚拟环境，从项目根目录运行。可用 `uv --no-cache run --no-sync python` 代替 `.venv/bin/python`。为保护已有结果，示例在忽略目录内创建新的实验目录。摘要只适用于已确认的这份 CSV，切勿自动计算新摘要来绕过审核。新的逐行审核文件使用 reviewed=true 和最终标签，不需要文件级确认。全类数据具备后去掉 --allow-subset。

```bash
set -e
mkdir -p models/intent
run=$(mktemp -d models/intent/replay.XXXXXX)
py=.venv/bin/python
export OMP_NUM_THREADS=4 OPENBLAS_NUM_THREADS=1
rev=614241f622f53c4eeff9890bdc4f31cfecc418b3
# 当前机器已有该快照。新机器第一次运行需允许 Hugging Face 下载。
export HF_HUB_OFFLINE=1

"$py" scripts/intent/prepare_training_data.py \
  --input data/intent/annotations/review/train_review.csv \
  --labels data/intent/mappings/labels.json \
  --approved-sha256 7924cc449ddb891e8b069a5922fbf75db4b99f3058130abba5e18b4e4073c08f \
  --allow-subset --seed 42 --validation-ratio 0.2 --output-dir "$run/data"

"$py" scripts/intent/generate_embeddings.py \
  --data-dir "$run/data" --output-dir "$run/features" \
  --model-name intfloat/multilingual-e5-small --model-revision "$rev" \
  --batch-size 32 --device cpu

export OMP_NUM_THREADS=1
for seed in 42 52 62; do
  "$py" scripts/intent/train_mlp.py --embedding-dir "$run/features" \
    --config configs/intent/mlp_prototype.yaml --seed "$seed" \
    --output-dir "$run/seed_$seed"
done

"$py" scripts/intent/train_logistic_regression.py --embedding-dir "$run/features" \
  --seed 42 --output-dir "$run/logistic_baseline"

for width in 64 256; do
  "$py" scripts/intent/train_mlp.py --embedding-dir "$run/features" \
    --seed 42 --hidden-dim "$width" --output-dir "$run/mlp_$width"
done

"$py" scripts/intent/evaluate_model.py --model-dir "$run/seed_42" \
  --embedding-dir "$run/features" --output-dir "$run/recheck"
export OMP_NUM_THREADS=4
"$py" scripts/intent/predict_intent.py --model-dir "$run/seed_42" \
  --query "请帮我查询今天的新闻"
"$py" scripts/intent/benchmark_intent.py --model-dir "$run/seed_42" \
  --input "$run/data/validation.jsonl" --output "$run/benchmark.json"
```

直接使用本次已训练权重可运行以下命令。

```bash
HF_HUB_OFFLINE=1 OMP_NUM_THREADS=4 .venv/bin/python scripts/intent/predict_intent.py \
  --model-dir models/intent/prototype_v1/seed_42 --query "请帮我查询今天的新闻"
```

本次实际输出候选 online，全局 ID 2，分数 0.987039。Python 调用可复用同一实例。空字符串会抛出 ValueError，批量调用返回每条摊销时间。

```python
from khoj.processor.intent.classifier import IntentClassifier

classifier = IntentClassifier("models/intent/prototype_v1/seed_42")
one = classifier.predict("请帮我查询今天的新闻")
batch = classifier.predict_batch(["请帮我查询今天的新闻", "What is recursion?"])
```

## 11. PR-4 前的决策

可以继续做离线拒识机制和评测接口的原型。暂不具备确定线上策略或接管路由的条件。

1. 补齐缺失七类，优先采集个人检索与公开检索、指定网页与搜索、执行代码与解释代码、绘图与结构图、单次查询与研究的双语近邻样本。
2. 复核高置信错误和冲突记录，保留审核人、理由与状态。扩充 other 的未知意图、权限不足、复合目标、省略指代和任务取消，单独建设挑战集。
3. 固定来源组并检查跨集合重复，建立独立验证、校准和最终测试协议。现有 dev/test 仍为保留资源，正式审核及隔离验证完成前不能宣称已有可用的独立测试结论。
4. 在独立校准集上评估概率校准和分意图误接收成本，再用锁定测试集比较线性模型和 MLP。当前报告只支持四类内部实验结论。
