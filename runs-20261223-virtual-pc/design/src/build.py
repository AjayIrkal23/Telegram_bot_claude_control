"""Writes all pages: python3 -B build.py"""
import importlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE / "pages")]
OUT = HERE.parent / "pages"

for source in sorted((HERE / "pages").glob("*.py")):
    for name, text in importlib.import_module(source.stem).build().items():
        (OUT / f"{name}.html").write_text(text)
        print(name, end=" ")
print()
