"""暗色视觉主题。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

from .paths import resource_path

BG = "#0B0E12"
SIDEBAR = "#0D1117"
SURFACE = "#12171E"
SURFACE_2 = "#171D25"
SURFACE_3 = "#1D242E"
BORDER = "#232B36"
BORDER_LIGHT = "#2E3845"
TEXT = "#F4F7FA"
TEXT_SOFT = "#C6CFDA"
MUTED = "#8A96A6"
MUTED_DIM = "#657181"
ACCENT = "#F2C14E"
ACCENT_BRIGHT = "#FFD36A"
ACCENT_DARK = "#1A160B"
GREEN = "#69D19B"
RED = "#F07178"
BLUE = "#78B7F2"


def _font_family() -> str:
    families = set(QFontDatabase.families())
    for candidate in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI"):
        if candidate in families:
            return candidate
    return "Segoe UI"


def apply_theme(app: QApplication) -> None:
    font = QFont(_font_family(), 12)
    # 保留平滑字形，避免 Windows 子像素抗锯齿在深色界面产生彩边。
    font.setStyleStrategy(
        QFont.StyleStrategy.PreferAntialias | QFont.StyleStrategy.NoSubpixelAntialias
    )
    app.setFont(font)
    app.setStyle("Fusion")
    app.setStyleSheet(stylesheet())


def stylesheet() -> str:
    chevron = resource_path("chevron-down.svg").as_posix()
    chevron_right = resource_path("chevron-right.svg").as_posix()
    return f"""
    * {{
        outline: none;
    }}
    QMainWindow, QWidget#Root {{
        background: {BG};
        color: {TEXT};
    }}
    QWidget {{
        color: {TEXT};
    }}
    QToolTip {{
        background: {SURFACE_3};
        color: {TEXT};
        border: 1px solid {BORDER_LIGHT};
        padding: 6px 8px;
        border-radius: 6px;
    }}
    QWidget#Sidebar {{
        background: {SIDEBAR};
        border-right: 1px solid #1A2029;
    }}
    QLabel#Brand {{
        color: {TEXT};
        font-size: 20px;
        font-weight: 700;
    }}
    QLabel#BrandEn {{
        color: {MUTED_DIM};
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 2px;
    }}
    QLabel#H1 {{
        color: {TEXT};
        font-size: 33px;
        font-weight: 700;
    }}
    QLabel#H2 {{
        color: {TEXT};
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel#Muted {{
        color: {MUTED};
        font-size: 13px;
    }}
    QLabel#Hint {{
        color: {MUTED};
        font-size: 14px;
    }}
    QLabel#Soft {{
        color: {TEXT_SOFT};
        font-size: 14px;
    }}
    QLabel#Error {{
        color: {RED};
        font-size: 13px;
    }}
    QLabel#Success {{
        color: {GREEN};
        font-size: 13px;
    }}
    QLabel#Caption {{
        color: {MUTED};
        font-size: 13px;
    }}
    QLabel#PhotoTitle {{
        color: {TEXT};
        font-size: 19px;
        font-weight: 700;
    }}
    QLabel a {{
        color: {TEXT_SOFT};
        text-decoration: none;
    }}
    QLabel#Badge {{
        background: {SURFACE_2};
        border: 1px solid {BORDER};
        border-radius: 9px;
        color: {MUTED};
        font-size: 14px;
        padding: 3px 8px;
    }}
    QLabel#BadgeStrong {{
        background: rgba(242, 193, 78, 0.10);
        border: 1px solid rgba(242, 193, 78, 0.28);
        border-radius: 9px;
        color: {ACCENT};
        font-size: 12px;
        padding: 3px 8px;
    }}
    QFrame#Panel {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: 16px;
    }}
    QFrame#Card {{
        background: {SURFACE};
        border: 1px solid {BORDER};
        border-radius: 13px;
    }}
    QFrame#KeyBanner {{
        background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
            stop:0 rgba(242,193,78,0.12), stop:1 rgba(242,193,78,0.035));
        border: 1px solid rgba(242,193,78,0.30);
        border-radius: 13px;
    }}
    QFrame#Divider {{
        background: {BORDER};
        max-height: 1px;
        border: none;
    }}
    QPushButton {{
        background: {SURFACE_2};
        border: 1px solid {BORDER};
        border-radius: 9px;
        color: {TEXT};
        font-size: 14px;
        font-weight: 500;
        padding: 9px 14px;
    }}
    QPushButton:hover {{
        background: {SURFACE_3};
        border-color: {BORDER_LIGHT};
    }}
    QPushButton:pressed {{
        background: #202833;
    }}
    QPushButton:disabled {{
        color: {MUTED_DIM};
        background: #141920;
        border-color: #1D242D;
    }}
    QPushButton[variant="primary"] {{
        background: {ACCENT};
        border: 1px solid {ACCENT};
        color: #17130A;
        font-weight: 700;
        padding: 11px 18px;
    }}
    QPushButton[variant="primary"]:hover {{
        background: {ACCENT_BRIGHT};
        border-color: {ACCENT_BRIGHT};
    }}
    QPushButton[variant="primary"]:disabled {{
        background: #4A4025;
        border-color: #4A4025;
        color: #9A8A61;
    }}
    QPushButton[variant="ghost"] {{
        background: transparent;
        border: 1px solid transparent;
        color: {MUTED};
        padding: 7px 9px;
    }}
    QPushButton[variant="ghost"]:hover {{
        background: {SURFACE_2};
        color: {TEXT};
        border-color: {BORDER};
    }}
    QPushButton[variant="outline"] {{
        background: transparent;
        border: 1px solid {BORDER_LIGHT};
        color: {TEXT_SOFT};
    }}
    QPushButton[variant="outline"]:hover {{
        background: {SURFACE_2};
        border-color: #3A4656;
        color: {TEXT};
    }}
    QPushButton[variant="chip"] {{
        background: {SURFACE_2};
        border: 1px solid {BORDER};
        border-radius: 14px;
        color: {TEXT_SOFT};
        font-size: 14px;
        font-weight: 500;
        padding: 6px 7px;
    }}
    QPushButton[variant="chip"]:hover {{
        background: {SURFACE_3};
        border-color: {BORDER_LIGHT};
        color: {TEXT};
    }}
    QPushButton[variant="chip"]:checked {{
        background: rgba(242, 193, 78, 0.14);
        border: 1px solid rgba(242, 193, 78, 0.55);
        color: {ACCENT};
    }}
    QPushButton[variant="nav"] {{
        background: transparent;
        border: none;
        border-radius: 9px;
        color: {MUTED};
        font-size: 14px;
        font-weight: 500;
        padding: 10px 12px;
        text-align: left;
    }}
    QPushButton[variant="nav"]:hover {{
        background: #141A22;
        color: {TEXT_SOFT};
    }}
    QPushButton[variant="nav"]:checked {{
        background: #191F27;
        color: {TEXT};
        border-left: 2px solid {ACCENT};
        padding-left: 10px;
    }}
    QPushButton[variant="segment"] {{
        background: transparent;
        border: 1px solid transparent;
        border-radius: 7px;
        color: {MUTED};
        font-size: 14px;
        font-weight: 500;
        padding: 6px 6px;
    }}
    QPushButton[variant="segment"]:hover {{
        color: {TEXT};
        background: {SURFACE_2};
    }}
    QPushButton[variant="segment"]:checked {{
        background: {ACCENT};
        color: #17130A;
        font-weight: 700;
        border-color: {ACCENT};
    }}
    QFrame#Segment {{
        background: #0E1319;
        border: 1px solid {BORDER};
        border-radius: 10px;
    }}
    QPushButton#LinkButton {{
        background: transparent;
        border: none;
        color: {ACCENT};
        font-size: 12px;
        font-weight: 500;
        padding: 2px;
        text-align: left;
    }}
    QPushButton#LinkButton:hover {{
        color: {ACCENT_BRIGHT};
        text-decoration: underline;
    }}
    QLineEdit, QSpinBox, QComboBox {{
        background: #0E1319;
        border: 1px solid {BORDER};
        border-radius: 8px;
        color: {TEXT};
        font-size: 14px;
        padding: 8px 10px;
        selection-background-color: #3C341C;
        selection-color: {TEXT};
    }}
    QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{
        border-color: rgba(242, 193, 78, 0.65);
        background: #10161D;
    }}
    QLineEdit:disabled, QSpinBox:disabled, QComboBox:disabled {{
        color: {MUTED_DIM};
        background: #11161C;
    }}
    QLineEdit[error="true"] {{
        border-color: rgba(240, 113, 120, 0.75);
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
        background: {SURFACE_2};
        border: 1px solid {BORDER_LIGHT};
        border-radius: 8px;
        color: {TEXT};
        selection-background-color: #2A2A1C;
        selection-color: {ACCENT};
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
        background: #303A47;
        border-radius: 3px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #424E5E;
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
        background: #303A47;
        border-radius: 3px;
        min-width: 28px;
    }}
    QMenu {{
        background: #171D25;
        border: 1px solid {BORDER_LIGHT};
        border-radius: 9px;
        color: {TEXT};
        font-size: 14px;
        padding: 6px;
    }}
    QMenu::item {{
        padding: 7px 26px 7px 12px;
        border-radius: 6px;
    }}
    QMenu::item:selected {{
        background: #262E38;
    }}
    QMenu::item:disabled {{
        color: {MUTED_DIM};
    }}
    QMenu::indicator {{
        width: 14px;
        height: 14px;
        margin-left: 6px;
    }}
    QMenu::separator {{
        height: 1px;
        background: {BORDER};
        margin: 5px 8px;
    }}
    QMenu::right-arrow {{
        image: url({chevron_right});
        width: 10px;
        height: 10px;
    }}
    """


def muted_color() -> QColor:
    return QColor(MUTED)


def accent_color() -> QColor:
    return QColor(ACCENT)


def asset(name: str) -> Path:
    return resource_path(name)
