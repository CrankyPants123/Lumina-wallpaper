"""自绘控件：流式标签、开关、分段选择、壁纸预览与轻提示。"""

from __future__ import annotations

from typing import Iterable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QAbstractButton,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from .theme import (
    ACCENT,
    BORDER,
    MUTED,
    MUTED_DIM,
    SURFACE,
    SURFACE_2,
    TEXT,
)


class FlowLayout(QLayout):
    """自动换行的水平布局，用来摆放风格标签。"""

    def __init__(self, parent: QWidget | None = None, margin: int = 0, h_spacing: int = 7, v_spacing: int = 7):
        super().__init__(parent)
        self._items: list = []
        self._h_spacing = h_spacing
        self._v_spacing = v_spacing
        self.setContentsMargins(margin, margin, margin, margin)

    def addItem(self, item) -> None:  # noqa: N802
        self._items.append(item)

    def count(self) -> int:
        return len(self._items)

    def itemAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items[index]
        return None

    def takeAt(self, index: int):  # noqa: N802
        if 0 <= index < len(self._items):
            return self._items.pop(index)
        return None

    def expandingDirections(self):  # noqa: N802
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return True

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self._do_layout(QRect(0, 0, width, 0), test_only=True)

    def setGeometry(self, rect: QRect) -> None:  # noqa: N802
        super().setGeometry(rect)
        self._do_layout(rect, test_only=False)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.minimumSize()

    def minimumSize(self) -> QSize:  # noqa: N802
        size = QSize()
        for item in self._items:
            size = size.expandedTo(item.minimumSize())
        margins = self.contentsMargins()
        size += QSize(margins.left() + margins.right(), margins.top() + margins.bottom())
        return size

    def _do_layout(self, rect: QRect, test_only: bool) -> int:
        margins = self.contentsMargins()
        effective = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x = effective.x()
        y = effective.y()
        line_height = 0
        for item in self._items:
            widget = item.widget()
            if widget is not None and widget.isHidden():
                continue
            hint = item.sizeHint()
            next_x = x + hint.width() + self._h_spacing
            if next_x - self._h_spacing > effective.right() and line_height > 0:
                x = effective.x()
                y = y + line_height + self._v_spacing
                next_x = x + hint.width() + self._h_spacing
                line_height = 0
            if not test_only:
                item.setGeometry(QRect(QPoint(x, y), hint))
            x = next_x
            line_height = max(line_height, hint.height())
        return y + line_height - rect.y() + margins.bottom()


class Switch(QAbstractButton):
    """iOS 风格的开关。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(42, 24)
        self._position = 0.0
        self._animation = QVariantAnimation(self)
        self._animation.setDuration(150)
        self._animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._animation.valueChanged.connect(self._on_animation)
        self.toggled.connect(self._animate)

    def _on_animation(self, value) -> None:
        self._position = float(value)
        self.update()

    def _animate(self, checked: bool) -> None:
        self._animation.stop()
        self._animation.setStartValue(self._position)
        self._animation.setEndValue(1.0 if checked else 0.0)
        self._animation.start()

    def setChecked(self, checked: bool) -> None:  # noqa: N802
        super().setChecked(checked)
        self._position = 1.0 if checked else 0.0
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(42, 24)

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        off = QColor("#2A333E")
        on = QColor(ACCENT)
        color = QColor(
            int(off.red() + (on.red() - off.red()) * self._position),
            int(off.green() + (on.green() - off.green()) * self._position),
            int(off.blue() + (on.blue() - off.blue()) * self._position),
        )
        painter.setPen(QPen(QColor(BORDER), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(track, 12, 12)
        margin = 3.0
        diameter = self.height() - margin * 2
        travel = self.width() - diameter - margin * 2
        x = margin + travel * self._position
        knob = QRectF(x, margin, diameter, diameter)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#FFFFFF") if self._position > 0.45 else QColor("#C5CEDA"))
        painter.drawEllipse(knob)


class SegmentedControl(QFrame):
    changed = Signal(str)

    def __init__(self, options: Iterable[tuple[str, str]], parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("Segment")
        self._ids: list[str] = []
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(3)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QAbstractButton] = {}
        for index, (key, label) in enumerate(options):
            button = QPushButton(label, self)
            button.setCheckable(True)
            button.setProperty("variant", "segment")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self._group.addButton(button, index)
            self._buttons[key] = button
            self._ids.append(key)
            layout.addWidget(button, 1)
        self._group.idClicked.connect(self._on_clicked)
        if self._ids:
            self._buttons[self._ids[0]].setChecked(True)

    def _on_clicked(self, index: int) -> None:
        if 0 <= index < len(self._ids):
            self.changed.emit(self._ids[index])

    def value(self) -> str:
        for key, button in self._buttons.items():
            if button.isChecked():
                return key
        return self._ids[0] if self._ids else ""

    def set_value(self, key: str) -> None:
        button = self._buttons.get(key)
        if button is not None and not button.isChecked():
            button.setChecked(True)


class StyleChip(QPushButton):
    styleToggled = Signal(str, bool)

    def __init__(self, style_id: str, label: str, checked: bool = False, parent: QWidget | None = None):
        super().__init__(label, parent)
        self.style_id = style_id
        self.setCheckable(True)
        self.setChecked(checked)
        self.setProperty("variant", "chip")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.toggled.connect(lambda state: self.styleToggled.emit(style_id, state))


class LogoMark(QWidget):
    def __init__(self, size: int = 36, parent: QWidget | None = None):
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(0, 0, self.width(), self.height())
        path = QPainterPath()
        path.addRoundedRect(rect, self.width() * 0.3, self.width() * 0.3)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor("#202838"))
        gradient.setColorAt(1.0, QColor("#11161D"))
        p.fillPath(path, gradient)
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.drawPath(path)

        sun = QRectF(self.width() * 0.57, self.height() * 0.19, self.width() * 0.23, self.width() * 0.23)
        p.setBrush(QColor(ACCENT))
        p.setPen(Qt.PenStyle.NoPen)
        p.drawEllipse(sun)

        mountain = QPainterPath()
        mountain.moveTo(self.width() * 0.14, self.height() * 0.73)
        mountain.lineTo(self.width() * 0.39, self.height() * 0.39)
        mountain.lineTo(self.width() * 0.55, self.height() * 0.58)
        mountain.lineTo(self.width() * 0.68, self.height() * 0.45)
        mountain.lineTo(self.width() * 0.88, self.height() * 0.73)
        mountain.closeSubpath()
        p.setBrush(QColor("#E8EDF4"))
        p.drawPath(mountain)

        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(
            QRectF(self.width() * 0.14, self.height() * 0.78, self.width() * 0.72, max(1.4, self.height() * 0.035)),
            2,
            2,
        )


class PreviewCard(QWidget):
    """大图预览。负责圆角裁切、占位插画、加载指示与文字叠层。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(430, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap: QPixmap | None = None
        self._scaled: QPixmap | None = None
        self._scaled_size = QSize()
        self._title = ""
        self._author = ""
        self._tag = "预览"
        self._has_photo = False
        self._loading = False
        self._angle = 0
        self._opacity = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(45)
        self._timer.timeout.connect(self._tick)
        self._fade = QVariantAnimation(self)
        self._fade.setDuration(320)
        self._fade.setStartValue(0.35)
        self._fade.setEndValue(1.0)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.valueChanged.connect(self._fade_value)

    def _fade_value(self, value) -> None:
        self._opacity = float(value)
        self.update()

    def _tick(self) -> None:
        self._angle = (self._angle + 9) % 360
        self.update()

    def set_photo(self, pixmap: QPixmap, title: str, author: str, tag: str = "预览") -> None:
        self._pixmap = pixmap if pixmap and not pixmap.isNull() else None
        self._scaled = None
        self._scaled_size = QSize()
        self._title = title
        self._author = author
        self._tag = tag
        self._has_photo = self._pixmap is not None
        self.set_loading(False)
        if self._has_photo:
            self._fade.stop()
            self._fade.start()
        self.update()

    def clear_photo(self) -> None:
        self._pixmap = None
        self._scaled = None
        self._has_photo = False
        self._title = ""
        self._author = ""
        self.set_loading(False)
        self.update()

    def set_placeholder_text(self, tag: str = "预览") -> None:
        self._tag = tag
        self.update()

    def set_tag(self, tag: str) -> None:
        self._tag = tag
        self.update()

    def set_loading(self, loading: bool) -> None:
        self._loading = loading
        if loading:
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def has_photo(self) -> bool:
        return self._has_photo

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._scaled = None
        self._scaled_size = QSize()
        super().resizeEvent(event)

    def _rounded_path(self) -> QPainterPath:
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        return path

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        path = self._rounded_path()
        p.save()
        p.setClipPath(path)
        p.fillPath(path, QColor(SURFACE))
        if self._has_photo and self._pixmap:
            if self._scaled is None or self._scaled_size != self.size():
                self._scaled = self._pixmap.scaled(
                    self.size(),
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                self._scaled_size = self.size()
            pix = self._scaled
            x = (self.width() - pix.width()) // 2
            y = (self.height() - pix.height()) // 2
            p.setOpacity(self._opacity)
            p.drawPixmap(x, y, pix)
            p.setOpacity(1.0)
        else:
            self._paint_placeholder(p)
        if self._has_photo:
            self._paint_overlay(p)
        if self._loading:
            self._paint_loading(p)
        p.restore()
        p.setPen(QPen(QColor(255, 255, 255, 18), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def _paint_placeholder(self, p: QPainter) -> None:
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor("#131A23"))
        gradient.setColorAt(0.55, QColor("#10151C"))
        gradient.setColorAt(1.0, QColor("#0C1015"))
        p.fillRect(self.rect(), gradient)

        # 远景光晕
        glow = QRadialGradient(self.width() * 0.73, self.height() * 0.30, self.width() * 0.42)
        glow.setColorAt(0.0, QColor(242, 193, 78, 48))
        glow.setColorAt(1.0, QColor(242, 193, 78, 0))
        p.fillRect(self.rect(), glow)

        sun = QRectF(self.width() * 0.67, self.height() * 0.25, 76, 76)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(242, 193, 78, 210))
        p.drawEllipse(sun)

        back = QPainterPath()
        back.moveTo(-30, self.height() * 0.78)
        back.lineTo(self.width() * 0.27, self.height() * 0.45)
        back.lineTo(self.width() * 0.46, self.height() * 0.64)
        back.lineTo(self.width() * 0.61, self.height() * 0.50)
        back.lineTo(self.width() + 30, self.height() * 0.80)
        back.lineTo(self.width() + 30, self.height() + 20)
        back.lineTo(-30, self.height() + 20)
        back.closeSubpath()
        p.setBrush(QColor("#19222C"))
        p.drawPath(back)

        front = QPainterPath()
        front.moveTo(-20, self.height() + 10)
        front.lineTo(-20, self.height() * 0.80)
        front.lineTo(self.width() * 0.18, self.height() * 0.62)
        front.lineTo(self.width() * 0.38, self.height() * 0.78)
        front.lineTo(self.width() * 0.58, self.height() * 0.58)
        front.lineTo(self.width() * 0.78, self.height() * 0.77)
        front.lineTo(self.width() + 20, self.height() * 0.69)
        front.lineTo(self.width() + 20, self.height() + 10)
        front.closeSubpath()
        p.setBrush(QColor("#101720"))
        p.drawPath(front)

        p.setPen(QColor(255, 255, 255, 26))
        p.drawLine(36, int(self.height() * 0.86), self.width() - 36, int(self.height() * 0.86))

        p.setPen(QColor(TEXT))
        title_font = QFont(self.font())
        title_font.setPixelSize(25)
        title_font.setWeight(QFont.Weight.Bold)
        p.setFont(title_font)
        title_rect = QRectF(36, self.height() * 0.55, self.width() - 72, 36)
        p.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "你的下一张桌面风景")

        p.setPen(QColor(MUTED))
        sub_font = QFont(self.font())
        sub_font.setPixelSize(16)
        p.setFont(sub_font)
        sub_rect = QRectF(36, self.height() * 0.55 + 38, self.width() - 72, 48)
        p.drawText(
            sub_rect,
            Qt.AlignmentFlag.AlignLeft.value | Qt.TextFlag.TextWordWrap.value,
            "填入 Access Key 后，Unsplash 的高清影像会在这里出现",
        )

        tag_font = QFont(self.font())
        tag_font.setPixelSize(13)
        tag_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(tag_font)
        p.setPen(QColor(MUTED_DIM))
        p.drawText(
            QRectF(36, 30, 200, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "LUMINA  /  UNSPLASH",
        )

    def _paint_overlay(self, p: QPainter) -> None:
        shade = QLinearGradient(0, self.height() * 0.45, 0, self.height())
        shade.setColorAt(0.0, QColor(0, 0, 0, 0))
        shade.setColorAt(1.0, QColor(0, 0, 0, 208))
        p.fillRect(self.rect(), shade)

        # 左上角状态标签
        tag_text = self._tag or "预览"
        tag_font = QFont(self.font())
        tag_font.setPixelSize(13)
        tag_font.setWeight(QFont.Weight.DemiBold)
        p.setFont(tag_font)
        metrics = QFontMetrics(tag_font)
        tag_width = metrics.horizontalAdvance(tag_text) + 20
        tag_rect = QRectF(20, 20, tag_width, 28)
        p.setPen(QPen(QColor(255, 255, 255, 35), 1))
        p.setBrush(QColor(8, 11, 15, 160))
        p.drawRoundedRect(tag_rect, 14, 14)
        p.setPen(QColor("#F2F5F8"))
        p.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, tag_text)

        # 底部标题 / 作者
        p.setPen(QColor("#FFFFFF"))
        title_font = QFont(self.font())
        title_font.setPixelSize(26)
        title_font.setWeight(QFont.Weight.Bold)
        p.setFont(title_font)
        metrics = QFontMetrics(title_font)
        available = max(80, self.width() - 44)
        title = metrics.elidedText(self._title or "Untitled", Qt.TextElideMode.ElideRight, available)
        p.drawText(
            QRectF(22, self.height() - 74, available, 36),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        p.setPen(QColor(220, 227, 235, 185))
        author_font = QFont(self.font())
        author_font.setPixelSize(14)
        p.setFont(author_font)
        author = f"Photo by {self._author}" if self._author else ""
        p.drawText(
            QRectF(22, self.height() - 36, available, 24),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            author,
        )

    def _paint_loading(self, p: QPainter) -> None:
        p.fillRect(self.rect(), QColor(7, 10, 14, 150))
        center = QPoint(self.width() // 2, self.height() // 2 - 10)
        rect = QRectF(center.x() - 17, center.y() - 17, 34, 34)
        pen = QPen(QColor(242, 193, 78, 230), 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(rect, int(-self._angle * 16), int(105 * 16))
        p.setPen(QPen(QColor(255, 255, 255, 70), 3))
        p.drawArc(rect, int((-self._angle + 125) * 16), int(235 * 16))

        p.setPen(QColor(TEXT))
        font = QFont(self.font())
        font.setPixelSize(14)
        p.setFont(font)
        p.drawText(
            QRectF(0, center.y() + 30, self.width(), 22),
            Qt.AlignmentFlag.AlignCenter,
            "正在挑选适合你屏幕的风景…",
        )


class ElidedLabel(QLabel):
    """按可用宽度省略的文本，避免照片标题把布局撑开。"""

    def __init__(self, text: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self._full_text = text
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._apply_text()

    def set_full_text(self, text: str) -> None:
        self._full_text = text or ""
        self.setToolTip(self._full_text)
        self._apply_text()

    def full_text(self) -> str:
        return self._full_text

    def _apply_text(self) -> None:
        available = max(10, self.width() - 2)
        text = QFontMetrics(self.font()).elidedText(
            self._full_text, Qt.TextElideMode.ElideRight, available
        )
        super().setText(text)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._apply_text()


class Toast(QLabel):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setStyleSheet(
            f"""
            QLabel#Toast {{
                background: {SURFACE_2};
                border: 1px solid {BORDER};
                border-radius: 9px;
                color: {TEXT};
                font-size: 14px;
                padding: 9px 16px;
            }}
            """
        )
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text: str, kind: str = "info", duration_ms: int = 3400) -> None:
        color = {"error": "#F07178", "success": "#69D19B"}.get(kind, TEXT)
        border = {
            "error": "rgba(240,113,120,0.45)",
            "success": "rgba(105,209,155,0.40)",
        }.get(kind, BORDER)
        self.setStyleSheet(
            f"""
            QLabel#Toast {{
                background: {SURFACE_2};
                border: 1px solid {border};
                border-radius: 9px;
                color: {color};
                font-size: 14px;
                padding: 9px 16px;
            }}
            """
        )
        self.setText(text)
        self._reposition()
        self.show()
        self.raise_()
        self._timer.start(duration_ms)

    def _reposition(self) -> None:
        parent = self.parentWidget()
        if parent:
            self.setMaximumWidth(max(1, parent.width() - 32))
            self.adjustSize()
            x = max(16, (parent.width() - self.width()) // 2)
            y = max(16, parent.height() - self.height() - 104)
            self.move(x, y)
