#!/usr/bin/env bash
# 在 Linux 上构建免安装目录（PyInstaller onedir）和 tar.gz。
set -euo pipefail

cd "$(dirname "$0")"

PYTHON="${PYTHON:-python3}"
VENV="${VENV:-.venv-linux}"

if [ ! -x "$VENV/bin/python" ]; then
    "$PYTHON" -m venv "$VENV"
fi

# shellcheck source=/dev/null
. "$VENV/bin/activate"

python -m pip install --upgrade pip
python -m pip install -r requirements-dev.txt

# 图标资源已经随仓库提交；这里只需打包应用本身。
python -m pytest -q
python -m PyInstaller --noconfirm --clean LuminaWallpaper.spec

ARCH="$(uname -m)"
ARCHIVE="$PWD/dist/LuminaWallpaper-linux-${ARCH}.tar.gz"
tar -C "$PWD/dist" -czf "$ARCHIVE" LuminaWallpaper

printf '\n构建完成：\n'
printf '  目录：dist/LuminaWallpaper/\n'
printf '  压缩包：%s\n' "$ARCHIVE"
printf '运行：dist/LuminaWallpaper/LuminaWallpaper\n'
