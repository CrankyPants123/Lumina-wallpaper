from datetime import datetime

from app.config import Settings, load_settings, save_settings
from app.styles import DEFAULT_STYLES


def test_defaults():
    settings = Settings()
    assert settings.has_key is False
    assert settings.selected_styles == list(DEFAULT_STYLES)
    assert settings.interval == "daily"
    assert settings.resolution_mode == "auto"
    assert settings.appearance_mode == "system"


def test_masked_key():
    assert Settings(access_key="").masked_key() == "未填写"
    assert Settings(access_key="abcdefgh").masked_key() == "••••••••"
    masked = Settings(access_key="1234567890abcdef").masked_key()
    assert masked.startswith("1234")
    assert masked.endswith("cdef")
    assert "••••" in masked


def test_roundtrip(tmp_path):
    path = tmp_path / "config.json"
    settings = Settings(
        access_key="  demo-key  ",
        selected_styles=["nature", "space", "unknown"],
        custom_keywords="  misty   forest ",
        resolution_mode="custom",
        resolution_width=3440,
        resolution_height=1440,
        interval="weekly",
        auto_rotate=False,
        appearance_mode="light",
    )
    save_settings(settings, path)
    loaded = load_settings(path)
    assert loaded.access_key == "demo-key"
    assert loaded.selected_styles == ["nature", "space"]
    assert loaded.custom_keywords == "misty forest"
    assert loaded.resolution_mode == "custom"
    assert loaded.resolution_width == 3440
    assert loaded.interval == "weekly"
    assert loaded.auto_rotate is False
    assert loaded.appearance_mode == "light"


def test_invalid_values_are_normalized():
    settings = Settings.from_dict(
        {
            "interval": "every-second",
            "resolution_mode": "ultrawide",
            "resolution_width": -50,
            "resolution_height": "abc",
            "auto_rotate": "yes",
            "appearance_mode": "sepia",
            "last_photo": "nope",
            "unknown_field": 1,
        }
    )
    assert settings.interval == "daily"
    assert settings.resolution_mode == "auto"
    assert settings.resolution_width == 0
    assert settings.resolution_height == 0
    assert settings.auto_rotate is True
    assert settings.appearance_mode == "system"
    assert settings.last_photo is None


def test_preset_without_dimensions_falls_back_to_auto():
    settings = Settings(resolution_mode="preset")
    assert settings.resolution_mode == "auto"


def test_corrupt_config_is_backed_up(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{broken", encoding="utf-8")
    loaded = load_settings(path)
    assert loaded.access_key == ""
    backups = list(tmp_path.glob("config.broken-*.json"))
    assert backups, "损坏的配置应保留备份"


def test_mark_changed_sets_next():
    settings = Settings(auto_rotate=True)
    settings.mark_changed({"id": "abc"})
    assert settings.last_photo == {"id": "abc"}
    assert settings.last_change_at
    assert settings.next_change_at
    assert datetime.fromisoformat(settings.next_change_at) > datetime.fromisoformat(
        settings.last_change_at
    )
