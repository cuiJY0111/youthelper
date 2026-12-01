#!/bin/sh
# 优题助手 · Linux 一键部署（NAS / 小主机 / 云服务器通用）
#
#   sudo sh install.sh
#
# 做三件事：装依赖、拷程序、注册 systemd 自启。
set -e

APP_DIR=/opt/youthelper
DATA_DIR=/var/lib/youthelper
USER_NAME=youthelper

echo '==> 检查 python3'
command -v python3 >/dev/null || { echo '需要 python3，先装一下'; exit 1; }
python3 - <<'PY'
import sys
sys.exit(0 if sys.version_info >= (3, 8) else 1)
PY

echo '==> 创建用户与目录'
id -u $USER_NAME >/dev/null 2>&1 || useradd --system --home $DATA_DIR --shell /usr/sbin/nologin $USER_NAME
mkdir -p $APP_DIR $DATA_DIR
chown -R $USER_NAME:$USER_NAME $DATA_DIR

echo '==> 拷贝程序（在本脚本所在目录的上一级）'
SRC=$(cd "$(dirname "$0")/.." && pwd)
cp -r $SRC/youthelper $SRC/run.py $APP_DIR/
chown -R $USER_NAME:$USER_NAME $APP_DIR

echo '==> 安装依赖（口语题合成录音用）'
python3 -m pip install --break-system-packages edge-tts 2>/dev/null || python3 -m pip install edge-tts || true

echo '==> 注册 systemd 服务'
cp "$(dirname "$0")/youthelper.service" /etc/systemd/system/youthelper.service
systemctl daemon-reload
systemctl enable youthelper
echo '编辑 /etc/systemd/system/youthelper.service 填好口令和访问令牌后执行：'
echo '  systemctl restart youthelper'
echo '查看日志： journalctl -u youthelper -f'