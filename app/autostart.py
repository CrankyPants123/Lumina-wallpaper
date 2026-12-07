"""开机启动：Windows 使用当前用户 Run 注册表项，Linux 使用 XDG autostart。"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from .paths import resource_path

LOGGER = logging.getLogger(__name__)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "LuminaWallpaper"
AUTOSTART_NAME = "LuminaWallpaper.desktop"


def _launch_parts() -> list[str]:
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve()), "--minimized"]
    entry = Path(__file__).resolve().parent.parent / "main.py"
    python = Path(sys.executable)
    if sys.platform == "win32":
        pythonw = python.with_name("pythonw.exe")
        python = pythonw if pythonw.exists() else python
    return [str(python.resolve()), str(entry), "--minimized"]


def _launch_command() -> str:
    """Windows Run 注册表项使用的带引号命令。"""
    return " ".join(f'"{part}"' for part in _launch_parts())


def _desktop_quote(argument: str) -> str:
    """按 Desktop Entry 规范引用一个 Exec 参数。"""
    escaped = argument.replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%")
    return f'"{escaped}"'


def _linux_autostart_path() -> Path:
    config_home = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config_home).expanduser() if config_home else Path.home() / ".config"
    return base / "autostart" / AUTOSTART_NAME


def _linux_desktop_entry() -> str:
    icon = resource_path("icon.png")
    exec_line = " ".join(_desktop_quote(part) for part in _launch_parts())
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Version=1.0\n"
        "Name=流光壁纸\n"
        "Name[en]=Lumina Wallpaper\n"
        "Comment=Unsplash desktop wallpaper\n"
        "Comment[zh_CN]=Unsplash 桌面壁纸\n"
        f"Exec={exec_line}\n"
        f"Icon={icon}\n"
        "Terminal=false\n"
        "Categories=Graphics;Utility;\n"
        "StartupNotify=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def _linux_is_enabled() -> bool:
    try:
        return _linux_autostart_path().is_file()
    except OSError:
        return False


def _linux_set_enabled(enabled: bool) -> bool:
    path = _linux_autostart_path()
    try:
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(f".{path.name}.tmp")
            temp.write_text(_linux_desktop_entry(), encoding="utf-8")
            temp.chmod(0o644)
            os.replace(temp, path)
        else:
            path.unlink(missing_ok=True)
        return True
    except OSError:
        LOGGER.exception("设置 Linux 开机启动失败：%s", path)
        return False


def is_enabled() -> bool:
    if sys.platform.startswith("linux"):
        return _linux_is_enabled()
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, VALUE_NAME)
            return bool(value)
    except FileNotFoundError:
        return False
    except OSError:
        return False


def set_enabled(enabled: bool) -> bool:
    if sys.platform.startswith("linux"):
        return _linux_set_enabled(enabled)
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE
        ) as key:
            if enabled:
                winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, _launch_command())
            else:
                try:
                    winreg.DeleteValue(key, VALUE_NAME)
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        LOGGER.exception("设置开机启动失败")
        return False
