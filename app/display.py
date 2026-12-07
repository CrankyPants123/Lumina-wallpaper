"""显示器与分辨率探测（Windows / Linux）。

Windows 必须在创建 QApplication 之前调用 ``enable_dpi_awareness()``，否则在
125% / 150% 缩放的屏幕上，系统会把 3840×2160 的 4K 屏报告成 3072×1728 之类的
逻辑尺寸。Linux 下由 Qt 自己处理缩放，再乘以 devicePixelRatio 得到物理像素。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

__all__ = [
    "Monitor",
    "enable_dpi_awareness",
    "list_monitors",
    "primary_monitor",
    "virtual_desktop",
    "describe_monitor",
]


@dataclass(frozen=True)
class Monitor:
    device: str
    x: int
    y: int
    width: int
    height: int
    primary: bool
    name: str = ""

    @property
    def label(self) -> str:
        tag = "主屏" if self.primary else "副屏"
        return f"{tag} · {self.width} × {self.height}"


_dpi_awareness_set = False


def enable_dpi_awareness() -> None:
    """Windows 下让进程获得真实物理像素坐标；Linux 下无需处理。"""
    global _dpi_awareness_set
    if _dpi_awareness_set or sys.platform != "win32":
        return
    _dpi_awareness_set = True
    user32 = ctypes.windll.user32
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = -4
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass
    try:
        # PROCESS_PER_MONITOR_DPI_AWARE = 2
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


if sys.platform == "win32":

    class _RECT(ctypes.Structure):
        _fields_ = [
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        ]

    class _MONITORINFOEXW(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", _RECT),
            ("rcWork", _RECT),
            ("dwFlags", wintypes.DWORD),
            ("szDevice", wintypes.WCHAR * 32),
        ]


def _fallback_monitor() -> Monitor:
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        try:
            width = int(user32.GetSystemMetrics(0))
            height = int(user32.GetSystemMetrics(1))
            if width > 0 and height > 0:
                return Monitor("\\\\.\\DISPLAY1", 0, 0, width, height, True, "主显示器")
        except Exception:
            pass
    return Monitor("display", 0, 0, 1920, 1080, True, "显示器")


def _qt_monitors() -> list[Monitor]:
    """Linux/Unix 下通过 Qt 获取屏幕物理像素。"""
    try:
        from PySide6.QtGui import QGuiApplication
    except Exception:
        return []

    app = QGuiApplication.instance()
    if app is None:
        return []

    try:
        screens = list(app.screens())
        primary_screen = app.primaryScreen()
    except Exception:
        return []

    monitors: list[Monitor] = []
    for screen in screens:
        try:
            geometry = screen.geometry()
            # QScreen 的几何尺寸是设备无关像素；Linux 高 DPI 下需要乘回缩放比。
            ratio = max(1.0, float(screen.devicePixelRatio()))
            width = max(1, int(round(geometry.width() * ratio)))
            height = max(1, int(round(geometry.height() * ratio)))
            x = int(round(geometry.x() * ratio))
            y = int(round(geometry.y() * ratio))
            name = str(screen.name() or screen.model() or "显示器")
        except Exception:
            continue
        monitors.append(
            Monitor(
                device=name,
                x=x,
                y=y,
                width=width,
                height=height,
                primary=screen == primary_screen,
                name=name,
            )
        )

    if not monitors:
        return []
    monitors.sort(key=lambda m: (not m.primary, m.x, m.y))
    return monitors


def _windows_monitors() -> list[Monitor]:
    monitors: list[Monitor] = []
    user32 = ctypes.windll.user32
    try:
        MonitorEnumProc = ctypes.WINFUNCTYPE(
            wintypes.BOOL,
            wintypes.HMONITOR,
            wintypes.HDC,
            ctypes.POINTER(_RECT),
            wintypes.LPARAM,
        )
    except AttributeError:
        return [_fallback_monitor()]

    def _callback(hmonitor, _hdc, _rect, _data):
        info = _MONITORINFOEXW()
        info.cbSize = ctypes.sizeof(_MONITORINFOEXW)
        if user32.GetMonitorInfoW(hmonitor, ctypes.byref(info)):
            r = info.rcMonitor
            device = str(info.szDevice)
            # 去掉 \\.\ 前缀，显示更干净
            name = device.replace("\\\\.\\", "")
            monitors.append(
                Monitor(
                    device=device,
                    x=int(r.left),
                    y=int(r.top),
                    width=int(r.right - r.left),
                    height=int(r.bottom - r.top),
                    primary=bool(info.dwFlags & 1),
                    name=name,
                )
            )
        return True

    try:
        callback = MonitorEnumProc(_callback)
        user32.EnumDisplayMonitors(None, None, callback, 0)
    except Exception:
        return [_fallback_monitor()]

    if not monitors:
        return [_fallback_monitor()]
    # 主屏优先，其余按坐标排序，保证界面列表稳定
    monitors.sort(key=lambda m: (not m.primary, m.x, m.y))
    return monitors


def list_monitors() -> list[Monitor]:
    if sys.platform == "win32":
        return _windows_monitors()
    monitors = _qt_monitors()
    return monitors or [_fallback_monitor()]


def primary_monitor() -> Monitor:
    monitors = list_monitors()
    for monitor in monitors:
        if monitor.primary:
            return monitor
    return monitors[0]


def virtual_desktop() -> tuple[int, int, int, int]:
    """所有显示器合起来的虚拟桌面区域 (x, y, width, height)。"""
    monitors = list_monitors()
    left = min(m.x for m in monitors)
    top = min(m.y for m in monitors)
    right = max(m.x + m.width for m in monitors)
    bottom = max(m.y + m.height for m in monitors)
    return left, top, right - left, bottom - top


def describe_monitor(monitor: Monitor | None = None) -> str:
    m = monitor or primary_monitor()
    return m.label
