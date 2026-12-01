#!/usr/bin/env bash
# ============================================================
#  优题助手 · 在 Linux/macOS 上交叉打包 Windows exe（wine + PyInstaller）
#
#  依赖： wine（wine64 + wine32）、python3
#  用法： bash build_exe.sh
# ============================================================
set -euo pipefail
cd "$(dirname "$0")"

WINEPREFIX="${WINEPREFIX:-$PWD/.wineprefix}"
export WINEPREFIX
PY_WIN="${PY_WIN:-C:\\Python311}"
WINE="${WINE:-wine}"

echo "=== 优题助手 · 交叉打包 Windows exe ==="
command -v "$WINE" >/dev/null || { echo "缺少 wine，请先安装 wine64 + wine32"; exit 1; }
[ -x "$WINEPREFIX/drive_c/Python311/python.exe" ] || {
  echo "wine 前缀里没有 Windows Python，请先在本机安装并指向 $PY_WIN"; exit 1; }

python3 research/make_icon.py || true

echo "--- PyInstaller ---"
"$WINE" "$WINEPREFIX/drive_c/Python311/python.exe" -m pip install --upgrade pip || true
"$WINE" "$WINEPREFIX/drive_c/Python311/python.exe" -m pip install pyinstaller

echo "--- 打包 ---"
"$WINE" "$WINEPREFIX/drive_c/Python311/python.exe" -m PyInstaller \
  --noconfirm --clean --onefile --windowed \
  --name "优题助手" \
  --add-data "youthelper/webui;youthelper/webui" \
  --icon "resources/icon.ico" \
  --hidden-import "youthelper.desktop" \
  --hidden-import "youthelper.engine" \
  --hidden-import "youthelper.webapp" \
  desktop.py

echo
echo "完成：dist/优题助手.exe"
