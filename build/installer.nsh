!macro customCheckAppRunning
  # ---------------------------------------------------------------------------
  # 自定义「程序正在运行」的处理。
  #
  # 默认做法有两个毛病：
  #   1) 先温和结束进程，碰上旧版（Python 单文件程序）这种「母进程+子进程」的组合，
  #      有时会留下子进程继续占着文件，于是反复重试后报「无法关闭」；
  #   2) 提示是英文，看不懂该点什么。
  #
  # 这里改成：
  #   1) 新版程序自带 quit-support.txt 标记文件，带 --quit 启动就能让正在跑的实例
  #      自己关干净（用 Exec 异步调用，绝不阻塞安装程序）；
  #   2) 再按安装目录把残留进程（包括旧版留下的子进程）一并强制结束；
  #   3) 还关不掉就用中文告诉用户怎么手动处理。
  # ---------------------------------------------------------------------------
  yhAppTry:
    # 1) 新版程序：先把退出请求递给它（异步，不会卡住安装程序）
    IfFileExists "$INSTDIR\resources\quit-support.txt" 0 yhAppKill
      Exec '"$INSTDIR\${APP_EXECUTABLE_FILENAME}" --quit'
      Sleep 1500
    yhAppKill:
    # 2) 按安装目录找残留进程（包括旧版留下的子进程），一并强制结束
    nsExec::Exec `"$PowerShellPath" -NoProfile -NonInteractive -C "Get-CimInstance Win32_Process | ? {$$_.Path -and $$_.Path.StartsWith('$INSTDIR','CurrentCultureIgnoreCase')} | % { Stop-Process -Id $$_.ProcessId -Force -ErrorAction SilentlyContinue }; Start-Sleep -Milliseconds 1200; if (Get-CimInstance Win32_Process | ? {$$_.Path -and $$_.Path.StartsWith('$INSTDIR','CurrentCultureIgnoreCase')}) { exit 1 } else { exit 0 }"`
    Pop $R0
    StrCmp $R0 "0" yhAppDone
    # 3) 还关不掉（多半是提权运行、或程序正卡在弹窗上），用中文告诉用户怎么办
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "优题助手还在运行，没能自动关掉。$\r$\n请先把它关掉（任务管理器里结束「优题助手.exe」），再点「重试」继续安装。" /SD IDCANCEL IDRETRY yhAppTry
    Quit
  yhAppDone:
!macroend
