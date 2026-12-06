from io import BytesIO

import pytest
from PIL import Image

from app.unsplash import NoSuitablePhoto
from app.wallpaper import prepare_wallpaper


class FakeClient:
    def __init__(self, width=5000, height=3000, color=(40, 80, 120)):
        self.width = width
        self.height = height
        self.color = color
        self.download_called = False
        self.trigger_called = False

    def download_bytes(self, url, **kwargs):
        image = Image.new("RGB", (self.width, self.height), self.color)
        buffer = BytesIO()
        image.save(buffer, format="JPEG", quality=90)
        return buffer.getvalue()

    def trigger_download(self, photo):
        self.trigger_called = True
        return True


PHOTO = {
    "id": "test-photo",
    "width": 5000,
    "height": 3000,
    "description": "test",
    "alt_description": "test",
    "color": "#000000",
    "user": {
        "name": "Tester",
        "username": "tester",
        "links": {"html": "https://unsplash.com/@tester"},
    },
    "links": {
        "html": "https://unsplash.com/photos/test-photo",
        "download_location": "https://api.unsplash.com/photos/test/download",
    },
    "urls": {"raw": "https://images.unsplash.com/test?fm=jpg"},
}


def test_prepare_wallpaper_creates_exact_size(tmp_path, monkeypatch):
    applied = []
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", lambda path: applied.append(path))
    client = FakeClient()
    meta = prepare_wallpaper(client, PHOTO, 3840, 2160, directory=tmp_path)

    assert meta["width"] == 3840
    assert meta["height"] == 2160
    assert meta["source_width"] == 5000
    assert meta["photo"]["id"] == "test-photo"
    assert client.trigger_called is True
    assert applied and applied[0].exists()

    with Image.open(meta["file"]) as image:
        assert image.size == (3840, 2160)
        assert image.format == "JPEG"


def test_prepare_wallpaper_rejects_small_source(tmp_path, monkeypatch):
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", lambda path: None)
    client = FakeClient(width=1920, height=1080)
    with pytest.raises(NoSuitablePhoto):
        prepare_wallpaper(client, PHOTO, 3840, 2160, directory=tmp_path)
    assert client.trigger_called is False
    assert not list(tmp_path.glob("lumina-*.jpg"))


def test_prepare_wallpaper_exact_source_size(tmp_path, monkeypatch):
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", lambda path: None)
    client = FakeClient(width=3840, height=2160)
    meta = prepare_wallpaper(client, PHOTO, 3840, 2160, directory=tmp_path)
    with Image.open(meta["file"]) as image:
        assert image.size == (3840, 2160)


def test_invalid_target(tmp_path):
    client = FakeClient()
    with pytest.raises(Exception):
        prepare_wallpaper(client, PHOTO, 0, 0, directory=tmp_path)
