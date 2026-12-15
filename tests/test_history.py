import os

from PIL import Image, ImageDraw

from app.history import list_history, remove_cached_wallpaper, restore_cached_wallpaper, set_favorite


def test_history_keeps_favorites_when_cached_wallpaper_is_removed(tmp_path):
    cache = tmp_path / "wallpapers"
    favorites = tmp_path / "favorites"
    cache.mkdir()
    wallpaper = cache / "lumina-20261206-120000-example-3840x2160.jpg"
    wallpaper.write_bytes(b"wallpaper data")
    other = cache / "older.png"
    other.write_bytes(b"an existing image")
    (cache / "download.tmp").touch()

    entries = list_history(
        cache, favorites, current_path=str(wallpaper), current_photo={"description": "Mountain"}
    )
    assert {entry.path for entry in entries} == {wallpaper, other}
    entry = next(entry for entry in entries if entry.path == wallpaper)
    assert entry.photo["title"] == "Mountain"

    assert set_favorite(entry, True, cache, favorites)
    assert set_favorite(entry, True, cache, favorites)
    assert len(list_history(cache, favorites)) == 2
    assert (favorites / wallpaper.name).read_bytes() == b"wallpaper data"
    assert len(list(favorites.glob("*.jpg"))) == 1

    remove_cached_wallpaper(wallpaper)
    saved = next(entry for entry in list_history(cache, favorites) if entry.favorite)
    assert saved.path == favorites / wallpaper.name
    assert saved.photo["title"] == "Mountain"

    assert not set_favorite(saved, False, cache, favorites)
    assert wallpaper.read_bytes() == b"wallpaper data"
    assert not list(favorites.iterdir())
    assert all(not entry.favorite for entry in list_history(cache, favorites))


def test_history_merges_reencodings_and_keeps_all_favorite_state(tmp_path):
    cache = tmp_path / "wallpapers"
    favorites = tmp_path / "favorites"
    cache.mkdir()
    favorites.mkdir()
    original = Image.new("RGB", (320, 180), "navy")
    ImageDraw.Draw(original).rectangle((80, 45, 240, 135), fill="gold")
    large = cache / "original.png"
    small = cache / "smaller.jpg"
    saved = favorites / "saved.png"
    duplicate = favorites / "duplicate.png"
    original.save(large)
    original.save(saved)
    duplicate.write_bytes(saved.read_bytes())
    original.resize((160, 90), Image.Resampling.LANCZOS).save(small, quality=90)
    os.utime(large, (1000, 1000))
    os.utime(small, (2000, 2000))
    different = cache / "different.png"
    ImageDraw.Draw(original).rectangle((80, 45, 240, 135), fill="red")
    original.save(different)

    entries = list_history(cache, favorites)
    assert len(entries) == 2
    entry = next(entry for entry in entries if entry.favorite)
    assert entry.path == small
    assert set(entry.favorite_paths) == {saved, duplicate}
    assert not set_favorite(entry, False, cache, favorites)
    assert not list(favorites.iterdir())
    assert len(list_history(cache, favorites)) == 2
    assert all(path.is_file() for path in (large, small, different))


def test_history_keeps_different_images_with_the_same_name(tmp_path):
    cache = tmp_path / "wallpapers"
    favorites = tmp_path / "favorites"
    cache.mkdir()
    favorites.mkdir()
    cached = cache / "image.png"
    saved = favorites / "image.png"
    Image.new("RGB", (100, 100), "red").save(cached)
    Image.new("RGB", (100, 100), "blue").save(saved)
    entries = list_history(cache, favorites)
    assert len(entries) == 2
    restored = restore_cached_wallpaper(next(entry for entry in entries if entry.favorite), cache, favorites)
    assert restored != cached
    assert restored.read_bytes() == saved.read_bytes()
