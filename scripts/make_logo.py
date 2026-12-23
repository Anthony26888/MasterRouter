"""Tạo logo Master Router (PNG + ICO) bằng Pillow, không cần asset ngoài."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ui" / "assets"
SIZE = 256
BLUE = "#2563eb"
DARK = "#111827"
WHITE = "#ffffff"
AMBER = "#f59e0b"


def _font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf" if bold
        else "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold
        else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def build() -> Image.Image:
    img = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([8, 8, SIZE - 8, SIZE - 8], radius=48,
                        fill=WHITE, outline=BLUE, width=10)

    # Đường dao cắt: vệt cong biểu thị router.
    d.arc([34, 40, SIZE - 34, SIZE - 60], start=200, end=340,
          fill=AMBER, width=12)
    d.polygon([(SIZE - 58, 74), (SIZE - 40, 86), (SIZE - 70, 98)], fill=AMBER)

    # Chữ MR.
    font = _font(96, bold=True)
    text = "MR"
    box = d.textbbox((0, 0), text, font=font)
    tw = box[2] - box[0]
    d.text(((SIZE - tw) / 2 - box[0], 104 - box[1]), text,
           font=font, fill=DARK)

    d.line([(58, 206), (SIZE - 58, 206)], fill=BLUE, width=6)
    return img


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    logo = build()
    logo.save(OUT / "logo_mr.png")
    logo.resize((64, 64), Image.LANCZOS).save(OUT / "logo_mr.ico",
                                             sizes=[(16, 16), (32, 32), (48, 48), (64, 64)])
    print("saved", OUT / "logo_mr.png", OUT / "logo_mr.ico")


if __name__ == "__main__":
    main()
