# Lumina Wallpaper

[简体中文](README.md)

Lumina Wallpaper is a Windows and Linux desktop wallpaper app for Unsplash, built with Python and PySide6.

![Lumina Wallpaper on first launch](docs/ui-onboarding.png)

The screenshot shows the Chinese interface before an Unsplash Access Key has been added. The resolution selector reads the primary display's physical resolution, which is 3840 × 2160 in this example.

## Features

- **Display-aware sizing.** Automatically use the primary display's physical resolution, including on high-DPI displays. Presets and custom dimensions are also available.
- **Image size checks.** Lumina checks both the source dimensions reported by Unsplash and the downloaded image's actual dimensions. It skips images that are too small and crops suitable images to the target size.
- **Wallpaper preferences.** Choose from 16 styles, combine them with custom search terms, and preview a photo before applying it.
- **History and favorites.** Open **历史** (History) in the left sidebar to browse cached wallpapers. Hover over a thumbnail for photo details, or right-click to set it as your wallpaper or add it to favorites. Select **已收藏** to view favorites.
- **Appearance.** Choose dark, light, or follow the system theme. Changes apply immediately and the system option updates when the desktop theme changes.
- **Windows and Linux.** Windows uses the system SPI wallpaper API. On Linux, Lumina detects GNOME, KDE Plasma, XFCE, Cinnamon, MATE, Sway, Hyprland, and common X11 desktops and uses their native wallpaper tools.
- **Scheduled rotation.** Change wallpapers hourly, daily, weekly, or monthly. Lumina remembers the next scheduled change, catches up after a restart or wake, and retries failed changes.
- **System tray.** Change the wallpaper, pause rotation, adjust the schedule, open settings, or quit from the tray. You can also start the app when you sign in.
- **Photo credits.** The app links to the photographer and Unsplash and calls the photo's download-tracking endpoint when downloading a wallpaper.

## Quick start

### Run from source (Windows)

Use Windows 10 or 11 and Python 3.10 or later. Python 3.12 is recommended. From the project root, run the following in PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe main.py
```

For console logs, use `.\.venv\Scripts\python.exe main.py --debug`.

### Run from source (Linux)

Use Python 3.10 or later (3.12 recommended) and `python3-venv`. On Debian/Ubuntu, also install the common Qt xcb runtime library:

```bash
sudo apt install python3-venv libxcb-cursor0 fonts-noto-cjk

python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Linux has no single wallpaper API, so Lumina detects the desktop and uses its native tool:

| Desktop | Tool |
| --- | --- |
| GNOME, Cinnamon, MATE | `gsettings` |
| KDE Plasma | `plasma-apply-wallpaperimage`, or `qdbus` / `qdbus6` |
| XFCE | `xfconf-query` |
| Sway | `swaymsg` |
| Hyprland | `hyprctl` with a running `hyprpaper` |
| Other X11 desktops | `feh`, `nitrogen`, `hsetroot`, or `xwallpaper` |

These tools normally ship with the desktop. Lumina reports which one is missing if none succeeds. GNOME tray icons need AppIndicator / StatusNotifier support (an extension may be required). Startup-at-login writes `~/.config/autostart/LuminaWallpaper.desktop`.

### Linux packages

Every GitHub release includes four Linux packages:

- `lumina-wallpaper_<version>_amd64.deb` / `lumina-wallpaper_<version>_arm64.deb`
- `lumina-wallpaper-<version>-1.x86_64.rpm` / `lumina-wallpaper-<version>-1.aarch64.rpm`

Debian / Ubuntu:

```bash
sudo apt install ./lumina-wallpaper_<version>_amd64.deb
```

Fedora / RHEL-family:

```bash
sudo dnf install ./lumina-wallpaper-<version>-1.x86_64.rpm
```

The package installs under `/opt/lumina-wallpaper/`, adds an application-menu entry, and provides the `lumina-wallpaper` command.

Linux packages are built on Ubuntu 24.04 and require glibc 2.39 or newer (Ubuntu 24.04+, Debian 13+, and similar distributions).

### Run a portable build (Windows)

Follow the [build instructions](#development-and-packaging), then open `dist\LuminaWallpaper\LuminaWallpaper.exe` in File Explorer. If you already have a portable archive, extract it completely first. Keep the entire `LuminaWallpaper` folder together with its dependencies when moving or sharing it. Windows SmartScreen may show an unknown-publisher prompt for the packaged executable.

## Connect to Unsplash

1. Sign in to [Unsplash Developers](https://unsplash.com/developers) and create an app under **Your apps**.
2. Review the API terms and copy the app's **Access Key**.
3. Paste the key into the **连接 Unsplash** field in Lumina and select **保存并连接** (Save and Connect).

Once the key is verified, the app shows **已连接** (Connected) and fetches a preview. You can update the key under **设置 → Unsplash 账户** (Settings → Unsplash Account).

The app also includes a four-step registration guide. Select **如何获取 Access Key？** on the main screen or **注册 / 获取 Access Key** in Settings to open it; both the signup and developer pages are linked there.

Unsplash demo apps start with a limit of 50 API requests per hour. If you reach the limit, wait for it to reset before trying again. [Unsplash API rate limits](https://unsplash.com/documentation#rate-limiting)

## Using Lumina

- **Styles and preview.** Select one or more styles and optionally add search terms such as `misty forest, long exposure`. The keyword label and example follow the system display language. With no selections or keywords, Lumina requests a random photo. Select **仅预览** (Preview Only) to preview a photo, then **应用这张壁纸** (Apply This Wallpaper) to download and apply it. **立即更换壁纸** in the tray changes the wallpaper directly.
- **Resolution.** Choose **自动** (Auto) to use the primary display's physical pixel dimensions. On Windows, Lumina enables Per-Monitor V2 DPI awareness; on Linux it multiplies Qt's screen geometry by `devicePixelRatio`. A 4K display scaled to 125% therefore still targets 3840 × 2160. You can also pick a preset or enter a custom size. Lumina downloads a suitable image, checks it with Pillow, and crops it to the target dimensions. The desktop may enlarge a wallpaper when the target is smaller than the display.
- **Rotation and tray.** The next change time is displayed in the main window and settings. Closing the window hides it in the tray by default. To stop the app, right-click the tray icon and choose **退出** (Quit). If Windows has hidden the icon, open the taskbar's hidden-icons menu; on Linux the tray needs StatusNotifier / AppIndicator support. With startup enabled, a saved key, and an available tray, Lumina starts minimized when you sign in. Windows uses the Run registry entry; Linux uses XDG autostart.

## Local data and privacy

Data lives in:

- Windows: `%LOCALAPPDATA%\LuminaWallpaper\`
- Linux: `${XDG_DATA_HOME:-~/.local/share}/LuminaWallpaper/`

```text
LuminaWallpaper/
├─ config.json             # Settings, Access Key, and last photo
├─ lumina.log              # Rotating application log
├─ cache/wallpapers/       # Recent wallpapers and their photo details
└─ favorites/              # Saved originals and their photo details
```

`config.json` stores the Access Key in plain text. Keep that file on your device when sharing logs or project files. Lumina uses `api.unsplash.com` for API requests and `images.unsplash.com` for photo downloads.

Favorites are stored separately from the cache and survive cache cleanup.

## Development and packaging

Windows:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools\ui_smoke.py
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Linux:

```bash
python3 -m venv .venv-linux
. .venv-linux/bin/activate
python -m pip install -r requirements-dev.txt
pytest -q

# Creates dist/LuminaWallpaper/ and dist/LuminaWallpaper-linux-*.tar.gz
bash build-linux.sh
```

The UI smoke test uses a fake API, writes screenshots to `docs/`, and leaves the desktop wallpaper as is. PyInstaller creates a portable onedir folder.

GitHub Actions builds release assets automatically:

- `.github/workflows/release.yml`: Windows installer, portable zip, and checksums
- `.github/workflows/linux-packages.yml`: `.deb` and `.rpm` for x86_64 and aarch64

The Linux packages use nFPM and can also be built from the Actions page after creating the matching release. They include a desktop entry, hicolor icons, the full onedir app under `/opt`, and a `/usr/bin/lumina-wallpaper` symlink.

### Release process

1. Update `app/__init__.py`, `assets/version_info.txt`, and the installer default version together.
2. Commit the changes, create and push a new tag (for example `V1.1.0`), then publish a release from that tag.
3. Both release workflows build from that tag and verify that `app/__init__.py` matches the tag version.
4. Existing release assets are not overwritten by default; only an explicit `overwrite_assets` run may replace them.
5. Copy the matching entry from [CHANGELOG.md](CHANGELOG.md) into the release notes.

Do not move or delete old tags such as `V1.0.0`; old source archives must remain unchanged, and each new version gets a new tag.

| Path | Purpose |
| --- | --- |
| `main.py` | Application entry point, DPI setup, and tray integration |
| `app/` | Interface, configuration, Unsplash client, scheduling, and cross-platform wallpaper integration |
| `app/linux_wallpaper.py` | Linux desktop-specific wallpaper backends |
| `assets/` | Application icons and interface assets |
| `build-linux.sh` | Linux PyInstaller build script |
| `packaging/` | nFPM package config and Linux desktop integration |
| `CHANGELOG.md` | Release notes by version |
| `tests/` | Unit tests |
| `tools/` | Icon generation and UI smoke test |

## Troubleshooting

### Access denied when setting a wallpaper or saving settings

A Windows process running at Low Integrity can have trouble writing to `%LOCALAPPDATA%` or setting the desktop wallpaper. Fully quit Lumina, extract or copy the complete portable build into a normal user folder such as Documents, then open it from File Explorer. When running from source, create the virtual environment in a project copy in a normal user folder. Enter the Access Key again if the app shows **未连接** (Disconnected). [Windows Mandatory Integrity Control](https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control)

### Linux cannot change the wallpaper

Check the detected desktop and the matching tool:

```bash
echo "$XDG_CURRENT_DESKTOP"
command -v gsettings xfconf-query swaymsg hyprctl feh
```

GNOME/Cinnamon/MATE use `gsettings`; KDE uses `plasma-apply-wallpaperimage` or `qdbus`; XFCE uses `xfconf-query`; Sway uses `swaymsg`; Hyprland needs `hyprpaper` running. Wayland sessions must launch Lumina from the desktop session, not from a terminal or SSH session without the session environment. Details go to `lumina.log`.

### No tray icon on Linux

The tray depends on StatusNotifier / AppIndicator support. GNOME hides legacy tray icons unless an extension is installed. When no tray is available, closing the window quits instead of hiding Lumina.

### Unsplash returns 403 or 429

If the error reports a request limit, wait for the quota to reset. For persistent 403 responses, check the application and Access Key in the Unsplash developer dashboard.

## Scope

Lumina supports Windows 10/11 and Linux (X11 and Wayland); macOS is not implemented. It chooses images based on the primary display and asks the system or desktop to apply them. Linux wallpaper support depends on desktop tools, and some niche desktops may require installing a generic X11 tool such as `feh`. The native title bar color on Linux is controlled by the desktop theme; Lumina's appearance setting changes the window content. Rotation runs while the app is open or in the system tray. The app uses the public Unsplash API with an Access Key.

## License

The source code is licensed under the [MIT License](LICENSE). Photos belong to their respective photographers and are subject to the [Unsplash License](https://unsplash.com/license) and [Unsplash API terms](https://unsplash.com/developers). Lumina is an unofficial project.
