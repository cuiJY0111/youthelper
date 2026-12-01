"""把 resources/*.b64 还原成真正的图标文件。

    python resources/restore_icons.py

图标是二进制，仓库里存的是 base64 文本；打完 exe 前先跑一次这个脚本。
"""
import base64
import os

HERE = os.path.dirname(os.path.abspath(__file__))

for name in ("icon.ico", "icon.png"):
    src = os.path.join(HERE, name + ".b64")
    if not os.path.isfile(src):
        continue
    with open(src, "r", encoding="ascii") as f:
        data = base64.b64decode(f.read())
    with open(os.path.join(HERE, name), "wb") as f:
        f.write(data)
    print("restored", name, len(data), "bytes")
