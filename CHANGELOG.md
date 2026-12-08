# Changelog

## 1.1.0 — 2026-12-08

### 修复

- 修复 XFCE 下 `xfconf-query -l` 的输出被丢弃，导致始终找不到壁纸属性的问题。
- 修复多风格搜索在切换关键词后沿用旧分页、错误跳过第一页的问题；每个关键词都从第 1 页开始。
- 修复壁纸设置或下载上报失败后，本次生成的 JPG 与元数据留在缓存中、反复失败会超过缓存上限的问题。
- 图片 CDN 请求改用不携带 Authorization 的独立 Session；带 Access Key 的请求只允许发往 `api.unsplash.com`。
- Linux 单实例启动增加文件锁，消除并发启动时“探测、删除 socket、监听”的竞态。
- 修复发布包版本与源码不一致的问题：应用版本、Windows 安装包、Linux 包和 Release 标签统一为 `1.1.0`。

### Linux 与打包

- 增加 GNOME、Cinnamon、MATE、XFCE、KDE、Sway、Hyprland 和常见 X11 桌面的壁纸后端。
- 增加 Linux 显示器物理分辨率探测、XDG 数据目录和 `~/.config/autostart` 开机启动。
- GitHub Actions 增加 x86_64 / aarch64 的 `.deb` 和 `.rpm` 构建与发布。
- 发布工作流只从 Release 对应的 tag 构建，并校验应用版本；默认禁止覆盖已有发布资产。

## 1.0.0

- 首个公开版本。
