"""生成应用图标（运行一次即可）。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SIZE = 1024


def _lerp(a: int, b: int, t: float) -> int:
    return int(a + (b - a) * t)


def build_icon() -> Image.Image:
    image = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle((20, 20, SIZE - 20, SIZE - 20), 280, fill=255)

    background = Image.new("RGBA", (SIZE, SIZE))
    for y in range(SIZE):
        t = y / SIZE
        color = (
            _lerp(28, 10, t),
            _lerp(38, 15, t),
            _lerp(54, 22, t),
            255,
        )
        ImageDraw.Draw(background).line((0, y, SIZE, y), fill=color)
    image.alpha_composite(Image.composite(background, Image.new("RGBA", (SIZE, SIZE)), mask))

    glow = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((470, 60, 1050, 640), fill=(242, 193, 78, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    image.alpha_composite(Image.composite(glow, Image.new("RGBA", (SIZE, SIZE)), mask))

    draw = ImageDraw.Draw(image)
    draw.ellipse((660, 205, 838, 383), fill=(242, 193, 78, 255))

    back = [(60, 760), (350, 390), (540, 600), (660, 470), (950, 760)]
    draw.polygon(back, fill=(31, 44, 59, 255))

    front = [(20, 900), (220, 610), (390, 745), (580, 540), (780, 760), (930, 680), (1010, 900)]
    draw.polygon(front, fill=(226, 234, 243, 255))

    front_shadow = [(20, 900), (220, 610), (390, 745), (470, 680), (470, 940), (20, 940)]
    draw.polygon(front_shadow, fill=(191, 205, 220, 255))

    draw.rounded_rectangle((130, 870, 894, 910), 20, fill=(255, 255, 255, 70))

    border = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle(
        (20, 20, SIZE - 20, SIZE - 20), 280, outline=(255, 255, 255, 40), width=5
    )
    image.alpha_composite(border)

    image.putalpha(Image.composite(image.getchannel("A"), Image.new("L", (SIZE, SIZE), 0), mask))
    return image.resize((512, 512), Image.Resampling.LANCZOS)


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    icon = build_icon()
    icon.save(ASSETS / "icon.png")
    icon.save(
        ASSETS / "icon.ico",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    icon.resize((64, 64), Image.Resampling.LANCZOS).save(ASSETS / "tray.png")
    print("图标已生成：", ASSETS / "icon.png")


if __name__ == "__main__":
    main()
