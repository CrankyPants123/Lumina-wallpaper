from io import BytesIO

import pytest
from PIL import Image

from app.history import list_history, remove_cached_wallpaper, set_favorite
from app.unsplash import NoSuitablePhoto
from app.wallpaper import (
    WallpaperError,
    apply_history_wallpaper,
    prepare_wallpaper,
    restore_wallpaper_after_resume,
)


def test_restore_after_resume_uses_existing_image_when_windows_resets_it(tmp_path, monkeypatch):
    expected = tmp_path / "last.jpg"
    Image.new("RGB", (32, 24)).save(expected)
    applied = []
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", applied.append)
    monkeypatch.setattr("app.wallpaper.current_wallpaper_path", lambda: expected)
    assert not restore_wallpaper_after_resume(expected)

    monkeypatch.setattr("app.wallpaper.current_wallpaper_path", lambda: None)
    assert restore_wallpaper_after_resume(expected)
    assert applied == [expected]
    assert not restore_wallpaper_after_resume(tmp_path / "missing.jpg")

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
    entry, = list_history(cache=tmp_path, favorites=tmp_path / "favorites")
    assert entry.path == applied[0]
    assert entry.photo["title"] == "test"
    assert entry.photo["author"] == "Tester"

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


def test_failed_apply_only_removes_this_attempt_and_keeps_current(tmp_path, monkeypatch):
    current = tmp_path / "lumina-current.jpg"
    Image.new("RGB", (320, 180), (20, 30, 40)).save(current)

    def fail_apply(path):
        raise WallpaperError("desktop refused")

    monkeypatch.setattr("app.wallpaper.apply_wallpaper", fail_apply)
    client = FakeClient()
    for _ in range(3):
        with pytest.raises(WallpaperError, match="desktop refused"):
            prepare_wallpaper(client, PHOTO, 640, 360, directory=tmp_path)

    assert current.exists()
    assert list(tmp_path.glob("lumina-*.jpg")) == [current]
    assert not list(tmp_path.glob("lumina-*.jpg.json"))
    assert not list(tmp_path.glob(".lumina-*.tmp"))


def test_failed_download_report_only_removes_this_attempt(tmp_path, monkeypatch):
    current = tmp_path / "lumina-current.jpg"
    Image.new("RGB", (320, 180), (20, 30, 40)).save(current)

    class FailingClient(FakeClient):
        def trigger_download(self, photo):
            raise RuntimeError("network report failed")

    monkeypatch.setattr("app.wallpaper.apply_wallpaper", lambda path: None)
    with pytest.raises(RuntimeError, match="network report failed"):
        prepare_wallpaper(FailingClient(), PHOTO, 640, 360, directory=tmp_path)

    assert current.exists()
    assert list(tmp_path.glob("lumina-*.jpg")) == [current]
    assert not list(tmp_path.glob("lumina-*.jpg.json"))


def test_apply_history_wallpaper_restores_a_favorite_and_keeps_its_dimensions(tmp_path, monkeypatch):
    cache = tmp_path / "wallpapers"
    favorites = tmp_path / "favorites"
    cache.mkdir()
    original = cache / "雾中的山.png"
    Image.new("RGB", (320, 180)).save(original)
    entry, = list_history(cache, favorites)
    set_favorite(entry, True, cache, favorites)
    remove_cached_wallpaper(original)
    saved, = list_history(cache, favorites)
    applied = []
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", applied.append)

    meta = apply_history_wallpaper(saved, cache)

    assert meta["file"] == str(original)
    assert (meta["width"], meta["height"]) == (320, 180)
    assert meta["photo"]["description"] == original.stem
    assert meta["photo"]["local_only"]
    assert saved.path.exists()
    with Image.open(original) as image:
        assert image.format == "PNG"
    with Image.open(applied[0]) as image:
        assert image.format == "JPEG"
        assert image.size == (320, 180)


def test_apply_history_wallpaper_uses_existing_jpeg_and_reports_missing_files(tmp_path, monkeypatch):
    original = tmp_path / "cached.jpg"
    Image.new("RGB", (640, 360)).save(original)
    entry, = list_history(tmp_path, tmp_path / "favorites")
    applied = []
    monkeypatch.setattr("app.wallpaper.apply_wallpaper", applied.append)

    apply_history_wallpaper(entry, tmp_path)
    assert applied == [original]
    original.unlink()

    with pytest.raises(WallpaperError, match="无法读取"):
        apply_history_wallpaper(entry, tmp_path)
    assert applied == [original]
