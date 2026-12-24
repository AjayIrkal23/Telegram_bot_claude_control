"""Draws the two made-up desktop wallpapers and their blurred copies, the "ambience" behind the glass: python3 walls.py"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ASSETS = Path(__file__).resolve().parent.parent / "assets"
W, H = 1920, 1080


def silk(seed: float, turn: float) -> tuple[np.ndarray, np.ndarray]:
    """A folded cloth: a slow field, bent by itself twice, and the light that falls on its slope."""
    y, x = np.mgrid[0:H, 0:W] / H
    u = x * np.cos(turn) + y * np.sin(turn)
    v = -x * np.sin(turn) + y * np.cos(turn)
    a = np.sin(1.7 * u + 1.1 * np.sin(1.3 * v + seed) + seed)
    b = np.sin(2.1 * v + 1.4 * a + 0.7 * seed)
    f = np.sin(3.1 * u + 1.9 * b + 0.9 * np.sin(2.3 * v - seed))
    height = 0.62 * f + 0.38 * np.sin(4.4 * v + 2.2 * f + seed)
    gy, gx = np.gradient(height, 1 / H)
    light = (-0.55 * gx - 0.65 * gy + 2.6) / np.sqrt(gx**2 + gy**2 + 6.8)
    return (height + 1) / 2, np.clip(light, 0, 1.2)


def save_ground(picture: np.ndarray, name: str) -> None:
    """Small and without loss: a lossy file shows blocks in so slow a run of colour. The browser enlarges it smoothly."""
    small = Image.fromarray(np.clip(picture, 0, 255).astype("uint8")).resize((480, 270), Image.LANCZOS)
    small.save(ASSETS / f"{name}.webp", lossless=True, method=6)


def paint(name: str, stops: list[str], day: list[str], seed: float, turn: float, dark: float) -> None:
    height, light = silk(seed, turn)
    rgb = np.array([[int(s[i : i + 2], 16) for i in (1, 3, 5)] for s in stops], float)
    level = np.clip(0.30 * height + 0.70 * light - dark, 0, 1)
    at = np.linspace(0, 1, len(stops))
    out = np.stack([np.interp(level, at, rgb[:, i]) for i in range(3)], -1)
    out += np.random.default_rng(1).normal(0, 0.9, out.shape)
    picture = Image.fromarray(np.clip(out, 0, 255).astype("uint8"))
    picture.save(ASSETS / f"wall-{name}.jpg", quality=90)
    small = picture.resize((240, 135), Image.LANCZOS).filter(ImageFilter.GaussianBlur(9))
    wide = np.asarray(small.resize((960, 540), Image.BICUBIC), float)
    save_ground(wide, f"blur-{name}")
    tone = np.clip((wide @ np.array([0.3, 0.6, 0.1]) - 12) / 120, 0, 1)
    pale = np.array([[int(s[i : i + 2], 16) for i in (1, 3, 5)] for s in day], float)
    save_ground(np.stack([np.interp(tone, np.linspace(0, 1, len(pale)), pale[:, i]) for i in range(3)], -1), f"day-{name}")



def grain() -> None:
    """A tile of fine grain over the ground: 8 bits are too few for a slow run of colour, and bars would show."""
    dots = np.random.default_rng(3).integers(0, 5, (256, 256)).astype("uint8")
    Image.merge("LA", (Image.fromarray(np.where(dots % 2, 255, 0).astype("uint8")), Image.fromarray(dots))).save(ASSETS / "grain.png")


grain()
paint("mercy", ["#050D11", "#0B2229", "#17474F", "#3B7F88", "#A9D6D3"], ["#BBD5D8", "#D3E5E6", "#E9F2F2", "#F8FBFB"], 0.6, 0.5, 0.24)
paint("girni", ["#0C0A09", "#211A16", "#46352A", "#87694D", "#DCC4A0"], ["#DDD0BF", "#E9E0D4", "#F3EEE7", "#FBF9F6"], 4.1, 0.35, 0.22)
