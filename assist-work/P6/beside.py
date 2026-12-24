"""beside.py out.png height file…: pictures side by side at one height."""
import sys
from PIL import Image

out, height, *files = sys.argv[1:]
height = int(height)
pics = [Image.open(f).convert("RGB") for f in files]
pics = [p.resize((round(p.width * height / p.height), height), Image.LANCZOS) for p in pics]
sheet = Image.new("RGB", (sum(p.width for p in pics) + 10 * (len(pics) - 1), height), (255, 0, 255))
x = 0
for p in pics:
    sheet.paste(p, (x, 0))
    x += p.width + 10
sheet.save(out)
