"""Measures the contrast of every text over what is really painted behind it (glass, pictures, blur):  python3 contrast.py <folder> [name]
shots.mjs --measure leaves two files for each page there: the page without its texts, and the place and colour of each text."""
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def light(rgb: np.ndarray) -> np.ndarray:
    v = rgb / 255
    v = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return v @ np.array([0.2126, 0.7152, 0.0722])


folder, only = Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else ""
lowest: dict[str, float] = {}
for file in sorted(folder.glob(f"*{only}*-texts.json")):
    name = file.name.removesuffix("-texts.json")
    picture = np.asarray(Image.open(folder / f"{name}-bg.png").convert("RGB"), float)
    bad: dict[str, float] = {}
    for text in json.loads(file.read_text()):
        x, y, w, h = (round(v * 2) for v in text["box"])
        ground = picture[max(y, 0) : y + h, max(x, 0) : x + w].reshape(-1, 3)
        if not len(ground):
            continue
        parts = [float(v) for v in re.findall(r"[\d.]+", text["color"])]
        alpha = (parts[3] if len(parts) > 3 else 1) * text["alpha"]
        ink = np.array(parts[:3]) * alpha + ground * (1 - alpha)
        a, b = light(ink), light(ground)
        ratio = (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)
        worst = float(np.percentile(ratio, 2))
        lowest[name] = min(lowest.get(name, 99), worst)
        if worst < (3 if text["size"] >= 24 else 4.5):
            key = f'{text["cls"]}: {text["text"]}'
            bad[key] = min(bad.get(key, 99), worst)
    print(f"{name}: lowest {lowest.get(name, 0):.1f}", *[f"\n   {v:.2f}  {k}" for k, v in sorted(bad.items(), key=lambda item: item[1])[:12]])
