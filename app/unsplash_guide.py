"""Unsplash 注册与 Access Key 申请引导。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .icons import app_icon

UNSPLASH_JOIN = "https://unsplash.com/join"
UNSPLASH_DEVELOPERS = "https://unsplash.com/developers"
UNSPLASH_DOCS = "https://unsplash.com/documentation"


def _open(url: str) -> None:
    QDesktopServices.openUrl(QUrl(url))


class UnsplashGuideDialog(QDialog):
    """四步完成的注册引导，整个流程不需要离开应用。"""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("获取 Unsplash Access Key")
        self.setWindowIcon(app_icon())
        self.setModal(True)
        self.resize(700, 680)
        self.setMinimumSize(600, 520)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(14)
        icon = QLabel()
        icon.setPixmap(app_icon().pixmap(52, 52))
        icon.setFixedSize(52, 52)
        header.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        titles = QVBoxLayout()
        titles.setSpacing(3)
        title = QLabel("连接 Unsplash")
        title.setObjectName("H2")
        subtitle = QLabel("用免费 Access Key 解锁 Unsplash 的高清照片。整个过程大约两分钟。")
        subtitle.setObjectName("Muted")
        subtitle.setWordWrap(True)
        titles.addWidget(title)
        titles.addWidget(subtitle)
        header.addLayout(titles, 1)
        outer.addLayout(header)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        steps = QVBoxLayout(content)
        steps.setContentsMargins(0, 0, 6, 0)
        steps.setSpacing(10)

        steps.addWidget(
            self._step(
                1,
                "注册或登录 Unsplash",
                "免费账号即可。已有账号的话，直接登录后进入下一步。",
                "打开 Unsplash 注册  ↗",
                UNSPLASH_JOIN,
            )
        )
        steps.addWidget(
            self._step(
                2,
                "创建一个开发者应用",
                "进入 Developers → Your apps → New application，按提示填写应用信息并接受 Unsplash API 使用条款。",
                "打开 Unsplash Developers  ↗",
                UNSPLASH_DEVELOPERS,
            )
        )
        steps.addWidget(
            self._step(
                3,
                "复制 Access Key",
                "在应用的 Keys 区域复制 Access Key。它是一个公开的 Client ID，不要复制或泄露 Secret key。",
            )
        )
        steps.addWidget(
            self._step(
                4,
                "回到流光壁纸验证",
                "把 Access Key 粘贴到主界面顶部的输入框，点击「保存并连接」。验证成功后就可以开始换壁纸了。",
            )
        )

        note = QLabel(
            "说明：免费 Demo 应用默认限制为每小时 50 次 API 请求。"
            "照片版权归 Unsplash 摄影师所有，应用会显示摄影师和 Unsplash 的署名链接。"
            "Access Key 只保存在本机配置文件中。"
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)
        steps.addWidget(note)
        steps.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        docs = QPushButton("查看 API 文档  ↗")
        docs.setObjectName("LinkButton")
        docs.setCursor(Qt.CursorShape.PointingHandCursor)
        docs.clicked.connect(lambda: _open(UNSPLASH_DOCS))
        footer.addWidget(docs)
        footer.addStretch(1)
        open_developers = QPushButton("打开开发者页面  ↗")
        open_developers.setProperty("variant", "primary")
        open_developers.setCursor(Qt.CursorShape.PointingHandCursor)
        open_developers.clicked.connect(lambda: _open(UNSPLASH_DEVELOPERS))
        footer.addWidget(open_developers)
        close_button = QPushButton("我已拿到 Key")
        close_button.setProperty("variant", "outline")
        close_button.setCursor(Qt.CursorShape.PointingHandCursor)
        close_button.clicked.connect(self.accept)
        footer.addWidget(close_button)
        outer.addLayout(footer)

    def _step(
        self,
        number: int,
        title: str,
        body: str,
        link_text: str | None = None,
        link_url: str | None = None,
    ) -> QFrame:
        card = QFrame()
        card.setObjectName("GuideStep")
        card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 14, 12)
        row.setSpacing(12)

        badge = QLabel(str(number))
        badge.setObjectName("StepNumber")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setFixedSize(28, 28)
        row.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        texts = QVBoxLayout()
        texts.setSpacing(3)
        heading = QLabel(title)
        heading.setObjectName("StepTitle")
        body_label = QLabel(body)
        body_label.setObjectName("Muted")
        body_label.setWordWrap(True)
        texts.addWidget(heading)
        texts.addWidget(body_label)
        if link_text and link_url:
            link = QPushButton(link_text)
            link.setObjectName("LinkButton")
            link.setCursor(Qt.CursorShape.PointingHandCursor)
            link.clicked.connect(lambda _checked=False, url=link_url: _open(url))
            texts.addWidget(link, 0, Qt.AlignmentFlag.AlignLeft)
        row.addLayout(texts, 1)
        return card
