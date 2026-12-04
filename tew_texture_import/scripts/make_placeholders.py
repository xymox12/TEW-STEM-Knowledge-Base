"""Write plain checker images wherever your own artwork is missing. Never overwrites.

These stand in for art in a fresh clone. They contain nothing from the game.
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
import config  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

WANTED = (
    ("pl0020/sheet/pl0020_tools_start.png", 2048, (150, 90, 50)),
    ("art/clothes/pl0020_clothes_user_composite.png", 1920, (60, 110, 110)),
    ("art/clothes/user_mask.png", 1920, None),          # white: replace the whole sheet
    ("stem/looks/_template/clothes.png", 3840, (90, 90, 120)),
    ("stem/looks/_template/hair.png", 2048, (110, 80, 60)),
    ("stem/looks/_template/beard.png", 2048, (80, 60, 50)),
    ("stem/looks/_template/boots.png", 2048, (150, 90, 50)),
)


def checker(size, colour):
    if colour is None:
        return Image.new("L", (size, size), 255)
    img = Image.new("RGB", (size, size), colour)
    draw = ImageDraw.Draw(img)
    cell = size // 16
    dark = tuple(c // 2 for c in colour)
    for y in range(16):
        for x in range(y % 2, 16, 2):
            draw.rectangle([x * cell, y * cell, (x + 1) * cell - 1, (y + 1) * cell - 1], fill=dark)
    return img


def main():
    for rel, size, colour in WANTED:
        path = config.LOCAL / rel
        if path.is_file():
            print("kept     : %s" % path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        checker(size, colour).save(path)
        print("wrote    : %s" % path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
