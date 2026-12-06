"""本地配置的读写与校验。"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from .paths import CONFIG_FILE, DATA_DIR
from .styles import DEFAULT_STYLES, INTERVAL_LABELS, STYLE_BY_ID

RESOLUTION_MODES = {"auto", "preset", "custom"}
APPEARANCE_MODES = {"system", "dark", "light"}
MAX_DIMENSION = 15360
MIN_DIMENSION = 640


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class Settings:
    access_key: str = ""
    selected_styles: list[str] = field(default_factory=lambda: list(DEFAULT_STYLES))
    custom_keywords: str = ""

    resolution_mode: str = "auto"
    resolution_width: int = 0
    resolution_height: int = 0

    appearance_mode: str = "system"
    interval: str = "daily"
    auto_rotate: bool = True
    close_to_tray: bool = True
    start_at_login: bool = False
    notify_on_change: bool = True

    next_change_at: str = ""
    last_change_at: str = ""
    last_photo: dict[str, Any] | None = None
    last_wallpaper_path: str = ""
    tray_hint_shown: bool = False

    def __post_init__(self) -> None:
        self.normalize()

    def normalize(self) -> None:
        self.access_key = (self.access_key or "").strip()
        self.custom_keywords = " ".join((self.custom_keywords or "").split())[:160]

        valid_styles = [
            s
            for s in self.selected_styles
            if isinstance(s, str) and s in STYLE_BY_ID
        ]
        self.selected_styles = list(dict.fromkeys(valid_styles))[:16]

        if self.resolution_mode not in RESOLUTION_MODES:
            self.resolution_mode = "auto"
        self.resolution_width = _clamp_dim(self.resolution_width)
        self.resolution_height = _clamp_dim(self.resolution_height)
        if self.resolution_mode in {"preset", "custom"} and not (
            self.resolution_width and self.resolution_height
        ):
            self.resolution_mode = "auto"

        if self.appearance_mode not in APPEARANCE_MODES:
            self.appearance_mode = "system"

        if self.interval not in INTERVAL_LABELS:
            self.interval = "daily"

        for attr in (
            "auto_rotate",
            "close_to_tray",
            "start_at_login",
            "notify_on_change",
            "tray_hint_shown",
        ):
            setattr(self, attr, bool(getattr(self, attr)))

        if self.last_photo is not None and not isinstance(self.last_photo, dict):
            self.last_photo = None
        if not isinstance(self.last_wallpaper_path, str):
            self.last_wallpaper_path = ""
        self.last_wallpaper_path = self.last_wallpaper_path.strip()

    @property
    def has_key(self) -> bool:
        return bool(self.access_key)

    def masked_key(self) -> str:
        key = self.access_key
        if not key:
            return "未填写"
        if len(key) <= 8:
            return "•" * len(key)
        return f"{key[:4]}••••••••{key[-4:]}"

    def apply_interval(self, interval: str, next_change: datetime | None = None) -> None:
        from .scheduler import next_occurrence

        if interval not in INTERVAL_LABELS:
            raise ValueError(f"未知的更换频率: {interval}")
        self.interval = interval
        self.next_change_at = (next_change or next_occurrence(interval)).isoformat(
            timespec="seconds"
        )

    def mark_changed(self, photo: dict[str, Any] | None = None) -> None:
        from .scheduler import next_occurrence

        now = datetime.now().astimezone()
        self.last_change_at = now.isoformat(timespec="seconds")
        self.next_change_at = next_occurrence(self.interval, now).isoformat(
            timespec="seconds"
        )
        if photo is not None:
            self.last_photo = photo

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Settings":
        known = {f for f in cls.__dataclass_fields__}
        clean = {k: v for k, v in data.items() if k in known}
        return cls(**clean)


def _clamp_dim(value: Any) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 0
    if number <= 0:
        return 0
    return max(MIN_DIMENSION, min(MAX_DIMENSION, number))


def load_settings(path: Path | None = None) -> Settings:
    target = path or CONFIG_FILE
    if not target.exists():
        return Settings()
    try:
        with target.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        if not isinstance(raw, dict):
            raise ValueError("配置根节点不是对象")
        return Settings.from_dict(raw)
    except Exception:
        # 配置损坏时保留现场，避免用户数据无声消失。
        try:
            backup = target.with_name(f"config.broken-{datetime.now():%Y%m%d-%H%M%S}.json")
            shutil.copy2(target, backup)
        except OSError:
            pass
        return Settings()


def save_settings(settings: Settings, path: Path | None = None) -> None:
    target = path or CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(settings.to_dict(), ensure_ascii=False, indent=2)
    fd, temp_name = tempfile.mkstemp(
        prefix="config.", suffix=".tmp", dir=str(target.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except OSError:
            pass
        raise


def reset_config(path: Path | None = None) -> None:
    target = path or CONFIG_FILE
    if target.exists():
        target.unlink()


def config_location() -> Path:
    return DATA_DIR
