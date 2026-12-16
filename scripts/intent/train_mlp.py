"""Fit an MLP to frozen features and reload the best internal validation checkpoint."""

import argparse
import logging
import random
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import torch
import yaml
from safetensors.torch import save_file
from sklearn.metrics import f1_score
from torch import nn
from torch.utils.data import DataLoader, TensorDataset

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from khoj.processor.intent.model import IntentMLP
from scripts.intent.evaluate_model import evaluate_saved, new_folder, start_experiment
from scripts.intent.generate_embeddings import load_features
from scripts.intent.plots import learning_curves
from scripts.intent.prepare_training_data import DEFAULT_LABELS, write_json


def epoch(
    model: IntentMLP,
    loader: DataLoader,
    criterion: nn.CrossEntropyLoss,
    device: str,
    optimizer: torch.optim.Optimizer | None = None,
) -> dict:
    model.train(optimizer is not None)
    total = denominator = 0.0
    truth, pred = [], []
    with torch.inference_mode(optimizer is None):
        for x, y in loader:
            x, y = x.to(device), y.to(device)
            if optimizer is not None:
                optimizer.zero_grad()
            logits = model(x)
            loss = criterion(logits, y)
            if optimizer is not None:
                loss.backward()
                optimizer.step()
            weight = len(y) if criterion.weight is None else criterion.weight[y].sum().item()
            total += loss.item() * weight
            denominator += weight
            truth.extend(y.tolist())
            pred.extend(logits.argmax(1).tolist())
    correct = int(np.sum(np.equal(truth, pred)))
    return dict(
        loss=total / denominator,
        correct=correct,
        accuracy=correct / len(truth),
        macro_f1=float(f1_score(truth, pred, average="macro", zero_division=0)),
    )


def train(embedding_dir: Path, output_dir: Path, config: dict, labels: Path = DEFAULT_LABELS) -> dict:
    meta, parts = load_features(embedding_dir, labels)
    cfg = config["training"]
    if (
        cfg["optimizer"] != "adamw"
        or cfg["early_stopping_metric"] != "macro_f1"
        or min(cfg["max_epochs"], cfg["early_stopping_patience"]) < 1
    ):
        raise ValueError("Use adamw, macro_f1 and positive epochs/patience")
    new_folder(output_dir)
    seed = cfg["seed"]
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    loaders = {}
    for name, (x, y, _) in parts.items():
        ds = TensorDataset(torch.from_numpy(x), torch.from_numpy(y))
        loaders[name] = DataLoader(
            ds, batch_size=cfg["batch_size"], shuffle=name == "train", generator=torch.Generator().manual_seed(seed)
        )
    device = cfg["device"]
    dims = dict(input_dim=parts["train"][0].shape[1], num_classes=len(meta["labels"]), **config["model"])
    model = IntentMLP(**dims).to(device)
    count = sum(p.numel() for p in model.parameters())
    if count != (dims["input_dim"] + 1) * dims["hidden_dim"] + (dims["hidden_dim"] + 1) * dims["num_classes"]:
        raise ValueError("Unexpected MLP parameter count")
    weights = None
    if cfg["class_weighted_loss"]:
        freq = np.bincount(parts["train"][1], minlength=dims["num_classes"])
        weights = torch.tensor(freq.sum() / (freq * len(freq)), dtype=torch.float32, device=device)
    criterion = nn.CrossEntropyLoss(weight=weights)
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg["learning_rate"], weight_decay=cfg["weight_decay"])
    history = []
    best_score = -1
    best_epoch = 0
    checkpoint = output_dir / "model.safetensors"
    for i in range(1, cfg["max_epochs"] + 1):
        start = perf_counter()
        record = {"epoch": i, "learning_rate": optimizer.param_groups[0]["lr"]}
        for name, loader in loaders.items():
            result = epoch(model, loader, criterion, device, optimizer if name == "train" else None)
            record.update({f"{name}_{k}": v for k, v in result.items()})
        record["epoch_seconds"] = perf_counter() - start
        logging.info("%s", record)
        history.append(record)
        write_json(output_dir / "training_history.json", history)
        if record["validation_macro_f1"] > best_score:
            best_score = record["validation_macro_f1"]
            best_epoch = i
            save_file(model.state_dict(), checkpoint)
        elif i - best_epoch >= cfg["early_stopping_patience"]:
            break
    start_experiment(
        output_dir,
        embedding_dir,
        meta,
        checkpoint,
        dims,
        cfg,
        count,
        kind="mlp",
        best_epoch=best_epoch,
        best_metrics=history[best_epoch - 1],
    )
    learning_curves(output_dir, history, best_epoch)
    return evaluate_saved(output_dir, parts["validation"], output_dir)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding-dir", type=Path, required=True)
    parser.add_argument("--labels", type=Path, default=DEFAULT_LABELS)
    parser.add_argument("--config", type=Path, default=Path("configs/intent/mlp_prototype.yaml"))
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--hidden-dim", type=int)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    config = yaml.safe_load(args.config.read_text(encoding="utf-8"))
    if args.seed is not None:
        config["training"]["seed"] = args.seed
    if args.hidden_dim is not None:
        config["model"]["hidden_dim"] = args.hidden_dim
    train(args.embedding_dir, args.output_dir, config, args.labels)
