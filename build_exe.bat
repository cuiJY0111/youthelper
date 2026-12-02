@echo off
rem ============================================================
rem  优题助手 · 一键打包 Windows 单文件 exe
rem  用法：双击本文件，或在命令行执行 build_exe.bat
rem  需要：Windows + Python 3.9+ （https://www.python.org/downloads/）
rem ============================================================
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo.
echo === 优题助手 · 打包 Windows 可执行文件 ===
echo.

rem --- 1. 检查 Python ---
python --version >nul 2>&1
if errorlevel 1 (
    echo [错误] 没有找到 python 命令。
    echo        请先安装 Python 3.9 以上版本，并在安装时勾选 "Add python.exe to PATH"。
    echo.
    pause
    exit /b 1
)
for /f "tokens=2" %%v in ('python --version 2^>^1') do set PYVER=%%v
echo [1/5] Python %PYVER%

rem --- 2. 准备 PyInstaller + 语音依赖 ---
rem     edge-tts       音质最好的语音引擎（需联网）
rem     piper-tts      离线语音引擎（语音模型一并打包进 exe）
rem     miniaudio      纯 Python 音频解码
rem     imageio-ffmpeg 提供随程序打包的 ffmpeg
python -m pip install --upgrade pip >nul 2>&1
python -m pip install pyinstaller edge-tts miniaudio cffi piper-tts onnxruntime imageio-ffmpeg >nul 2>&1
python -c "import PyInstaller" 2>nul
if errorlevel 1 (
    echo [错误] PyInstaller 安装失败，请检查网络后重试。
    echo.
    pause
    exit /b 1
)
python -c "import edge_tts, miniaudio, piper" 2>nul
if errorlevel 1 (
    echo [警告] 语音依赖没装全，exe 里的语音功能会退化。
)
echo [2/5] 依赖就绪

rem --- 3. 准备图标 ---
python research\make_icon.py >nul 2>&1
if not exist resources\icon.ico (
    echo [3/5] 未生成图标（缺少 Pillow），将使用默认图标
) else (
    echo [3/5] 图标已就绪
)

rem --- 4. 准备内置资源（语音模型 + ffmpeg）---
echo [4/5] 准备语音模型与 ffmpeg…
python prep_bundle.py
if errorlevel 1 (
    echo.
    echo [错误] 内置资源没准备好（语音模型或 ffmpeg 缺失）。
    echo.
    pause
    exit /b 1
)

rem --- 5. 前端语法自检（有 node 就查，没有就跳过）---
node --check "youthelper\webui\app.js" >nul 2>&1
if errorlevel 1 (
    echo [错误] app.js 有语法错误，打包出来界面会白屏。
    node --check "youthelper\webui\app.js"
    pause
    exit /b 1
)

rem --- 6. 打包 ---
echo [5/5] 开始打包（约 2-5 分钟；exe 会比较大，因为内置了语音模型）…
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "优题助手" ^
  --add-data "youthelper/webui;youthelper/webui" ^
  --add-data "_bundle/voices;assets/voices" ^
  --add-data "_bundle/bin;assets/bin" ^
  --add-data "_bundle/espeak-ng-data;piper/espeak-ng-data" ^
  --icon "resources/icon.ico" ^
  --hidden-import "youthelper.desktop" ^
  --hidden-import "youthelper.engine" ^
  --hidden-import "youthelper.webapp" ^
  --hidden-import "edge_tts" ^
  --hidden-import "miniaudio" ^
  --hidden-import "_miniaudio" ^
  --hidden-import "_cffi_backend" ^
  --hidden-import "piper" ^
  --hidden-import "piper.voice" ^
  --hidden-import "piper.phonemize_espeak" ^
  --hidden-import "piper.config" ^
  --hidden-import "piper.const" ^
  --hidden-import "piper.phoneme_ids" ^
  --hidden-import "piper.espeakbridge" ^
  --hidden-import "piper.tashkeel" ^
  --hidden-import "onnxruntime" ^
  --hidden-import "onnxruntime.capi" ^
  --collect-all "edge_tts" ^
  --collect-all "miniaudio" ^
  --collect-all "cffi" ^
  --collect-all "certifi" ^
  --collect-binaries "piper" ^
  --collect-binaries "onnxruntime" ^
  --exclude-module torch --exclude-module torchaudio --exclude-module tensorboard ^
  --exclude-module lightning --exclude-module onnx --exclude-module librosa --exclude-module pandas ^
  --exclude-module piper.train --exclude-module piper.hebrew --exclude-module piper.phonemize_hebrew ^
  --exclude-module piper.phonemize_chinese --exclude-module piper.phonemize_japanese ^
  --exclude-module piper.phonemize_thai --exclude-module piper.g2pw_onnx ^
  --exclude-module piper.patch_voice_with_alignment --exclude-module piper.download_voices ^
  --exclude-module piper.audio_playback --exclude-module piper.http_server ^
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
echo  双击即可运行：不用装 Python，也不用另外装语音相关的东西。
echo  口令与配置保存在 %%USERPROFILE%%\.youthelper\config.json
echo ============================================================
echo.
start "" "dist"
pause