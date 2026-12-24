"""Regenerate `scanned_uz_2pages.pdf`: an image-only PDF (no text layer), like a scanned document.

Text is rendered to a 200 dpi bitmap, rotated slightly and blurred to look like a scan, then wrapped as a PDF
by Pillow. Page 1 is Uzbek (Latin) with digits, page 2 is Uzbek (Cyrillic) and Russian. Run manually:

    cd services/api && uv run python tests/fixtures/documents/make_scanned_pdf.py [FONT.ttf]

The committed PDF is what the tests use; the font is only needed to regenerate it (default: DejaVu Sans).
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

DPI = 200
A4 = (int(8.27 * DPI), int(11.69 * DPI))
OUT = Path(__file__).with_name("scanned_uz_2pages.pdf")

PAGES = [
    [
        ("Iqtisodiyot va moliya", 56),
        ("", 30),
        ("2025-yilda yalpi ichki mahsulot 5,6 foizga o‘sdi.", 36),
        ("Inflyatsiya darajasi 9,8 foiz bo‘ldi.", 36),
        ("Eksport hajmi 26 milliard dollarni tashkil etdi.", 36),
        ("Qishloq xo‘jaligi ulushi 24 foiz.", 36),
    ],
    [
        ("Иқтисодиёт ва молия", 56),
        ("", 30),
        ("Ялпи ички маҳсулот 2025 йилда 5,6 фоизга ўсди.", 36),
        ("Экономика Узбекистана выросла на 6,5 процента.", 36),
        ("Инфляция составила 9,8 процента.", 36),
    ],
]


def render(lines: list[tuple[str, int]], font_path: str) -> Image.Image:
    img = Image.new("L", A4, 255)
    draw = ImageDraw.Draw(img)
    y = 200
    for text, size in lines:
        font = ImageFont.truetype(font_path, size)
        draw.text((160, y), text, font=font, fill=0)
        y += int(size * 1.9)
    # A scanner never feeds the page perfectly straight, and its optics soften the edges.
    img = img.rotate(0.6, resample=Image.Resampling.BICUBIC, fillcolor=255)
    return img.filter(ImageFilter.GaussianBlur(0.8))


def main() -> None:
    font_path = sys.argv[1] if len(sys.argv) > 1 else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
    pages = [render(lines, font_path) for lines in PAGES]
    pages[0].save(OUT, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
