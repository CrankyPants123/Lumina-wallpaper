# 流光壁纸 · Lumina Wallpaper

[English](README.en.md)

一个面向 Windows 和 Linux 的 Unsplash 桌面壁纸客户端。界面参考 macOS 上的 Unsplash Wallpaper：安静、克制，把照片和设置放在同一屏里。使用 Python + PySide6 实现。

![流光壁纸主界面](docs/ui-onboarding.png)

> 上图是首次启动、尚未填写 Access Key 的状态，分辨率一栏直接读取了本机 4K 主屏的 `3840 × 2160` 物理像素。

## 功能

- **Unsplash Access Key**：主界面顶部直接粘贴，验证后立即生效；也可以随时在「设置 → Unsplash 账户」里更换。
- **按屏幕物理分辨率下载**：自动识别主显示器真实像素（在 4K + 125% 缩放的环境下识别为 `3840 × 2160`，不是 `3072 × 1728`）。也支持 4K / 2K / 1080p / 超宽屏 / 5K 预设和自定义宽高。
- **校验原图尺寸**：先按原图元数据筛选，下载后再用 Pillow 校验实际像素。任一边低于目标分辨率时会跳过该图片，避免放大低清图片。
- **风格筛选**：16 个中文预设（自然、山川、海洋、森林、城市、建筑、极简、抽象、星空、夜景、纹理、旅行、花卉、动物、秋色、沙漠），可多选；另支持自定义英文关键词。每次更换从选中的风格 / 关键词中随机挑一种。
- **历史与收藏**：从左侧「历史」浏览本机壁纸缓存。悬浮可查看图片信息，右键可设为壁纸或收藏。收藏的图片可以单独筛选。
- **外观**：深色、浅色、跟随系统三种模式，切换即时生效；跟随系统时也会随桌面主题变化。
- **Windows / Linux**：Windows 使用系统 SPI 设置壁纸；Linux 自动识别 GNOME、KDE Plasma、XFCE、Cinnamon、MATE、Sway、Hyprland 等桌面并调用对应工具。
- **自动更换**：每小时、每天、每周、每月四档；可暂停、可随时立即更换。下次更换时间持久化，应用关闭期间错过的更换会在下次启动后补上，失败会自动重试。
- **托盘控制**：常驻系统托盘。右键菜单可以直接「立即更换」、暂停/恢复自动更换、切换四档频率、打开设置或退出。
- **接近原生的使用体验**：关闭窗口可最小化到托盘、开机静默启动、更换后系统通知、单实例运行、自适应深色/浅色标题栏。
- **合规与署名**：界面展示摄影师与 Unsplash 的署名链接（带 UTM 参数），并在真正下载时调用 Unsplash 的 `download_location` 接口。

## 快速开始

### 从源码运行（Windows）

要求 Windows 10 或 11 和 Python 3.10 以上版本，推荐 Python 3.12。在项目根目录打开普通的 PowerShell 窗口，运行以下命令。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe main.py
```

调试时可以使用 `.\.venv\Scripts\python.exe main.py --debug` 查看控制台日志。

### 从源码运行（Linux）

要求 Python 3.10 以上（推荐 3.12）和 `python3-venv`。Debian / Ubuntu 还需要 Qt 常用的 xcb 运行库：

```bash
sudo apt install python3-venv libxcb-cursor0 fonts-noto-cjk

python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Linux 没有统一的壁纸接口，应用会根据当前桌面环境自动选择工具：

| 桌面环境 | 使用的工具 |
| --- | --- |
| GNOME、Cinnamon、MATE | `gsettings` |
| KDE Plasma | `plasma-apply-wallpaperimage`，或 `qdbus` / `qdbus6` |
| XFCE | `xfconf-query` |
| Sway | `swaymsg` |
| Hyprland | `hyprctl` + 运行中的 `hyprpaper` |
| 其他 X11 桌面 | `feh`、`nitrogen`、`hsetroot` 或 `xwallpaper` |

这些工具通常随桌面环境安装；缺失时应用会提示需要安装哪一个。GNOME 的托盘图标依赖 AppIndicator / StatusNotifier 支持，必要时需要安装对应扩展。开机启动会写入 `~/.config/autostart/LuminaWallpaper.desktop`。

### Linux 安装包

GitHub Release 会附带四个 Linux 安装包：

- `lumina-wallpaper_<版本>_amd64.deb` / `lumina-wallpaper_<版本>_arm64.deb`
- `lumina-wallpaper-<版本>-1.x86_64.rpm` / `lumina-wallpaper-<版本>-1.aarch64.rpm`

Debian / Ubuntu 安装：

```bash
sudo apt install ./lumina-wallpaper_<版本>_amd64.deb
```

Fedora / RHEL 系安装：

```bash
sudo dnf install ./lumina-wallpaper-<版本>-1.x86_64.rpm
```

安装后可以从应用菜单打开，也可以在终端运行 `lumina-wallpaper`。程序安装在 `/opt/lumina-wallpaper/`。

Linux 包在 Ubuntu 24.04 上构建，要求 glibc 2.39 或更新版本（Ubuntu 24.04+、Debian 13+ 等）。

### 运行便携版（Windows）

按[开发与打包](#开发与打包)构建后，在文件资源管理器中双击 `dist\LuminaWallpaper\LuminaWallpaper.exe`。已有便携版压缩包的话，先完整解压。移动或分享程序时请一并复制整个 `LuminaWallpaper` 文件夹。Windows SmartScreen 可能会提示打包程序的发布者未知。

## 填写 Unsplash Access Key

1. 打开 <https://unsplash.com/developers>，登录后进入 **Your apps → New application**。
2. 勾选并接受 Unsplash API 使用条款（照片仅用于展示，应用需要遵守 API 指南）。
3. 创建应用后，复制 **Access Key**。
4. 回到流光壁纸，把 Key 粘贴到主界面顶部的「连接 Unsplash」输入框，点击「保存并连接」。

验证成功后应用会立刻拉取一张预览，状态变成「已连接」。Key 只保存在本机的配置文件中。

应用内也提供了四步注册引导：点击主界面右上角的「如何获取 Access Key？」或设置页的「注册 / 获取 Access Key」，会打开带官方链接的说明窗口。

> Unsplash 的 Demo 应用默认限制为 **每小时 50 次 API 请求**。达到上限后，等待配额恢复再试。详见 [Unsplash API 请求限额](https://unsplash.com/documentation#rate-limiting)。

## 使用说明

### 风格

- 点击风格标签可多选；每换一次壁纸，会从所选风格（以及自定义关键词）里随机挑一个查询词。
- 一个都不选且关键词为空时，等价于「随机壁纸」。
- 自定义关键词的标签和示例跟随系统显示语言。可输入任意语言的关键词，例如 `雾中森林、长曝光` 或 `misty forest, long exposure`。
- 点击「仅预览」或「换一张预览」可查看照片。预览加载后，点击「应用这张壁纸」会下载目标分辨率的图片并设置为桌面壁纸。
- 托盘里的「立即更换壁纸」会跳过确认，直接搜索 → 下载 → 设置。

### 分辨率

「自动」使用主显示器的**物理像素**。Windows 下应用在创建窗口之前启用了 Per-Monitor V2 DPI 感知；Linux 下用 Qt 的屏幕几何尺寸乘以 `devicePixelRatio` 计算，因此高缩放比例不会把 4K 误报成 1080p/2K。

选择预设或自定义时，应用会：

1. 在 Unsplash 搜索结果中优先保留原图宽高都不小于目标的照片；
2. 通过 Unsplash 的 `raw` 图片地址按目标宽高请求 `fit=crop` 的 JPEG；
3. 下载到本地后用 Pillow 再核对一次实际像素；
4. 用 `ImageOps.fit` 以中心略偏上的位置裁切到精确的目标尺寸，只缩小，不放大。

因此即使选择 3840×2160，最终文件也一定是 3840×2160。若目标低于屏幕，系统仍可能为了铺满桌面而放大显示；想要最清晰就选「自动」或 4K。

### 自动更换与托盘

- 更换频率可设为每小时 / 每天 / 每周 / 每月，倒计时从最近一次成功更换开始计算；右侧和设置页都会显示「下次更换」。
- 关闭主窗口默认只是隐藏到托盘，后台继续按时更换。想真正退出，请右键托盘图标 →「退出」。
- 托盘右键菜单：
  - 打开主界面
  - 立即更换壁纸
  - 自动更换（勾选/暂停）
  - 更换频率（每小时 / 每天 / 每周 / 每月）
  - 设置…
  - 退出
- Windows 的托盘图标可能被收进「显示隐藏的图标」里，可以把它拖到任务栏常驻区域；Linux 的托盘由 StatusNotifier / AppIndicator 提供，GNOME 可能需要安装扩展。
- 开启「开机自动启动」后，登录系统时会以 `--minimized` 启动到托盘（前提是已经配置了 Key，且托盘可用）。Windows 使用注册表 Run 项，Linux 使用 XDG autostart。

## 数据与隐私

应用数据位置：

- Windows：`%LOCALAPPDATA%\LuminaWallpaper\`
- Linux：`${XDG_DATA_HOME:-~/.local/share}/LuminaWallpaper/`

```text
LuminaWallpaper/
├─ config.json                 # 设置、Access Key、上次照片信息
├─ lumina.log                  # 滚动日志（不含完整 Key）
├─ cache/wallpapers/           # 最近 24 张壁纸及照片信息
└─ favorites/                  # 收藏的原图及照片信息
```

- `config.json` 中的 Access Key 以明文保存。分享日志或项目文件时，请把该配置文件留在本机。
- 应用只与 `api.unsplash.com`、`images.unsplash.com` 通信，不会把 Key 发送到其他服务器。
- 壁纸文件用于本地设置桌面。
- 收藏保存在缓存目录之外，清理旧缓存时会保留。

## 开发与打包

Windows：

```powershell
# 安装开发依赖
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt

# 单元测试
.\.venv\Scripts\python.exe -m pytest -q

# 无网络 UI 冒烟测试（假 API，会截图到 docs/，不会真的修改桌面）
.\.venv\Scripts\python.exe tools\ui_smoke.py

# 构建 exe（生成 dist\LuminaWallpaper\）
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Linux：

```bash
python3 -m venv .venv-linux
. .venv-linux/bin/activate
python -m pip install -r requirements-dev.txt
pytest -q

# 构建 Linux onedir 目录和 dist/LuminaWallpaper-linux-*.tar.gz
bash build-linux.sh
```

打包使用 PyInstaller 的 onedir 模式，生成的目录包含可执行文件及其运行依赖。

GitHub Actions 会在发布 Release 时自动构建：

- `.github/workflows/release.yml`：Windows 安装包、便携 zip 和校验文件
- `.github/workflows/linux-packages.yml`：x86_64 / aarch64 的 `.deb` 和 `.rpm`

当前源码版本为 `1.1.0`；发布标签请使用 `V1.1.0`，不要修改旧的 `V1.0.0` 标签。

Linux 包使用 nFPM 构建，也支持在 Actions 页面手动触发；需要先创建对应的 Release。包内包含桌面入口、hicolor 图标、`/opt` 下的完整 onedir 应用及 `/usr/bin/lumina-wallpaper` 软链接。

### 发布流程

1. 修改 `app/__init__.py`、`assets/version_info.txt` 和安装包默认版本，确保三者一致。
2. 提交代码，创建并推送新标签（例如 `V1.1.0`），然后基于该标签发布 Release。
3. 两个发布工作流都从该标签构建，并校验 `app/__init__.py` 的版本等于标签版本。
4. 默认不会覆盖 Release 中已存在的资产；只有显式勾选 `overwrite_assets` 才会覆盖。
5. 发布说明使用 [CHANGELOG.md](CHANGELOG.md) 对应版本的条目。

不要移动或删除旧标签（例如 `V1.0.0`）；旧版本源码归档应保持不变，新版本使用新标签发布。

### 目录结构

```text
main.py                     # 入口：DPI、单实例、QApplication、托盘
app/
  config.py                 # Settings 数据类、校验、原子保存
  display.py                # Windows / Linux 显示器枚举与物理分辨率
  integrity.py              # 检测 Windows 低权限进程
  unsplash.py               # Unsplash API、搜索、尺寸过滤、URL 构造
  wallpaper.py              # 下载、实际尺寸校验、裁切、跨平台设置壁纸
  linux_wallpaper.py        # Linux 桌面（GNOME/KDE/XFCE/Sway 等）壁纸后端
  scheduler.py              # 每小时/天/周/月的日期计算与展示
  main_window.py            # 主界面与交互、后台任务
  tray.py                   # 托盘菜单
  widgets.py                # 预览卡片、开关、分段选择、Toast
  theme.py                  # 深色 / 浅色主题 QSS
  single_instance.py        # 单实例
  autostart.py              # Windows Run / Linux XDG 开机启动
  workers.py                # QThreadPool 后台任务
assets/                     # 图标与箭头 SVG
build-linux.sh              # Linux PyInstaller 构建脚本
packaging/                  # Linux nFPM 配置、桌面入口和维护脚本
CHANGELOG.md                # 版本与发布说明
tests/                      # 配置、调度、API、图片处理、Linux 后端测试
tools/
  make_icon.py              # 生成 icon.png / icon.ico
  ui_smoke.py               # 假 API 的端到端 UI 冒烟测试
```

## 常见问题

### 提示 `[WinError 5] 拒绝访问` 或无法写入 `AppData\Local\LuminaWallpaper`

应用以 Windows 低完整性级别运行时，可能无法写入 `%LOCALAPPDATA%` 或设置桌面壁纸。

处理方式：

1. 完全退出当前应用（如果关闭窗口只是隐藏到了托盘，请右键托盘图标 →「退出」）。
2. 将完整的便携版文件夹解压或复制到普通的本地用户目录，例如「文档」，再在文件资源管理器中双击 `LuminaWallpaper.exe`。从源码运行时，也请在普通本地用户目录的项目副本中创建虚拟环境。
3. 应用显示「未连接」时，重新填写 Access Key。

即使从资源管理器启动，继承了低完整性标记的可执行文件仍会受到限制。检测到低完整性时，应用会显示提示，关闭窗口即可退出。 [Windows 完整性级别说明](https://learn.microsoft.com/en-us/windows/win32/secauthz/mandatory-integrity-control)

### 托盘图标不见了

Windows 可能把它收进了任务栏右下角的「显示隐藏的图标」区域，拖出来即可。

Linux 下托盘依赖桌面提供的 StatusNotifier / AppIndicator 支持；GNOME 默认不显示传统托盘图标，需要安装 AppIndicator 扩展。没有托盘时，关闭窗口会直接退出，避免应用隐藏在后台无法重新打开。

### Linux 下无法更换壁纸

先确认当前桌面和对应工具是否可用：

```bash
echo "$XDG_CURRENT_DESKTOP"
command -v gsettings xfconf-query swaymsg hyprctl feh
```

GNOME/Cinnamon/MATE 使用 `gsettings`；KDE 使用 `plasma-apply-wallpaperimage` 或 `qdbus`；XFCE 使用 `xfconf-query`；Sway 使用 `swaymsg`；Hyprland 需要 `hyprpaper` 正在运行。Wayland 下请从正常的桌面会话启动应用，不要从没有会话环境变量的终端或 SSH 会话启动。详细错误会写入 `lumina.log`。

### Unsplash 返回 403 / 429

如果错误提示已达到请求限额，等待配额恢复再试。持续收到 403 时，请在 Unsplash 开发者后台检查应用和 Access Key 的状态。

## 已知边界

- 支持 Windows 10/11 和 Linux（X11 / Wayland）；暂未实现 macOS。
- 只按**主显示器**分辨率取图，然后由系统或桌面环境应用到显示器。没有实现「每块屏幕不同壁纸」。
- Linux 壁纸设置依赖桌面环境提供的工具，较小众的桌面可能没有自动适配；此时可以安装 `feh` 等 X11 工具作为备选。
- Linux 的原生标题栏颜色由桌面主题控制，应用内切换深色 / 浅色主要影响窗口内容。
- 暂无内置图片编辑或独立的幻灯片播放器。
- 目前不支持 OAuth 登录、Like/收藏等需要用户授权的接口，只使用 Access Key 就能调用的公共接口。
- 自动更换依赖应用进程存活（可缩到托盘）。电脑关机/休眠期间不会换；唤醒或下次启动后会补上到期的更换。

## 版权

- 本项目代码使用 MIT License（见 [LICENSE](LICENSE)）。
- 所有照片版权归 Unsplash 摄影师所有，使用受 [Unsplash License](https://unsplash.com/license) 与 [API 使用条款](https://unsplash.com/developers) 约束。
- 这是一个非官方项目，与 Unsplash 没有隶属关系。
