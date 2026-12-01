@echo off
rem ============================================================
rem  优题助手 · 一键打包 Windows 单文件 exe
rem  用法：双击本文件，或在命令行执行 build_exe.bat
rem  需要：Windows + Python 3.8+ （https://www.python.org/downloads/）
rem ============================================================
setlocal
cd /d "%~dp0"

echo.
echo === 优题助手 · 打包 Windows 可执行文件 ===
echo.

rem --- 1. 检查 Python ---
python --version >nul 2>&1
if errorlevel 1 (
  echo [错误] 没有找到 python 命令。
  echo        请先安装 Python 3.8 以上版本，并在安装时勾选 "Add python.exe to PATH"。
  echo.
  pause
  exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [1/4] Python %PYVER%

rem --- 2. 准备 PyInstaller + TTS 依赖 ---
rem     edge-tts  = 音质最好的语音引擎（需联网）
rem     miniaudio = 纯 Python 音频解码，让 edge-tts 的 mp3 不依赖 ffmpeg
python -m pip install --upgrade pip >nul 2>&1
python -m pip install pyinstaller edge-tts miniaudio cffi >nul 2>&1
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
  echo [错误] PyInstaller 安装失败，请检查网络后重试。
  echo        也可以手动执行： pip install pyinstaller
  echo.
  pause
  exit /b 1
)
python -c "import edge_tts, miniaudio" 2>nul
if errorlevel 1 (
  echo [警告] edge-tts 或 miniaudio 未装好，exe 里的语音功能会退化到系统语音。
  echo        建议执行： pip install edge-tts miniaudio
)
echo [2/4] PyInstaller 就绪

rem --- 3. 生成图标（缺少 Pillow 时跳过） ---
python research\make_icon.py >nul 2>&1
if not exist resources\icon.ico (
  echo [3/4] 未生成图标（缺少 Pillow），将使用默认图标
) else (
  echo [3/4] 图标已就绪
)

rem --- 4. 打包 ---
echo [4/4] 开始打包（首次约 1-3 分钟）…
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "优题助手" ^
  --add-data "youthelper/webui;youthelper/webui" ^
  --icon "resources/icon.ico" ^
  --hidden-import "youthelper.desktop" ^
  --hidden-import "youthelper.engine" ^
  --hidden-import "youthelper.webapp" ^
  --hidden-import "edge_tts" ^
  --hidden-import "miniaudio" ^
  --hidden-import "_miniaudio" ^
  --hidden-import "_cffi_backend" ^
  --collect-all "edge_tts" ^
  --collect-all "miniaudio" ^
  --collect-all "cffi" ^
  --collect-all "certifi" ^
  desktop.py
if errorlevel 1 (
  echo.
  echo [错误] 打包失败，请把上面的报错信息发出来。
  pause
  exit /b 1
)

echo.
echo ============================================================
echo  打包完成：dist\优题助手.exe
echo  双击即可运行，无需安装 Python。
echo  口令与配置保存在 %%USERPROFILE%%\.youthelper\config.json
echo ============================================================
echo.
start "" "dist"
pause
