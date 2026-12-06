"""系统托盘图标与快捷菜单。"""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from .paths import resource_path
from .scheduler import humanize_next
from .styles import INTERVAL_LABELS
from .theme import ACCENT

LOGGER = logging.getLogger(__name__)


def _fallback_icon() -> QIcon:
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(2, 2, 60, 60, 18, 18)
    painter.fillPath(path, QColor("#11161D"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(ACCENT))
    painter.drawEllipse(36, 12, 16, 16)
    mountain = QPainterPath()
    mountain.moveTo(9, 48)
    mountain.lineTo(25, 25)
    mountain.lineTo(35, 37)
    mountain.lineTo(44, 29)
    mountain.lineTo(56, 48)
    mountain.closeSubpath()
    painter.setBrush(QColor("#EEF2F7"))
    painter.drawPath(mountain)
    painter.end()
    return QIcon(pixmap)


class TrayController(QObject):
    def __init__(self, window: QWidget):
        super().__init__(window)
        self.window = window
        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        icon_path = resource_path("icon.png")
        icon = QIcon(str(icon_path)) if icon_path.exists() else QIcon()
        if icon.isNull():
            icon = _fallback_icon()
        self.tray = QSystemTrayIcon(icon, self)
        self.tray.setToolTip("流光壁纸")

        self.menu = QMenu()
        self.next_action = QAction("尚未安排", self.menu)
        self.next_action.setEnabled(False)
        self.menu.addAction(self.next_action)
        self.menu.addSeparator()

        self.open_action = QAction("打开主界面", self.menu)
        self.open_action.triggered.connect(lambda _checked=False: self.window.show_window())
        self.menu.addAction(self.open_action)

        self.change_action = QAction("立即更换壁纸", self.menu)
        self.change_action.triggered.connect(
            lambda _checked=False: self.window.change_now(source="tray")
        )
        self.menu.addAction(self.change_action)
        self.menu.addSeparator()

        self.auto_action = QAction("自动更换", self.menu)
        self.auto_action.setCheckable(True)
        self.auto_action.triggered.connect(
            lambda checked=False: self.window.set_auto_rotate(bool(checked))
        )
        self.menu.addAction(self.auto_action)

        self.frequency_menu = QMenu("更换频率", self.menu)
        self.interval_group = QActionGroup(self)
        self.interval_group.setExclusive(True)
        self.interval_actions: dict[str, QAction] = {}
        for key, label in INTERVAL_LABELS.items():
            action = QAction(label, self)
            action.setCheckable(True)
            action.triggered.connect(
                lambda _checked=False, interval=key: self.window.set_interval(interval)
            )
            self.interval_group.addAction(action)
            self.frequency_menu.addAction(action)
            self.interval_actions[key] = action
        self.menu.addMenu(self.frequency_menu)
        self.menu.addSeparator()

        self.settings_action = QAction("设置…", self.menu)
        self.settings_action.triggered.connect(
            lambda _checked=False: self.window.open_settings()
        )
        self.menu.addAction(self.settings_action)

        self.quit_action = QAction("退出", self.menu)
        self.quit_action.triggered.connect(lambda _checked=False: self.window.quit_app())
        self.menu.addAction(self.quit_action)

        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_activated)
        if self.available:
            self.tray.show()

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.show_window()

    def sync(self) -> None:
        settings = self.window.settings
        auto = settings.auto_rotate
        has_key = settings.has_key
        busy = bool(getattr(self.window, "_busy", None))

        self.auto_action.blockSignals(True)
        self.auto_action.setChecked(auto)
        self.auto_action.blockSignals(False)
        for key, action in self.interval_actions.items():
            action.blockSignals(True)
            action.setChecked(key == settings.interval)
            action.blockSignals(False)

        if not has_key:
            next_text = "未连接 Unsplash"
            tooltip = "流光壁纸 · 请打开主界面填写 Access Key"
        elif not auto:
            next_text = "自动更换已暂停"
            tooltip = f"流光壁纸 · 已暂停 · {settings.masked_key()}"
        else:
            next_text = f"下次更换 · {humanize_next(settings.next_change_at)}"
            tooltip = (
                f"流光壁纸 · {INTERVAL_LABELS[settings.interval]} · "
                f"{humanize_next(settings.next_change_at)}"
            )
        self.next_action.setText(next_text)
        self.tray.setToolTip(tooltip)
        self.change_action.setEnabled(has_key and not busy)
        self.frequency_menu.setEnabled(True)

    def show_message(self, title: str, message: str) -> None:
        if not self.available:
            return
        try:
            self.tray.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                5000,
            )
        except Exception:
            LOGGER.debug("系统通知发送失败", exc_info=True)

    def hide(self) -> None:
        self.tray.hide()
