# 优题助手 · 安装开机自动启动（当前用户）
#
#   powershell -ExecutionPolicy Bypass -File deploy\安装开机自启.ps1
#
# 做三件事：把 exe 装到固定位置、在「启动」文件夹放快捷方式、以后开机自动起服务（不弹浏览器）。
# 只监听本机（127.0.0.1）：同一局域网里的其他电脑访问不到，账号只在这台电脑上用。
# 取消自启：删掉启动文件夹里那个「优题助手」快捷方式即可。
$ErrorActionPreference = 'Stop'

$src = Join-Path (Split-Path -Parent $PSScriptRoot) 'dist\优题助手.exe'
if (-not (Test-Path -LiteralPath $src)) {
    Write-Error "找不到 $src，请先打包（build_exe.bat）"
    exit 1
}

$install = Join-Path $env:LOCALAPPDATA 'Programs\优题助手'
New-Item -ItemType Directory -Force -Path $install | Out-Null
Copy-Item -LiteralPath $src -Destination (Join-Path $install '优题助手.exe') -Force

$startup = [Environment]::GetFolderPath('Startup')
$sh = New-Object -ComObject WScript.Shell
$lnkPath = Join-Path $startup '优题助手.lnk'
$lnk = $sh.CreateShortcut($lnkPath)
$lnk.TargetPath = Join-Path $install '优题助手.exe'
$lnk.Arguments = '--no-browser --host 127.0.0.1'
$lnk.WorkingDirectory = $install
$lnk.Description = '优题助手 · 开机自动启动本机服务'
$lnk.Save()

Write-Host "已安装：$install\优题助手.exe"
Write-Host "开机自启：$lnkPath"
Write-Host '取消自启：删掉上面那个快捷方式即可。'