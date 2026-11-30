"""Tile generated images into one labelled contact sheet for review.
Run with ComfyUI's Python (has PIL):
  ~/ai-studio/comfyui/.venv/bin/python -I contact_sheet.py OUT.jpg "<glob>" ["<glob>" ...] [--cols 5] [--size 300]
Example: ... contact_sheet.py ~/Desktop/AI素材/pixel-biohazard/_contact_sheets/sheet_v3.jpg "~/Desktop/AI素材/pixel-biohazard/characters/*/*_v3_*.png"
"""
import glob, os, sys
from PIL import Image, ImageDraw

args = sys.argv[1:]
cols = int(args[args.index("--cols") + 1]) if "--cols" in args else 5
T = int(args[args.index("--size") + 1]) if "--size" in args else 300
args = [a for i, a in enumerate(args) if a not in ("--cols", "--size") and (i == 0 or args[i - 1] not in ("--cols", "--size"))]
out, patterns = os.path.expanduser(args[0]), args[1:]
files = sorted(f for p in patterns for f in glob.glob(os.path.expanduser(p)))
if not files:
    sys.exit("no files matched")
rows = (len(files) + cols - 1) // cols
sheet = Image.new("RGB", (cols * T, rows * (T + 22)), "white")
d = ImageDraw.Draw(sheet)
for i, f in enumerate(files):
    im = Image.open(f).convert("RGB")
    im.thumbnail((T, T))
    x, y = (i % cols) * T, (i // cols) * (T + 22)
    sheet.paste(im, (x + (T - im.width) // 2, y + (T - im.height) // 2))
    d.text((x + 3, y + T + 4), os.path.basename(f).replace("_00001_.png", "")[:44], fill="black")
os.makedirs(os.path.dirname(out), exist_ok=True)
sheet.save(out, quality=88)
print(len(files), "images ->", out)
