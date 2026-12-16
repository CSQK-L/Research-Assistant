"""Headless PNG charts using Khoj's existing Pillow dependency."""

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INK = "#172e46"
TEAL = "#007969"
BLUE = "#2863cb"


def canvas(width: int, height: int, title: str):
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    draw.font = ImageFont.load_default(size=16)
    draw.text((28, 22), title, fill=INK, font=ImageFont.load_default(size=23))
    return image, draw


def matrix_plot(folder: Path, matrix: np.ndarray, names: list[str], normalized: bool) -> None:
    n = len(names)
    w, h = 148, 76
    title = "Internal validation   /   True rows, predicted columns"
    image, draw = canvas(190 + n * w, 115 + n * h, title + ("   /   Row %" if normalized else "   /   Count"))
    for i, name in enumerate(names):
        draw.text((155, 94 + h * (i + 0.5)), name, fill=INK, anchor="rm")
        draw.text((170 + w * (i + 0.5), 71), name, fill=INK, anchor="mm")
    for (i, j), value in np.ndenumerate(matrix):
        level = value if normalized else value / max(matrix.max(), 1)
        x, y = 170 + w * j, 94 + h * i
        draw.rectangle((x, y, x + w - 2, y + h - 2), fill=tuple(int(245 - level * v) for v in (228, 158, 110)))
        text = f"{value:.1%}" if normalized else str(value)
        draw.text((x + w / 2, y + h / 2), text, fill="white" if level > 0.57 else INK, anchor="mm")
    image.save(folder / ("confusion_matrix_normalized.png" if normalized else "confusion_matrix.png"))


def learning_curves(folder: Path, history: list[dict], best: int) -> None:
    for filename, title, keys in [
        ("train_loss", "Training loss", ["train_loss"]),
        ("validation_loss", "Internal validation loss", ["validation_loss"]),
        ("accuracy_curve", "Accuracy", ["train_accuracy", "validation_accuracy"]),
        ("macro_f1_curve", "Internal validation macro-F1", ["validation_macro_f1"]),
    ]:
        image, draw = canvas(870, 455, title)
        n = len(history)
        top = max(r[k] for r in history for k in keys) * 1.05 if filename.endswith("loss") else 1

        def x(i):
            return 86 + 740 * i / max(n - 1, 1)

        for i in range(6):
            y = 385 - i * 62
            draw.line((86, y, 826, y), fill="#dae4ed")
            draw.text((72, y), f"{top * i / 5:.2f}", fill=INK, anchor="rm")
        for i in range(0, n, max(1, n // 10)):
            draw.text((x(i), 400), str(i + 1), fill=INK, anchor="mt")
        draw.text((456, 425), "Epoch", fill=INK, anchor="mt")
        draw.line((x(best - 1), 75, x(best - 1), 385), fill="#b5681a", width=2)
        draw.text((800, 32), f"Best epoch {best}", fill="#994a0a", anchor="rm")
        for key in keys:
            train = key.startswith("train_")
            color = TEAL if train else BLUE
            draw.text((455 if train else 545, 32), "Train" if train else "Validation", fill=color, anchor="lm")
            points = [(x(i), 385 - r[key] * 310 / max(top, 1e-8)) for i, r in enumerate(history)]
            draw.line(points, fill=color, width=3)
            for a, b in points:
                draw.ellipse((a - 2, b - 2, a + 2, b + 2), fill=color)
        image.save(folder / f"{filename}.png")
