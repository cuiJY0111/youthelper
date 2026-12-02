"""语音合成（TTS）与录音格式化。

优题网的口语题必须上传真实音频、由讯飞语音引擎打分，接口是：

    POST /api/homework/v1/sound/score
    {"audio": "<base64 wav>", "sound_parm": {...}}
    → {"score": 8.6, "sound_id": "...", "sound_url": "http://..."}

本模块负责把「参考文本」变成一段服务端能打分的录音：

    参考文本 → TTS 引擎 → 音频 → 16kHz 单声道 WAV → base64

引擎按可用性自动检测，顺序：

    1. edge-tts   —— 免费无 key，需联网，音质最好
    2. piper      —— 本地离线，语音模型已随程序一起打包，开箱即用
    3. 系统 TTS    —— Windows 用 System.Speech（零安装），macOS 用 `say`

合成时首选引擎如果失败（断网、被墙等），会自动换一个引擎重试，
所以口语题不会因为某个引擎临时抽风就整份交不了。

音频转 16k 单声道 WAV 有三级兜底：

    ffmpeg（已随程序打包）→ 纯 Python 重采样（WAV 源）→ miniaudio 解码（mp3 等压缩源）
"""
import base64
import os
import shutil
import subprocess
import sys
import tempfile
import wave

try:                                    # Python 3.11 起仍是标准库，3.13 起弃用
    import audioop
except ImportError:                     # pragma: no cover
    audioop = None


TARGET_RATE = 16000                     # 服务端评测采样率（sound_parm_zhiyan.sampleRate）


# --------------------------------------------------------------------- 工具
_IS_WIN = os.name == "nt"


def _log(msg):
    """写日志到桌面版的日志文件；失败不影响主流程。"""
    try:
        from .desktop import log
        log(msg)
    except Exception:
        pass


def _run(cmd, **kw):
    """执行外部命令（TTS 引擎 / ffmpeg / 自定义命令）。

    Windows 上必须加 CREATE_NO_WINDOW + SW_HIDE：打包成 --windowed 的无窗口
    exe 后父进程没有控制台，直接 spawn 控制台程序（powershell / cmd / ffmpeg）
    会让系统临时开一个黑框闪一下。这里是全程序唯一的子进程入口，统一处理。
    """
    if _IS_WIN:
        kw.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0            # SW_HIDE
        kw.setdefault("startupinfo", si)
    _log(f"[voice] 执行外部命令：{cmd}")
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def _assets(*parts):
    """内置资源目录。

    打包成 exe 后资源在 PyInstaller 的临时解压目录（sys._MEIPASS）里；
    源码运行时在项目下的 _bundle 目录里。两边结构一致：

        _bundle/voices/*.onnx    语音模型
        _bundle/bin/ffmpeg.exe   音频转换工具
    """
    if getattr(sys, "frozen", False):
        base = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(sys.executable)),
                            "assets")
    else:
        base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                            "_bundle")
    return os.path.join(base, *parts)


def ffmpeg_path():
    """ffmpeg 路径：先用随程序打包的那份，再用系统里装的。"""
    name = "ffmpeg.exe" if _IS_WIN else "ffmpeg"
    bundled = _assets("bin", name)
    if os.path.isfile(bundled):
        return bundled
    return shutil.which("ffmpeg")


def miniaudio_available():
    """miniaudio 是否可用（纯 Python 音频解码兜底；装上就不需要 ffmpeg）。"""
    try:
        import miniaudio  # noqa: F401
        return True
    except Exception:
        return False


def _decode_via_miniaudio(src, dst):
    """用 miniaudio 把 mp3 等压缩音频转成 16kHz 单声道 WAV。

    edge-tts 输出的是 MP3，过去没有 ffmpeg 就只能报错；miniaudio 自带 libmpg123，
    可以纯 Python 解码，而且 decode_file 能直接指定采样率与声道，省掉自己重采样。
    不可用或解码失败时返回 None，由调用方决定下一步。
    """
    try:
        import miniaudio
    except Exception:
        return None
    try:
        d = miniaudio.decode_file(src,
                                  output_format=miniaudio.SampleFormat.SIGNED16,
                                  nchannels=1,
                                  sample_rate=TARGET_RATE)
        pcm = d.samples.tobytes()
    except Exception:
        return None
    if not pcm:
        return None
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TARGET_RATE)
        w.writeframes(pcm)
    return dst


def to_wav16k(src, dst):
    """把任意音频转成 16kHz 单声道 WAV（服务端要求）。

    三级兜底：ffmpeg → 纯 Python 重采样（WAV 源）→ miniaudio 解码（mp3 等压缩源）。
    """
    ff = ffmpeg_path()
    if ff:
        r = _run([ff, "-y", "-v", "error", "-i", src,
                  "-ac", "1", "-ar", str(TARGET_RATE), "-acodec", "pcm_s16le", dst])
        if r.returncode == 0 and os.path.isfile(dst) and os.path.getsize(dst) > 44:
            return dst
        raise RuntimeError(f"ffmpeg 转换失败：{r.stderr.strip()[:200]}")

    if src.lower().endswith(".wav"):
        return _resample_wav_py(src, dst)

    out = _decode_via_miniaudio(src, dst)
    if out:
        return out

    raise RuntimeError(
        "需要 ffmpeg 或 miniaudio 才能把音频转成评测所需的 WAV。\n"
        "  · pip install miniaudio    （纯 Python，装上就够用）\n"
        "  · Windows: winget install ffmpeg    macOS: brew install ffmpeg")


def _resample_wav_py(src, dst):
    """纯 Python WAV → 16k 单声道（WAV 源且无 ffmpeg 时的兜底）。"""
    if audioop is None:
        raise RuntimeError("当前 Python 无 audioop 模块，无法重采样，请安装 ffmpeg")
    with wave.open(src, "rb") as w:
        nch, sw, fr, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if sw != 2:
        raise RuntimeError(f"仅支持 16bit WAV（当前 {sw * 8}bit），请安装 ffmpeg")
    if nch == 2:
        raw = audioop.tomono(raw, sw, 0.5, 0.5)
    if fr != TARGET_RATE:
        raw, _ = audioop.ratecv(raw, sw, 1, fr, TARGET_RATE, None)
    with wave.open(dst, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(TARGET_RATE)
        w.writeframes(raw)
    return dst


def wav_to_b64(path):
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode()


# --------------------------------------------------------------------- 引擎
class TTSBackend:
    name = "base"
    label = "基础引擎"
    hint = ""

    def available(self):
        return False

    def detail(self):
        return ""

    def synth(self, text, workdir):
        """返回音频文件路径。"""
        raise NotImplementedError


class EdgeTTSBackend(TTSBackend):
    name = "edge"
    label = "edge-tts（微软 Edge 语音，需联网）"
    hint = "pip install edge-tts"

    # 默认音色：2026-11 实测，同一份公开卷朗读短文 8.8/9.0
    # （en-US-AriaNeural 8.7、en-GB-SoniaNeural 8.8、en-US-BrianNeural 8.8）
    def __init__(self, voice="en-US-BrianNeural"):
        self.voice = voice

    def available(self):
        try:
            import edge_tts  # noqa: F401
            return True
        except Exception:
            return False

    def detail(self):
        return f"voice={self.voice}"

    def synth(self, text, workdir):
        import asyncio

        import edge_tts

        out = os.path.join(workdir, "tts_edge.mp3")

        async def run():
            comm = edge_tts.Communicate(text, self.voice)
            await comm.save(out)

        # 微软的语音服务有时连不上（断网 / 被墙），别让它把整个流程卡死
        try:
            asyncio.run(asyncio.wait_for(run(), timeout=40))
        except asyncio.TimeoutError:
            raise RuntimeError("在线语音合成超时（网络不通）")
        if not os.path.isfile(out) or os.path.getsize(out) < 1024:
            raise RuntimeError("edge-tts 未产出有效音频")
        return out


class PiperBackend(TTSBackend):
    name = "piper"
    label = "piper（本地离线，需语音模型）"
    hint = "pip install piper-tts，并下载 en_US-lessac-medium 模型到 ~/.local/share/piper"

    def __init__(self, model=None):
        self.model = model or self._find_model()

    @staticmethod
    def _find_model():
        """找语音模型：先找随程序打包的那份，再找用户自己下载的。"""
        for folder in (_assets("voices"),
                       os.environ.get("PIPER_VOICES") or
                       os.path.expanduser("~/.local/share/piper")):
            if not folder or not os.path.isdir(folder):
                continue
            names = sorted(os.listdir(folder))
            for pref in ("en_", ""):
                for fn in names:
                    if fn.endswith(".onnx") and fn.startswith(pref):
                        return os.path.join(folder, fn)
        return None

    def available(self):
        if not self.model:
            return False
        try:
            import piper  # noqa: F401
            return True
        except Exception:
            return shutil.which("piper") is not None

    def detail(self):
        return os.path.basename(self.model) if self.model else "未找到 en_* 模型"

    def synth(self, text, workdir):
        out = os.path.join(workdir, "tts_piper.wav")
        exe = shutil.which("piper")
        if exe:
            r = _run([exe, "-m", self.model, "-f", out], input=text + "\n")
            if r.returncode != 0:
                raise RuntimeError(f"piper 失败：{r.stderr.strip()[:200]}")
        else:
            self._synth_python(text, out)
        if not os.path.isfile(out) or os.path.getsize(out) < 1024:
            raise RuntimeError("piper 未产出有效音频")
        return out

    def _synth_python(self, text, out):
        """用 piper 的 Python 接口合成（打包成 exe 后走这条路）。"""
        from piper import PiperVoice

        voice = PiperVoice.load(self.model)
        # 不同版本接口不一样：新版 synthesize_wav(text, wave 对象)，旧版 synthesize(text, wave 对象)
        fn = getattr(voice, "synthesize_wav", None)
        if fn is None:
            fn = voice.synthesize
        try:
            fn(text, out)                      # 有些版本直接收路径
        except (TypeError, AttributeError, ValueError):
            with wave.open(out, "wb") as wf:
                fn(text, wf)


class SystemTTSBackend(TTSBackend):
    """零安装的系统语音合成：Windows PowerShell / macOS say / Linux espeak。"""
    name = "system"
    label = "系统语音（零安装，音质一般）"
    hint = "Windows 自带 SAPI；macOS 自带 say；Linux 需 espeak-ng"

    def available(self):
        if sys.platform.startswith("win"):
            return True
        if sys.platform == "darwin" and shutil.which("say"):
            return True
        if shutil.which("espeak-ng"):
            return True
        if shutil.which("espeak"):
            return True
        return False

    def detail(self):
        if sys.platform.startswith("win"):
            return "Windows SAPI（System.Speech）"
        if sys.platform == "darwin":
            return "macOS say"
        if shutil.which("espeak-ng"):
            return "espeak-ng"
        return "espeak"

    def synth(self, text, workdir):
        if sys.platform.startswith("win"):
            out = os.path.join(workdir, "tts_sys.wav")
            ps = (
                "$ErrorActionPreference='Stop';"
                "Add-Type -AssemblyName System.Speech;"
                "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
                f"$s.SetOutputToWaveFile('{out}');"
                f"$s.Speak([System.Text.Encoding]::UTF8.GetString("
                f"[System.Convert]::FromBase64String('{base64.b64encode(text.encode('utf-8')).decode()}')));"
                "$s.Dispose()"
            )
            r = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps])
            if not os.path.isfile(out) or os.path.getsize(out) < 1024:
                raise RuntimeError(f"系统 TTS 失败：{r.stderr.strip()[:200]}")
            return out

        if sys.platform == "darwin" and shutil.which("say"):
            out = os.path.join(workdir, "tts_sys.aiff")
            r = _run(["say", "-v", "Samantha", "-o", out, "--data-format=LEI16@16000", text])
            if r.returncode != 0:
                raise RuntimeError(f"say 失败：{r.stderr.strip()[:200]}")
            return out

        exe = shutil.which("espeak-ng") or shutil.which("espeak")
        out = os.path.join(workdir, "tts_sys.wav")
        r = _run([exe, "-v", "en-us", "-s", "150", "-w", out, text])
        if r.returncode != 0:
            raise RuntimeError(f"espeak 失败：{r.stderr.strip()[:200]}")
        return out


class CmdBackend(TTSBackend):
    """自定义命令引擎：把文本与输出路径交给用户自己的 TTS 命令。

    占位符：{text_file} 文本文件、{out} 输出音频路径、{text} 文本本身（不适合含引号的文本）。
    例：--tts-cmd "edge-tts -v en-US-AriaNeural --text {text_file} --write-media {out}"
    """
    name = "cmd"
    label = "自定义命令"
    hint = "用 --tts-cmd 指定你自己的 TTS 命令"

    def __init__(self, cmd=None):
        self.cmd = cmd

    def available(self):
        return bool(self.cmd)

    def detail(self):
        return self.cmd or "未指定"

    def synth(self, text, workdir):
        if not self.cmd:
            raise RuntimeError("未指定自定义 TTS 命令")
        txt = os.path.join(workdir, "tts_cmd.txt")
        out = os.path.join(workdir, "tts_cmd.out")
        with open(txt, "w", encoding="utf-8") as f:
            f.write(text)
        cmd = self.cmd.replace("{text_file}", txt).replace("{out}", out)
        cmd = cmd.replace("{text}", text.replace("'", ""))
        r = _run(cmd, shell=True)
        if not os.path.isfile(out) or os.path.getsize(out) < 1024:
            raise RuntimeError(f"自定义 TTS 命令未产出有效音频：{r.stderr.strip()[:160]}")
        return out


BACKENDS = [EdgeTTSBackend(), PiperBackend(), SystemTTSBackend()]


def detect_backends(extra_cmd=None):
    """返回所有可用引擎。extra_cmd 非空时把自定义命令引擎也纳入。"""
    out = [b for b in BACKENDS if b.available()]
    if extra_cmd:
        out.insert(0, CmdBackend(extra_cmd))
    return out


def get_backend(name=None, cmd=None):
    """按名称取引擎；name 为空则自动检测优先级最高的可用引擎。"""
    if name == "cmd":
        b = CmdBackend(cmd)
        if not b.available():
            raise RuntimeError("自定义 TTS 命令为空")
        return b
    if name:
        for b in BACKENDS:
            if b.name == name:
                if not b.available():
                    raise RuntimeError(f"引擎 {name} 不可用：{b.hint}")
                return b
        raise RuntimeError(f"未知 TTS 引擎：{name}")

    avail = detect_backends()
    if not avail:
        raise RuntimeError(
            "本机没有可用的 TTS 引擎。任选一种安装：\n"
            "  · pip install edge-tts        （免费、需联网、音质最好）\n"
            "  · pip install piper-tts       （本地离线，需另下语音模型）\n"
            "  · Windows/macOS 自带系统语音（零安装，音质一般）")
    return avail[0]


def install_hint():
    return "\n".join(f"  · {b.label}：{b.hint}" for b in BACKENDS)


# --------------------------------------------------------------------- 对外
def synthesize(text, workdir=None, backend=None, voice=None, cmd=None):
    """把文本合成为评测用 WAV，返回 (路径, 引擎)。

    backend: 指定引擎名；None = 自动检测。
    voice:   覆盖引擎默认音色（仅 edge-tts 生效）。
    cmd:     自定义命令模板（backend="cmd" 时使用）。

    首选引擎失败时会自动换下一个可用的引擎重试，全部失败才报错 ——
    口语题不能因为某个引擎临时抽风就整份交不了。
    """
    if not text or not text.strip():
        raise RuntimeError("待合成文本为空")
    tmp = workdir or tempfile.mkdtemp(prefix="youthelper-tts-")
    os.makedirs(tmp, exist_ok=True)

    first = get_backend(backend, cmd)
    order = [first]
    for b in detect_backends():
        if b.name != first.name:
            order.append(b)

    dst = os.path.join(tmp, "tts_16k.wav")
    last = None
    for eng in order:
        try:
            if voice and isinstance(eng, EdgeTTSBackend):
                eng.voice = voice
            src = eng.synth(text.strip(), tmp)
            to_wav16k(src, dst)
            if eng is not first:
                _log(f"[voice] {first.label} 失败，已改用 {eng.label}")
            return dst, eng
        except Exception as e:
            last = e
            _log(f"[voice] {eng.label} 失败：{e}")
    raise RuntimeError("所有语音引擎都没能合成成功：%s" % (last,))
