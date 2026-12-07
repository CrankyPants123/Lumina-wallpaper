from app import autostart


def test_linux_autostart_roundtrip(monkeypatch, tmp_path):
    monkeypatch.setattr(autostart.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(autostart.sys, "frozen", False, raising=False)

    path = tmp_path / "autostart" / autostart.AUTOSTART_NAME
    assert autostart.is_enabled() is False
    assert autostart.set_enabled(True) is True
    assert path.is_file()
    content = path.read_text(encoding="utf-8")
    assert "[Desktop Entry]" in content
    assert "Exec=" in content
    assert "--minimized" in content
    assert "X-GNOME-Autostart-enabled=true" in content
    assert autostart.is_enabled() is True

    assert autostart.set_enabled(False) is True
    assert not path.exists()
    assert autostart.is_enabled() is False


def test_linux_autostart_uses_xdg_config_home(monkeypatch, tmp_path):
    monkeypatch.setattr(autostart.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(autostart.sys, "frozen", False, raising=False)

    assert autostart.set_enabled(True) is True
    assert (
        tmp_path / "config" / "autostart" / autostart.AUTOSTART_NAME
    ).is_file()


def test_desktop_exec_quoting():
    assert autostart._desktop_quote("/tmp/a b") == '"/tmp/a b"'
    assert autostart._desktop_quote('/tmp/a"b') == '"/tmp/a\\"b"'
    assert autostart._desktop_quote("/tmp/100%") == '"/tmp/100%%"'
