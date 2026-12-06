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
    QGraphicsBlurEffect,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QHBoxLayout,
    QLabel,
    QLayout,
    QPushButton,
    QSizePolicy,
    QWidget,
)

from . import theme
from .icons import app_icon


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
        palette = theme.current()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        off = QColor(palette.switch_off)
        on = QColor(palette.accent)
        color = QColor(
            int(off.red() + (on.red() - off.red()) * self._position),
            int(off.green() + (on.green() - off.green()) * self._position),
            int(off.blue() + (on.blue() - off.blue()) * self._position),
        )
        painter.setPen(QPen(QColor(palette.border), 1))
        painter.setBrush(color)
        painter.drawRoundedRect(track, 12, 12)
        margin = 3.0
        diameter = self.height() - margin * 2
        travel = self.width() - diameter - margin * 2
        x = margin + travel * self._position
        knob = QRectF(x, margin, diameter, diameter)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(
            QColor(
                palette.switch_knob_on
                if self._position > 0.45
                else palette.switch_knob_off
            )
        )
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
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        dpr = max(1.0, self.devicePixelRatioF())
        physical = max(16, round(self._size * dpr))
        pixmap = app_icon().pixmap(physical, physical)
        if pixmap.isNull():
            return
        pixmap.setDevicePixelRatio(dpr)
        p.drawPixmap(0, 0, pixmap)


class PreviewCard(QWidget):
    """大图预览。负责圆角裁切、占位插画、加载指示与文字叠层。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setMinimumSize(430, 300)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._pixmap: QPixmap | None = None
        self._scaled: QPixmap | None = None
        self._scaled_size = QSize()
        self._blurred: QPixmap | None = None
        self._blurred_size = QSize()
        self._title = ""
        self._author = ""
        self._tag = "预览"
        self._has_photo = False
        self._loading = False
        self._angle = 0
        self._opacity = 1.0
        self._hover_text = False
        self.setMouseTracking(True)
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
        self._blurred = None
        self._blurred_size = QSize()
        self._title = title
        self._author = author
        self._tag = tag
        self._has_photo = self._pixmap is not None
        self._hover_text = False
        self.set_loading(False)
        if self._has_photo:
            self._fade.stop()
            self._fade.start()
        self.update()

    def clear_photo(self) -> None:
        self._pixmap = None
        self._scaled = None
        self._blurred = None
        self._blurred_size = QSize()
        self._has_photo = False
        self._title = ""
        self._author = ""
        self._hover_text = False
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
        self._blurred = None
        self._blurred_size = QSize()
        super().resizeEvent(event)

    def _normal_text_zone(self) -> QRectF:
        return QRectF(0, max(0, self.height() - 112), self.width(), min(112, self.height()))

    def _hover_text_zone(self) -> QRectF:
        return QRectF(0, self.height() * 0.36, self.width(), self.height() * 0.64)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        super().mouseMoveEvent(event)
        if not self._has_photo:
            return
        position = event.position()
        inside = self._normal_text_zone().contains(position) or (
            self._hover_text and self._hover_text_zone().contains(position)
        )
        if inside != self._hover_text:
            self._hover_text = inside
            self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self._hover_text:
            self._hover_text = False
            self.update()
        super().leaveEvent(event)

    def _rounded_path(self) -> QPainterPath:
        rect = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(rect, 16, 16)
        return path

    def paintEvent(self, event) -> None:  # noqa: N802
        palette = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        path = self._rounded_path()
        p.save()
        p.setClipPath(path)
        p.fillPath(path, QColor(palette.surface))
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
        p.setPen(QPen(QColor(palette.border_light), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)

    def _paint_placeholder(self, p: QPainter) -> None:
        palette = theme.current()
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0.0, QColor(palette.placeholder_top))
        gradient.setColorAt(0.55, QColor(palette.placeholder_mid))
        gradient.setColorAt(1.0, QColor(palette.placeholder_bottom))
        p.fillRect(self.rect(), gradient)

        # 远景光晕
        glow = QRadialGradient(self.width() * 0.73, self.height() * 0.30, self.width() * 0.42)
        glow_color = QColor(palette.accent)
        glow_color.setAlpha(48)
        transparent = QColor(palette.accent)
        transparent.setAlpha(0)
        glow.setColorAt(0.0, glow_color)
        glow.setColorAt(1.0, transparent)
        p.fillRect(self.rect(), glow)

        sun = QRectF(self.width() * 0.67, self.height() * 0.25, 76, 76)
        p.setPen(Qt.PenStyle.NoPen)
        sun_color = QColor(palette.accent)
        sun_color.setAlpha(210)
        p.setBrush(sun_color)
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
        p.setBrush(QColor(palette.placeholder_far))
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
        p.setBrush(QColor(palette.placeholder_near))
        p.drawPath(front)

        p.setPen(QColor(palette.placeholder_line))
        p.drawLine(36, int(self.height() * 0.86), self.width() - 36, int(self.height() * 0.86))

        p.setPen(QColor(palette.text))
        title_font = QFont(self.font())
        title_font.setPixelSize(25)
        title_font.setWeight(QFont.Weight.Bold)
        p.setFont(title_font)
        title_rect = QRectF(36, self.height() * 0.55, self.width() - 72, 36)
        p.drawText(title_rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, "你的下一张桌面风景")

        p.setPen(QColor(palette.muted))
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
        p.setPen(QColor(palette.placeholder_brand))
        p.drawText(
            QRectF(36, 30, 200, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "LUMINA  /  UNSPLASH",
        )

    def _paint_overlay(self, p: QPainter) -> None:
        if not self._hover_text:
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

        if self._hover_text:
            self._paint_full_text(p)
            return

        # 底部标题 / 作者：预览时使用较小字体并允许省略。
        p.setPen(QColor("#FFFFFF"))
        title_font = QFont(self.font())
        title_font.setPixelSize(22)
        title_font.setWeight(QFont.Weight.Bold)
        p.setFont(title_font)
        metrics = QFontMetrics(title_font)
        available = max(80, self.width() - 44)
        title = metrics.elidedText(self._title or "Untitled", Qt.TextElideMode.ElideRight, available)
        p.drawText(
            QRectF(22, self.height() - 64, available, 30),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            title,
        )

        p.setPen(QColor(220, 227, 235, 185))
        author_font = QFont(self.font())
        author_font.setPixelSize(12)
        p.setFont(author_font)
        author = f"Photo by {self._author}" if self._author else ""
        p.drawText(
            QRectF(22, self.height() - 32, available, 20),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            author,
        )

    def _blurred_background(self) -> QPixmap | None:
        if self._blurred is not None and self._blurred_size == self.size():
            return self._blurred
        if self._scaled is None or self._scaled.isNull():
            return None
        left = (self._scaled.width() - self.width()) // 2
        top = (self._scaled.height() - self.height()) // 2
        visible = self._scaled.copy(QRect(left, top, self.width(), self.height()))
        if visible.isNull():
            visible = self._scaled
        # 先缩小再做小半径高斯模糊，最后放大；比全尺寸模糊快很多，也更柔和。
        small_w = max(24, self.width() // 12)
        small_h = max(24, self.height() // 12)
        small = visible.scaled(
            small_w,
            small_h,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        scene = QGraphicsScene()
        item = QGraphicsPixmapItem(small)
        blur = QGraphicsBlurEffect()
        blur.setBlurRadius(3.2)
        blur.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
        item.setGraphicsEffect(blur)
        scene.addItem(item)
        result = QPixmap(small.size())
        result.fill(Qt.GlobalColor.transparent)
        painter = QPainter(result)
        scene.render(
            painter,
            QRectF(result.rect()),
            QRectF(small.rect()),
        )
        painter.end()
        self._blurred = result.scaled(
            self.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._blurred_size = QSize(self.size())
        return self._blurred

    def _paint_full_text(self, p: QPainter) -> None:
        """悬停时展开的完整标题图层。"""
        inner_width = max(120, self.width() - 56)
        title_font = QFont(self.font())
        title_font.setPixelSize(18)
        title_font.setWeight(QFont.Weight.Bold)
        author_font = QFont(self.font())
        author_font.setPixelSize(12)
        title_metrics = QFontMetrics(title_font)
        author_metrics = QFontMetrics(author_font)
        author_text = f"Photo by {self._author}" if self._author else ""
        author_height = author_metrics.height() if author_text else 0
        # 最多占预览卡片的 72%，给标题留出足够的换行空间。
        max_panel_height = max(110.0, self.height() * 0.72)
        title_height = title_metrics.boundingRect(
            0,
            0,
            inner_width,
            10000,
            int(
                Qt.AlignmentFlag.AlignLeft.value
                | Qt.AlignmentFlag.AlignTop.value
                | Qt.TextFlag.TextWordWrap.value
            ),
            self._title or "Untitled",
        ).height()
        panel_height = min(max_panel_height, title_height + author_height + 32)
        panel = QRectF(
            16,
            self.height() - panel_height - 16,
            self.width() - 32,
            panel_height,
        )

        panel_path = QPainterPath()
        panel_path.addRoundedRect(panel, 14, 14)
        p.save()
        p.setClipPath(panel_path)
        blurred = self._blurred_background()
        if blurred is not None and not blurred.isNull():
            p.drawPixmap(0, 0, blurred)
        else:
            p.fillRect(panel, QColor(7, 10, 14, 120))
        # 半透明深色渐变压住模糊背景，保证浅色照片上的文字可读，
        # 但不使用完全不透明的纯黑。
        tint = QLinearGradient(0, panel.top(), 0, panel.bottom())
        tint.setColorAt(0.0, QColor(8, 11, 15, 86))
        tint.setColorAt(1.0, QColor(8, 11, 15, 138))
        p.fillRect(panel, tint)
        p.restore()

        p.setPen(QPen(QColor(255, 255, 255, 44), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(panel, 14, 14)
        accent = QColor(theme.current().accent)
        p.setPen(QPen(accent, 2))
        p.drawLine(
            QPoint(int(panel.left() + 18), int(panel.top() + 1)),
            QPoint(int(panel.right() - 18), int(panel.top() + 1)),
        )

        p.setFont(title_font)
        title_rect = QRectF(
            panel.left() + 16,
            panel.top() + 14,
            panel.width() - 32,
            max(20.0, panel.height() - author_height - 30),
        )
        title_flags = int(
            Qt.AlignmentFlag.AlignLeft.value
            | Qt.AlignmentFlag.AlignTop.value
            | Qt.TextFlag.TextWordWrap.value
        )
        p.setPen(QColor(0, 0, 0, 120))
        p.drawText(title_rect.translated(1, 2), title_flags, self._title or "Untitled")
        p.setPen(QColor("#FFFFFF"))
        p.drawText(title_rect, title_flags, self._title or "Untitled")

        if author_text:
            p.setFont(author_font)
            author_rect = QRectF(
                panel.left() + 16,
                panel.bottom() - author_height - 12,
                panel.width() - 32,
                author_height,
            )
            p.setPen(QColor(0, 0, 0, 100))
            p.drawText(
                author_rect.translated(1, 1),
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                author_text,
            )
            p.setPen(QColor(220, 227, 235, 220))
            p.drawText(
                author_rect,
                Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                author_text,
            )

    def _paint_loading(self, p: QPainter) -> None:
        palette = theme.current()
        p.fillRect(self.rect(), QColor(7, 10, 14, 150))
        center = QPoint(self.width() // 2, self.height() // 2 - 10)
        rect = QRectF(center.x() - 17, center.y() - 17, 34, 34)
        pen_color = QColor(palette.accent)
        pen_color.setAlpha(230)
        pen = QPen(pen_color, 3)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(rect, int(-self._angle * 16), int(105 * 16))
        p.setPen(QPen(QColor(255, 255, 255, 70), 3))
        p.drawArc(rect, int((-self._angle + 125) * 16), int(235 * 16))

        # 遮罩始终是深色的，文字不能跟随浅色主题变黑。
        p.setPen(QColor("#F2F5F8"))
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
        self.apply_theme()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self.hide)
        self.hide()

    def _style(self, color: str, border: str) -> str:
        palette = theme.current()
        return f"""
            QLabel#Toast {{
                background: {palette.surface_2};
                border: 1px solid {border};
                border-radius: 9px;
                color: {color};
                font-size: 14px;
                padding: 9px 16px;
            }}
            """

    def apply_theme(self) -> None:
        palette = theme.current()
        self.setStyleSheet(self._style(palette.text, palette.border))

    def show_message(self, text: str, kind: str = "info", duration_ms: int = 3400) -> None:
        palette = theme.current()
        if kind == "error":
            color = palette.red
            border = theme.rgba(palette.red, 0.45)
        elif kind == "success":
            color = palette.green
            border = theme.rgba(palette.green, 0.40)
        else:
            color = palette.text
            border = palette.border
        self.setStyleSheet(self._style(color, border))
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
