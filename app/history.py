"""本地壁纸索引、照片信息与收藏的文件存储。"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from threading import Lock
from typing import Any, Callable

from PIL import Image, ImageChops, ImageOps, ImageStat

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
    favorite_paths: tuple[Path, ...] = ()


@dataclass(frozen=True)
class _ImageFingerprint:
    digest: bytes
    aspect: float = 0
    pixels: bytes = b""

    def matches(self, other: _ImageFingerprint) -> bool:
        if self.digest == other.digest:
            return True
        if not self.pixels or not other.pixels:
            return False
        if abs(self.aspect - other.aspect) > min(self.aspect, other.aspect) * 0.005:
            return False
        first = Image.frombytes("RGBA", (48, 48), self.pixels)
        second = Image.frombytes("RGBA", (48, 48), other.pixels)
        # Keep only near-identical frames, allowing resampling and JPEG compression.
        difference = ImageStat.Stat(ImageChops.difference(first, second))
        return max(difference.mean) <= 2.5 and max(difference.rms) <= 8


@lru_cache(maxsize=256)
def _fingerprint_file(path: Path, _version: tuple[int, int, int]) -> _ImageFingerprint:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(block)
        file.seek(0)
        try:
            with Image.open(file) as image:
                if not getattr(image, "is_animated", False):
                    width, height = image.size
                    if image.getexif().get(274) in (5, 6, 7, 8):
                        width, height = height, width
                    image.draft("RGB", (96, 96))
                    thumbnail = ImageOps.exif_transpose(image).convert("RGBA").resize(
                        (48, 48), Image.Resampling.LANCZOS
                    )
                    return _ImageFingerprint(digest.digest(), width / height, thumbnail.tobytes())
        except (OSError, ValueError, Image.DecompressionBombError):
            pass
    return _ImageFingerprint(digest.digest())


def _fingerprint(path: Path) -> _ImageFingerprint | None:
    try:
        stat = path.stat()
        return _fingerprint_file(path, (stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    except OSError:
        return None


def _same_image(first: Path, second: Path) -> bool:
    left, right = _fingerprint(first), _fingerprint(second)
    return left is not None and right is not None and left.matches(right)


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


def _image_files(directory: Path) -> list[tuple[Path, float]]:
    try:
        paths = list(directory.iterdir())
    except FileNotFoundError:
        return []
    files = []
    for path in paths:
        if path.suffix.lower() not in _IMAGE_SUFFIXES or path.is_symlink():
            continue
        try:
            if path.is_file():
                files.append((path, path.stat().st_mtime))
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
    groups: list[tuple[_ImageFingerprint | None, list[HistoryEntry]]] = []
    for path, modified_at in sorted(cached + saved, key=lambda item: (item[1], item[0].name), reverse=True):
        fingerprint = _fingerprint(path)
        photo = _read_photo_info(path)
        if not photo and path == current and current_photo:
            photo = _photo_info(current_photo)
        item = HistoryEntry(path, modified_at, photo, path.parent == favorites)
        for existing, group in groups:
            if fingerprint is not None and existing is not None and fingerprint.matches(existing):
                group.append(item)
                break
        else:
            groups.append((fingerprint, [item]))

    entries = []
    for _, group in groups:
        display = next((item for item in group if not item.favorite), group[0])
        favorite_paths = tuple(item.path for item in group if item.favorite)
        photo = display.photo or next((item.photo for item in group if item.photo), {})
        entries.append(
            HistoryEntry(display.path, group[0].modified_at, photo, bool(favorite_paths), favorite_paths)
        )
    return entries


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
    with _FILE_LOCK:
        return _restore_cached(entry, cache, favorites)


def _restore_cached(entry: HistoryEntry, cache: Path, favorites: Path) -> Path:
    if entry.path.parent == cache and entry.path.is_file():
        return entry.path
    saved = entry.favorite_paths or (favorites / entry.path.name,)
    source = next((path for path in (entry.path, *saved) if path.is_file()), entry.path)
    original = cache / entry.path.name
    if original.is_file() and _same_image(original, source):
        return original
    cache.mkdir(parents=True, exist_ok=True)
    target = _unused_path(original)
    _copy_wallpaper(source, target, entry.photo)
    return target


def _unused_path(path: Path) -> Path:
    target = path
    index = 1
    while target.exists() or target.is_symlink():
        target = path.with_stem(f"{path.stem}-{index}")
        index += 1
    return target


def set_favorite(
    entry: HistoryEntry,
    favorite: bool,
    cache: Path = WALLPAPER_DIR,
    favorites: Path = FAVORITES_DIR,
) -> bool:
    with _FILE_LOCK:
        if favorite and not entry.favorite:
            favorites.mkdir(parents=True, exist_ok=True)
            target = favorites / entry.path.name
            if not target.is_file() or not _same_image(entry.path, target):
                _copy_wallpaper(entry.path, _unused_path(target), entry.photo)
        elif not favorite and entry.favorite:
            saved = entry.favorite_paths or (favorites / entry.path.name,)
            if any(path.is_file() for path in saved):
                _restore_cached(entry, cache, favorites)
                for path in saved:
                    if path.is_file():
                        _remove_image(path)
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
