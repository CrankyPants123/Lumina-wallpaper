"""开发用 UI 冒烟测试：用假 API 走通保存 Key → 预览 → 应用 → 设置 → 托盘。

不会访问网络，也不会真的修改桌面壁纸。
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from datetime import datetime, timedelta
from io import BytesIO
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["LUMINA_HOME"] = tempfile.mkdtemp(prefix="lumina-ui-")
os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402
from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import app.wallpaper as wallpaper_module  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main_window import MainWindow  # noqa: E402
from app import theme  # noqa: E402
from app.unsplash_guide import UnsplashGuideDialog  # noqa: E402
from app.tray import TrayController  # noqa: E402
from app.unsplash import AuthError, PhotoCandidate  # noqa: E402

DOCS = ROOT / "docs"
DOCS.mkdir(exist_ok=True)

PHOTO = {
    "id": "demo-photo",
    "width": 4800,
    "height": 3200,
    "color": "#16202A",
    "description": "demo alpine lake",
    "alt_description": "demo alpine lake",
    "user": {
        "name": "Lumina Demo",
        "username": "lumina",
        "links": {"html": "https://unsplash.com"},
    },
    "links": {
        "html": "https://unsplash.com",
        "download_location": "https://api.unsplash.com/photos/demo/download",
    },
    "urls": {
        "raw": "https://images.unsplash.com/demo?fm=jpg",
        "regular": "https://images.unsplash.com/demo?w=1600",
        "small": "https://images.unsplash.com/demo?w=400",
    },
}


def make_demo_image() -> tuple[bytes, bytes]:
    width, height = 4800, 3200
    image = Image.new("RGB", (width, height))
    draw = ImageDraw.Draw(image)
    top = (19, 32, 47)
    bottom = (210, 153, 111)
    for y in range(height):
        t = y / height
        color = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line((0, y, width, y), fill=color)

    glow = Image.new("RGB", (width, height), (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((width * 0.58, height * 0.12, width * 0.88, height * 0.52), fill=(255, 203, 120))
    glow = glow.filter(ImageFilter.GaussianBlur(180))
    image = Image.blend(image, glow, 0.35)
    draw = ImageDraw.Draw(image)

    draw.ellipse((width * 0.70, height * 0.20, width * 0.78, height * 0.33), fill=(255, 219, 157))
    layers = [
        ((52, 76, 92), 0.48, 0.64),
        ((35, 57, 72), 0.57, 0.72),
        ((23, 39, 51), 0.68, 0.82),
        ((13, 24, 33), 0.78, 0.94),
    ]
    for color, baseline, peak in layers:
        points = [(0, height)]
        for i in range(9):
            x = width * i / 8
            y = height * (baseline if i % 2 else peak) + (i % 3) * 40
            points.append((x, int(y)))
        points.extend([(width, height), (0, height)])
        draw.polygon(points, fill=color)

    draw.rectangle((0, height * 0.89, width, height), fill=(9, 16, 22))
    image.save(DOCS / "demo-wallpaper.jpg", quality=90)
    preview = image.resize((1600, 1067), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    preview.save(buffer, format="JPEG", quality=88)
    return (DOCS / "demo-wallpaper.jpg").read_bytes(), buffer.getvalue()


class FakeClient:
    full_bytes: bytes = b""
    preview_bytes: bytes = b""

    def __init__(self, key: str):
        self.key = key

    def verify_key(self):
        if self.key.startswith("bad"):
            raise AuthError("Access Key 无效或已失效，请重新填写。")
        return PHOTO

    def find_photo(self, queries, width, height, rng=None):
        assert width >= 640 and height >= 640
        assert self.full_bytes, "demo image not generated"
        return PhotoCandidate(photo=PHOTO, query="nature landscape", style_label="自然风光")

    def fetch_preview(self, photo):
        return self.preview_bytes

    def download_bytes(self, url, **kwargs):
        return self.full_bytes

    def trigger_download(self, photo):
        return True

    def close(self):
        pass


def wait_until(app: QApplication, predicate, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return
        time.sleep(0.03)
    raise AssertionError("等待超时")


def main() -> int:
    full, preview = make_demo_image()
    FakeClient.full_bytes = full
    FakeClient.preview_bytes = preview

    applied_paths: list[Path] = []
    wallpaper_module.apply_wallpaper = lambda path: applied_paths.append(Path(path))

    app = QApplication(sys.argv)
    app.setApplicationName("LuminaWallpaperTest")
    settings = Settings(
        auto_rotate=True,
        interval="daily",
        resolution_mode="auto",
        close_to_tray=False,
        appearance_mode="dark",
    )
    window = MainWindow(settings, client_factory=FakeClient)
    window.show()
    app.processEvents()
    assert window._pages.currentIndex() == 0
    assert window._target_resolution() == (3840, 2160), window._target_resolution()

    window.grab().save(str(DOCS / "ui-onboarding.png"))
    print("captured ui-onboarding.png")

    window._banner_input.setText("demo-key-1234567890")
    window._banner_button.click()
    wait_until(app, lambda: settings.has_key)
    wait_until(app, lambda: window._candidate is not None)
    assert window._primary_btn.text() == "应用这张壁纸"
    print("preview loaded")

    window._primary_btn.click()
    wait_until(app, lambda: bool(settings.last_wallpaper_path))
    wait_until(app, lambda: bool(applied_paths))
    assert Path(settings.last_wallpaper_path).exists()
    assert window._primary_btn.text() == "立即更换"
    window._toast.hide()
    app.processEvents()
    window.grab().save(str(DOCS / "ui-discover.png"))
    print("captured ui-discover.png")

    # 频率 / 分辨率 / 样式
    window._on_interval_changed("weekly")
    assert settings.interval == "weekly"
    assert settings.next_change_at
    window._style_chips["space"].setChecked(True)
    assert "space" in settings.selected_styles
    for index in range(window._resolution_combo.count()):
        data = window._resolution_combo.itemData(index)
        if data and data[0] == "preset" and data[1] == 2560:
            window._resolution_combo.setCurrentIndex(index)
            break
    assert settings.resolution_mode == "preset"
    assert (settings.resolution_width, settings.resolution_height) == (2560, 1440)

    # 设置页与托盘
    window.open_settings()
    window._toast.hide()
    app.processEvents()
    window.grab().save(str(DOCS / "ui-settings.png"))
    print("captured ui-settings.png")

    # 浅色主题
    window._on_theme_mode_changed("light")
    window._toast.hide()
    app.processEvents()
    assert theme.current().mode == "light"
    window.grab().save(str(DOCS / "ui-settings-light.png"))
    print("captured ui-settings-light.png")

    window._switch_page(0)
    app.processEvents()
    window.grab().save(str(DOCS / "ui-discover-light.png"))
    print("captured ui-discover-light.png")
    window.open_settings()
    app.processEvents()

    # Unsplash 注册引导
    guide = UnsplashGuideDialog(window)
    guide.show()
    app.processEvents()
    guide.grab().save(str(DOCS / "ui-unsplash-guide.png"))
    guide.close()
    print("captured ui-unsplash-guide.png")

    # 自动更换：把下次时间设为已到期，调度器应下载并应用
    sentinel = "2000-01-01T00:00:00+08:00"
    settings.last_change_at = sentinel
    settings.auto_rotate = True
    settings.next_change_at = (
        datetime.now().astimezone() - timedelta(minutes=1)
    ).isoformat(timespec="seconds")
    window._sync_auto_ui()
    window._check_schedule()
    wait_until(app, lambda: settings.last_change_at != sentinel)
    assert settings.auto_rotate is True
    assert window._busy is None
    print("auto rotation tick applied")

    tray = TrayController(window)
    window.attach_tray(tray)
    tray.sync()
    assert tray.interval_actions["weekly"].isChecked()
    assert tray.change_action.isEnabled()
    tray.interval_actions["hourly"].trigger()
    assert settings.interval == "hourly"
    tray.hide()

    QCoreApplication.processEvents()
    print("UI SMOKE OK; cache:", os.environ["LUMINA_HOME"])
    window._really_quit = True
    window.close()
    app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
