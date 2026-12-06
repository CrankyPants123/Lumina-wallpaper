# 流光壁纸 · Lumina Wallpaper

一个面向 Windows 的 Unsplash 桌面壁纸客户端。界面参考 macOS 上的 Unsplash Wallpaper：安静、克制，把照片和设置放在同一屏里。使用 Python + PySide6 实现。

![流光壁纸主界面](docs/ui-onboarding.png)

> 上图是首次启动、尚未填写 Access Key 的状态，分辨率一栏直接读取了本机 4K 主屏的 `3840 × 2160` 物理像素。

## 功能

- **Unsplash Access Key**：主界面顶部直接粘贴，验证后立即生效；也可以随时在「设置 → Unsplash 账户」里更换。
- **按屏幕物理分辨率下载**：自动识别主显示器真实像素（在 4K + 125% 缩放的环境下识别为 `3840 × 2160`，不是 `3072 × 1728`）。也支持 4K / 2K / 1080p / 超宽屏 / 5K 预设和自定义宽高。
- **绝不拿低清图硬撑 4K**：先按原图元数据筛选，下载后再用 Pillow 校验实际像素；任何一边低于目标分辨率都会放弃并提示，不会上传放大。
- **风格筛选**：16 个中文预设（自然、山川、海洋、森林、城市、建筑、极简、抽象、星空、夜景、纹理、旅行、花卉、动物、秋色、沙漠），可多选；另支持自定义英文关键词。每次更换从选中的风格 / 关键词中随机挑一种。
- **自动更换**：每小时、每天、每周、每月四档；可暂停、可随时立即更换。下次更换时间持久化，应用关闭期间错过的更换会在下次启动后补上，失败会自动重试。
- **托盘控制**：常驻系统托盘。右键菜单可以直接「立即更换」、暂停/恢复自动更换、切换四档频率、打开设置或退出。
- **接近原生的使用体验**：关闭窗口可最小化到托盘、开机静默启动、更换后系统通知、单实例运行、深色标题栏。
- **合规与署名**：界面展示摄影师与 Unsplash 的署名链接（带 UTM 参数），并在真正下载时调用 Unsplash 的 `download_location` 接口。

## 快速开始

### 方式一：运行打包好的程序

项目已经包含免安装版，可以直接解压：

```text
dist\LuminaWallpaper-portable.zip
```

解压后双击 `LuminaWallpaper\LuminaWallpaper.exe`；也可以直接运行未压缩的：

```text
dist\LuminaWallpaper\LuminaWallpaper.exe
```

这是免安装版，**需要把整个 `LuminaWallpaper` 文件夹一起复制**，不能只拿 exe。首次启动可能会被 Windows Defender / SmartScreen 询问，这是 PyInstaller 打包程序的常见现象；源代码在本目录，可自行审查或重新打包。

> **请从文件资源管理器双击 exe。** 不要从聊天窗口、远程控制软件或沙箱的「文件卡片」直接打开：这些环境可能把进程降为 Windows 低权限（Low Integrity），导致 `%LOCALAPPDATA%` 写入被拒绝，并且 Windows 会拒绝更换壁纸（典型错误是 `[WinError 5] 拒绝访问`）。如果看到这类提示，请完全退出应用，在资源管理器中重新双击 exe，再重新填写 Key。

### 方式二：从源码运行

要求 Windows 10/11、Python 3.10+（推荐 3.12）。

```powershell
cd D:\MyWallpaper
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\pythonw.exe main.py
```

调试时可以改用 `python.exe main.py` 查看控制台日志，或加 `--debug`。

## 填写 Unsplash Access Key

1. 打开 <https://unsplash.com/developers>，登录后进入 **Your apps → New application**。
2. 勾选并接受 Unsplash API 使用条款（照片仅用于展示，应用需要遵守 API 指南）。
3. 创建应用后，复制 **Access Key**（不是 Secret key）。
4. 回到流光壁纸，把 Key 粘贴到主界面顶部的「连接 Unsplash」输入框，点击「保存并连接」。

验证成功后应用会立刻拉取一张预览，状态变成「已连接」。Key 只保存在本机的配置文件中。

> Unsplash 的免费 Demo 应用默认限制为 **每小时 50 次 API 请求**。正常更换一次通常消耗 1～2 次请求；如果频繁点预览/更换后看到 403，等一段时间即可。

## 使用说明

### 风格

- 点击风格标签可多选；每换一次壁纸，会从所选风格（以及自定义关键词）里随机挑一个查询词。
- 一个都不选且关键词为空时，等价于「随机壁纸」。
- 自定义关键词支持英文逗号/空格，例如 `misty forest, long exposure`。Unsplash 对英文检索更准确。
- 右侧「换一张预览」只获取图片预览，不改变桌面；预览加载后主按钮会变成「应用这张壁纸」，确认后再下载目标分辨率并设置。
- 托盘里的「立即更换壁纸」会跳过确认，直接搜索 → 下载 → 设置。

### 分辨率

「自动」使用主显示器的**物理像素**。应用在创建窗口之前调用了 Windows Per-Monitor V2 DPI 感知，因此高缩放比例不会把 4K 误报成 1080p/2K。

选择预设或自定义时，应用会：

1. 在 Unsplash 搜索结果中优先保留原图宽高都不小于目标的照片；
2. 通过 Unsplash 的 `raw` 图片地址按目标宽高请求 `fit=crop` 的 JPEG；
3. 下载到本地后用 Pillow 再核对一次实际像素；
4. 用 `ImageOps.fit` 以中心略偏上的位置裁切到精确的目标尺寸，只缩小，不放大。

因此即使选择 3840×2160，最终文件也一定是 3840×2160。若目标低于屏幕，Windows 仍会为了铺满桌面而放大显示——界面会给出提示；想要最清晰就选「自动」或 4K。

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
- 托盘图标可能被 Windows 收进「显示隐藏的图标」里，可以把它拖到任务栏常驻区域。
- 开启「开机自动启动」后，登录 Windows 时会以 `--minimized` 静默启动到托盘（前提是已经配置了 Key）。

## 数据与隐私

应用数据位于：

```text
%LOCALAPPDATA%\LuminaWallpaper\
├─ config.json                 # 设置、Access Key、上次照片信息
├─ lumina.log                  # 滚动日志（不含完整 Key）
└─ cache\wallpapers\*.jpg      # 最近 24 张壁纸
```

- `config.json` 中的 Access Key 为明文。Unsplash Access Key 是公开的 Client-ID，不是密码；如果你在共享电脑上使用，请注意这一点。
- 应用只与 `api.unsplash.com`、`images.unsplash.com` 通信，不会把 Key 发送到其他服务器。
- 壁纸文件只用于本地设置桌面；删除缓存不会影响当前壁纸。

## 开发与打包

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

打包使用 PyInstaller 的 onedir 模式，体积比 onefile 大一些，但启动快、被杀毒软件误报的概率低。

### 目录结构

```text
main.py                     # 入口：DPI、单实例、QApplication、托盘
app/
  config.py                 # Settings 数据类、校验、原子保存
  display.py                # Windows 显示器枚举与物理分辨率
  integrity.py              # 检测 Windows 低权限进程，给出正常启动提示
  unsplash.py               # Unsplash API、搜索、尺寸过滤、URL 构造
  wallpaper.py              # 下载、实际尺寸校验、裁切、SPI 设置壁纸
  scheduler.py              # 每小时/天/周/月的日期计算与展示
  main_window.py            # 主界面与交互、后台任务
  tray.py                   # 托盘菜单
  widgets.py                # 预览卡片、开关、分段选择、Toast
  theme.py                  # 深色主题 QSS
  single_instance.py        # 单实例
  autostart.py              # HKCU Run 开机启动
  workers.py                # QThreadPool 后台任务
assets/                     # 图标与箭头 SVG
tests/                      # 配置、调度、API、图片处理单元测试
tools/
  make_icon.py              # 生成 icon.png / icon.ico
  ui_smoke.py               # 假 API 的端到端 UI 冒烟测试
```

## 常见问题

### 提示 `[WinError 5] 拒绝访问` 或无法写入 `AppData\Local\LuminaWallpaper`

这通常不是 Unsplash Key 的问题，而是应用被低权限环境启动了。低权限进程不能写 `%LOCALAPPDATA%`，Windows 也会拒绝它更换桌面壁纸。

处理方式：

1. 完全退出当前应用（如果关闭窗口只是隐藏到了托盘，请右键托盘图标 →「退出」）。
2. 打开文件资源管理器，进入解压后的 `LuminaWallpaper` 文件夹，双击 `LuminaWallpaper.exe`。
3. 重新填写 Access Key（低权限时 Key 无法保存）。

新版应用检测到低权限时会直接给出提示，并在这种情况下不创建托盘图标，避免关闭窗口后单实例把再次启动挡住。正常从资源管理器双击启动时进程是 Medium Integrity，不会出现这个问题。

### 托盘图标不见了

Windows 可能把它收进了任务栏右下角的「显示隐藏的图标」区域，拖出来即可。

### Unsplash 返回 403 / 429

免费 Demo 应用限制为每小时 50 次 API 请求；等待一段时间再试。也可以减少频繁预览操作。

## 已知边界

- 目前只支持 Windows 桌面壁纸；没有实现 macOS/Linux。
- 只按**主显示器**分辨率取图，然后由 Windows 应用到所有显示器。没有实现「每块屏幕不同壁纸」。
- 没有内置图片编辑、收藏夹、历史浏览或 slideshow 独立播放器；重点是按时换一张清晰、好看的 Unsplash 图片。
- 目前不支持 OAuth 登录、Like/收藏等需要用户授权的接口，只使用 Access Key 就能调用的公共接口。
- 自动更换依赖应用进程存活（可缩到托盘）。电脑关机/休眠期间不会换；唤醒或下次启动后会补上到期的更换。

## 版权

- 本项目代码使用 MIT License（见 [LICENSE](LICENSE)）。
- 所有照片版权归 Unsplash 摄影师所有，使用受 [Unsplash License](https://unsplash.com/license) 与 [API 使用条款](https://unsplash.com/developers) 约束。
- 这是一个非官方项目，与 Unsplash 没有隶属关系。
