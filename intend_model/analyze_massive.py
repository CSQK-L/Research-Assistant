import json
from collections import Counter
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
RAW_DATA_DIR = DATA_DIR / "raw" / "1.1" / "data"
LOCALES = ("en-US", "zh-CN")


def analyze_dataset(path: Path) -> dict:
    intent_counter = Counter()
    partition_counter = Counter()

    with path.open(encoding="utf-8") as dataset:
        for line in dataset:
            if line.strip():
                record = json.loads(line)
                intent_counter[record["intent"]] += 1
                partition_counter[record["partition"]] += 1

    return {
        "total": sum(partition_counter.values()),
        "partition_distribution": dict(partition_counter),
        "intent_distribution": dict(intent_counter.most_common()),
    }


def main() -> None:
    statistics = {}
    for locale in LOCALES:
        summary = analyze_dataset(RAW_DATA_DIR / f"{locale}.jsonl")
        statistics[locale] = summary

        print(f"\n{locale}")
        print("Total:", summary["total"])
        print("\nPartition distribution:")
        for name, count in summary["partition_distribution"].items():
            print(name, count)
        print("\nIntent distribution:")
        for name, count in summary["intent_distribution"].items():
            print(name, count)

    output_path = DATA_DIR / "massive_statistics.json"
    output_path.write_text(json.dumps(statistics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"\nStatistics saved to {output_path}")


if __name__ == "__main__":
    main()
