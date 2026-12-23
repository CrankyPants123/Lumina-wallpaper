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
    os.utime(saved, (1000, 1000))
    os.utime(duplicate, (1000, 1000))
    different = cache / "different.png"
    ImageDraw.Draw(original).rectangle((80, 45, 240, 135), fill="red")
    original.save(different)

    entries = list_history(cache, favorites)
    assert len(entries) == 2
    entry = next(entry for entry in entries if entry.favorite)
    assert entry.path == large
    assert entry.favorite_path == saved
    assert not set_favorite(entry, False, cache, favorites)
    assert set(favorites.iterdir()) == {duplicate}
    assert len(list_history(cache, favorites)) == 2
    assert all(path.is_file() for path in (large, small, different))
    assert next(entry for entry in list_history(cache, favorites) if entry.favorite).favorite_path == duplicate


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


def test_unfavorite_after_clearing_cache_keeps_other_similar_version(tmp_path):
    cache = tmp_path / "wallpapers"
    favorites = tmp_path / "favorites"
    cache.mkdir()
    favorites.mkdir()
    original = Image.new("RGB", (320, 180), (20, 40, 80))
    ImageDraw.Draw(original).rectangle((80, 45, 240, 135), fill=(180, 140, 50))
    variant = original.copy()
    ImageDraw.Draw(variant).rectangle((120, 70, 130, 80), fill=(186, 141, 50))
    older = cache / "older.png"
    newer = cache / "newer.png"
    for path, image, mtime in ((older, original, 1000), (newer, variant, 2000)):
        image.save(path)
        os.utime(path, (mtime, mtime))
        saved = favorites / path.name
        saved.write_bytes(path.read_bytes())
        os.utime(saved, (mtime, mtime))
    assert older.read_bytes() != newer.read_bytes()

    for path in (older, newer):
        remove_cached_wallpaper(path)
    assert not list(cache.iterdir())

    selected, = list_history(cache, favorites)
    assert selected.path == favorites / newer.name
    assert not set_favorite(selected, False, cache, favorites)
    assert not (favorites / newer.name).exists()
    with Image.open(favorites / older.name) as kept:
        assert kept.tobytes() == original.tobytes()
    with Image.open(newer) as restored:
        assert restored.tobytes() == variant.tobytes()
    remaining, = list_history(cache, favorites)
    assert remaining.favorite
    assert remaining.path == favorites / older.name

def test_delete_history_protects_current_and_replaced_files(tmp_path):
    from app.history import delete_history

    cache, saved = tmp_path / "cache", tmp_path / "saved"
    cache.mkdir()
    saved.mkdir()
    for name in ("a", "b", "c", "d"):
        (cache / f"{name}.jpg").write_bytes(name.encode())
    (saved / "copy.jpg").write_bytes(b"a")
    (saved / "copy.jpg.json").write_text("{}")
    (cache / "a.jpg.json").write_text("{}")
    entries = list_history(cache, saved)
    (cache / "b.jpg").write_bytes(b"replacement")
    assert delete_history(entries, str(cache / "c.jpg"), cache, saved) == (2, 1, 1)
    assert not list(saved.iterdir())
    assert {p.name for p in cache.iterdir()} == {"b.jpg", "c.jpg"}


def test_delete_only_exact_copies(tmp_path):
    from app.history import delete_history

    cache, saved = tmp_path / "cache", tmp_path / "saved"
    cache.mkdir()
    saved.mkdir()
    Image.new("RGB", (80, 80), "navy").save(cache / "a.png")
    Image.new("RGB", (160, 160), "navy").save(saved / "a.png")
    entries = list_history(cache, saved)
    assert len(entries) == 1
    assert delete_history(entries, "", cache, saved) == (1, 0, 0)
    assert (cache / "a.png").exists()
    assert not (saved / "a.png").exists()
