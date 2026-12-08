import sys
from pathlib import Path

import pytest

from app import linux_wallpaper as lw


def _image(tmp_path: Path) -> Path:
    path = tmp_path / "wall paper #1.jpg"
    path.write_bytes(b"not-a-real-jpeg")
    return path


def _clear_desktop(monkeypatch) -> None:
    for key in (
        "XDG_CURRENT_DESKTOP",
        "DESKTOP_SESSION",
        "GDMSESSION",
        "KDE_FULL_SESSION",
        "KDE_SESSION_VERSION",
        "GNOME_DESKTOP_SESSION_ID",
        "SWAYSOCK",
        "HYPRLAND_INSTANCE_SIGNATURE",
        "WAYLAND_DISPLAY",
        "DISPLAY",
    ):
        monkeypatch.delenv(key, raising=False)


def test_run_preserves_stdout_on_success():
    ok, output = lw._run(
        [sys.executable, "-c", "print('captured-output')"]
    )
    assert ok is True
    assert output.strip() == "captured-output"


def test_desktop_key():
    assert lw.desktop_key({"XDG_CURRENT_DESKTOP": "ubuntu:GNOME"}) == "gnome"
    assert lw.desktop_key({"DESKTOP_SESSION": "plasmawayland"}) == "kde"
    assert lw.desktop_key({"XDG_CURRENT_DESKTOP": "X-Cinnamon"}) == "cinnamon"
    assert lw.desktop_key({"XDG_CURRENT_DESKTOP": "XFCE"}) == "xfce"
    assert lw.desktop_key({"SWAYSOCK": "/run/user/1000/sway.sock"}) == "sway"
    assert lw.desktop_key({"HYPRLAND_INSTANCE_SIGNATURE": "abc"}) == "hyprland"
    assert lw.desktop_key({}) == ""


def test_gnome_uses_gsettings_uri(monkeypatch, tmp_path):
    _clear_desktop(monkeypatch)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    calls = []
    monkeypatch.setattr(lw, "_which", lambda name: f"/usr/bin/{name}" if name == "gsettings" else None)

    def fake_run(command, timeout=10.0):
        calls.append(list(command))
        return True, ""

    monkeypatch.setattr(lw, "_run", fake_run)
    image = _image(tmp_path)
    lw.set_wallpaper(image)

    assert calls[0] == [
        "gsettings",
        "set",
        "org.gnome.desktop.background",
        "picture-uri",
        image.as_uri(),
    ]
    assert any("picture-options" in call for call in calls)


def test_xfce_updates_discovered_properties(monkeypatch, tmp_path):
    _clear_desktop(monkeypatch)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "XFCE")
    calls = []
    monkeypatch.setattr(lw, "_which", lambda name: f"/usr/bin/{name}" if name == "xfconf-query" else None)

    def fake_run(command, timeout=10.0):
        calls.append(list(command))
        if "-l" in command:
            return (
                True,
                "/backdrop/screen0/monitor0/workspace0/last-image\n"
                "/backdrop/screen0/monitor0/workspace0/image-style\n",
            )
        return True, ""

    monkeypatch.setattr(lw, "_run", fake_run)
    image = _image(tmp_path)
    lw.set_wallpaper(image)

    assert any(
        call[0] == "xfconf-query"
        and "-s" in call
        and any("last-image" in arg for arg in call)
        for call in calls
    )
    assert any(
        "/backdrop/screen0/monitor0/workspace0/last-image" in call
        for call in calls
    )
    assert any(
        "/backdrop/screen0/monitor0/workspace0/image-style" in call
        for call in calls
    )


def test_unknown_x11_falls_back_to_feh(monkeypatch, tmp_path):
    _clear_desktop(monkeypatch)
    monkeypatch.setenv("DISPLAY", ":0")
    calls = []
    monkeypatch.setattr(lw, "_which", lambda name: f"/usr/bin/{name}" if name == "feh" else None)

    def fake_run(command, timeout=10.0):
        calls.append(list(command))
        return True, ""

    monkeypatch.setattr(lw, "_run", fake_run)
    image = _image(tmp_path)
    lw.set_wallpaper(image)

    assert calls[0] == ["/usr/bin/feh", "--bg-fill", str(image)]


def test_kde_uses_qdbus_script(monkeypatch, tmp_path):
    _clear_desktop(monkeypatch)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    calls = []
    monkeypatch.setattr(
        lw,
        "_which",
        lambda name: "/usr/bin/qdbus6" if name == "qdbus6" else None,
    )

    def fake_run(command, timeout=10.0):
        calls.append(list(command))
        return True, ""

    monkeypatch.setattr(lw, "_run", fake_run)
    image = _image(tmp_path)
    lw.set_wallpaper(image)

    assert calls[0][:5] == [
        "/usr/bin/qdbus6",
        "org.kde.plasmashell",
        "/PlasmaShell",
        "org.kde.PlasmaShell",
        "evaluateScript",
    ]
    assert image.as_uri() in calls[0][5]


def test_missing_tools_raise_helpful_error(monkeypatch, tmp_path):
    _clear_desktop(monkeypatch)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setattr(lw, "_which", lambda name: None)
    monkeypatch.setattr(lw, "_run", lambda command, timeout=10.0: (False, "unused"))

    with pytest.raises(lw.LinuxWallpaperError) as exc:
        lw.set_wallpaper(_image(tmp_path))
    assert "gsettings" in str(exc.value)
    assert "Linux" in str(exc.value)


def test_missing_file_raises(tmp_path):
    with pytest.raises(lw.LinuxWallpaperError):
        lw.set_wallpaper(tmp_path / "missing.jpg")
