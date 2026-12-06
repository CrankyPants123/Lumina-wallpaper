"""把网络请求放到 Qt 线程池，避免界面卡住。"""

from __future__ import annotations

import logging
import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, Signal

from .unsplash import UnsplashError
from .wallpaper import WallpaperError

LOGGER = logging.getLogger(__name__)


class WorkerSignals(QObject):
    finished = Signal(object)
    failed = Signal(str, str)  # kind, message
    progress = Signal(str)


class Worker(QRunnable):
    def __init__(self, fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.fn = fn
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    def run(self) -> None:  # noqa: D401
        try:
            result = self.fn(*self.args, **self.kwargs)
        except (UnsplashError, WallpaperError) as exc:
            message = getattr(exc, "message", str(exc))
            kind = getattr(exc, "kind", "error")
            LOGGER.warning("后台任务失败 [%s]: %s", kind, message)
            self.signals.failed.emit(kind, message)
        except Exception as exc:  # noqa: BLE001
            LOGGER.error("后台任务未处理异常：\n%s", traceback.format_exc())
            self.signals.failed.emit(
                "unknown",
                f"发生了意外错误：{exc}\n详细信息已写入日志。",
            )
        else:
            self.signals.finished.emit(result)
