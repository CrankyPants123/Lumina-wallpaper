"""Linux 桌面壁纸设置后端。

Linux 没有统一的壁纸接口，因此按桌面环境选择对应的命令行工具。所有命令
都直接传 argv，不经过 shell，避免壁纸路径中的空格和引号引发注入问题。
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Mapping, Sequence

LOGGER = logging.getLogger(__name__)

_COMMAND_TIMEOUT = 10.0
Strategy = tuple[str, Callable[[Path], tuple[bool, str]]]


class LinuxWallpaperError(RuntimeError):
    """Linux 壁纸设置失败，消息可直接展示给用户。"""


def _which(name: str) -> str | None:
    return shutil.which(name)


def _run(command: Sequence[str], timeout: float = _COMMAND_TIMEOUT) -> tuple[bool, str]:
    """执行命令并返回成功状态。

    成功时第二个返回值是命令的 stdout，失败时是简短的错误描述。调用方需要
    读取列表结果（例如 ``xfconf-query -l``）时不能把成功输出丢掉。
    """
    try:
        result = subprocess.run(
            list(command),
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError:
        return False, f"{command[0]} 未安装"
    except subprocess.TimeoutExpired:
        return False, f"{command[0]} 执行超时"
    except OSError as exc:
        return False, f"{command[0]} 无法执行：{exc}"
    if result.returncode == 0:
        return True, result.stdout.strip()
    detail = (result.stderr or result.stdout or "").strip().replace("\n", " ")
    if len(detail) > 240:
        detail = detail[:237] + "..."
    return False, f"{command[0]} 退出码 {result.returncode}" + (
        f"：{detail}" if detail else ""
    )


def desktop_key(env: Mapping[str, str] | None = None) -> str:
    """根据会话环境判断桌面类型；返回空字符串表示未知。"""
    values = env if env is not None else os.environ
    tokens = " ".join(
        str(values.get(key, ""))
        for key in (
            "XDG_CURRENT_DESKTOP",
            "DESKTOP_SESSION",
            "GDMSESSION",
            "KDE_FULL_SESSION",
            "KDE_SESSION_VERSION",
            "GNOME_DESKTOP_SESSION_ID",
            "SWAYSOCK",
            "HYPRLAND_INSTANCE_SIGNATURE",
        )
    ).lower()

    if values.get("SWAYSOCK"):
        return "sway"
    if values.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return "hyprland"
    if "kde" in tokens or "plasma" in tokens:
        return "kde"
    if "xfce" in tokens:
        return "xfce"
    if "cinnamon" in tokens:
        return "cinnamon"
    if "mate" in tokens:
        return "mate"
    if any(
        name in tokens
        for name in ("gnome", "unity", "budgie", "pantheon", "ubuntu", "pop")
    ):
        return "gnome"
    if "sway" in tokens:
        return "sway"
    if "hyprland" in tokens:
        return "hyprland"
    if "lxde" in tokens or "lxqt" in tokens:
        return "lxde"
    return ""


def _gnome(path: Path) -> tuple[bool, str]:
    if not _which("gsettings"):
        return False, "未找到 gsettings"
    uri = path.as_uri()
    schema = "org.gnome.desktop.background"
    ok, error = _run(["gsettings", "set", schema, "picture-uri", uri])
    if not ok:
        return False, error
    # GNOME 42+ 的深色壁纸键；旧版本没有这个键时忽略失败即可。
    _run(["gsettings", "set", schema, "picture-uri-dark", uri])
    _run(["gsettings", "set", schema, "picture-options", "zoom"])
    return True, ""


def _cinnamon(path: Path) -> tuple[bool, str]:
    if not _which("gsettings"):
        return False, "未找到 gsettings"
    uri = path.as_uri()
    schema = "org.cinnamon.desktop.background"
    ok, error = _run(["gsettings", "set", schema, "picture-uri", uri])
    if not ok:
        return False, error
    _run(["gsettings", "set", schema, "picture-options", "zoom"])
    return True, ""


def _mate(path: Path) -> tuple[bool, str]:
    if not _which("gsettings"):
        return False, "未找到 gsettings"
    schema = "org.mate.background"
    ok, error = _run(["gsettings", "set", schema, "picture-filename", str(path)])
    if not ok:
        return False, error
    _run(["gsettings", "set", schema, "picture-options", "zoom"])
    return True, ""


def _xfce(path: Path) -> tuple[bool, str]:
    if not _which("xfconf-query"):
        return False, "未找到 xfconf-query"
    ok, output = _run(["xfconf-query", "-c", "xfce4-desktop", "-l"])
    if not ok:
        return False, output
    properties = [
        line.strip()
        for line in output.splitlines()
        if line.strip().endswith(("/last-image", "/image-path"))
    ]
    if not properties:
        return False, "xfce4-desktop 中没有找到壁纸属性"
    changed = 0
    for prop in properties:
        ok, _ = _run(
            ["xfconf-query", "-c", "xfce4-desktop", "-p", prop, "-s", str(path)]
        )
        if ok:
            changed += 1
            # 5 = zoom，让不同比例的图片铺满屏幕。
            style_prop = prop.rsplit("/", 1)[0] + "/image-style"
            _run(["xfconf-query", "-c", "xfce4-desktop", "-p", style_prop, "-s", "5"])
    if not changed:
        return False, "xfconf-query 未能写入任何显示器属性"
    return True, ""


def _kde(path: Path) -> tuple[bool, str]:
    direct = _which("plasma-apply-wallpaperimage")
    if direct:
        ok, error = _run([direct, str(path)])
        if ok:
            return True, ""
        errors = [error]
    else:
        errors = []

    script = (
        "var allDesktops = desktops();"
        "for (var i = 0; i < allDesktops.length; i++) {"
        "var d = allDesktops[i];"
        'd.wallpaperPlugin = "org.kde.image";'
        'd.currentConfigGroup = Array("Wallpaper", "org.kde.image", "General");'
        f"d.writeConfig(\"Image\", {json.dumps(path.as_uri())});"
        "}"
    )
    for tool in ("qdbus6", "qdbus"):
        executable = _which(tool)
        if not executable:
            continue
        ok, error = _run(
            [
                executable,
                "org.kde.plasmashell",
                "/PlasmaShell",
                "org.kde.PlasmaShell",
                "evaluateScript",
                script,
            ]
        )
        if ok:
            return True, ""
        errors.append(error)
    if not errors:
        return False, "未找到 plasma-apply-wallpaperimage 或 qdbus"
    return False, "；".join(errors)


def _sway(path: Path) -> tuple[bool, str]:
    executable = _which("swaymsg")
    if not executable:
        return False, "未找到 swaymsg"
    ok, error = _run(
        [executable, "output", "*", "bg", str(path), "fill"],
    )
    if ok:
        return True, ""
    return False, error


def _hyprland(path: Path) -> tuple[bool, str]:
    executable = _which("hyprctl")
    if not executable:
        return False, "未找到 hyprctl"
    ok, error = _run([executable, "hyprpaper", "preload", str(path)])
    if not ok:
        return False, error
    ok, error = _run(
        [executable, "hyprpaper", "wallpaper", f",{path}"],
    )
    if ok:
        return True, ""
    return False, error


def _x11(path: Path) -> tuple[bool, str]:
    if not os.environ.get("DISPLAY"):
        return False, "当前会话没有 DISPLAY"
    commands: list[tuple[str, list[str]]] = [
        ("feh", ["feh", "--bg-fill", str(path)]),
        ("nitrogen", ["nitrogen", "--set-zoom-fill", "--save", str(path)]),
        ("hsetroot", ["hsetroot", "-fill", str(path)]),
        ("xwallpaper", ["xwallpaper", "--zoom", str(path)]),
    ]
    errors: list[str] = []
    for name, command in commands:
        executable = _which(name)
        if not executable:
            continue
        ok, error = _run([executable, *command[1:]])
        if ok:
            return True, ""
        errors.append(error)
    if not errors:
        return False, "未找到 feh / nitrogen / hsetroot / xwallpaper"
    return False, "；".join(errors)


def _pcmanfm(path: Path) -> tuple[bool, str]:
    executable = _which("pcmanfm")
    if not executable:
        return False, "未找到 pcmanfm"
    ok, error = _run([executable, "--set-wallpaper", str(path)])
    if ok:
        return True, ""
    return False, error


def _strategies(key: str) -> list[Strategy]:
    known: dict[str, list[Strategy]] = {
        "gnome": [("GNOME", _gnome)],
        "cinnamon": [("Cinnamon", _cinnamon)],
        "mate": [("MATE", _mate)],
        "xfce": [("XFCE", _xfce)],
        "kde": [("KDE Plasma", _kde)],
        "sway": [("Sway", _sway)],
        "hyprland": [("Hyprland", _hyprland)],
        "lxde": [("PCManFM", _pcmanfm), ("X11", _x11)],
    }
    if key in known:
        return known[key]
    if os.environ.get("WAYLAND_DISPLAY"):
        return [
            ("Hyprland", _hyprland),
            ("Sway", _sway),
        ]
    if os.environ.get("DISPLAY"):
        return [
            ("X11", _x11),
            ("PCManFM", _pcmanfm),
        ]
    return [
        ("GNOME", _gnome),
        ("Cinnamon", _cinnamon),
        ("MATE", _mate),
        ("XFCE", _xfce),
        ("KDE Plasma", _kde),
        ("Sway", _sway),
        ("Hyprland", _hyprland),
        ("X11", _x11),
    ]


def _help_message(key: str) -> str:
    desktop = key or "未知桌面"
    return (
        f"无法在当前的 Linux 桌面（{desktop}）设置壁纸。\n"
        "请确认已安装对应工具：GNOME/Cinnamon/MATE 需要 gsettings；"
        "KDE 需要 plasma-apply-wallpaperimage 或 qdbus；XFCE 需要 xfconf-query；"
        "Sway 需要 swaymsg；Hyprland 需要运行中的 hyprpaper；"
        "其他 X11 桌面可安装 feh、nitrogen、hsetroot 或 xwallpaper。\n"
        "设置好工具后重试；也可以查看 lumina.log 中的详细错误。"
    )


def set_wallpaper(path: Path) -> None:
    """在当前 Linux 桌面设置壁纸，失败时抛出 LinuxWallpaperError。"""
    resolved = Path(path).resolve()
    if not resolved.is_file():
        raise LinuxWallpaperError("壁纸文件不存在。")

    key = desktop_key()
    strategies = _strategies(key)
    errors: list[str] = []
    for name, strategy in strategies:
        try:
            ok, error = strategy(resolved)
        except Exception as exc:  # 防御异常第三方命令处理
            LOGGER.debug("Linux 壁纸策略 %s 异常", name, exc_info=True)
            ok, error = False, str(exc)
        if ok:
            LOGGER.info("已通过 %s 设置 Linux 壁纸：%s", name, resolved)
            return
        LOGGER.info("Linux 壁纸策略 %s 失败：%s", name, error)
        errors.append(f"{name}: {error}")

    LOGGER.warning("所有 Linux 壁纸策略均失败：%s", " | ".join(errors))
    raise LinuxWallpaperError(_help_message(key))
