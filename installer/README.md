# Windows 安装包

发布版提供两种 Windows 分发形式：

- `LuminaWallpaper-Setup-x.y.z.exe`：由 Inno Setup 生成的安装程序，按当前用户安装到 `%LOCALAPPDATA%\Programs\LuminaWallpaper`，不需要管理员权限，可选创建桌面快捷方式。
- `LuminaWallpaper-x.y.z-portable.zip`：解压后直接运行 `LuminaWallpaper\LuminaWallpaper.exe`。

安装包和便携包都由 GitHub Actions 在 Windows runner 上构建，并自动上传到对应的 GitHub Release。

## 自动构建

工作流：[`.github/workflows/release.yml`](../.github/workflows/release.yml)

### 发布新版本

1. 创建一个标签（例如 `v1.1.0`）并推送到 GitHub。
2. 基于该标签在 GitHub 上发布 Release。
3. `release: published` 事件会自动触发工作流：运行测试、构建 PyInstaller 目录、编译 Inno Setup 安装包，并上传：
   - `LuminaWallpaper-Setup-1.1.0.exe`
   - `LuminaWallpaper-1.1.0-portable.zip`
   - `SHA256SUMS.txt`

### 补传已有 Release（例如 v1.0.0）

旧的 Release 发布时工作流还不存在，需要手动触发一次：

1. 打开仓库的 **Actions → Build Windows release**。
2. 点击 **Run workflow**。
3. `tag` 填 `v1.0.0`，`source_ref` 填 `master`。
4. 运行完成后，资产会自动附加到 `v1.0.0` Release。

> `source_ref` 是本次编译使用的源码 ref。补传旧版本时，如果旧标签本身不包含本工作流，使用 `master`；发布新版本时不需要手动运行。

## 本地构建安装包

```powershell
# 1. 构建 PyInstaller 目录：dist\LuminaWallpaper\
powershell -ExecutionPolicy Bypass -File .\build.ps1

# 2. 安装 Inno Setup 6 后执行：
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  "/DMyAppVersion=1.0.0" `
  "installer\LuminaWallpaper.iss"

# 3. 产物
# dist\installer\LuminaWallpaper-Setup-1.0.0.exe
```

安装包未做代码签名，Windows SmartScreen 可能显示「未知发布者」。如果以后配置了代码签名证书，可以在 Inno Setup 的 `[Setup]` 段增加 `SignTool`，并在工作流中导入证书。

安装程序只写入当前用户目录和注册表卸载项，不请求管理员权限。应用数据（配置、日志、壁纸缓存）仍由应用自己保存在 `%LOCALAPPDATA%\LuminaWallpaper`，卸载安装包不会删除这些用户数据。

> 构建使用 Inno Setup。Inno Setup 6.7 起对商业用途有单独的许可要求；本项目是免费开源发布。如果以后要商业分发，请先确认 Inno Setup 的许可条款。
