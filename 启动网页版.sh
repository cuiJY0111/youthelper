#!/usr/bin/env bash
cd "$(dirname "$0")"
echo "正在启动优题助手..."
exec python3 run.py "$@"
