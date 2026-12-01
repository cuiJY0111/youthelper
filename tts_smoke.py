# -*- coding: utf-8 -*-
"""打包冒烟测试：验证 exe 里的 edge-tts + miniaudio 真能合成出 16k 单声道 WAV。"""
import os, sys, wave, tempfile, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from youthelper import voice

print("[1] miniaudio_available =", voice.miniaudio_available())
print("[2] ffmpeg =", voice.ffmpeg_path())
print("[3] backends =", [(b.name, b.available()) for b in voice.BACKENDS])
edge = [b for b in voice.BACKENDS if b.name == "edge"]
if edge:
    print("[4] 默认音色 =", edge[0].detail())

tmp = tempfile.mkdtemp(prefix="yt-smoke-")
try:
    dst, eng = voice.synthesize(
        "This is a smoke test for the packaged voice engine.",
        workdir=tmp)
    with wave.open(dst, "rb") as w:
        print("[5] RESULT engine=%s ch=%d sw=%d rate=%d frames=%d dur=%.2fs" % (
            eng.name, w.getnchannels(), w.getsampwidth(),
            w.getframerate(), w.getnframes(),
            w.getnframes() / w.getframerate()))
        assert w.getframerate() == 16000 and w.getnchannels() == 1
        assert w.getsampwidth() == 2
    print("[6] SMOKE TEST PASSED")
except Exception as e:
    print("[6] SMOKE TEST FAILED:", type(e).__name__, str(e)[:400])
    traceback.print_exc()
    sys.exit(1)
