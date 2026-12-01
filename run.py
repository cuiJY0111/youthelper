#!/usr/bin/env python3
"""优题助手 一键启动。

    python3 run.py            启动网页界面
    python3 run.py --port 9000
    python3 run.py --cli whoami
"""
import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def main():
    ap = argparse.ArgumentParser(description="优题助手 启动器")
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--cli", help="直接执行某条 CLI 命令，如 whoami / homework / library")
    args = ap.parse_args()

    if sys.version_info < (3, 8):
        print("需要 Python 3.8 或更高版本，当前为", ".".join(map(str, sys.version_info[:3])))
        return 1

    if args.cli:
        from youthelper.cli import main as cli_main
        return cli_main(args.cli.split())

    from youthelper.webapp import serve
    serve(host=args.host, port=args.port, open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    sys.exit(main())
