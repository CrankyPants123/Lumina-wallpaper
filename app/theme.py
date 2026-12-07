"""深色 / 浅色主题，以及跟随 Windows / Linux 桌面主题的自动模式。"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

from .paths import resource_path


@dataclass(frozen=True)
class Palette:
    mode: str
    dark: bool
    bg: str
    sidebar: str
    surface: str
    surface_2: str
    surface_3: str
    border: str
    border_light: str
    text: str
    text_soft: str
    muted: str
    muted_dim: str
    accent: str
    accent_bright: str
    accent_text: str
    on_accent: str
    green: str
    red: str
    blue: str
    input_bg: str
    input_focus_bg: str
    input_disabled_bg: str
    selection_bg: str
    selection_text: str
    sidebar_border: str
    button_pressed: str
    disabled_bg: str
    disabled_border: str
    primary_disabled_bg: str
    primary_disabled_text: str
    outline_hover_border: str
    nav_hover: str
    nav_checked: str
    segment_bg: str
    scrollbar: str
    scrollbar_hover: str
    menu_bg: str
    menu_selected: str
    overlay_bg: str
    placeholder_top: str
    placeholder_mid: str
    placeholder_bottom: str
    placeholder_far: str
    placeholder_near: str
    placeholder_line: str
    placeholder_brand: str
    switch_off: str
    switch_knob_off: str
    switch_knob_on: str


DARK = Palette(
    mode="dark",
    dark=True,
    bg="#0B0E12",
    sidebar="#0D1117",
    surface="#12171E",
    surface_2="#171D25",
    surface_3="#1D242E",
    border="#232B36",
    border_light="#2E3845",
    text="#F4F7FA",
    text_soft="#C6CFDA",
    muted="#8A96A6",
    muted_dim="#657181",
    accent="#F2C14E",
    accent_bright="#FFD36A",
    accent_text="#F2C14E",
    on_accent="#17130A",
    green="#69D19B",
    red="#F07178",
    blue="#78B7F2",
    input_bg="#0E1319",
    input_focus_bg="#10161D",
    input_disabled_bg="#11161C",
    selection_bg="#3C341C",
    selection_text="#F4F7FA",
    sidebar_border="#1A2029",
    button_pressed="#202833",
    disabled_bg="#141920",
    disabled_border="#1D242D",
    primary_disabled_bg="#4A4025",
    primary_disabled_text="#9A8A61",
    outline_hover_border="#3A4656",
    nav_hover="#141A22",
    nav_checked="#191F27",
    segment_bg="#0E1319",
    scrollbar="#303A47",
    scrollbar_hover="#424E5E",
    menu_bg="#171D25",
    menu_selected="#262E38",
    overlay_bg="rgba(11,14,18,0.94)",
    placeholder_top="#131A23",
    placeholder_mid="#10151C",
    placeholder_bottom="#0C1015",
    placeholder_far="#19222C",
    placeholder_near="#101720",
    placeholder_line="#3A4656",
    placeholder_brand="#657181",
    switch_off="#2A333E",
    switch_knob_off="#C5CEDA",
    switch_knob_on="#FFFFFF",
)


LIGHT = Palette(
    mode="light",
    dark=False,
    bg="#F6F3ED",
    sidebar="#EEE8DF",
    surface="#FFFFFF",
    surface_2="#F6F1E9",
    surface_3="#EDE6DA",
    border="#E2D9CC",
    border_light="#CCC0B0",
    text="#20262D",
    text_soft="#4C5762",
    muted="#6F7985",
    muted_dim="#969EA7",
    accent="#F2C14E",
    accent_bright="#FFD36A",
    accent_text="#8C6000",
    on_accent="#1C1608",
    green="#1F8A58",
    red="#C53A43",
    blue="#2D6FB5",
    input_bg="#FFFFFF",
    input_focus_bg="#FFFCF6",
    input_disabled_bg="#F3EEE6",
    selection_bg="#F2E1B8",
    selection_text="#20262D",
    sidebar_border="#DED4C7",
    button_pressed="#E8E0D3",
    disabled_bg="#F3EFE8",
    disabled_border="#E6DED2",
    primary_disabled_bg="#E6D3A3",
    primary_disabled_text="#8E7A48",
    outline_hover_border="#B6A998",
    nav_hover="#E7DFD3",
    nav_checked="#E1D6C7",
    segment_bg="#F2ECE3",
    scrollbar="#C8BEB1",
    scrollbar_hover="#A99F91",
    menu_bg="#FFFFFF",
    menu_selected="#F1E8DB",
    overlay_bg="rgba(255,255,255,0.94)",
    placeholder_top="#EDE4D6",
    placeholder_mid="#E7DCCB",
    placeholder_bottom="#DCCFBB",
    placeholder_far="#D3C4AE",
    placeholder_near="#C4B198",
    placeholder_line="#B8A98F",
    placeholder_brand="#8D877D",
    switch_off="#D8CFC3",
    switch_knob_off="#FFFFFF",
    switch_knob_on="#FFFFFF",
)

APPEARANCE_MODES = ("system", "dark", "light")
_current: Palette = DARK
_font_configured = False


def current() -> Palette:
    return _current


def rgba(color: str, alpha: float) -> str:
    """把 #RRGGBB 和 0..1 透明度转成 QSS 需要的 rgba()。"""
    value = QColor(color)
    return (
        f"rgba({value.red()}, {value.green()}, {value.blue()}, "
        f"{max(0, min(255, int(alpha * 255)))})"
    )


def _font_family() -> str:
    families = set(QFontDatabase.families())
    for candidate in (
        "Microsoft YaHei UI",
        "Microsoft YaHei",
        "PingFang SC",
        "Noto Sans CJK SC",
        "Noto Sans SC",
        "Source Han Sans SC",
        "WenQuanYi Micro Hei",
        "Segoe UI",
        "DejaVu Sans",
    ):
        if candidate in families:
            return candidate
    return "Sans Serif"


def _windows_theme() -> str | None:
    if sys.platform != "win32":
        return None
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(value) else "dark"
    except Exception:
        return None


def resolve_mode(mode: str) -> str:
    """把 system / dark / light 解析成实际要使用的 dark / light。"""
    normalized = (mode or "system").strip().lower()
    if normalized in {"dark", "light"}:
        return normalized
    # Windows 的用户主题注册表最直接，也能覆盖 Qt 不发出变化信号的情况。
    windows_mode = _windows_theme()
    if windows_mode:
        return windows_mode
    app = QApplication.instance()
    if app is not None:
        try:
            scheme = app.styleHints().colorScheme()
            if scheme == Qt.ColorScheme.Dark:
                return "dark"
            if scheme == Qt.ColorScheme.Light:
                return "light"
        except Exception:
            pass
    return "dark"


def _apply_app_palette(app: QApplication, palette: Palette) -> None:
    qt_palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: palette.bg,
        QPalette.ColorRole.WindowText: palette.text,
        QPalette.ColorRole.Base: palette.input_bg,
        QPalette.ColorRole.AlternateBase: palette.surface_2,
        QPalette.ColorRole.Text: palette.text,
        QPalette.ColorRole.Button: palette.surface_2,
        QPalette.ColorRole.ButtonText: palette.text,
        QPalette.ColorRole.Highlight: palette.accent,
        QPalette.ColorRole.HighlightedText: palette.on_accent,
        QPalette.ColorRole.ToolTipBase: palette.surface_3,
        QPalette.ColorRole.ToolTipText: palette.text,
        QPalette.ColorRole.PlaceholderText: palette.muted,
    }
    for role, color in roles.items():
        qt_palette.setColor(role, QColor(color))
    qt_palette.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor(palette.muted_dim))
    qt_palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor(palette.muted_dim)
    )
    app.setPalette(qt_palette)


def apply_theme(app: QApplication, mode: str = "dark") -> str:
    """应用主题并返回实际使用的 dark / light。"""
    global _current, _font_configured
    resolved = resolve_mode(mode)
    _current = DARK if resolved == "dark" else LIGHT

    if not _font_configured:
        font = QFont(_font_family(), 12)
        # 保留平滑字形，避免 Windows 子像素抗锯齿在深色界面产生彩边。
        font.setStyleStrategy(
            QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.NoSubpixelAntialias
        )
        app.setFont(font)
        app.setStyle("Fusion")
        _font_configured = True

    _apply_app_palette(app, _current)
    app.setStyleSheet(stylesheet())
    return resolved


def stylesheet() -> str:
    p = _current
    chevron_name = "chevron-down.svg" if p.dark else "chevron-down-light.svg"
    chevron_right_name = "chevron-right.svg" if p.dark else "chevron-right-light.svg"
    chevron = resource_path(chevron_name).as_posix()
    chevron_right = resource_path(chevron_right_name).as_posix()
    return f"""
    * {{
        outline: none;
    }}
    QMainWindow, QWidget#Root {{
        background: {p.bg};
        color: {p.text};
    }}
    QDialog, QMessageBox {{
        background: {p.bg};
        color: {p.text};
    }}
    QWidget {{
        color: {p.text};
    }}
    QToolTip {{
        background: {p.surface_3};
        color: {p.text};
        border: 1px solid {p.border_light};
        padding: 6px 8px;
        border-radius: 6px;
    }}
    QWidget#Sidebar {{
        background: {p.sidebar};
        border-right: 1px solid {p.sidebar_border};
    }}
    QLabel#Brand {{
        color: {p.text};
        font-size: 20px;
        font-weight: 700;
    }}
    QLabel#BrandEn {{
        color: {p.muted_dim};
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 2px;
    }}
    QLabel#H1 {{
        color: {p.text};
        font-size: 33px;
        font-weight: 700;
    }}
    QLabel#H2 {{
        color: {p.text};
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#Muted {{
        color: {p.muted};
        font-size: 13px;
    }}
    QLabel#Hint {{
        color: {p.muted};
        font-size: 14px;
    }}
    QLabel#Soft {{
        color: {p.text_soft};
        font-size: 14px;
    }}
    QLabel#Error {{
        color: {p.red};
        font-size: 13px;
    }}
    QLabel#Success {{
        color: {p.green};
        font-size: 13px;
    }}
    QLabel#Caption {{
        color: {p.muted};
        font-size: 12px;
    }}
    QLabel#PhotoTitle {{
        color: {p.text};
        font-size: 17px;
        font-weight: 700;
    }}
    QLabel a {{
        color: {p.text_soft};
        text-decoration: none;
    }}
    QLabel#Badge {{
        background: {p.surface_2};
        border: 1px solid {p.border};
        border-radius: 9px;
        color: {p.muted};
        font-size: 12px;
        padding: 3px 8px;
    }}
    QLabel#BadgeStrong {{
        background: {rgba(p.accent, 0.10)};
        border: 1px solid {rgba(p.accent, 0.28)};
        border-radius: 9px;
        color: {p.accent_text};
        font-size: 12px;
        padding: 3px 8px;
    }}
    QFrame#Panel {{
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: 16px;
    }}
    QFrame#Card {{
        background: {p.surface};
        border: 1px solid {p.border};
        border-radius: 13px;
    }}
    QFrame#HistoryOverlay {{
        background: {p.overlay_bg};
        border-bottom-left-radius: 11px;
        border-bottom-right-radius: 11px;
    }}
    QFrame#KeyBanner {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 {rgba(p.accent, 0.12)}, stop:1 {rgba(p.accent, 0.035)});
        border: 1px solid {rgba(p.accent, 0.30)};
        border-radius: 13px;
    }}
    QFrame#Divider {{
        background: {p.border};
        max-height: 1px;
        border: none;
    }}
    QFrame#GuideStep {{
        background: {p.surface_2};
        border: 1px solid {p.border};
        border-radius: 11px;
    }}
    QLabel#StepNumber {{
        background: {rgba(p.accent, 0.16)};
        border: 1px solid {rgba(p.accent, 0.44)};
        border-radius: 14px;
        color: {p.accent_text};
        font-size: 14px;
        font-weight: 700;
    }}
    QLabel#StepTitle {{
        color: {p.text};
        font-size: 15px;
        font-weight: 600;
    }}
    QPushButton {{
        background: {p.surface_2};
        border: 1px solid {p.border};
        border-radius: 9px;
        color: {p.text};
        font-size: 14px;
        font-weight: 500;
        padding: 9px 14px;
    }}
    QPushButton:hover {{
        background: {p.surface_3};
        border-color: {p.border_light};
    }}
    QPushButton:pressed {{
        background: {p.button_pressed};
    }}
    QPushButton:disabled {{
        color: {p.muted_dim};
        background: {p.disabled_bg};
        border-color: {p.disabled_border};
    }}
    QPushButton[variant="primary"] {{
        background: {p.accent};
        border: 1px solid {p.accent};
        color: {p.on_accent};
        font-weight: 700;
        padding: 11px 18px;
    }}
    QPushButton[variant="primary"]:hover {{
        background: {p.accent_bright};
        border-color: {p.accent_bright};
    }}
    QPushButton[variant="primary"]:disabled {{
        background: {p.primary_disabled_bg};
        border-color: {p.primary_disabled_bg};
        color: {p.primary_disabled_text};
    }}
    QPushButton[variant="ghost"] {{
        background: transparent;
        border: 1px solid transparent;
        color: {p.muted};
        padding: 7px 9px;
    }}
    QPushButton[variant="ghost"]:hover {{
        background: {p.surface_2};
        color: {p.text};
        border-color: {p.border};
    }}
    QPushButton[variant="outline"] {{
        background: transparent;
        border: 1px solid {p.border_light};
        color: {p.text_soft};
    }}
    QPushButton[variant="outline"]:hover {{
        background: {p.surface_2};
        border-color: {p.outline_hover_border};
        color: {p.text};
    }}
    QPushButton[variant="chip"] {{
        background: {p.surface_2};
        border: 1px solid {p.border};
        border-radius: 14px;
        color: {p.text_soft};
        font-size: 14px;
        font-weight: 500;
        padding: 6px 7px;
    }}
    QPushButton[variant="chip"]:hover {{
        background: {p.surface_3};
        border-color: {p.border_light};
        color: {p.text};
    }}
    QPushButton[variant="chip"]:checked {{
        background: {rgba(p.accent, 0.14)};
        border: 1px solid {rgba(p.accent, 0.55)};
        color: {p.accent_text};
    }}
    QPushButton[variant="nav"] {{
        background: transparent;
        border: none;
        border-radius: 9px;
        color: {p.muted};
        font-size: 14px;
        font-weight: 500;
        padding: 10px 12px;
        text-align: left;
    }}
    QPushButton[variant="nav"]:hover {{
        background: {p.nav_hover};
        color: {p.text_soft};
    }}
    QPushButton[variant="nav"]:checked {{
        background: {p.nav_checked};
        color: {p.text};
        border-left: 2px solid {p.accent};
        padding-left: 10px;
    }}
    QPushButton[variant="segment"] {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        color: {p.muted};
        font-size: 14px;
        font-weight: 500;
        padding: 6px 6px;
    }}
    QPushButton[variant="segment"]:hover {{
        color: {p.text};
        background: {p.surface_2};
    }}
    QPushButton[variant="segment"]:checked {{
        background: {p.accent};
        color: {p.on_accent};
        font-weight: 700;
        border-color: {p.accent};
    }}
    QPushButton[historyAction="true"] {{
        padding: 5px 9px;
    }}
    QFrame#Segment {{
        background: {p.segment_bg};
        border: 1px solid {p.border};
        border-radius: 10px;
    }}
    QPushButton#LinkButton {{
        background: transparent;
        border: none;
        color: {p.accent_text};
        font-size: 12px;
        font-weight: 500;
        padding: 2px;
        text-align: left;
    }}
    QPushButton#LinkButton:hover {{
        color: {p.accent_text};
        text-decoration: underline;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        background: {p.input_bg};
        border: 1px solid {p.border};
        border-radius: 8px;
        color: {p.text};
        font-size: 14px;
        padding: 8px 10px;
        selection-background-color: {p.selection_bg};
        selection-color: {p.selection_text};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border-color: {rgba(p.accent, 0.65)};
        background: {p.input_focus_bg};
    }}
    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
        color: {p.muted_dim};
        background: {p.input_disabled_bg};
    }}
    QLineEdit[error="true"] {{
        border-color: {rgba(p.red, 0.75)};
    }}
    QComboBox {{
        padding-right: 28px;
    }}
    QComboBox::drop-down {{
        subcontrol-origin: padding;
        subcontrol-position: center right;
        width: 26px;
        border: none;
    }}
    QComboBox::down-arrow {{
        image: url({chevron});
        width: 10px;
        height: 10px;
    }}
    QComboBox QAbstractItemView {{
        background: {p.surface_2};
        border: 1px solid {p.border_light};
        border-radius: 8px;
        color: {p.text};
        selection-background-color: {rgba(p.accent, 0.18)};
        selection-color: {p.accent_text};
        padding: 4px;
        outline: none;
    }}
    QSpinBox::up-button, QSpinBox::down-button {{
        width: 0px;
        border: none;
    }}
    QScrollArea {{
        background: transparent;
        border: none;
    }}
    QScrollArea > QWidget > QWidget {{
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 7px;
        margin: 2px 0 2px 0;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar};
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 7px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar};
        border-radius: 3px;
        min-width: 28px;
    }}
    QMenu {{
        background: {p.menu_bg};
        border: 1px solid {p.border_light};
        border-radius: 9px;
        color: {p.text};
        font-size: 14px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 26px 7px 12px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: {p.menu_selected};
    }}
    QMenu::item:disabled {{
        color: {p.muted_dim};
    }}
    QMenu::indicator {{
        width: 14px;
        height: 14px;
        margin-left: 6px;
    }}
    QMenu::separator {{
        height: 1px;
        background: {p.border};
        margin: 5px 8px;
    }}
    QMenu::right-arrow {{
        image: url({chevron_right});
        width: 10px;
        height: 10px;
    }}
    """


def muted_color() -> QColor:
    return QColor(_current.muted)


def accent_color() -> QColor:
    return QColor(_current.accent)


def asset(name: str) -> Path:
    return resource_path(name)
