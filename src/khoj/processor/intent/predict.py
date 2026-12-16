"""使用已训练的 MLP 预测问题类别，省略问题时进入交互模式。"""

import argparse
import os
from pathlib import Path

DEFAULT_MODEL_DIR = Path(__file__).resolve().parents[4] / "models/intent/prototype_v1/seed_42"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", nargs="?", help="要分类的问题")
    parser.add_argument("--model-dir", type=Path, default=DEFAULT_MODEL_DIR, help="MLP 模型目录")
    args = parser.parse_args()
    if args.query is not None and not args.query.strip():
        parser.error("问题不能为空")
    if not (args.model_dir / "model.safetensors").is_file():
        parser.error(f"找不到 MLP 权重，请检查模型目录 {args.model_dir}")

    # Use the cached E5 snapshot without contacting the Hub on every startup.
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    from khoj.processor.intent.classifier import IntentClassifier

    classifier = IntentClassifier(args.model_dir)

    def predict(query: str) -> None:
        result = classifier.predict(query)
        print(f"预测类别：{result.label}（置信度 {result.confidence:.2%}）")

    if args.query is not None:
        '''单次模式,用户直接在命令行传入query'''
        predict(args.query)
        return

    print("输入问题后按回车，输入 /exit 退出。")
    while True:
        try:
            query = input("问题 > ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if query.lower() in {"/exit", "exit", "quit"}:
            break
        if query:
            predict(query)


if __name__ == "__main__":
    main()
