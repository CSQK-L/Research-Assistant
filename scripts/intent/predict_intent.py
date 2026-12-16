"""Print one candidate intent with uncalibrated probabilities and measured latencies."""

import argparse
import json
from dataclasses import asdict
from pathlib import Path

from khoj.processor.intent.classifier import IntentClassifier

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--query", required=True)
    args = parser.parse_args()
    result = IntentClassifier(args.model_dir, args.device).predict(args.query)
    print(json.dumps(dict(query=args.query, **asdict(result)), ensure_ascii=False, indent=2))
