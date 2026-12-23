"""图片落盘、尺寸校验与 Windows / Linux 桌面壁纸设置。"""

from __future__ import annotations

import ctypes
import logging
import os
import re
import sys
import tempfile
from contextvars import ContextVar
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .history import HistoryEntry, remove_cached_wallpaper, restore_cached_wallpaper, save_photo_info
from .paths import WALLPAPER_DIR
from .unsplash import (
    NoSuitablePhoto,
    UnsplashClient,
    photo_summary,
    render_url,
)

LOGGER = logging.getLogger(__name__)
wallpaper_change_reason = ContextVar("wallpaper_change_reason", default="未标记")
Image.MAX_IMAGE_PIXELS = 120_000_000
KEEP_WALLPAPERS = 24


class WallpaperError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def prepare_wallpaper(
    client: UnsplashClient,
    photo: dict[str, Any],
    width: int,
    height: int,
    directory: Path | None = None,
) -> dict[str, Any]:
    """下载原始分辨率、裁切到目标尺寸、设置为壁纸，并返回元数据。

    整个过程在后台线程执行，不触碰 Qt 对象。
    """
    if width <= 0 or height <= 0:
        raise WallpaperError("目标分辨率无效。")
    target_dir = directory or WALLPAPER_DIR
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise WallpaperError(
            f"无法创建壁纸缓存目录：{target_dir}\n"
            "请检查目录写入权限；如果应用是从受限环境启动的，"
            "请关闭后从正常的桌面会话重新启动。"
        ) from exc

    url = render_url(photo, width, height)
    LOGGER.info("下载壁纸 %s，目标 %s×%s", photo.get("id", "?"), width, height)
    payload = client.download_bytes(url, referer="https://unsplash.com/")

    try:
        with Image.open(BytesIO(payload)) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
    except Exception as exc:
        raise WallpaperError("下载到的文件不是有效图片，请换一张重试。") from exc

    source_width, source_height = image.size
    if source_width < width or source_height < height:
        raise NoSuitablePhoto(
            f"这张原图只有 {source_width} × {source_height}，低于目标 {width} × {height}，"
            "已为你放弃，避免把图片放大后变糊。请换一张或降低目标分辨率。"
        )

    # 按目标比例裁切；只有原图足够大时才会缩放，且永远是缩小。
    image = ImageOps.fit(
        image.convert("RGB"),
        (width, height),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.45),
    )

    photo_id = re.sub(r"[^A-Za-z0-9_-]", "", str(photo.get("id", "photo")))[:24] or "photo"
    # 微秒级时间戳避免同一秒内重试时覆盖已有壁纸；失败清理才不会误删旧文件。
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    filename = f"lumina-{stamp}-{photo_id}-{width}x{height}.jpg"
    final_path = target_dir / filename
    temp_path = target_dir / f".{filename}.tmp"

    try:
        image.save(
            temp_path,
            format="JPEG",
            quality=92,
            optimize=True,
            progressive=True,
        )
        os.replace(temp_path, final_path)
    except Exception as exc:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise WallpaperError("壁纸文件写入失败，请检查磁盘空间。") from exc

    summary = photo_summary(photo)

    # 只有确认图片已成功写入，才上报并更换桌面。任何一步失败都必须回收
    # 本次新生成的图片，否则反复失败会把缓存撑到超出上限。旧的当前壁纸和
    # 收藏位于其他文件/目录，不会被这次清理触碰。
    try:
        client.trigger_download(photo)
        apply_wallpaper(final_path)
    except Exception:
        try:
            remove_cached_wallpaper(final_path)
        except OSError:
            LOGGER.debug("清理失败壁纸文件时出错：%s", final_path, exc_info=True)
        raise

    try:
        save_photo_info(final_path, summary)
    except OSError:
        LOGGER.debug("无法保存壁纸信息：%s", final_path, exc_info=True)

    metadata = {
        "file": str(final_path),
        "width": width,
        "height": height,
        "source_width": source_width,
        "source_height": source_height,
        "applied_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "photo": summary,
    }
    prune_wallpapers(target_dir, keep=KEEP_WALLPAPERS, current=final_path)
    LOGGER.info("壁纸已应用：%s", final_path)
    return metadata


def apply_history_wallpaper(
    entry: HistoryEntry,
    cache: Path = WALLPAPER_DIR,
) -> dict[str, Any]:
    """将历史原图应用到桌面，保留缓存路径和照片信息。"""
    try:
        path = restore_cached_wallpaper(entry, cache)
    except OSError as exc:
        raise WallpaperError("无法读取这张本地图片，请检查文件是否可用。") from exc
    width, height = _apply_local_image(path, cache.parent / "desktop")

    info = entry.photo
    title = str(info.get("title") or "")
    if not title:
        title = "本地壁纸" if path.name.startswith("lumina-") else path.stem
    author = str(info.get("author") or "")
    author_url = str(info.get("author_url") or "")
    photo_url = str(info.get("photo_url") or "")
    return {
        "file": str(path),
        "width": width,
        "height": height,
        "photo": {
            "description": title,
            "local_only": not author,
            "user": {
                "name": author,
                "link": author_url if author_url.startswith("https://unsplash.com/") else "",
            },
            "links": {
                "html": photo_url if photo_url.startswith("https://unsplash.com/") else "https://unsplash.com/",
            },
        },
    }


def _apply_local_image(path: Path, desktop_dir: Path) -> tuple[int, int]:
    converted = None
    try:
        with Image.open(path) as image:
            if image.format == "JPEG" and image.getexif().get(274, 1) == 1:
                width, height = image.size
                image.verify()
            else:
                image = ImageOps.exif_transpose(image)
                width, height = image.size
                desktop_dir.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(
                    prefix="history-", suffix=".jpg", dir=desktop_dir, delete=False
                ) as output:
                    converted = Path(output.name)
                    image.convert("RGB").save(output, format="JPEG", quality=95)
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        if converted is not None:
            converted.unlink(missing_ok=True)
        raise WallpaperError("无法读取或转换这张本地图片，请检查文件是否可用。") from exc

    try:
        apply_wallpaper(converted or path)
    except WallpaperError:
        if converted is not None:
            converted.unlink(missing_ok=True)
        raise
    if converted is not None:
        for previous in converted.parent.glob("history-*.jpg"):
            if previous != converted:
                try:
                    previous.unlink()
                except OSError:
                    LOGGER.debug("无法清理旧的桌面转换图片：%s", previous, exc_info=True)

    return width, height


def restore_wallpaper_after_resume(path: Path) -> bool:
    """仅在 Windows 当前壁纸发生变化时重新应用本地图片。"""
    expected = path.resolve()
    if not expected.is_file():
        LOGGER.info("壁纸恢复检查跳过：原图不存在 %r", str(expected))
        return False
    current = current_wallpaper_path()
    if current is not None and current.resolve() == expected:
        return False
    LOGGER.info("壁纸恢复检查发现不一致：系统路径=%r；预期路径=%r", str(current) if current else None, str(expected))
    _apply_local_image(expected, WALLPAPER_DIR.parent / "desktop")
    return True


def apply_wallpaper(path: Path) -> None:
    resolved = Path(path).resolve()
    if not resolved.is_file():
        raise WallpaperError("壁纸文件不存在。")

    if sys.platform.startswith("linux"):
        from .linux_wallpaper import LinuxWallpaperError
        from .linux_wallpaper import set_wallpaper as set_linux_wallpaper

        try:
            set_linux_wallpaper(resolved)
        except LinuxWallpaperError as exc:
            raise WallpaperError(str(exc)) from exc
        return

    if sys.platform != "win32":
        raise WallpaperError("当前系统暂不支持直接设置桌面壁纸，请使用 Windows 或 Linux。")

    SPI_SETDESKWALLPAPER = 0x0014
    SPIF_UPDATEINIFILE = 0x01
    SPIF_SENDCHANGE = 0x02
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.SystemParametersInfoW.argtypes = [
        ctypes.c_uint,
        ctypes.c_uint,
        ctypes.c_wchar_p,
        ctypes.c_uint,
    ]
    user32.SystemParametersInfoW.restype = ctypes.c_bool
    reason = wallpaper_change_reason.get()
    LOGGER.info("应用请求设置壁纸：原因=%s；路径=%r", reason, str(resolved))
    result = user32.SystemParametersInfoW(
        SPI_SETDESKWALLPAPER,
        0,
        str(resolved),
        SPIF_UPDATEINIFILE | SPIF_SENDCHANGE,
    )
    if not result:
        error_code = ctypes.get_last_error()
        LOGGER.warning("应用设置壁纸失败：原因=%s；Windows 错误=%d；路径=%r", reason, error_code, str(resolved))
        if error_code == 5:
            raise WallpaperError(
                "Windows 拒绝设置桌面壁纸：当前进程权限不足（错误码 5）。\n"
                "请不要从聊天窗口或受限沙箱直接启动，改为在文件资源管理器中双击 "
                "LuminaWallpaper.exe 重新打开。"
            )
        raise WallpaperError(
            f"Windows 未能设置桌面壁纸（错误码 {error_code}），请稍后重试。"
        )
    LOGGER.info("Windows 已接受应用的壁纸设置：原因=%s；路径=%r", reason, str(resolved))


def prune_wallpapers(directory: Path, keep: int = KEEP_WALLPAPERS, current: Path | None = None) -> None:
    try:
        files = sorted(
            (p for p in directory.glob("lumina-*.jpg") if p.is_file()),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
    except OSError:
        return
    current_resolved = current.resolve() if current else None
    for old in files[keep:]:
        try:
            if current_resolved and old.resolve() == current_resolved:
                continue
            remove_cached_wallpaper(old)
        except OSError:
            LOGGER.debug("清理旧壁纸失败: %s", old)


def query_windows_wallpaper_path() -> str | None:
    """成功时返回 Windows 报告的路径（空字符串表示无壁纸），失败返回 None。"""
    if sys.platform != "win32":
        return None
    try:
        buffer = ctypes.create_unicode_buffer(32768)
        SPI_GETDESKWALLPAPER = 0x0073
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETDESKWALLPAPER, len(buffer), buffer, 0
        )
        if ok:
            return buffer.value
    except (OSError, ValueError):
        LOGGER.debug("读取 Windows 壁纸路径失败", exc_info=True)
    return None


def current_wallpaper_path() -> Path | None:
    value = query_windows_wallpaper_path()
    if value:
        path = Path(value)
        try:
            if path.is_file():
                return path
        except OSError:
            LOGGER.debug("无法访问 Windows 壁纸路径", exc_info=True)
    return None


def open_in_explorer(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
        return
    import subprocess

    try:
        subprocess.Popen(["xdg-open", str(path)])
    except OSError as exc:
        LOGGER.warning("无法用 xdg-open 打开目录：%s", exc)


def human_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return "0 B"


def human_file_size(path: Path) -> str:
    try:
        return human_bytes(path.stat().st_size)
    except OSError:
        return "—"
