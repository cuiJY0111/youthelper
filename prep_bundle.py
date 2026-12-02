# -*- coding: utf-8 -*-
"""准备打包用的内置资源（语音模型 + ffmpeg）。

    python prep_bundle.py

做两件事：
  1. 把 ffmpeg 可执行文件放进 _bundle/bin/（从 imageio-ffmpeg 取，不用另外下载）
  2. 检查 _bundle/voices/ 里的语音模型齐不齐；缺了就从镜像下一个

打包时 _bundle 整个塞进 exe，用户拿到的就是自带语音功能的单文件程序。
"""
import os
import shutil
import sys
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
BUNDLE = os.path.join(ROOT, "_bundle")
VOICES = os.path.join(BUNDLE, "voices")
BIN = os.path.join(BUNDLE, "bin")

# 语音模型：英文 medium（音质够用，63MB）。huggingface.co 在国内常常连不上，
# 所以默认走 hf-mirror.com 这个镜像，地址一样只是换了域名。
MODEL_BASE = ("https://hf-mirror.com/rhasspy/piper-voices/resolve/main/"
              "en/en_US/lessac/medium/")
MODEL_FILES = ("en_US-lessac-medium.onnx.json", "en_US-lessac-medium.onnx")
UA = {"User-Agent": "Mozilla/5.0"}


def prep_ffmpeg():
    """把 ffmpeg 放进 _bundle/bin/。"""
    os.makedirs(BIN, exist_ok=True)
    dst = os.path.join(BIN, "ffmpeg.exe" if os.name == "nt" else "ffmpeg")
    if os.path.isfile(dst) and os.path.getsize(dst) > 1000000:
        print("ffmpeg 已就绪 (%.1f MB)" % (os.path.getsize(dst) / 1048576))
        return True
    try:
        import imageio_ffmpeg
    except ImportError:
        print("缺少 imageio-ffmpeg，请先执行：pip install imageio-ffmpeg")
        return False
    src = imageio_ffmpeg.get_ffmpeg_exe()
    shutil.copyfile(src, dst)
    print("ffmpeg 已就绪 (%.1f MB)" % (os.path.getsize(dst) / 1048576))
    return True


def fetch_model():
    """下载语音模型（断点续传）。"""
    os.makedirs(VOICES, exist_ok=True)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for fn in MODEL_FILES:
        dst = os.path.join(VOICES, fn)
        pos = os.path.getsize(dst) if os.path.exists(dst) else 0
        total = 0
        tries = 0
        while True:
            try:
                req = urllib.request.Request(MODEL_BASE + fn,
                                             headers=dict(UA, Range="bytes=%d-" % pos))
                with opener.open(req, timeout=90) as r:
                    cr = r.headers.get("Content-Range", "")
                    if total == 0 and "/" in cr:
                        total = int(cr.split("/")[-1])
                    while True:
                        chunk = r.read(1048576)
                        if not chunk:
                            break
                        with open(dst, "ab") as f:
                            f.write(chunk)
                        pos += len(chunk)
                        if pos % (10 * 1048576) < 1048576:
                            print("  %s %.0f/%.0f MB" % (fn, pos / 1048576, total / 1048576))
                if (total and pos >= total) or (not total and pos > 0):
                    break
            except Exception as e:
                tries += 1
                print("  重试 %d：%s" % (tries, e))
                if tries > 40:
                    raise
                time.sleep(3)
        print("  %s 完成 (%.1f MB)" % (fn, pos / 1048576))
    return True


def check_voices():
    """检查语音模型齐不齐，缺就下一个。"""
    if not os.path.isdir(VOICES) or not [f for f in os.listdir(VOICES) if f.endswith(".onnx")]:
        print("没有语音模型，正在下载（约 63MB，只需要一次）…")
        fetch_model()
    ok = True
    for fn in sorted(os.listdir(VOICES)):
        if not fn.endswith(".onnx"):
            continue
        p = os.path.join(VOICES, fn)
        cfg = p + ".json"
        if not os.path.isfile(cfg):
            print("  模型缺少配置文件：%s" % cfg)
            ok = False
        else:
            print("  语音模型：%s (%.1f MB)" % (fn, os.path.getsize(p) / 1048576))
    return ok



def prep_espeak():
    """把 piper 的 espeak-ng 数据拷到 _bundle/espeak-ng-data/。"""
    dst = os.path.join(BUNDLE, "espeak-ng-data")
    if os.path.isdir(dst) and os.listdir(dst):
        print("espeak-ng 数据已就绪")
        return True
    try:
        import piper.phonemize_espeak as pe
    except ImportError:
        print("缺少 piper-tts，请先执行：pip install piper-tts")
        return False
    src = str(pe.ESPEAK_DATA_DIR)
    if not os.path.isdir(src):
        print("找不到 espeak-ng 数据目录：%s" % src)
        return False
    if os.path.isdir(dst):
        shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    print("espeak-ng 数据已就绪")
    return True


if __name__ == '__main__':
    a = prep_ffmpeg()
    b = prep_espeak()
    c = check_voices()
    sys.exit(0 if (a and b and c) else 1)