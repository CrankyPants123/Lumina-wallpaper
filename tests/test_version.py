from pathlib import Path

from app import __version__


ROOT = Path(__file__).resolve().parents[1]


def test_release_metadata_uses_the_same_version():
    assert f"## {__version__}" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert (
        f"FileVersion', '{__version__}'"
        in (ROOT / "assets" / "version_info.txt").read_text(encoding="utf-8")
    )
    assert (
        f'#define MyAppVersion "{__version__}"'
        in (ROOT / "installer" / "LuminaWallpaper.iss").read_text(encoding="utf-8")
    )
