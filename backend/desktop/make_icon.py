"""Draws the BookToSpeech icon in the app's palette and saves it as .ico files.

Run from backend/ after changing the design:  python -m desktop.make_icon
Writes desktop/icon.ico (the .exe, via booktospeech.spec) and frontend/public/favicon.ico (the browser tab).
"""
from pathlib import Path

from PIL import Image, ImageDraw

# The palette from the README
VIOLET = "#502D55"  # background
PLUM = "#935073"  # book cover
PEACH = "#F6DBC0"  # bookmark ribbon
CREAM = "#F8F4E9"  # pages

SIZE = 1024  # drawn 4x larger than the biggest icon, then scaled down for smooth edges
ICON_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
BACKEND = Path(__file__).resolve().parents[1]
OUTPUTS = [BACKEND / "desktop" / "icon.ico", BACKEND.parent / "frontend" / "public" / "favicon.ico"]


def draw() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((0, 0, SIZE, SIZE), radius=220, fill=VIOLET)
    # Pages: a cream block peeking out to the right of and below the cover
    pen.rounded_rectangle((300, 210, 790, 830), radius=40, fill=CREAM)
    # The cover, with a darker spine strip on the left
    pen.rounded_rectangle((250, 170, 740, 800), radius=48, fill=PLUM)
    pen.rectangle((250, 170, 320, 800), fill=VIOLET)
    pen.rounded_rectangle((250, 170, 340, 800), radius=48, outline=PLUM, width=24)
    # Bookmark ribbon hanging from the top edge, ending in a V
    pen.polygon([(560, 170), (660, 170), (660, 470), (610, 420), (560, 470)], fill=PEACH)
    return image


def main() -> None:
    icon = draw().resize((256, 256), Image.Resampling.LANCZOS)
    for path in OUTPUTS:
        icon.save(path, format="ICO", sizes=ICON_SIZES)
        print(f"wrote {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
