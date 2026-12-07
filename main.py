"""流光壁纸 —— Unsplash Windows / Linux 桌面壁纸客户端。

启动方式：
    python main.py
可选参数：
    --minimized   启动后只显示托盘图标（开机自启使用）
    --debug       输出调试日志
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
import traceback
from pathlib import Path

from app import __version__
from app.display import enable_dpi_awareness
from app.integrity import is_low_integrity
from app.logging_setup import setup_logging


def _set_app_user_model_id() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
            "Lumina.Wallpaper.1"
        )
    except Exception:
        pass


def _show_integrity_warning(window, message_box_cls) -> None:
    launch_target = (
        Path(sys.executable).resolve()
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve()
    )
    box = message_box_cls(window)
    box.setIcon(message_box_cls.Icon.Warning)
    box.setWindowTitle("需要正常权限运行")
    box.setText(
        "当前应用运行在 Windows 低权限环境。\n"
        "通常是直接从聊天窗口 / 沙箱的文件卡片打开了 exe。\n\n"
        "这种权限下，Windows 会拒绝写入 AppData，也会拒绝更换桌面壁纸。\n"
        "请退出应用，然后在文件资源管理器中双击：\n\n"
        f"{launch_target}\n\n"
        "重新打开后需要重新填写 Access Key（低权限下 Key 无法保存）。"
    )
    exit_button = box.addButton("退出应用", message_box_cls.ButtonRole.AcceptRole)
    box.addButton("继续查看", message_box_cls.ButtonRole.RejectRole)
    box.exec()
    if box.clickedButton() is exit_button:
        window.quit_app()


def _install_exception_hook() -> None:
    def hook(exc_type, exc_value, exc_tb) -> None:
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        logging.getLogger("lumina").critical("未捕获异常：\n%s", text)
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox

            if QApplication.instance() is not None:
                QMessageBox.critical(
                    None,
                    "流光壁纸遇到了一个问题",
                    f"程序发生未处理的错误：\n{exc_value}\n\n详细信息已写入日志文件。",
                )
        except Exception:
            pass

    sys.excepthook = hook


def main() -> int:
    if sys.version_info < (3, 10):
        print("需要 Python 3.10 或更高版本。", file=sys.stderr)
        return 1

    if sys.platform == "win32":
        # Windows 默认字体后端仍可能使用 ClearType，FreeType 支持灰度抗锯齿。
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:fontengine=freetype")

    # 关键：必须在创建 QApplication 之前声明 DPI 感知，否则 4K 屏会被报告为逻辑分辨率。
    enable_dpi_awareness()
    logger = logging.getLogger("lumina")

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox

    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass

    app = QApplication(sys.argv)
    app.setApplicationName("LuminaWallpaper")
    app.setApplicationDisplayName("流光壁纸")
    app.setOrganizationName("Lumina")
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)
    if sys.platform.startswith("linux"):
        # 与 Linux 安装包的 .desktop 文件同名，便于 Wayland 任务栏归组。
        app.setDesktopFileName("lumina-wallpaper")
    _set_app_user_model_id()

    from app.single_instance import SingleInstance

    guard = SingleInstance("LuminaWallpaper-SingleInstance")
    try:
        if not guard.acquire():
            return 0
    except OSError as exc:
        QMessageBox.critical(None, "流光壁纸", f"无法启动单实例服务。\n\n{exc}")
        return 1

    setup_logging(debug="--debug" in sys.argv)
    logger.info("流光壁纸 v%s 启动", __version__)

    from app.icons import app_icon
    from app.tray import TrayController
    from app.config import load_settings
    from app.main_window import MainWindow

    icon = app_icon()
    if not icon.isNull():
        app.setWindowIcon(icon)

    _install_exception_hook()

    settings = load_settings()
    window = MainWindow(settings)
    low_integrity = is_low_integrity()
    if low_integrity:
        logger.warning(
            "当前进程运行在 Windows 低权限环境，无法写 AppData 或更换壁纸。"
        )

    tray: TrayController | None = None
    # 托盘不可用时不能把窗口藏起来，否则用户没有入口重新打开应用。
    from PySide6.QtWidgets import QSystemTrayIcon

    # 低权限模式不挂托盘：确保用户点关闭就能真正退出，避免重新启动时被单实例拦住。
    if not low_integrity and QSystemTrayIcon.isSystemTrayAvailable():
        controller = TrayController(window)
        if controller.available:
            tray = controller
            window.attach_tray(controller)
    if tray is None:
        window.tray = None

    guard.activated.connect(window.show_window)

    start_hidden = (
        "--minimized" in sys.argv
        and tray is not None
        and settings.has_key
        and not low_integrity
    )
    if start_hidden:
        logger.info("以托盘模式启动")
    else:
        window.show()

    if low_integrity and os.environ.get("LUMINA_SKIP_INTEGRITY_WARNING") != "1":
        QTimer.singleShot(300, lambda: _show_integrity_warning(window, QMessageBox))

    try:
        exit_code = app.exec()
    finally:
        guard.close()
    logger.info("流光壁纸退出，代码 %s", exit_code)
    return int(exit_code)


if __name__ == "__main__":
    raise SystemExit(main())
