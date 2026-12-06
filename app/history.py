"""本地壁纸索引、照片信息与收藏的文件存储。"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from typing import Any, Callable

from .paths import FAVORITES_DIR, WALLPAPER_DIR

LOGGER = logging.getLogger(__name__)
_FILE_LOCK = Lock()
_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif", ".tif", ".tiff"}


@dataclass(frozen=True)
class HistoryEntry:
    path: Path
    modified_at: float
    photo: dict[str, Any]
    favorite: bool


def _metadata_path(path: Path) -> Path:
    return path.with_suffix(path.suffix + ".json")


def _write_atomically(path: Path, write: Callable[[Path], object]) -> None:
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    os.close(fd)
    try:
        write(Path(temporary))
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _photo_info(photo: dict[str, Any]) -> dict[str, Any]:
    user = photo.get("user") or {}
    return {
        "title": photo.get("description") or photo.get("alt_description") or "",
        "author": user.get("name") or "",
        "author_url": user.get("link") or "",
        "photo_url": (photo.get("links") or {}).get("html") or "",
    }


def save_photo_info(path: Path, photo: dict[str, Any]) -> None:
    payload = json.dumps(_photo_info(photo), ensure_ascii=False)
    _write_atomically(
        _metadata_path(path), lambda temp: temp.write_text(payload, encoding="utf-8")
    )


def _read_photo_info(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(_metadata_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _image_files(directory: Path) -> dict[str, tuple[Path, float]]:
    try:
        paths = list(directory.iterdir())
    except FileNotFoundError:
        return {}
    files = {}
    for path in paths:
        if path.suffix.lower() not in _IMAGE_SUFFIXES or path.is_symlink():
            continue
        try:
            if path.is_file():
                files[path.name.casefold()] = (path, path.stat().st_mtime)
        except FileNotFoundError:
            continue
    return files


def list_history(
    cache: Path = WALLPAPER_DIR,
    favorites: Path = FAVORITES_DIR,
    *,
    current_path: str = "",
    current_photo: dict[str, Any] | None = None,
) -> list[HistoryEntry]:
    cached, saved = _image_files(cache), _image_files(favorites)
    current = Path(current_path) if current_path else None
    entries = []
    for key, (path, modified_at) in (saved | cached).items():
        photo = _read_photo_info(path)
        if not photo and key in saved and key in cached:
            photo = _read_photo_info(saved[key][0])
        if not photo and path == current and current_photo:
            photo = _photo_info(current_photo)
        entries.append(HistoryEntry(path, modified_at, photo, key in saved))
    return sorted(entries, key=lambda entry: (entry.modified_at, entry.path.name), reverse=True)


def _remove_image(path: Path) -> None:
    path.unlink()
    try:
        _metadata_path(path).unlink(missing_ok=True)
    except OSError:
        LOGGER.debug("无法清理壁纸信息：%s", path, exc_info=True)


def remove_cached_wallpaper(path: Path) -> None:
    with _FILE_LOCK:
        _remove_image(path)


def read_wallpaper_bytes(path: Path) -> bytes:
    with _FILE_LOCK:
        return path.read_bytes()


def restore_cached_wallpaper(
    entry: HistoryEntry,
    cache: Path = WALLPAPER_DIR,
    favorites: Path = FAVORITES_DIR,
) -> Path:
    original = cache / entry.path.name
    with _FILE_LOCK:
        if not original.is_file():
            cache.mkdir(parents=True, exist_ok=True)
            source = entry.path if entry.path.is_file() else favorites / entry.path.name
            _copy_wallpaper(source, original, entry.photo)
    return original


def set_favorite(
    entry: HistoryEntry,
    favorite: bool,
    cache: Path = WALLPAPER_DIR,
    favorites: Path = FAVORITES_DIR,
) -> bool:
    name = entry.path.name
    original, saved = cache / name, favorites / name
    with _FILE_LOCK:
        if favorite and not saved.is_file():
            favorites.mkdir(parents=True, exist_ok=True)
            _copy_wallpaper(original, saved, entry.photo)
        elif not favorite and saved.is_file():
            if not original.is_file():
                cache.mkdir(parents=True, exist_ok=True)
                _copy_wallpaper(saved, original, entry.photo)
            _remove_image(saved)
    return favorite


def _copy_wallpaper(source: Path, target: Path, photo: dict[str, Any]) -> None:
    if photo:
        payload = json.dumps(photo, ensure_ascii=False)
        _write_atomically(
            _metadata_path(target), lambda temp: temp.write_text(payload, encoding="utf-8")
        )
    try:
        _write_atomically(target, lambda temp: shutil.copy2(source, temp))
    except OSError:
        _metadata_path(target).unlink(missing_ok=True)
        raise
