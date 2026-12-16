# 运行 MASSIVE 预标注

该流程将 MASSIVE 1.1 的英文和简体中文原始语句转成可审核的候选记录。数据由 Amazon Science 发布，署名 FitzGerald 等人，数据许可为 CC BY 4.0。 [官方仓库](https://github.com/alexa/massive) · [数据卡和许可](https://huggingface.co/datasets/AmazonScience/massive) · [官方意图定义](https://huggingface.co/datasets/AmazonScience/massive/blob/main/massive.py)

从仓库根目录执行。使用项目虚拟环境中已有的 Python 和 PyYAML。以下命令使用 uv 的现有环境。也可将 `uv --no-cache run --no-sync python` 换成 `.venv/bin/python`。

```bash
# 查看参数、只验证配置、计算真实数据的统计
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --help
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --validate-config
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py --dry-run

# 生成默认批次。输入沿用当前工作区的 MASSIVE 1.1 目录
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py \
    --input-dir intend_model/data/raw/1.1/data \
    --labels data/intent/mappings/labels.json \
    --original-intents data/intent/mappings/massive_intents.json \
    --mapping data/intent/mappings/massive_to_khoj.yaml \
    --output-dir data/intent/annotations \
    --report-dir data/intent/reports \
    --locales en-US zh-CN
```

```bash
# 单独生成另一批次，选择随机种子和配额
uv --no-cache run --no-sync python scripts/intent/prepare_massive.py \
    --seed 123 \
    --output-dir data/intent/annotations/seed-123 \
    --report-dir data/intent/reports/seed-123

uv --no-cache run --no-sync python scripts/intent/prepare_massive.py \
    --max-other-train-groups 10 --direct-review-groups 25 \
    --output-dir data/intent/annotations/quota-10-25 \
    --report-dir data/intent/reports/quota-10-25

# 在独立于 Django 和数据库的环境中运行本模块测试
uv --no-cache run --no-sync python -m pytest -q -c /dev/null --rootdir=. -p no:django --noconftest tests/intent
```

输入目录每种语言有一个 `<locale>.jsonl`，原始意图使用官方字符串名称。数值意图应先用来源数据的 ClassLabel 元信息解析。程序校验文件名对应语言、必需字段、非空文本、意图合法性、同语种 ID 唯一性及同组意图与划分的一致性。异常时打印文件和行号并终止。显式无标签划分 `unlabeled` / `test_unlabeled` 中没有意图的记录单独计入报告，未知划分会报错。真实 V1.1 文件只含 `train`、`dev` 和 `test`。缺少所选语言之一的组写入报告并给出提示，请求单语言时仅校验所选语言。

CLI 显式配额优先于单条规则 `max_train_groups`，单条规则优先于 YAML 默认配额。默认随机种子为 42，Other 每类训练样本最多 20 组，Direct 每类训练人工抽查最多 40 组。抽样先稳定排序，并用种子、策略和意图初始化各自的随机序列。原始划分始终保留。Dev 和 Test 中所有未丢弃的候选记录分别进入审核。

## 结果文件

| 位置 | 内容 |
|---|---|
| `annotations/auto_labeled.jsonl` | Direct 的所有预标注，包括本轮未抽查的训练样本 |
| `annotations/needs_review.jsonl` | Review 候选，建议标签为空 |
| `annotations/sampled_other.jsonl` | Other 入选训练组和 Dev/Test 的 Other 候选 |
| `annotations/excluded_samples.jsonl` | 被抽样排除的训练记录和 Discard 审计记录，附原因 |
| `annotations/review/{train,dev,test}_review.csv` | 可编辑的人工审核队列 |
| `reports/massive_prelabel_report.json` | 版本、输入与配置 SHA-256、数量、抽样参数、完整性和生成文件哈希 |

CSV 使用带 BOM 的 UTF-8 和标准 CSV 转义。`candidate_labels` 是 JSON 数组。可能被表格软件识别为公式的单元格会加上一个单引号，原文已有的起始单引号也会加一层前缀。从原始 CSV 读取时，单元格首字符是单引号就去掉一个，可恢复导出前的值。JSONL 始终保留原文。

输出路径已有生成文件时默认终止。指定新的 `--output-dir` 即可创建新批次，此时报告默认写入该目录的 `reports/` 子目录，仍可用 `--report-dir` 显式指定报告位置。只有在确需更新原生成批次时使用 `--overwrite`，程序会检查旧报告清单中的 CSV 哈希和审核字段。有编辑或无法验证时退出。写入前完成全部校验，先在目标文件系统暂存，再逐个发布，最后发布带文件哈希的报告。若生成过程被强制中止，可用报告哈希确认批次是否完整。发生中断且生成目录仍有 `.massive_prelabel.lock` 时，使用独立目录可立即继续生成。

默认原始数据目录、预标注输出及 JSON 报告均被 Git 忽略。人工审核遵循 [标注规范](labeling_guidelines.md)，本阶段的产物仍是待确认的候选。
