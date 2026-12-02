#!/usr/bin/env python3
"""优题助手 桌面版入口。

打包成 Windows 单文件 exe 时以本文件为入口：

    pyinstaller --noconfirm --clean --onefile --windowed \
        --name 优题助手 --add-data "youthelper/webui;youthelper/webui" desktop.py

双击 exe 即启动本地服务并自动打开浏览器；已在运行时会直接唤起浏览器。

    优题助手.exe --selftest    只跑一遍自检（弹窗看结果），不开服务
"""
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _parse_args(argv):
    opts = {"host": "127.0.0.1", "port": None, "browser": True, "token": None,
            "selftest": False}
    i = 0
    while i < len(argv):
        a = argv[i]
        if a in ("--no-browser", "--nobrowser"):
            opts["browser"] = False
        elif a == "--port" and i + 1 < len(argv):
            try:
                opts["port"] = int(argv[i + 1])
            except ValueError:
                pass
            i += 1
        elif a == "--host" and i + 1 < len(argv):
            opts["host"] = argv[i + 1]
            i += 1
        elif a == "--token" and i + 1 < len(argv):
            opts["token"] = argv[i + 1]
            i += 1
        elif a == "--selftest":
            opts["selftest"] = True
        elif a in ("--help", "-h"):
            print(__doc__)
            raise SystemExit(0)
        i += 1
    return opts


def main():
    from youthelper.desktop import launch, log, show_error

    opts = _parse_args(sys.argv[1:])
    log(f"启动参数 {opts}")
    if opts.get("selftest"):
        from youthelper.desktop import run_selftest

        return run_selftest()
    return launch(host=opts["host"], port=opts["port"], open_browser=opts["browser"],
                  token=opts.get("token"))


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        tb = traceback.format_exc()
        try:
            from youthelper.desktop import show_error
            show_error("优题助手无法启动", tb[-1500:])
        except Exception:
            print(tb, file=sys.stderr)
        sys.exit(1)
