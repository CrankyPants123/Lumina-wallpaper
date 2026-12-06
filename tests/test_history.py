from app.history import list_history, remove_cached_wallpaper, set_favorite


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
    assert len(list_history(cache, favorites)) == 2
    assert (favorites / wallpaper.name).read_bytes() == b"wallpaper data"

    remove_cached_wallpaper(wallpaper)
    saved = next(entry for entry in list_history(cache, favorites) if entry.favorite)
    assert saved.path == favorites / wallpaper.name
    assert saved.photo["title"] == "Mountain"

    assert not set_favorite(saved, False, cache, favorites)
    assert wallpaper.read_bytes() == b"wallpaper data"
    assert not list(favorites.iterdir())
    assert all(not entry.favorite for entry in list_history(cache, favorites))
