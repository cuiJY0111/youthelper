# -*- coding: utf-8 -*-
"""打包成 zip。

关键点：给每个条目置 UTF-8 标志位（flag_bits |= 0x800）。
Python 的 zipfile 写中文名时会正确置位，而很多工具（包括某些版本的
PowerShell Expand-Archive）不加这个标志位 —— 结果就是 Windows 上
解压出来全是乱码，带 ? 的文件名还会直接报「路径中具有非法字符」。

    python pack_zip.py [输出路径]
"""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))
DEFAULT_OUT = os.path.join(os.path.dirname(ROOT), "优题助手_v1.8.0.zip")
OUT = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_OUT

# _bundle 里是语音模型（63MB）和 ffmpeg，只在打包时用，不进源码包
EXCLUDE_DIRS = {"build", "build_smoke", "dist", "__pycache__", ".git", ".idea",
                 "_bundle"}
EXCLUDE_EXT = {".pyc", ".pyo", ".log"}


def collect():
    items = []
    for base, dirs, names in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in EXCLUDE_DIRS]
        for n in sorted(names):
            if os.path.splitext(n)[1].lower() in EXCLUDE_EXT:
                continue
            p = os.path.join(base, n)
            rel = os.path.relpath(p, ROOT).replace("\\", "/")
            items.append((rel, p))
    return sorted(items)


def main():
    files = collect()
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel, p in files:
            zi = zipfile.ZipInfo(rel, date_time=(2026, 11, 30, 18, 0, 0))
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.flag_bits |= 0x800          # ← 文件名按 UTF-8 解释
            zi.external_attr = 0o644 << 16
            with open(p, "rb") as f:
                z.writestr(zi, f.read())
    # 复核：解出来的名字必须是可读中文
    with zipfile.ZipFile(OUT) as z:
        bad = [i.filename for i in z.infolist()
               if not i.filename.isascii() and not i.flag_bits & 0x800]
    print("已打包 %d 个文件 -> %s (%.2f MB)" % (len(files), OUT, os.path.getsize(OUT) / 1048576))
    print("UTF-8 标志位缺失条目:", len(bad))
    if bad:
        print("  警告:", bad[:5])
    return 0


if __name__ == "__main__":
    sys.exit(main())
