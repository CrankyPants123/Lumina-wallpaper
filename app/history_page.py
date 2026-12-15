"""本地壁纸历史与收藏界面。"""

from __future__ import annotations

from html import escape
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QRectF, QSize, Qt, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QContextMenuEvent, QImage, QImageReader, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .config import Settings
from .history import HistoryEntry, list_history, read_wallpaper_bytes, set_favorite
from .unsplash import with_attribution
from .widgets import ElidedLabel, SegmentedControl
from .workers import Worker

_GAP = 14
_CARD_WIDTH = 240


def _read_thumbnail(path: Path) -> tuple[QImage, QSize]:
    try:
        data = QByteArray(read_wallpaper_bytes(path))
    except OSError:
        return QImage(), QSize()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.ReadOnly)
    reader = QImageReader(buffer)
    size = reader.size()
    bounds = QSize(512, 360)
    if size.width() > bounds.width() or size.height() > bounds.height():
        reader.setScaledSize(size.scaled(bounds, Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read(), size


def _credit_link(label: str, url: str) -> str:
    parsed = QUrl(url)
    if parsed.scheme() != "https" or parsed.host() != "unsplash.com":
        return escape(label)
    return (
        f'<a href="{escape(with_attribution(url), quote=True)}">'
        f"{escape(label)}</a>"
    )


class HistoryCard(QWidget):
    favorite_requested = Signal(object)
    wallpaper_requested = Signal(object)

    def __init__(self, entry: HistoryEntry):
        super().__init__()
        self.entry = entry
        self._image = QImage()
        self._thumbnail_worker: Worker | None = None
        self._thumbnail_loaded = False
        self.setFixedHeight(166)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        title = str(entry.photo.get("title") or "")
        if not title:
            title = "本地壁纸" if entry.path.name.startswith("lumina-") else entry.path.stem
        self.setAccessibleName(title)

        self._overlay = QFrame(self)
        self._overlay.setObjectName("HistoryOverlay")
        layout = QVBoxLayout(self._overlay)
        layout.setContentsMargins(12, 8, 10, 10)
        layout.setSpacing(3)
        row = QHBoxLayout()
        row.setSpacing(8)
        title_label = ElidedLabel(title)
        title_label.setObjectName("Soft")
        row.addWidget(title_label, 1)
        self.favorite_button = QPushButton("取消收藏" if entry.favorite else "收藏")
        self.favorite_button.setProperty("variant", "outline" if entry.favorite else "primary")
        self.favorite_button.setProperty("historyAction", True)
        self.favorite_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.favorite_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favorite_button.clicked.connect(self._request_favorite)
        row.addWidget(self.favorite_button)
        layout.addLayout(row)
        self.favorite_button.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._menu = QMenu(self)
        self._menu.addAction("设为壁纸", self._request_wallpaper)
        self._menu.addAction(self.favorite_button.text(), self._request_favorite)

        author = str(entry.photo.get("author") or "")
        if author:
            credit = QLabel(
                _credit_link(author, str(entry.photo.get("author_url") or ""))
                + " · "
                + _credit_link("Unsplash", str(entry.photo.get("photo_url") or "https://unsplash.com/"))
            )
            credit.setObjectName("Caption")
            credit.setTextFormat(Qt.TextFormat.RichText)
            credit.setOpenExternalLinks(True)
            credit.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            credit.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            layout.addWidget(credit)

        self._date = datetime.fromtimestamp(entry.modified_at).strftime("%Y-%m-%d")
        self._details = ElidedLabel()
        self._details.setObjectName("Hint")
        self._set_details(QSize())
        layout.addWidget(self._details)
        self._overlay.hide()

    def _set_details(self, size: QSize) -> None:
        dimensions = f"{size.width()} × {size.height()}" if size.isValid() else ""
        self._details.set_full_text(" · ".join(part for part in (dimensions, self._date) if part))

    def _request_favorite(self) -> None:
        if self.favorite_button.isEnabled():
            self.favorite_requested.emit(self.entry)

    def _request_wallpaper(self) -> None:
        self.wallpaper_requested.emit(self.entry)

    def contextMenuEvent(self, event: QContextMenuEvent) -> None:  # noqa: N802
        position = event.globalPos()
        if event.reason() == QContextMenuEvent.Reason.Keyboard:
            position = self.mapToGlobal(self.rect().center())
        event.accept()
        self._menu.popup(position)

    def _sync_overlay(self) -> None:
        self._overlay.setVisible(self.underMouse() or self.hasFocus())
        self.update()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self._overlay.show()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self._overlay.setVisible(self.hasFocus())

    def focusInEvent(self, event) -> None:  # noqa: N802
        super().focusInEvent(event)
        self._sync_overlay()

    def focusOutEvent(self, event) -> None:  # noqa: N802
        super().focusOutEvent(event)
        self._sync_overlay()

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._request_favorite()
            event.accept()
            return
        super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        height = self._overlay.sizeHint().height()
        self._overlay.setGeometry(1, self.height() - height - 1, self.width() - 2, height)

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._thumbnail_loaded and self._thumbnail_worker is None:
            self._thumbnail_worker = Worker(_read_thumbnail, self.entry.path)
            self._thumbnail_worker.signals.finished.connect(self._thumbnail_ready)
            self._thumbnail_worker.signals.failed.connect(self._thumbnail_failed)
            QThreadPool.globalInstance().start(self._thumbnail_worker)

        palette = theme.current()
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        clip = QPainterPath()
        clip.addRoundedRect(bounds, 12, 12)
        painter.setClipPath(clip)
        painter.fillRect(self.rect(), QColor(palette.surface))
        if not self._image.isNull():
            scale = max(bounds.width() / self._image.width(), bounds.height() / self._image.height())
            width, height = bounds.width() / scale, bounds.height() / scale
            source = QRectF((self._image.width() - width) / 2, (self._image.height() - height) / 2, width, height)
            painter.drawImage(bounds, self._image, source)
        elif self._thumbnail_loaded:
            painter.setPen(QColor(palette.muted))
            painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, "图片不可用")
        if self.entry.favorite:
            badge = QRectF(bounds.right() - 36, 8, 28, 28)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(11, 14, 18, 230))
            painter.drawEllipse(badge)
            painter.setPen(QColor(palette.accent))
            painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, "★")
            painter.setBrush(Qt.BrushStyle.NoBrush)
        if self.hasFocus():
            painter.setPen(QColor(palette.accent))
            painter.drawPath(clip)

    @Slot(object)
    def _thumbnail_ready(self, result: tuple[QImage, QSize]) -> None:
        self._image, size = result
        self._thumbnail_worker = None
        self._thumbnail_loaded = True
        self._set_details(size)
        self.update()

    @Slot(str, str)
    def _thumbnail_failed(self, _kind: str, _message: str) -> None:
        self._thumbnail_ready((QImage(), QSize()))


class HistoryPage(QWidget):
    message = Signal(str, str)
    wallpaper_requested = Signal(object)

    def __init__(self, settings: Settings):
        super().__init__()
        self._settings = settings
        self._cards: list[HistoryCard] = []
        self._history_worker: Worker | None = None
        self._refresh_pending = False
        self._favorite_worker: Worker | None = None
        self._columns = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 22, 28, 24)
        layout.setSpacing(15)
        header = QHBoxLayout()
        heading = QLabel("历史")
        heading.setObjectName("H1")
        header.addWidget(heading)
        header.addStretch(1)
        self._filter = SegmentedControl([("all", "全部"), ("saved", "已收藏")])
        self._filter.changed.connect(self._relayout)
        header.addWidget(self._filter)
        layout.addLayout(header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(1, 1, _GAP, 1)
        self._grid = QGridLayout()
        self._grid.setSpacing(_GAP)
        content_layout.addLayout(self._grid)
        content_layout.addStretch(1)
        self._scroll.setWidget(content)

        self._empty = QLabel("暂无历史壁纸")
        self._empty.setObjectName("Muted")
        self._empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._content = QStackedWidget()
        self._content.addWidget(self._scroll)
        self._content.addWidget(self._empty)
        layout.addWidget(self._content, 1)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        self.refresh()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self._column_count() != self._columns:
            self._relayout()

    def _column_count(self) -> int:
        return max(1, (self._content.width() - _GAP) // (_CARD_WIDTH + _GAP))

    def refresh_theme(self) -> None:
        for card in self._cards:
            card.update()

    def refresh(self) -> None:
        if self._history_worker is not None:
            self._refresh_pending = True
            return
        self._history_worker = Worker(
            list_history,
            current_path=self._settings.last_wallpaper_path,
            current_photo=self._settings.last_photo,
        )
        self._history_worker.signals.finished.connect(self._history_loaded)
        self._history_worker.signals.failed.connect(self._history_failed)
        self._relayout()
        QThreadPool.globalInstance().start(self._history_worker)

    def _finish_history_load(self) -> bool:
        self._history_worker = None
        if self._refresh_pending:
            self._refresh_pending = False
            self.refresh()
            return False
        return True

    @Slot(str, str)
    def _history_failed(self, _kind: str, _message: str) -> None:
        if self._finish_history_load():
            self._empty.setText("无法读取本地壁纸。")
            self._content.setCurrentWidget(self._empty)

    @Slot(object)
    def _history_loaded(self, entries: list[HistoryEntry]) -> None:
        if not self._finish_history_load():
            return
        if entries != [card.entry for card in self._cards]:
            previous = {card.entry.path: card for card in self._cards}
            cards = []
            for entry in entries:
                card = previous.get(entry.path)
                if card is not None and card.entry == entry:
                    previous.pop(entry.path)
                else:
                    card = HistoryCard(entry)
                    card.favorite_requested.connect(self._toggle_favorite)
                    card.wallpaper_requested.connect(self.wallpaper_requested.emit)
                cards.append(card)
            for card in previous.values():
                self._grid.removeWidget(card)
                card.hide()
                card.deleteLater()
            self._cards = cards
        self._relayout()

    def _relayout(self) -> None:
        saved_only = self._filter.value() == "saved"
        columns = self._column_count()
        for index in range(max(self._columns, columns)):
            self._grid.setColumnStretch(index, int(index < columns))
        self._columns = columns
        visible = 0
        for card in self._cards:
            self._grid.removeWidget(card)
            if saved_only and not card.entry.favorite:
                card.hide()
                continue
            self._grid.addWidget(card, *divmod(visible, columns))
            card.show()
            visible += 1
        if self._history_worker is not None:
            self._empty.setText("正在读取本地壁纸…")
        else:
            self._empty.setText("暂无收藏" if saved_only else "暂无历史壁纸")
        self._content.setCurrentWidget(self._scroll if visible else self._empty)

    @Slot(object)
    def _toggle_favorite(self, entry: HistoryEntry) -> None:
        if self._favorite_worker is not None:
            return
        self._favorite_worker = Worker(set_favorite, entry, not entry.favorite)
        self._favorite_worker.signals.finished.connect(self._favorite_saved)
        self._favorite_worker.signals.failed.connect(self._favorite_failed)
        QThreadPool.globalInstance().start(self._favorite_worker)

    @Slot(object)
    def _favorite_saved(self, saved: bool) -> None:
        self._favorite_worker = None
        self.refresh()
        self.message.emit("已收藏壁纸。" if saved else "已取消收藏。", "success")

    @Slot(str, str)
    def _favorite_failed(self, _kind: str, _message: str) -> None:
        self._favorite_worker = None
        self.refresh()
        self.message.emit("未能更新收藏，请检查图片和存储目录。", "error")
