"""口语题自动作答：合成录音 → 官方语音评分 → 拿到分数。

流程（与官方 App 完全一致，只是把「真人录音」换成「TTS 录音」）：

    参考文本  →  TTS 引擎  →  16kHz 单声道 WAV
             →  POST /api/homework/v1/sound/score
             →  {"score":…, "sound_id":…, "sound_url":…}
             →  塞进 paper/record 载荷的 items[].sound
"""
import os
import tempfile

from .models import Info, Paper
from .voice import synthesize, wav_to_b64


class VoiceTask:
    """一道口语题的录音任务。"""

    def __init__(self, question, info, text, variants=None):
        self.question = question
        self.info = info
        self.text = text
        self.variants = variants or [text]
        self.score = None
        self.sound_id = ""
        self.sound_url = ""
        self.engine = ""
        self.error = ""

    @property
    def ok(self):
        return self.score is not None

    def to_sound(self):
        """转成提交载荷里的 sound 对象。"""
        if not self.ok:
            return {}
        return {"score": self.score, "sound_id": self.sound_id, "sound_url": self.sound_url}

    def summary(self):
        return {
            "info_id": self.info.info_id,
            "type": self.info.type_name,
            "core_type": self.info.core_type,
            "text": self.text,
            "score": self.score,
            "sound_id": self.sound_id,
            "engine": self.engine,
            "error": self.error,
        }


def collect_tasks(paper):
    """从试卷里挑出所有需要录音的题组，并准备要读的文本。"""
    tasks = []
    for q in paper.questions:
        for info in q.infos:
            if info.type not in (4, 5, 6, 7, 8, 9, 10):
                continue
            text = (info.speak_text or "").strip()
            if not text:
                continue
            variants = [text]
            # 回答/转述题有多个备选表述，逐个试可拿到更高分
            if info.type in (4, 5):
                refs = []
                for it in info.items:
                    refs.extend(it.references)
                seen = {text}
                for r in sorted(refs, key=len, reverse=True):
                    r = (r or "").strip()
                    if r and r not in seen:
                        seen.add(r)
                        variants.append(r)
            tasks.append(VoiceTask(q, info, text, variants[:3]))
    return tasks


def run_task(api, task, backend=None, voice=None, workdir=None, on_progress=None, cmd=None):
    """合成 → 评分 → 回填 task。返回 task。"""
    tmp = workdir or tempfile.mkdtemp(prefix="youthelper-voice-")
    os.makedirs(tmp, exist_ok=True)
    best = None

    for idx, variant in enumerate(task.variants):
        try:
            wav, eng = synthesize(variant, workdir=tmp, backend=backend, voice=voice, cmd=cmd)
            task.engine = f"{eng.name}"
        except Exception as e:
            task.error = str(e)
            break

        if on_progress:
            on_progress(task, f"合成第 {idx + 1}/{len(task.variants)} 段语音…")

        try:
            res = api.sound_score(wav_to_b64(wav), task.info.sound_parm)
        except Exception as e:
            task.error = f"语音评分失败：{e}"
            break

        score = res.get("score")
        if score is None:
            task.error = "语音评分接口未返回分数"
            break

        if best is None or (score or 0) > (best.get("score") or 0):
            best = {"score": score, "sound_id": res.get("sound_id", ""),
                    "sound_url": res.get("sound_url", "")}

        if idx + 1 < len(task.variants) and task.variants[idx + 1]:
            continue

    if best:
        task.score = best["score"]
        task.sound_id = best["sound_id"]
        task.sound_url = best["sound_url"]
        task.error = ""
    return task


def run_all(api, paper, backend=None, voice=None, on_progress=None, cmd=None):
    """完成整卷所有口语题的录音与评分。"""
    tasks = collect_tasks(paper)
    tmp = tempfile.mkdtemp(prefix="youthelper-voice-")
    done = []
    for t in tasks:
        if on_progress:
            on_progress(t, f"{t.info.type_name}：合成参考文本并评分…")
        done.append(run_task(api, t, backend=backend, voice=voice, workdir=tmp,
                              on_progress=on_progress, cmd=cmd))
    return done
