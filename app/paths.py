"""应用使用的文件路径。

配置和缓存放在用户目录，而不是程序目录，避免升级 / 只读安装目录带来的问题。
可用 LUMINA_HOME 环境变量覆盖（测试和便携模式会用到）。
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "LuminaWallpaper"


def _base_dir() -> Path:
    override = os.environ.get("LUMINA_HOME")
    if override:
        return Path(override).expanduser()
    local = os.environ.get("LOCALAPPDATA")
    if local:
        return Path(local) / APP_DIR_NAME
    return Path.home() / f".{APP_DIR_NAME.lower()}"


DATA_DIR = _base_dir()
CONFIG_FILE = DATA_DIR / "config.json"
CACHE_DIR = DATA_DIR / "cache"
WALLPAPER_DIR = CACHE_DIR / "wallpapers"
PREVIEW_DIR = CACHE_DIR / "previews"
FAVORITES_DIR = DATA_DIR / "favorites"
LOG_FILE = DATA_DIR / "lumina.log"


def ensure_dirs() -> None:
    for path in (DATA_DIR, CACHE_DIR, WALLPAPER_DIR, PREVIEW_DIR):
        path.mkdir(parents=True, exist_ok=True)


def resource_path(*parts: str) -> Path:
    """返回随程序分发的资源路径，兼容 PyInstaller 的临时解包目录。"""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base.joinpath("assets", *parts)
