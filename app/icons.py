"""从内置的多分辨率 PNG 构建设备无关的 QIcon。"""

from __future__ import annotations

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon

from .paths import resource_path

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 96, 128, 256, 512, 1024)


def app_icon() -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        path = resource_path("icons", f"icon-{size}.png")
        if path.is_file():
            icon.addFile(str(path), QSize(size, size))
    if icon.isNull():
        for name in ("icon.ico", "icon.png"):
            path = resource_path(name)
            if path.is_file():
                icon.addFile(str(path))
                break
    return icon
