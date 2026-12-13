"""记录 Windows 壁纸路径与主题缓存的可观测变化。"""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from .wallpaper import query_windows_wallpaper_path

LOGGER = logging.getLogger(__name__)


class WallpaperMonitor:
    def __init__(self) -> None:
        app_data = os.environ.get("APPDATA")
        self._theme_cache = (
            Path(app_data) / "Microsoft" / "Windows" / "Themes" / "TranscodedWallpaper"
            if app_data else None
        )
        self._previous: tuple[str, tuple[int, int] | None] | None = None
        self._last_resume: float | None = None

    def note_resume(self) -> None:
        self._last_resume = time.monotonic()

    def sample(self, trigger: str) -> None:
        path = query_windows_wallpaper_path()
        if path is None:
            return
        cache = None
        if self._theme_cache is not None:
            try:
                info = self._theme_cache.stat()
                cache = (info.st_mtime_ns, info.st_size)
            except OSError:
                pass
        previous = self._previous
        self._previous = (path, cache)
        if previous is None:
            LOGGER.info("壁纸监听基线：系统路径=%r", path)
            return
        old_path, old_cache = previous
        path_changed = os.path.normcase(old_path) != os.path.normcase(path)
        cache_changed = old_cache != cache
        if not path_changed and not cache_changed:
            return

        resume_context = ""
        if self._last_resume is not None:
            elapsed = time.monotonic() - self._last_resume
            if elapsed <= 60:
                resume_context = f"；距系统唤醒 {elapsed:.1f} 秒"
        if path_changed:
            LOGGER.info(
                "观察到系统壁纸路径变化：%r -> %r；检测途径=%s；主题缓存变化=%s%s；触发进程未知",
                old_path, path, trigger, "是" if cache_changed else "否", resume_context,
            )
        else:
            LOGGER.info(
                "观察到主题壁纸缓存变化：系统路径仍为 %r；检测途径=%s%s；触发进程未知",
                path, trigger, resume_context,
            )
