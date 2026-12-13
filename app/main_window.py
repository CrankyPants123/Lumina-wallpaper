"""主窗口与交互逻辑。"""

from __future__ import annotations

import ctypes
import html
import logging
import platform
import sys
from ctypes import wintypes
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QLocale, Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, theme
from .autostart import set_enabled as set_autostart
from .config import APPEARANCE_MODES, Settings, save_settings
from .display import Monitor, primary_monitor
from .history import HistoryEntry, remove_cached_wallpaper
from .history_page import HistoryPage
from .icons import app_icon
from .paths import WALLPAPER_DIR, ensure_dirs
from .scheduler import humanize_next, is_due, retry_at
from .styles import (
    INTERVAL_HINTS,
    INTERVAL_LABELS,
    RESOLUTION_PRESETS,
    STYLE_PRESETS,
)
from .unsplash import (
    PhotoCandidate,
    UnsplashClient,
    build_queries,
    photo_page_url,
    photo_title,
    photographer_name,
    with_attribution,
)
from .wallpaper import (
    apply_history_wallpaper,
    human_bytes,
    open_in_explorer,
    prepare_wallpaper,
    restore_wallpaper_after_resume,
    wallpaper_change_reason,
)
from .wallpaper_monitor import WallpaperMonitor
from .widgets import (
    ElidedLabel,
    LogoMark,
    PreviewCard,
    SegmentedControl,
    StyleChip,
    Switch,
    Toast,
)
from .workers import Worker

LOGGER = logging.getLogger(__name__)
_DISCOVER_PAGE, _HISTORY_PAGE, _SETTINGS_PAGE = range(3)
_WM_POWERBROADCAST = 0x0218
_WM_SETTINGCHANGE = 0x001A
_SPI_SETDESKWALLPAPER = 0x0014
_PBT_APMSUSPEND = 0x0004
_POWER_RESUME_EVENTS = {0x0007, 0x0012}  # PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC

_KEYWORD_FIELD_TEXT = {
    QLocale.Language.English: ("Custom keywords", "e.g. misty forest, long exposure"),
    QLocale.Language.Japanese: ("カスタムキーワード", "例：霧の森、長時間露光"),
    QLocale.Language.Korean: ("사용자 정의 키워드", "예: 안개 낀 숲, 장노출"),
    QLocale.Language.French: ("Mots-clés personnalisés", "Ex. forêt brumeuse, pose longue"),
    QLocale.Language.German: ("Eigene Suchbegriffe", "Z. B. Nebelwald, Langzeitbelichtung"),
    QLocale.Language.Spanish: (
        "Palabras clave personalizadas", "Ej. bosque con niebla, larga exposición"
    ),
    QLocale.Language.Portuguese: (
        "Palavras-chave personalizadas", "Ex. floresta enevoada, longa exposição"
    ),
    QLocale.Language.Italian: ("Parole chiave personalizzate", "Es. bosco nebbioso, lunga esposizione"),
    QLocale.Language.Russian: ("Свои ключевые слова", "Например, туманный лес, длинная выдержка"),
}


def _keyword_field_text(locale: QLocale) -> tuple[str, str]:
    languages = locale.uiLanguages()
    preferred = QLocale(languages[0]) if languages else locale
    if preferred.language() == QLocale.Language.Chinese:
        if preferred.script() == QLocale.Script.TraditionalHanScript:
            return "自訂關鍵字", "例如：霧中森林、長時間曝光"
        return "自定义关键词", "例如：雾中森林、长曝光"
    return _KEYWORD_FIELD_TEXT.get(
        preferred.language(), _KEYWORD_FIELD_TEXT[QLocale.Language.English]
    )


def _divider() -> QFrame:
    line = QFrame()
    line.setObjectName("Divider")
    line.setFixedHeight(1)
    return line


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("Hint")
    return label


def _colorref(color: str) -> int:
    value = QColor(color)
    return value.red() | (value.green() << 8) | (value.blue() << 16)


class MainWindow(QMainWindow):
    def __init__(
        self,
        settings: Settings,
        client_factory: Callable[[str], UnsplashClient] = UnsplashClient,
    ):
        super().__init__()
        self.settings = settings
        self._client_factory = client_factory
        self._pool = QThreadPool.globalInstance()
        self._workers: set[Worker] = set()
        self._busy: str | None = None
        self._candidate: dict[str, Any] | None = None
        self._current_photo: dict[str, Any] | None = settings.last_photo
        self._connection_ok: bool | None = True if settings.has_key else None
        self._really_quit = False
        self._titlebar_done = False
        self.tray: Any | None = None

        self._monitor: Monitor = primary_monitor()
        self._resolved_appearance = theme.apply_theme(
            QApplication.instance(), self.settings.appearance_mode
        )

        self.setWindowTitle("流光壁纸 · Unsplash")
        self.setMinimumSize(1080, 720)
        self.resize(1200, 800)
        self.setWindowIcon(app_icon())

        self._keyword_timer = QTimer(self)
        self._keyword_timer.setSingleShot(True)
        self._keyword_timer.setInterval(650)
        self._keyword_timer.timeout.connect(self._commit_keywords)

        self._build_ui()
        self._toast = Toast(self)
        self._history_page.message.connect(self._toast.show_message)
        self._load_initial_state()
        self._sync_all()

        try:
            QApplication.instance().styleHints().colorSchemeChanged.connect(
                self._on_system_color_scheme_changed
            )
        except (AttributeError, TypeError):
            LOGGER.debug("当前 Qt 不支持系统配色变化通知", exc_info=True)

        self._schedule_timer = QTimer(self)
        self._schedule_timer.setInterval(20_000)
        self._schedule_timer.timeout.connect(self._check_schedule)
        self._schedule_timer.start()
        QTimer.singleShot(1800, self._check_schedule)

        if sys.platform == "win32":
            self._wallpaper_monitor = WallpaperMonitor()
            self._wallpaper_monitor.sample("启动")
            self._wallpaper_poll = QTimer(self)
            self._wallpaper_poll.setInterval(2000)
            self._wallpaper_poll.timeout.connect(lambda: self._sample_wallpaper("定时检查"))
            self._wallpaper_poll.start()
            self._wallpaper_notice = QTimer(self)
            self._wallpaper_notice.setSingleShot(True)
            self._wallpaper_notice.timeout.connect(lambda: self._sample_wallpaper("Windows 设置变更通知"))
            self._resume_timer = QTimer(self)
            self._resume_timer.setSingleShot(True)
            self._resume_timer.timeout.connect(self._restore_after_resume)
            self._resume_checks = 0
            self._resume_busy_retries = 0
            # 隐藏启动到托盘时也需要原生窗口接收电源广播。
            self.winId()

        # Qt 在部分 Windows 主题组合下不会发出 colorSchemeChanged；
        # 轮询一次注册表，确保“跟随系统”能真正自动切换。
        self._appearance_timer = QTimer(self)
        self._appearance_timer.setInterval(3_000)
        self._appearance_timer.timeout.connect(self._poll_system_appearance)
        self._appearance_timer.start()

        if settings.auto_rotate and settings.has_key and not settings.next_change_at:
            settings.apply_interval(settings.interval)
            self._persist()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_sidebar())

        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_discover_page())
        self._history_page = HistoryPage(self.settings)
        self._history_page.wallpaper_requested.connect(self._apply_history_entry)
        self._pages.insertWidget(_HISTORY_PAGE, self._history_page)
        self._pages.addWidget(self._build_settings_page())
        self._pages.setCurrentIndex(_DISCOVER_PAGE)
        layout.addWidget(self._pages, 1)

        self._center_on_screen()

    def _center_on_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        available = screen.availableGeometry()
        x = available.x() + max(0, (available.width() - self.width()) // 2)
        y = available.y() + max(0, (available.height() - self.height()) // 2)
        self.move(x, y)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 24, 18, 20)
        layout.setSpacing(10)

        brand = QHBoxLayout()
        brand.setSpacing(10)
        brand.addWidget(LogoMark(34))
        names = QVBoxLayout()
        names.setSpacing(0)
        title = QLabel("流光壁纸")
        title.setObjectName("Brand")
        english = QLabel("LUMINA")
        english.setObjectName("BrandEn")
        names.addWidget(title)
        names.addWidget(english)
        brand.addLayout(names)
        brand.addStretch(1)
        layout.addLayout(brand)
        layout.addSpacing(24)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self._nav_buttons: list[QPushButton] = []
        for index, text in enumerate(("发现", "历史", "设置")):
            button = QPushButton(text)
            button.setProperty("variant", "nav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setMinimumHeight(38)
            self._nav_group.addButton(button, index)
            self._nav_buttons.append(button)
            layout.addWidget(button)
        self._nav_buttons[_DISCOVER_PAGE].setChecked(True)
        self._nav_group.idClicked.connect(self._switch_page)

        layout.addStretch(1)

        status_card = QFrame()
        status_card.setObjectName("Card")
        card_layout = QVBoxLayout(status_card)
        card_layout.setContentsMargins(12, 11, 12, 11)
        card_layout.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(6)
        palette = theme.current()
        self._sidebar_dot = QLabel("●")
        self._sidebar_dot.setStyleSheet(f"color: {palette.muted_dim}; font-size: 13px;")
        self._sidebar_interval = QLabel("每天")
        self._sidebar_interval.setStyleSheet(
            f"color: {palette.text_soft}; font-size: 13px; font-weight: 600;"
        )
        top.addWidget(self._sidebar_dot)
        top.addWidget(self._sidebar_interval)
        top.addStretch(1)
        card_layout.addLayout(top)
        self._sidebar_next = QLabel("尚未安排")
        self._sidebar_next.setObjectName("Hint")
        self._sidebar_next.setWordWrap(True)
        card_layout.addWidget(self._sidebar_next)
        layout.addWidget(status_card)

        version = QLabel(f"v{__version__}  ·  {platform.system()}")
        version.setObjectName("Hint")
        version.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(version)
        return sidebar

    def _switch_page(self, index: int) -> None:
        if 0 <= index < self._pages.count():
            self._pages.setCurrentIndex(index)
            self._nav_buttons[index].setChecked(True)

    def _page_header(self, title: str, subtitle: str) -> tuple[QWidget, QHBoxLayout]:
        wrapper = QWidget()
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        heading = QLabel(title)
        heading.setObjectName("H1")
        sub = QLabel(subtitle)
        sub.setObjectName("Muted")
        texts.addWidget(heading)
        texts.addWidget(sub)
        row.addLayout(texts)
        row.addStretch(1)
        return wrapper, row

    def _build_discover_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(28, 22, 28, 24)
        layout.setSpacing(15)

        header, header_row = self._page_header("发现", "让每一次解锁，都遇见新的风景。")
        self._status_pill = QLabel("●  未连接")
        self._status_pill.setObjectName("Badge")
        header_row.addWidget(self._status_pill, 0, Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(header)

        self._key_banner = self._build_key_banner()
        layout.addWidget(self._key_banner)

        body = QHBoxLayout()
        body.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(12)
        self._preview_card = PreviewCard()
        self._preview_card.set_placeholder_text("预览")
        left.addWidget(self._preview_card, 1)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(12)
        meta_texts = QVBoxLayout()
        meta_texts.setSpacing(2)
        self._photo_title = ElidedLabel("等待第一张壁纸")
        self._photo_title.setObjectName("PhotoTitle")
        self._photo_credit = QLabel("照片来自 Unsplash")
        self._photo_credit.setObjectName("Caption")
        self._photo_credit.setTextFormat(Qt.TextFormat.RichText)
        self._photo_credit.setOpenExternalLinks(True)
        self._photo_credit.setTextInteractionFlags(
            Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self._photo_credit.setSizePolicy(
            QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred
        )
        meta_texts.addWidget(self._photo_title)
        meta_texts.addWidget(self._photo_credit)
        meta_row.addLayout(meta_texts, 1)
        self._meta_badge = QLabel("—")
        self._meta_badge.setObjectName("Badge")
        self._meta_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        meta_row.addWidget(self._meta_badge, 0, Qt.AlignmentFlag.AlignVCenter)
        left.addLayout(meta_row)

        action_row = QHBoxLayout()
        action_row.setSpacing(9)
        self._primary_btn = QPushButton("立即更换")
        self._primary_btn.setProperty("variant", "primary")
        self._primary_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._primary_btn.setMinimumHeight(42)
        self._primary_btn.clicked.connect(self._on_primary)
        self._preview_btn = QPushButton("仅预览")
        self._preview_btn.setProperty("variant", "outline")
        self._preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._preview_btn.setMinimumHeight(42)
        self._preview_btn.setFixedWidth(118)
        self._preview_btn.clicked.connect(self._refresh_preview)
        action_row.addWidget(self._primary_btn, 1)
        action_row.addWidget(self._preview_btn)
        left.addLayout(action_row)

        body.addLayout(left, 1)
        body.addWidget(self._build_control_panel())
        layout.addLayout(body, 1)
        return page

    def _build_key_banner(self) -> QFrame:
        banner = QFrame()
        banner.setObjectName("KeyBanner")
        layout = QVBoxLayout(banner)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(10)
        title = QLabel("连接 Unsplash")
        title.setObjectName("H2")
        subtitle = QLabel("使用已有的 Access Key 进行本地测试。")
        subtitle.setObjectName("Muted")
        top.addWidget(title)
        top.addWidget(subtitle)
        top.addStretch(1)
        layout.addLayout(top)

        row = QHBoxLayout()
        row.setSpacing(8)
        self._banner_input = QLineEdit()
        self._banner_input.setPlaceholderText("粘贴你的 Unsplash Access Key…")
        self._banner_input.setEchoMode(QLineEdit.EchoMode.Password)
        self._banner_input.setClearButtonEnabled(True)
        self._banner_input.setMinimumHeight(36)
        self._banner_input.returnPressed.connect(self._save_key_from_banner)
        self._banner_button = QPushButton("保存并连接")
        self._banner_button.setProperty("variant", "primary")
        self._banner_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._banner_button.setMinimumHeight(36)
        self._banner_button.clicked.connect(self._save_key_from_banner)
        self._banner_status = QLabel("")
        self._banner_status.setObjectName("Hint")
        self._banner_status.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        row.addWidget(self._banner_input, 1)
        row.addWidget(self._banner_button)
        row.addWidget(self._banner_status, 1)
        layout.addLayout(row)
        return banner

    def _section_title(self, title: str, hint: str = "") -> QWidget:
        wrapper = QWidget()
        row = QHBoxLayout(wrapper)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        label = QLabel(title)
        label.setObjectName("H2")
        row.addWidget(label)
        if hint:
            hint_label = QLabel(hint)
            hint_label.setObjectName("Hint")
            hint_label.setAlignment(
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
            )
            row.addWidget(hint_label, 1)
        else:
            row.addStretch(1)
        return wrapper

    def _build_control_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("Panel")
        panel.setFixedWidth(368)
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QWidget()
        layout = QVBoxLayout(inner)
        layout.setContentsMargins(16, 16, 12, 16)
        layout.setSpacing(11)

        layout.addWidget(self._section_title("壁纸偏好", "自动保存"))
        layout.addWidget(self._section_title("风格", "可多选"))

        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        self._style_chips: dict[str, StyleChip] = {}
        for index, preset in enumerate(STYLE_PRESETS):
            chip = StyleChip(
                preset.id,
                preset.label,
                checked=preset.id in self.settings.selected_styles,
            )
            chip.setToolTip(preset.hint or preset.query)
            chip.setMinimumHeight(29)
            chip.styleToggled.connect(self._on_style_toggled)
            self._style_chips[preset.id] = chip
            grid.addWidget(chip, index // 4, index % 4)
        for column in range(4):
            grid.setColumnStretch(column, 1)
        layout.addWidget(grid_widget)

        keyword_label, keyword_example = _keyword_field_text(QLocale.system())
        custom_label_row = QHBoxLayout()
        custom_label = QLabel(keyword_label)
        custom_label.setObjectName("Soft")
        custom_label_row.addWidget(custom_label)
        custom_label_row.addStretch(1)
        self._style_summary = QLabel("")
        self._style_summary.setObjectName("Hint")
        custom_label_row.addWidget(self._style_summary)
        layout.addLayout(custom_label_row)

        self._custom_edit = QLineEdit()
        custom_label.setBuddy(self._custom_edit)
        self._custom_edit.setPlaceholderText(keyword_example)
        self._custom_edit.setText(self.settings.custom_keywords)
        self._custom_edit.setClearButtonEnabled(True)
        self._custom_edit.textChanged.connect(self._start_keyword_timer)
        self._custom_edit.editingFinished.connect(self._commit_keywords)
        layout.addWidget(self._custom_edit)

        layout.addWidget(_divider())
        layout.addWidget(self._section_title("分辨率", "原图直出"))

        self._resolution_combo = QComboBox()
        self._resolution_combo.setMinimumHeight(36)
        self._resolution_combo.currentIndexChanged.connect(self._on_resolution_changed)
        layout.addWidget(self._resolution_combo)

        self._custom_resolution = QWidget()
        custom_res = QHBoxLayout(self._custom_resolution)
        custom_res.setContentsMargins(0, 0, 0, 0)
        custom_res.setSpacing(6)
        self._custom_width = QSpinBox()
        self._custom_width.setRange(640, 15360)
        self._custom_width.setSingleStep(16)
        self._custom_width.setSuffix(" px")
        self._custom_height = QSpinBox()
        self._custom_height.setRange(640, 15360)
        self._custom_height.setSingleStep(16)
        self._custom_height.setSuffix(" px")
        times = QLabel("×")
        times.setObjectName("Hint")
        apply_custom = QPushButton("应用")
        apply_custom.setProperty("variant", "outline")
        apply_custom.clicked.connect(self._apply_custom_resolution)
        custom_res.addWidget(self._custom_width, 1)
        custom_res.addWidget(times)
        custom_res.addWidget(self._custom_height, 1)
        custom_res.addWidget(apply_custom)
        self._custom_resolution.hide()
        layout.addWidget(self._custom_resolution)

        layout.addWidget(_divider())

        auto_row = QHBoxLayout()
        auto_row.setSpacing(8)
        auto_label = QLabel("自动更换")
        auto_label.setObjectName("H2")
        auto_row.addWidget(auto_label)
        auto_row.addStretch(1)
        self._auto_switch_main = Switch()
        self._auto_switch_main.toggled.connect(self._on_auto_toggled)
        auto_row.addWidget(self._auto_switch_main)
        layout.addLayout(auto_row)

        self._interval_main = SegmentedControl(
            [(key, label) for key, label in INTERVAL_LABELS.items()]
        )
        self._interval_main.changed.connect(self._on_interval_changed)
        layout.addWidget(self._interval_main)

        self._next_label = QLabel("")
        self._next_label.setObjectName("Hint")
        self._next_label.setWordWrap(True)
        layout.addWidget(self._next_label)
        layout.addStretch(1)

        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return panel

    def _build_settings_page(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 32)
        layout.setSpacing(14)

        header, _ = self._page_header("设置", "账户、自动更换与桌面行为都在这里。")
        layout.addWidget(header)

        # --- Unsplash 账户
        card, card_layout = self._new_card()
        card_layout.addWidget(self._section_title("Unsplash 账户"))
        card_layout.addWidget(
            _hint("Access Key 仅保存在本机，不会发送到 Unsplash 以外的任何地方。")
        )
        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self._key_edit = QLineEdit()
        self._key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_edit.setPlaceholderText("粘贴 Access Key…")
        self._key_edit.setMinimumHeight(38)
        self._key_edit.setText(self.settings.access_key)
        self._key_edit.returnPressed.connect(self._save_key_from_settings)
        self._key_reveal = QPushButton("显示")
        self._key_reveal.setProperty("variant", "outline")
        self._key_reveal.setCheckable(True)
        self._key_reveal.toggled.connect(self._toggle_key_echo)
        self._settings_key_button = QPushButton("验证并保存")
        self._settings_key_button.setProperty("variant", "primary")
        self._settings_key_button.setMinimumWidth(104)
        self._settings_key_button.clicked.connect(self._save_key_from_settings)
        key_row.addWidget(self._key_edit, 1)
        key_row.addWidget(self._key_reveal)
        key_row.addWidget(self._settings_key_button)
        card_layout.addLayout(key_row)

        status_row = QHBoxLayout()
        self._settings_key_status = QLabel("")
        self._settings_key_status.setObjectName("Hint")
        self._settings_key_status.setWordWrap(True)
        status_row.addWidget(self._settings_key_status, 1)
        card_layout.addLayout(status_row)
        layout.addWidget(card)

        # --- 外观
        card, card_layout = self._new_card()
        card_layout.addWidget(self._section_title("外观"))
        card_layout.addWidget(_hint("选择深色或浅色，也可以跟随系统自动切换。"))
        self._theme_segment = SegmentedControl(
            [("dark", "深色"), ("light", "浅色"), ("system", "跟随系统")]
        )
        self._theme_segment.set_value(self.settings.appearance_mode)
        self._theme_segment.changed.connect(self._on_theme_mode_changed)
        card_layout.addWidget(self._theme_segment)
        self._theme_note = QLabel("")
        self._theme_note.setObjectName("Hint")
        self._theme_note.setWordWrap(True)
        card_layout.addWidget(self._theme_note)
        layout.addWidget(card)

        # --- 自动更换
        card, card_layout = self._new_card()
        auto_header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        title = QLabel("自动更换")
        title.setObjectName("H2")
        titles.addWidget(title)
        titles.addWidget(_hint("按你选择的节奏，从风格池中自动挑选并设置壁纸。"))
        auto_header.addLayout(titles, 1)
        self._auto_switch_settings = Switch()
        self._auto_switch_settings.toggled.connect(self._on_auto_toggled)
        auto_header.addWidget(self._auto_switch_settings, 0, Qt.AlignmentFlag.AlignTop)
        card_layout.addLayout(auto_header)

        self._interval_settings = SegmentedControl(
            [(key, label) for key, label in INTERVAL_LABELS.items()]
        )
        self._interval_settings.changed.connect(self._on_interval_changed)
        card_layout.addWidget(self._interval_settings)

        next_row = QHBoxLayout()
        self._settings_next = QLabel("")
        self._settings_next.setObjectName("Soft")
        next_row.addWidget(self._settings_next, 1)
        change_now = QPushButton("立即更换一次")
        change_now.setProperty("variant", "outline")
        change_now.clicked.connect(lambda: self._full_change(source="manual"))
        next_row.addWidget(change_now)
        card_layout.addLayout(next_row)
        layout.addWidget(card)

        # --- 桌面行为
        card, card_layout = self._new_card()
        card_layout.addWidget(self._section_title("桌面行为"))
        self._startup_switch = self._toggle_row(
            card_layout,
            "开机自动启动",
            self.settings.start_at_login,
        )
        self._startup_switch.toggled.connect(self._on_startup_toggled)
        self._close_tray_switch = self._toggle_row(
            card_layout,
            "关闭窗口时最小化到托盘",
            self.settings.close_to_tray,
        )
        self._close_tray_switch.toggled.connect(self._on_close_to_tray_toggled)
        self._notify_switch = self._toggle_row(
            card_layout,
            "更换后发送系统通知",
            self.settings.notify_on_change,
        )
        self._notify_switch.toggled.connect(self._on_notify_toggled)
        layout.addWidget(card)

        # --- 存储
        card, card_layout = self._new_card()
        card_layout.addWidget(self._section_title("存储"))
        self._storage_label = QLabel("")
        self._storage_label.setObjectName("Soft")
        card_layout.addWidget(self._storage_label)
        storage_path = QLabel(str(WALLPAPER_DIR))
        storage_path.setObjectName("Hint")
        storage_path.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        storage_path.setWordWrap(True)
        card_layout.addWidget(storage_path)
        storage_actions = QHBoxLayout()
        open_folder = QPushButton("打开壁纸文件夹")
        open_folder.setProperty("variant", "outline")
        open_folder.clicked.connect(
            lambda: open_in_explorer(WALLPAPER_DIR if WALLPAPER_DIR.exists() else WALLPAPER_DIR.parent)
        )
        clear_cache = QPushButton("清理旧壁纸")
        clear_cache.setProperty("variant", "ghost")
        clear_cache.clicked.connect(self._clear_old_wallpapers)
        storage_actions.addWidget(open_folder)
        storage_actions.addWidget(clear_cache)
        storage_actions.addStretch(1)
        card_layout.addLayout(storage_actions)
        layout.addWidget(card)

        # --- 关于
        card, card_layout = self._new_card()
        card_layout.addWidget(self._section_title("关于"))
        about = QLabel(
            f"流光壁纸 v{__version__}\n"
            "一个安静的 Unsplash 桌面壁纸客户端。照片版权归摄影师所有，"
            "使用请遵守 Unsplash API 指南。"
        )
        about.setObjectName("Muted")
        about.setWordWrap(True)
        card_layout.addWidget(about)
        links = QHBoxLayout()
        unsplash_link = QPushButton("Unsplash  ↗")
        unsplash_link.setObjectName("LinkButton")
        unsplash_link.clicked.connect(
            lambda: self._open_url("https://unsplash.com/?utm_source=lumina_wallpaper&utm_medium=referral")
        )
        license_link = QPushButton("API 使用条款  ↗")
        license_link.setObjectName("LinkButton")
        license_link.clicked.connect(
            lambda: self._open_url("https://help.unsplash.com/en/articles/2511245-unsplash-api-guidelines")
        )
        links.addWidget(unsplash_link)
        links.addWidget(license_link)
        links.addStretch(1)
        card_layout.addLayout(links)
        layout.addWidget(card)

        layout.addStretch(1)
        for index in range(layout.count()):
            widget = layout.itemAt(index).widget()
            if widget is not None:
                widget.setMaximumWidth(860)
        scroll.setWidget(content)
        outer.addWidget(scroll)
        return page

    def _new_card(self) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("Card")
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 17, 20, 17)
        layout.setSpacing(10)
        return card, layout

    def _toggle_row(
        self,
        parent_layout: QVBoxLayout,
        title: str,
        checked: bool,
    ) -> Switch:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(12)
        label = QLabel(title)
        label.setObjectName("Soft")
        layout.addWidget(label, 1)
        switch = Switch()
        switch.setAccessibleName(title)
        switch.setChecked(checked)
        layout.addWidget(switch, 0, Qt.AlignmentFlag.AlignVCenter)
        parent_layout.addWidget(row)
        return switch

    # ------------------------------------------------------------- settings
    def _sync_all(self) -> None:
        self._sync_key_ui()
        self._sync_auto_ui()
        self._build_resolution_combo()
        self._update_style_summary()
        self._update_storage()
        self._sync_theme_ui()
        self._sync_tray()

    def _sync_key_ui(self) -> None:
        palette = theme.current()
        has_key = self.settings.has_key
        self._key_banner.setVisible(not has_key)
        if self._key_edit.text().strip() != self.settings.access_key:
            self._key_edit.setText(self.settings.access_key)
        if has_key:
            state = "已连接" if self._connection_ok is not False else "Key 可能已失效"
            self._settings_key_status.setText(
                f"{state} · {self.settings.masked_key()}"
            )
            self._settings_key_status.setStyleSheet(
                f"color: {palette.green if self._connection_ok is not False else palette.red};"
                " font-size: 13px;"
            )
        else:
            self._settings_key_status.setText("尚未配置 Access Key。")
            self._settings_key_status.setStyleSheet(
                f"color: {palette.muted}; font-size: 13px;"
            )
        self._update_status_pill()

    def _update_status_pill(self) -> None:
        palette = theme.current()
        if not self.settings.has_key:
            text = "●  未连接"
            color = palette.accent_text
            border = theme.rgba(palette.accent, 0.34)
            bg = theme.rgba(palette.accent, 0.10)
        elif self._connection_ok is False:
            text = "●  连接失败"
            color = palette.red
            border = theme.rgba(palette.red, 0.30)
            bg = theme.rgba(palette.red, 0.08)
        else:
            text = "●  已连接"
            color = palette.green
            border = theme.rgba(palette.green, 0.28)
            bg = theme.rgba(palette.green, 0.07)
        self._status_pill.setText(text)
        self._status_pill.setStyleSheet(
            f"background: {bg}; border: 1px solid {border}; border-radius: 11px;"
            f"color: {color}; font-size: 13px; padding: 5px 10px;"
        )

    def _sync_auto_ui(self) -> None:
        palette = theme.current()
        for switch in (self._auto_switch_main, self._auto_switch_settings):
            switch.blockSignals(True)
            switch.setChecked(self.settings.auto_rotate)
            switch.blockSignals(False)
        self._interval_main.set_value(self.settings.interval)
        self._interval_settings.set_value(self.settings.interval)

        self._sidebar_interval.setText(INTERVAL_LABELS[self.settings.interval])
        self._sidebar_interval.setStyleSheet(
            f"color: {palette.text_soft}; font-size: 13px; font-weight: 600;"
        )
        if not self.settings.has_key:
            next_text = "连接 Unsplash 后开始"
            dot_color = palette.muted_dim
        elif not self.settings.auto_rotate:
            next_text = "自动更换已暂停"
            dot_color = palette.muted
        else:
            next_text = humanize_next(self.settings.next_change_at)
            dot_color = palette.green
        self._sidebar_dot.setStyleSheet(f"color: {dot_color}; font-size: 13px;")
        self._sidebar_next.setText(f"下次 · {next_text}" if self.settings.has_key else next_text)
        self._next_label.setText(
            f"{INTERVAL_HINTS[self.settings.interval]}\n下次更换：{next_text}"
            if self.settings.auto_rotate
            else f"{INTERVAL_HINTS[self.settings.interval]}\n自动更换已暂停"
        )
        self._settings_next.setText(
            f"下次更换：{next_text}" if self.settings.auto_rotate else "自动更换已暂停"
        )
        self._sync_tray()

    def _sync_tray(self) -> None:
        if self.tray is not None:
            try:
                self.tray.sync()
            except Exception:
                LOGGER.debug("同步托盘失败", exc_info=True)

    def attach_tray(self, tray: Any) -> None:
        self.tray = tray
        self._sync_tray()

    def _sync_theme_ui(self) -> None:
        if not hasattr(self, "_theme_segment"):
            return
        self._theme_segment.set_value(self.settings.appearance_mode)
        resolved = "深色" if self._resolved_appearance == "dark" else "浅色"
        if self.settings.appearance_mode == "system":
            self._theme_note.setText(f"当前跟随系统外观：{resolved}。")
        else:
            self._theme_note.setText(f"当前使用{resolved}主题。")

    def _on_theme_mode_changed(self, mode: str) -> None:
        if mode not in APPEARANCE_MODES:
            return
        if mode == self.settings.appearance_mode:
            self._sync_theme_ui()
            return
        self.settings.appearance_mode = mode
        self._persist()
        self._refresh_theme()
        label = {"dark": "深色", "light": "浅色", "system": "跟随系统"}[mode]
        self._toast.show_message(f"外观已切换为{label}。", "success")

    def _on_system_color_scheme_changed(self, *_args: Any) -> None:
        if self.settings.appearance_mode == "system":
            self._refresh_theme()

    def _poll_system_appearance(self) -> None:
        if self.settings.appearance_mode != "system":
            return
        if theme.resolve_mode("system") != self._resolved_appearance:
            self._refresh_theme()

    def _refresh_theme(self) -> None:
        """重新应用 QSS，并刷新那些无法由 QSS 自动更新的自绘/内联颜色。"""
        self._resolved_appearance = theme.apply_theme(
            QApplication.instance(), self.settings.appearance_mode
        )
        self._sync_theme_ui()
        self._sync_key_ui()
        self._sync_auto_ui()
        self._refresh_credit()
        if hasattr(self, "_history_page"):
            self._history_page.refresh_theme()
        if hasattr(self, "_toast"):
            self._toast.apply_theme()
        if hasattr(self, "_preview_card"):
            self._preview_card.update()
        for switch in self.findChildren(Switch):
            switch.update()
        for logo in self.findChildren(LogoMark):
            logo.update()
        self.update()
        self._apply_dark_titlebar()


    def _build_resolution_combo(self) -> None:
        combo = self._resolution_combo
        combo.blockSignals(True)
        combo.clear()
        auto_label = (
            f"自动 · 主屏 {self._monitor.width} × {self._monitor.height}"
        )
        combo.addItem(auto_label, ("auto", 0, 0))
        matched = False
        for name, width, height in RESOLUTION_PRESETS:
            combo.addItem(f"{name} · {width} × {height}", ("preset", width, height))
            if (
                self.settings.resolution_mode == "preset"
                and self.settings.resolution_width == width
                and self.settings.resolution_height == height
            ):
                matched = True
        if (
            self.settings.resolution_mode == "preset"
            and not matched
            and self.settings.resolution_width
        ):
            combo.addItem(
                f"当前设置 · {self.settings.resolution_width} × {self.settings.resolution_height}",
                ("preset", self.settings.resolution_width, self.settings.resolution_height),
            )
        combo.addItem("自定义…", ("custom", 0, 0))

        target_index = 0
        if self.settings.resolution_mode == "preset":
            for index in range(combo.count()):
                data = combo.itemData(index)
                if (
                    data
                    and data[0] == "preset"
                    and data[1] == self.settings.resolution_width
                    and data[2] == self.settings.resolution_height
                ):
                    target_index = index
                    break
        elif self.settings.resolution_mode == "custom":
            target_index = combo.count() - 1
        combo.setCurrentIndex(target_index)
        combo.blockSignals(False)

        custom_visible = self.settings.resolution_mode == "custom"
        self._custom_resolution.setVisible(custom_visible)
        width = self.settings.resolution_width or self._monitor.width
        height = self.settings.resolution_height or self._monitor.height
        self._custom_width.setValue(width)
        self._custom_height.setValue(height)

    def _target_resolution(self) -> tuple[int, int]:
        if self.settings.resolution_mode == "auto":
            monitor = primary_monitor()
            self._monitor = monitor
            return monitor.width, monitor.height
        if self.settings.resolution_width and self.settings.resolution_height:
            return self.settings.resolution_width, self.settings.resolution_height
        monitor = primary_monitor()
        return monitor.width, monitor.height

    def _on_resolution_changed(self, index: int) -> None:
        data = self._resolution_combo.itemData(index)
        if not data:
            return
        kind, width, height = data
        if kind == "custom":
            self._custom_resolution.show()
            self._custom_width.setValue(
                self.settings.resolution_width or self._monitor.width
            )
            self._custom_height.setValue(
                self.settings.resolution_height or self._monitor.height
            )
            self._custom_width.setFocus()
            return
        self._custom_resolution.hide()
        if kind == "auto":
            self.settings.resolution_mode = "auto"
            self.settings.resolution_width = 0
            self.settings.resolution_height = 0
        else:
            self.settings.resolution_mode = "preset"
            self.settings.resolution_width = int(width)
            self.settings.resolution_height = int(height)
        self._persist()
        self._resolution_changed_effects()
        self._toast.show_message(
            f"输出分辨率已设为 {self._target_resolution()[0]} × {self._target_resolution()[1]}"
        )

    def _apply_custom_resolution(self) -> None:
        width = int(self._custom_width.value())
        height = int(self._custom_height.value())
        self.settings.resolution_mode = "custom"
        self.settings.resolution_width = width
        self.settings.resolution_height = height
        self._persist()
        self._resolution_changed_effects()
        self._toast.show_message(f"输出分辨率已设为 {width} × {height}")

    def _resolution_changed_effects(self) -> None:
        target_w, target_h = self._target_resolution()
        if self._candidate:
            photo = self._candidate["photo"]
            if (
                int(photo.get("width", 0)) < target_w
                or int(photo.get("height", 0)) < target_h
            ):
                self._candidate = None
                self._preview_card.set_tag("预览 · 尺寸不足")
                self._update_action_buttons()
                self._toast.show_message(
                    "当前预览的原图不足以覆盖新分辨率，已取消应用候选。",
                    "error",
                )
            else:
                self._update_meta_badge(target_w, target_h)
        self._sync_auto_ui()

    def _start_keyword_timer(self) -> None:
        self._keyword_timer.start()

    def _commit_keywords(self) -> None:
        self._keyword_timer.stop()
        text = " ".join(self._custom_edit.text().split())
        if text == self.settings.custom_keywords:
            return
        self.settings.custom_keywords = text
        self._persist()
        self._update_style_summary()

    def _on_style_toggled(self, style_id: str, checked: bool) -> None:
        selected = [
            preset.id
            for preset in STYLE_PRESETS
            if self._style_chips[preset.id].isChecked()
        ]
        self.settings.selected_styles = selected
        self._persist()
        self._update_style_summary()

    def _update_style_summary(self) -> None:
        count = len(self.settings.selected_styles)
        custom = bool(self.settings.custom_keywords)
        if count == 0 and not custom:
            text = "随机"
        elif custom and count:
            text = f"{count} 种风格 + 关键词"
        elif custom:
            text = "仅关键词"
        else:
            text = f"{count} 种风格"
        self._style_summary.setText(text)
        self._style_summary.setToolTip(
            "每次更换会从所选风格与自定义关键词中随机挑选一种。"
        )

    # ------------------------------------------------------------------ key
    def _save_key_from_banner(self) -> None:
        self._verify_and_save_key(
            self._banner_input,
            self._banner_button,
            self._banner_status,
            banner=True,
        )

    def _save_key_from_settings(self) -> None:
        self._verify_and_save_key(
            self._key_edit,
            self._settings_key_button,
            self._settings_key_status,
            banner=False,
        )

    def _verify_and_save_key(
        self,
        edit: QLineEdit,
        button: QPushButton,
        status: QLabel,
        banner: bool,
    ) -> None:
        palette = theme.current()
        if self._busy:
            self._toast.show_message("正在处理另一项操作，请稍候。")
            return
        key = edit.text().strip()
        if not key:
            self._mark_input_error(edit, True)
            status.setText("请先填写 Access Key。")
            status.setStyleSheet(f"color: {palette.red}; font-size: 13px;")
            return
        if not self._ensure_dirs():
            status.setText("无法写入应用数据目录，请从正常的桌面会话启动。")
            status.setStyleSheet(f"color: {palette.red}; font-size: 13px;")
            return
        self._mark_input_error(edit, False)
        status.setText("正在连接 Unsplash…")
        status.setStyleSheet(f"color: {palette.muted}; font-size: 13px;")
        button.setText("验证中…")

        def task() -> bool:
            client = self._client_factory(key)
            try:
                client.verify_key()
                return True
            finally:
                client.close()

        def success(_result: Any) -> None:
            button.setText("保存并连接" if banner else "验证并保存")
            self.settings.access_key = key
            self._connection_ok = True
            if not self.settings.next_change_at:
                self.settings.apply_interval(self.settings.interval)
            self._persist()
            self._sync_key_ui()
            self._sync_auto_ui()
            self._save_key_to_edits(key)
            self._toast.show_message("Access Key 已验证并保存。", "success")
            QTimer.singleShot(250, self._refresh_preview)

        def failure(kind: str, message: str) -> None:
            button.setText("保存并连接" if banner else "验证并保存")
            status.setText(message.split("\n")[0])
            status.setStyleSheet(f"color: {theme.current().red}; font-size: 13px;")
            self._mark_input_error(edit, True)
            if kind == "auth":
                self._connection_ok = False
                self._update_status_pill()
            self._toast.show_message(message.split("\n")[0], "error", 5000)

        self._run_worker("key", task, success, failure)

    def _save_key_to_edits(self, key: str) -> None:
        for edit in (self._banner_input, self._key_edit):
            edit.blockSignals(True)
            edit.setText(key)
            edit.blockSignals(False)

    def _toggle_key_echo(self, checked: bool) -> None:
        self._key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self._key_reveal.setText("隐藏" if checked else "显示")

    def _mark_input_error(self, edit: QLineEdit, error: bool) -> None:
        edit.setProperty("error", "true" if error else "false")
        edit.style().unpolish(edit)
        edit.style().polish(edit)

    def _ensure_key(self) -> bool:
        if self.settings.has_key:
            return True
        self.show_window()
        self._banner_input.setFocus()
        self._toast.show_message("请先填写 Unsplash Access Key。")
        return False

    # --------------------------------------------------------------- actions
    def _on_primary(self) -> None:
        if self._candidate:
            self._apply_candidate()
        else:
            self._full_change(source="manual")

    def _apply_history_entry(self, entry: HistoryEntry) -> None:
        if self._busy:
            self._toast.show_message("正在处理另一项操作，请稍候。")
            return
        self._run_worker(
            "apply",
            lambda: apply_history_wallpaper(entry),
            lambda meta: self._handle_applied(meta, source="history"),
            lambda _kind, message: self._toast.show_message(message.split("\n")[0], "error", 5200),
            wallpaper_reason="历史或收藏",
        )

    def _apply_candidate(self) -> None:
        if not self._candidate:
            self._full_change(source="manual")
            return
        if not self._ensure_key():
            return
        target_w, target_h = self._target_resolution()
        photo = self._candidate["photo"]
        if (
            int(photo.get("width", 0)) < target_w
            or int(photo.get("height", 0)) < target_h
        ):
            self._candidate = None
            self._update_action_buttons()
            self._toast.show_message(
                "这张预览不足目标分辨率，正在为你重新挑选…", "error"
            )
            self._full_change(source="manual")
            return
        if not self._ensure_dirs():
            return
        key = self.settings.access_key

        def task() -> dict[str, Any]:
            client = self._client_factory(key)
            try:
                return prepare_wallpaper(client, photo, target_w, target_h)
            finally:
                client.close()

        def success(meta: dict[str, Any]) -> None:
            self._handle_applied(meta, source="manual")

        def failure(_kind: str, message: str) -> None:
            self._preview_card.set_loading(False)
            self._toast.show_message(message.split("\n")[0], "error", 5200)

        self._run_worker("apply", task, success, failure, wallpaper_reason="手动应用预览")

    def _refresh_preview(self) -> None:
        if not self._ensure_key():
            return
        if self._busy:
            self._toast.show_message("正在处理另一项操作，请稍候。")
            return
        target_w, target_h = self._target_resolution()
        key = self.settings.access_key
        queries = build_queries(
            self.settings.selected_styles, self.settings.custom_keywords
        )

        def task() -> dict[str, Any]:
            client = self._client_factory(key)
            try:
                candidate: PhotoCandidate = client.find_photo(
                    queries, target_w, target_h
                )
                preview = client.fetch_preview(candidate.photo)
                return {
                    "photo": candidate.photo,
                    "preview": preview,
                    "query": candidate.query,
                    "style_label": candidate.style_label,
                    "target": (target_w, target_h),
                }
            finally:
                client.close()

        def success(result: dict[str, Any]) -> None:
            pixmap = QPixmap()
            if not pixmap.loadFromData(result["preview"]):
                self._preview_card.set_loading(False)
                self._toast.show_message("预览图解析失败，请重试。", "error")
                return
            photo = result["photo"]
            self._candidate = {
                "photo": photo,
                "pixmap": pixmap,
                "target": result["target"],
                "style_label": result.get("style_label", ""),
            }
            self._display_candidate()
            self._toast.show_message(
                f"已获取「{result.get('style_label') or '随机'}」预览，点击「应用这张壁纸」即可更换。",
                "success",
            )

        def failure(_kind: str, message: str) -> None:
            self._preview_card.set_loading(False)
            if _kind == "auth":
                self._connection_ok = False
                self._sync_key_ui()
                self._sync_auto_ui()
            self._toast.show_message(message.split("\n")[0], "error", 5400)

        self._run_worker("preview", task, success, failure)
        self._preview_card.set_loading(True)
        self._primary_btn.setEnabled(False)
        self._preview_btn.setEnabled(False)

    def _full_change(self, source: str = "manual") -> None:
        if not self._ensure_key():
            return
        if self._busy:
            self._toast.show_message("正在处理另一项操作，请稍候。")
            return
        target_w, target_h = self._target_resolution()
        if not self._ensure_dirs():
            return
        key = self.settings.access_key
        queries = build_queries(
            self.settings.selected_styles, self.settings.custom_keywords
        )

        def task() -> dict[str, Any]:
            client = self._client_factory(key)
            try:
                candidate = client.find_photo(queries, target_w, target_h)
                meta = prepare_wallpaper(client, candidate.photo, target_w, target_h)
                meta["style_label"] = candidate.style_label
                return meta
            finally:
                client.close()

        def success(meta: dict[str, Any]) -> None:
            self._handle_applied(meta, source=source)

        def failure(kind: str, message: str) -> None:
            self._on_change_failure(kind, message, source=source)

        self._run_worker(
            "change", task, success, failure,
            wallpaper_reason="定时更换" if source == "auto" else "手动更换",
        )

    def _handle_applied(self, meta: dict[str, Any], source: str) -> None:
        photo = meta.get("photo") or {}
        self.settings.last_photo = photo
        self.settings.last_wallpaper_path = meta.get("file", "")
        self.settings.mark_changed(photo)
        self._current_photo = photo
        self._candidate = None
        self._persist()

        pixmap = QPixmap(meta.get("file", ""))
        if pixmap.isNull():
            self._toast.show_message("壁纸已设置，但本地预览读取失败。", "error")
        else:
            self._display_photo(
                photo,
                pixmap,
                tag="当前桌面",
                target_w=int(meta.get("width", 0)),
                target_h=int(meta.get("height", 0)),
            )
        self._update_action_buttons()
        self._sync_auto_ui()
        self._update_storage()
        if self._history_page.isVisible():
            self._history_page.refresh()
        self._toast.show_message("桌面已焕新。", "success")
        if self.settings.notify_on_change and (
            source in {"auto", "tray"} or not self.isVisible()
        ):
            self._notify("桌面已焕新", f"{photo_title(photo)} · {photographer_name(photo)}")
        LOGGER.info("壁纸更换完成（%s）", source)

    def _on_change_failure(self, kind: str, message: str, source: str) -> None:
        if source == "auto":
            if kind == "auth":
                self.settings.auto_rotate = False
                self._connection_ok = False
            else:
                # 限流等久一点，网络抖动 / 服务端错误稍后再试。
                delay = 30 if kind == "rate_limit" else 60 if kind == "no_photo" else 10
                self.settings.next_change_at = retry_at(delay).isoformat(
                    timespec="seconds"
                )
            self._persist()
            self._sync_auto_ui()
            self._notify("自动更换失败", message.split("\n")[0])
        if kind == "auth":
            self._connection_ok = False
            self._sync_key_ui()
            self._sync_auto_ui()
        self._toast.show_message(message.split("\n")[0], "error", 5600)

    def _display_candidate(self) -> None:
        if not self._candidate:
            return
        photo = self._candidate["photo"]
        target_w, target_h = self._candidate["target"]
        self._display_photo(
            photo,
            self._candidate["pixmap"],
            tag="预览 · 未应用",
            target_w=target_w,
            target_h=target_h,
        )
        self._preview_card.set_loading(False)
        self._update_action_buttons()

    def _display_photo(
        self,
        photo: dict[str, Any],
        pixmap: QPixmap,
        tag: str,
        target_w: int,
        target_h: int,
    ) -> None:
        title = photo_title(photo)
        local_only = photo.get("local_only")
        author = "" if local_only else photographer_name(photo)
        self._preview_card.set_photo(pixmap, title, author, tag=tag)
        self._photo_title.set_full_text(title)
        self._photo_credit.setText("来自本地缓存" if local_only else self._credit_html(photo))
        self._photo_credit.setToolTip("" if local_only else photo_page_url(photo))
        self._update_meta_badge(target_w, target_h, photo)

    def _update_meta_badge(
        self, target_w: int, target_h: int, photo: dict[str, Any] | None = None
    ) -> None:
        photo = photo or (self._candidate or {}).get("photo") or self._current_photo or {}
        source_w = int(photo.get("width", 0) or 0)
        source_h = int(photo.get("height", 0) or 0)
        self._meta_badge.setToolTip("")
        if target_w and target_h:
            self._meta_badge.setText(f"输出 {target_w} × {target_h}")
            if source_w and source_h:
                self._meta_badge.setToolTip(
                    f"Unsplash 原图 {source_w} × {source_h}，本地裁切为 {target_w} × {target_h}"
                )
        else:
            self._meta_badge.setText("—")

    def _credit_html(self, photo: dict[str, Any]) -> str:
        palette = theme.current()
        user = (photo.get("user") or {})
        name = html.escape(user.get("name") or "Unsplash 摄影师")
        photo_link = html.escape(photo_page_url(photo), quote=True)
        user_link = html.escape(
            with_attribution(user.get("link") or photo_link), quote=True
        )
        return (
            f'<span style="color:{palette.muted};">Photo by </span>'
            f'<a href="{user_link}" style="color:{palette.text_soft}; text-decoration:none;">{name}</a>'
            f'<span style="color:{palette.muted};"> on </span>'
            f'<a href="https://unsplash.com/?utm_source=lumina_wallpaper&utm_medium=referral" '
            f'style="color:{palette.text_soft}; text-decoration:none;">Unsplash</a>'
        )

    def _refresh_credit(self) -> None:
        palette = theme.current()
        if self._candidate:
            photo = self._candidate["photo"]
        else:
            photo = self._current_photo
        if photo and photo.get("local_only"):
            self._photo_credit.setText("来自本地缓存")
            self._photo_credit.setToolTip("")
        elif photo:
            self._photo_credit.setText(self._credit_html(photo))
            self._photo_credit.setToolTip(photo_page_url(photo))
        else:
            self._photo_credit.setText(
                f'<span style="color:{palette.muted};">照片来自 </span>'
                f'<a href="https://unsplash.com/?utm_source=lumina_wallpaper&utm_medium=referral" '
                f'style="color:{palette.text_soft}; text-decoration:none;">Unsplash</a>'
            )
            self._photo_credit.setToolTip("")

    def _update_action_buttons(self) -> None:
        if self._busy:
            self._primary_btn.setEnabled(False)
            self._preview_btn.setEnabled(False)
            self._primary_btn.setText("正在处理…")
            return
        self._primary_btn.setEnabled(True)
        self._preview_btn.setEnabled(True)
        if self._candidate:
            self._primary_btn.setText("应用这张壁纸")
            self._preview_btn.setText("换一张预览")
        else:
            self._primary_btn.setText("立即更换")
            self._preview_btn.setText("仅预览")

    def _set_busy(self, busy: str | None) -> None:
        self._busy = busy
        self._update_action_buttons()
        key_buttons = [self._banner_button, self._settings_key_button]
        for button in key_buttons:
            button.setEnabled(busy is None)
        if busy is None:
            self._banner_button.setText("保存并连接")
            self._settings_key_button.setText("验证并保存")

    def _run_worker(
        self,
        kind: str,
        fn: Callable[[], Any],
        on_success: Callable[[Any], None],
        on_failure: Callable[[str, str], None],
        *,
        wallpaper_reason: str | None = None,
    ) -> None:
        self._set_busy(kind)

        def run() -> Any:
            if wallpaper_reason is None:
                return fn()
            token = wallpaper_change_reason.set(wallpaper_reason)
            try:
                return fn()
            finally:
                wallpaper_change_reason.reset(token)

        worker = Worker(run)
        # 必须保留引用：QRunnable 执行完毕后若 Python 侧对象被回收，
        # 尚未派发的 finished / failed 队列信号会一起消失。
        self._workers.add(worker)
        worker.signals.finished.connect(
            lambda result: self._worker_finished(worker, result, on_success)
        )
        worker.signals.failed.connect(
            lambda error_kind, message: self._worker_failed(
                worker, error_kind, message, on_failure
            )
        )
        self._pool.start(worker)

    def _worker_finished(
        self, worker: Worker, result: Any, on_success: Callable[[Any], None]
    ) -> None:
        self._workers.discard(worker)
        self._set_busy(None)
        on_success(result)

    def _worker_failed(
        self,
        worker: Worker,
        kind: str,
        message: str,
        on_failure: Callable[[str, str], None],
    ) -> None:
        self._workers.discard(worker)
        self._set_busy(None)
        on_failure(kind, message)

    # --------------------------------------------------------------- schedule
    def _on_auto_toggled(self, checked: bool) -> None:
        if checked == self.settings.auto_rotate:
            self._sync_auto_ui()
            return
        self.settings.auto_rotate = checked
        if checked and not self.settings.next_change_at:
            self.settings.apply_interval(self.settings.interval)
        self._persist()
        self._sync_auto_ui()
        self._toast.show_message(
            "自动更换已开启。" if checked else "自动更换已暂停。",
            "success" if checked else "info",
        )
        if checked:
            QTimer.singleShot(300, self._check_schedule)

    def _on_interval_changed(self, interval: str) -> None:
        if interval == self.settings.interval:
            self._sync_auto_ui()
            return
        self.settings.apply_interval(interval)
        self._persist()
        self._sync_auto_ui()
        self._toast.show_message(
            f"已改为{INTERVAL_LABELS[interval]}更换 · 下次 {humanize_next(self.settings.next_change_at)}"
        )

    def set_interval(self, interval: str) -> None:
        if interval in INTERVAL_LABELS:
            self._on_interval_changed(interval)

    def set_auto_rotate(self, enabled: bool) -> None:
        self._on_auto_toggled(enabled)

    def _check_schedule(self) -> None:
        self._refresh_display_if_changed()
        self._sync_auto_ui()
        if not self.settings.auto_rotate or not self.settings.has_key:
            return
        if self._busy:
            return
        if not self.settings.next_change_at:
            self.settings.apply_interval(self.settings.interval)
            self._persist()
            self._sync_auto_ui()
            return
        if is_due(self.settings.next_change_at):
            LOGGER.info("到达自动更换时间")
            self._full_change(source="auto")

    def change_now(self, source: str = "tray") -> None:
        self._full_change(source=source)

    def _refresh_display_if_changed(self) -> None:
        monitor = primary_monitor()
        if (
            monitor.width == self._monitor.width
            and monitor.height == self._monitor.height
        ):
            return
        self._monitor = monitor
        if self._resolution_combo.count() > 0:
            self._resolution_combo.setItemText(
                0, f"自动 · 主屏 {monitor.width} × {monitor.height}"
            )
        if self.settings.resolution_mode == "auto":
            self._resolution_changed_effects()

    # ---------------------------------------------------------------- system
    def _on_startup_toggled(self, checked: bool) -> None:
        if checked == self.settings.start_at_login:
            return
        ok = set_autostart(checked)
        if not ok:
            self._startup_switch.blockSignals(True)
            self._startup_switch.setChecked(not checked)
            self._startup_switch.blockSignals(False)
            self._toast.show_message("无法写入开机启动项，请检查系统权限。", "error")
            return
        self.settings.start_at_login = checked
        self._persist()
        self._toast.show_message(
            "已开启开机启动，登录后会在托盘运行。" if checked else "已关闭开机启动。",
            "success",
        )

    def _on_close_to_tray_toggled(self, checked: bool) -> None:
        self.settings.close_to_tray = checked
        self._persist()

    def _on_notify_toggled(self, checked: bool) -> None:
        self.settings.notify_on_change = checked
        self._persist()

    def _update_storage(self) -> None:
        try:
            files = list(WALLPAPER_DIR.glob("lumina-*.jpg"))
            total = sum(f.stat().st_size for f in files if f.is_file())
        except OSError:
            files, total = [], 0
        self._storage_label.setText(
            f"已保存 {len(files)} 张壁纸，占用 {human_bytes(total)}。"
        )

    def _clear_old_wallpapers(self) -> None:
        if self._busy in {"apply", "change"}:
            self._toast.show_message("正在更换壁纸，请稍后清理。")
            return
        files = list(WALLPAPER_DIR.glob("lumina-*.jpg"))
        current = Path(self.settings.last_wallpaper_path) if self.settings.last_wallpaper_path else None
        removable = [f for f in files if not current or f.resolve() != current.resolve()]
        if not removable:
            self._toast.show_message("没有可清理的旧壁纸。")
            return
        answer = QMessageBox.question(
            self,
            "清理旧壁纸",
            f"将清理 {len(removable)} 张旧壁纸的缓存，当前壁纸和收藏会保留。继续吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        removed = 0
        for path in removable:
            try:
                remove_cached_wallpaper(path)
                removed += 1
            except OSError:
                pass
        self._update_storage()
        self._toast.show_message(f"已清理 {removed} 张旧壁纸。", "success")

    def _open_url(self, url: str) -> None:
        QDesktopServices.openUrl(QUrl(url))

    def _notify(self, title: str, message: str) -> None:
        if self.tray is not None:
            self.tray.show_message(title, message)

    def _load_initial_state(self) -> None:
        path = Path(self.settings.last_wallpaper_path) if self.settings.last_wallpaper_path else None
        if path and path.is_file():
            pixmap = QPixmap(str(path))
            if not pixmap.isNull():
                photo = self.settings.last_photo or {}
                self._display_photo(
                    photo, pixmap, tag="当前桌面", target_w=pixmap.width(), target_h=pixmap.height()
                )
                self._update_action_buttons()
                return
        self._preview_card.clear_photo()
        self._photo_title.set_full_text("等待第一张壁纸")
        palette = theme.current()
        self._photo_credit.setText(
            f'<span style="color:{palette.muted};">照片来自 </span>'
            f'<a href="https://unsplash.com/?utm_source=lumina_wallpaper&utm_medium=referral" '
            f'style="color:{palette.text_soft}; text-decoration:none;">Unsplash</a>'
        )
        self._meta_badge.setText("—")
        if self.settings.has_key:
            QTimer.singleShot(700, self._refresh_preview)

    # ---------------------------------------------------------------- window
    def show_window(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._sync_all()

    def open_settings(self) -> None:
        self.show_window()
        self._switch_page(_SETTINGS_PAGE)

    def quit_app(self) -> None:
        self._really_quit = True
        if self.tray is not None:
            self.tray.hide()
        QApplication.instance().quit()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._really_quit or not self.settings.close_to_tray or self.tray is None:
            self._really_quit = True
            if self.tray is not None:
                self.tray.hide()
            event.accept()
            QApplication.instance().quit()
            return
        event.ignore()
        self.hide()
        if not self.settings.tray_hint_shown:
            self.settings.tray_hint_shown = True
            self._persist()
            self._notify(
                "流光壁纸仍在运行",
                "下次更换会按时进行。右键托盘图标可以快速切换频率或退出。",
            )

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if hasattr(self, "_toast"):
            self._toast._reposition()

    def nativeEvent(self, event_type, message):  # noqa: N802
        if event_type == b"windows_generic_MSG" and hasattr(self, "_resume_timer"):
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == _WM_SETTINGCHANGE and msg.wParam == _SPI_SETDESKWALLPAPER:
                self._wallpaper_notice.start(100)
            elif msg.message == _WM_POWERBROADCAST:
                if msg.wParam == _PBT_APMSUSPEND:
                    LOGGER.info("电源事件：系统即将休眠或睡眠")
                elif msg.wParam in _POWER_RESUME_EVENTS:
                    LOGGER.info("电源事件：系统已唤醒（通知 0x%04X）", msg.wParam)
                    self._wallpaper_monitor.note_resume()
                    self._resume_checks = 2
                    self._resume_busy_retries = 15
                    self._resume_timer.start(2000)
                    QTimer.singleShot(0, lambda: self._sample_wallpaper("系统唤醒"))
        return super().nativeEvent(event_type, message)

    def _sample_wallpaper(self, trigger: str) -> None:
        if not self._really_quit:
            self._wallpaper_monitor.sample(trigger)

    def _restore_after_resume(self) -> None:
        if self._really_quit:
            return
        self._sample_wallpaper("唤醒恢复检查")
        if not self.settings.last_wallpaper_path:
            return
        if self._busy:
            if self._resume_busy_retries:
                self._resume_busy_retries -= 1
                self._resume_timer.start(2000)
            return

        self._resume_checks -= 1
        if self._resume_checks:
            # Windows 外壳可能在恢复后稍晚才重新加载主题。
            self._resume_timer.start(5000)
        path = Path(self.settings.last_wallpaper_path)
        self._run_worker(
            "apply",
            lambda: restore_wallpaper_after_resume(path),
            lambda restored: LOGGER.info("系统唤醒后已恢复壁纸：%s", path) if restored else None,
            lambda kind, message: LOGGER.warning("唤醒后恢复壁纸失败 [%s]：%s", kind, message),
            wallpaper_reason="唤醒后自动恢复",
        )

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if not self._titlebar_done:
            self._titlebar_done = True
            QTimer.singleShot(70, self._apply_dark_titlebar)

    def _apply_dark_titlebar(self) -> None:
        if sys.platform != "win32" or not self.isVisible():
            return
        palette = theme.current()
        try:
            hwnd = int(self.winId())
            dwm = ctypes.windll.dwmapi
            enabled = ctypes.c_int(1 if palette.dark else 0)
            for attribute in (20, 19):
                result = dwm.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(enabled), ctypes.sizeof(enabled)
                )
                if result == 0:
                    break
            # Windows 11：标题栏 / 边框 / 文字颜色
            colors = (
                (35, _colorref(palette.bg)),
                (34, _colorref(palette.border)),
                (36, _colorref(palette.text)),
            )
            for attribute, color in colors:
                value = ctypes.c_int(color)
                dwm.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                )
        except Exception:
            LOGGER.debug("设置标题栏颜色失败", exc_info=True)

    def _persist(self) -> None:
        try:
            self.settings.normalize()
            save_settings(self.settings)
        except Exception as exc:
            LOGGER.exception("保存配置失败")
            self._toast.show_message(f"保存配置失败：{exc}", "error", 5000)

    def _ensure_dirs(self) -> bool:
        try:
            ensure_dirs()
            return True
        except OSError:
            LOGGER.exception("创建应用数据目录失败")
            self._toast.show_message(
                "无法写入应用数据目录。请关闭应用后从正常的桌面会话重新启动。",
                "error",
                7000,
            )
            return False
