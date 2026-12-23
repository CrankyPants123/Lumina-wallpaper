import logging

from app.wallpaper_monitor import WallpaperMonitor


def test_records_path_and_cache_changes_without_guessing_the_cause(monkeypatch, tmp_path, caplog):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    cache = tmp_path / "Microsoft" / "Windows" / "Themes" / "TranscodedWallpaper"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"old")
    system_paths = iter(["a.jpg", "a.jpg", None, "b.jpg", "b.jpg", ""])
    monkeypatch.setattr(
        "app.wallpaper_monitor.query_windows_wallpaper_path", lambda: next(system_paths)
    )
    with caplog.at_level(logging.INFO, logger="app.wallpaper_monitor"):
        monitor = WallpaperMonitor()
        monitor.sample("启动")
        monitor.sample("定时检查")
        monitor.sample("读取失败")
        assert len(caplog.records) == 1

        monitor.note_resume()
        monitor.sample("Windows 设置变更通知")
        cache.write_bytes(b"new wallpaper")
        monitor.sample("定时检查")
        monitor.sample("定时检查")

    assert "'a.jpg' -> 'b.jpg'" in caplog.messages[1]
    assert "距系统唤醒" in caplog.messages[1]
    assert "触发进程未知" in caplog.messages[1]
    assert "主题壁纸缓存变化" in caplog.messages[2]
    assert "'b.jpg' -> ''" in caplog.messages[3]
