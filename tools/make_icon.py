"""从 SVG 母版生成应用所需的全套图标。

用法：
    python tools/make_icon.py

需要项目虚拟环境中的 PySide6 和 Pillow。生成：
    assets/icons/icon-{size}.png
    assets/icon.png / assets/icon.ico / assets/tray.png
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512, 1024)
ICO_SIZES = ((16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256))


def render_svg(svg_path: Path, size: int, target: Path) -> None:
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError(f"无效的 SVG：{svg_path}")
    image = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    if not image.save(str(target), "PNG"):
        raise RuntimeError(f"无法写入：{target}")


def main() -> None:
    if sys.platform == "win32" or (
        sys.platform.startswith("linux")
        and not os.environ.get("DISPLAY")
        and not os.environ.get("WAYLAND_DISPLAY")
    ):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication

    app = QGuiApplication([])
    app.processEvents()

    svg_path = ASSETS / "icon.svg"
    if not svg_path.is_file():
        raise SystemExit(f"找不到 SVG 母版：{svg_path}")

    icons_dir = ASSETS / "icons"
    icons_dir.mkdir(parents=True, exist_ok=True)
    for size in ICON_SIZES:
        render_svg(svg_path, size, icons_dir / f"icon-{size}.png")
        print(f"生成 icons/icon-{size}.png")

    # 应用窗口和托盘使用 512px 的通用 PNG。
    render_svg(svg_path, 512, ASSETS / "icon.png")
    render_svg(svg_path, 64, ASSETS / "tray.png")

    # EXE / Inno Setup 使用多尺寸 ICO。
    from PIL import Image

    base = Image.open(icons_dir / "icon-1024.png").convert("RGBA")
    ico_path = ASSETS / "icon.ico"
    base.save(ico_path, format="ICO", sizes=list(ICO_SIZES))
    # 供桌面快捷方式使用一个独立路径，避免 Explorer 继续命中旧图标缓存。
    (icons_dir / "icon.ico").write_bytes(ico_path.read_bytes())
    print("生成 icon.png、tray.png、icon.ico、icons/icon.ico")


if __name__ == "__main__":
    main()
