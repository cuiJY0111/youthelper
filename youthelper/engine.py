"""高层求解流程：取卷 → 生成作答方案 →（可选）合成语音并评分 → 提交 → 复查 → 取分。

CLI 与网页界面都调用这里，保证两边行为一致。
"""
from .api import APIError, load_paper
from .models import parse_paper
from .solver import MODE_RECORD, SolvePlan
from .voice_solver import collect_tasks, run_task


class SolveResult:
    def __init__(self):
        self.paper = None
        self.plan = None
        self.voice_tasks = []
        self.submitted = 0
        self.report = None
        self.errors = []
        self.engine = ""
        self.notes = []
        self.records_detail = []   # 每个题组的提交结果
        self.verified = {"checked": False, "done": 0, "total": 0, "note": ""}
        self.report_error = ""
        self.report_body = {}
        self.homework_check = {"ok": True, "checked": False, "message": ""}

    def summary(self):
        s = self.plan.summary() if self.plan else {}
        s.update({
            "submitted": self.submitted,
            "voice_done": len([t for t in self.voice_tasks if t.ok]),
            "voice_total": len(self.voice_tasks),
            "engine": self.engine,
        })
        return s


def check_homework(api, homework_id, paper_id):
    """校验「这份作业关联的试卷」与「当前要提交的试卷」是否一致。

    服务端对 paper/record 一律返回 code=200 且没有回执，作业关联错了也不会报错，
    只会静默丢分 —— 所以提交前必须自己核对。
    """
    out = {"ok": True, "checked": False, "message": ""}
    try:
        info = api.homework_info(homework_id)
    except APIError as e:
        out["message"] = f"未能校验作业归属（{e}）"
        return out
    out["checked"] = True
    hp = info.get("paper_id") or (info.get("paper") or {}).get("paper_id")
    if not hp:
        return out
    try:
        same = int(hp) == int(paper_id)
    except (TypeError, ValueError):
        same = str(hp) == str(paper_id)
    if not same:
        out["ok"] = False
        out["message"] = (f"作业 homework_id={homework_id} 关联的是试卷 paper_id={hp}，"
                          f"当前打开的是 paper_id={paper_id}，提交不会计到这份作业上。")
    return out


def verify_submission(api, paper_id, homework_id):
    """提交后回读试卷，核对服务端是否真的记录了作答。

    paper/record 没有回执，只能靠回读验证（item.had_do / answered）。
    """
    out = {"checked": False, "done": 0, "total": 0, "note": ""}
    for choice in (0, 1):
        try:
            raw = api.paper_do(paper_id, choice=choice, homework_id=homework_id)
        except APIError:
            continue
        try:
            p = parse_paper(raw, paper_id)
        except Exception:
            continue
        items = p.items
        if not items:
            continue
        out["checked"] = True
        out["done"] = sum(1 for it in items if it.had_do)
        out["total"] = len(items)
        out["note"] = f"已回读服务端作答记录：{out['done']}/{out['total']} 题标记为已作答"
        return out
    out["note"] = "服务端未开放试卷回读（公开试卷或无做题权限），无法自动复查"
    return out


def solve_paper(api, paper_id, source="auto", homework_id=None, submit=False,
                use_voice=True, tts_backend=None, voice=None, on_progress=None,
                tts_cmd=None, on_step=None):
    """完整跑一遍：解析试卷 → 作答方案 → 语音评分 → 提交 → 复查 → 取分。

    on_progress(msg)            —— 纯文本进度回显（CLI 用）。
    on_step(phase, cur, total, msg) —— 结构化进度（网页版进度条用）：
        phase ∈ prepare / check / voice / submit / verify / report
        cur/total 是该阶段的「已完成 / 总数」，total=0 表示该阶段不计数。
    """
    res = SolveResult()

    def say(msg):
        if on_progress:
            on_progress(msg)

    def step(phase, cur=0, total=0, msg=""):
        if on_step:
            on_step(phase, cur, total, msg)

    say("正在读取试卷…")
    step("prepare", 0, 0, "正在读取试卷…")
    paper = load_paper(api, paper_id, source, homework_id,
                       warn=lambda m: (res.notes.append(m), say(m)))
    res.paper = paper
    res.plan = SolvePlan(paper, homework_id)

    # 提交前先核对作业关联，避免「交到了别的卷子上」这种静默失败
    if homework_id:
        step("check", 0, 0, "正在核对作业与试卷的对应关系…")
        res.homework_check = check_homework(api, homework_id, paper.paper_id)
        if not res.homework_check["ok"]:
            res.errors.append(res.homework_check["message"])
            say(res.homework_check["message"])
            step("check", 0, 0, res.homework_check["message"])
            return res

    # ---- 客观题：标准答案已在 plan.records 里；口语题：需要录音 ----
    if use_voice:
        tasks = collect_tasks(paper)
        if tasks:
            say(f"共 {len(tasks)} 道口语题需要录音，正在准备语音引擎…")
            step("voice", 0, len(tasks), f"共 {len(tasks)} 道口语题需要录音，正在准备语音引擎…")
            import tempfile

            tmp = tempfile.mkdtemp(prefix="youthelper-voice-")
            for idx_t, t in enumerate(tasks):
                say(f"{t.info.type_name}：合成参考文本并评分…")
                step("voice", idx_t, len(tasks), f"第 {idx_t + 1}/{len(tasks)} 题 · {t.info.type_name}：合成参考文本并评分…")
                try:
                    run_task(api, t, backend=tts_backend, voice=voice, workdir=tmp, cmd=tts_cmd,
                             on_progress=lambda tk, m: step(
                                 "voice", idx_t, len(tasks),
                                 f"第 {idx_t + 1}/{len(tasks)} 题 · {tk.info.type_name}：{m}"))
                except Exception as e:
                    t.error = str(e)
                step("voice", idx_t + 1, len(tasks), f"第 {idx_t + 1}/{len(tasks)} 题完成")
                if t.ok:
                    res.plan.attach_sound(t.info.info_id, t.to_sound())
                else:
                    res.errors.append(f"{t.info.type_name}（info_id={t.info.info_id}）：{t.error}")
            res.voice_tasks = tasks
            if tasks and tasks[0].engine:
                res.engine = tasks[0].engine

    if not submit:
        return res

    say("正在提交作答…")
    step("submit", 0, len(res.plan.records), "正在提交作答…")
    plan = res.plan
    for n_rec, rec in enumerate(plan.records):
        meta = plan.meta_of(rec["info_id"])
        item = {
            "info_id": rec["info_id"], "type": meta.get("type_name", ""),
            "group": meta.get("group", ""), "sort_info": rec.get("sort_info"),
            "items": len(rec.get("items") or []),
            "has_sound": any(it.get("sound") for it in rec.get("items") or []),
            "answered": any(it.get("answers") for it in rec.get("items") or []),
            "status": rec.get("status"), "ok": False, "error": "",
        }
        try:
            api.paper_record(rec)
            res.submitted += 1
            item["ok"] = True
        except APIError as e:
            item["error"] = str(e)
            res.errors.append(f"提交失败（info_id={rec['info_id']} {meta.get('type_name', '')}）：{e}")
        res.records_detail.append(item)
        step("submit", n_rec + 1, len(plan.records),
             f"已提交 {n_rec + 1}/{len(plan.records)} 个题组")

    say("正在核对服务端记录…")
    step("verify", 0, 0, "正在核对服务端记录…")
    res.verified = verify_submission(api, paper.paper_id, homework_id)

    say("正在获取成绩…")
    step("report", 0, 0, "正在获取成绩…")
    try:
        rep, body, err = api.paper_report_best(paper.paper_id, homework_id)
        res.report = {"total": rep.get("total"), "full": rep.get("full"),
                      "types": rep.get("type_list") or [],
                      "score_id": rep.get("score_id"),
                      "time_start": rep.get("time_start"),
                      "time_end": rep.get("time_end")}
        res.report_body = body
    except APIError as e:
        res.report_error = str(e)
        res.errors.append(f"获取成绩失败：{e}")
    return res
