"""本地网页界面：浏览器打开即可用，数据不离开本机。

    python -m youthelper web        # 默认 http://127.0.0.1:8770
"""
import json
import os
import secrets
import sys
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .api import APIError, YouTiAPI, homework_rows, load_paper
from .config import Config
from .exporter import answer_sheet, export, papers_html
from .voice import BACKENDS, detect_backends, ffmpeg_path
from .solver import SolvePlan


def _find_webui():
    """定位前端资源目录（兼容 PyInstaller 打包后的临时解包目录）。"""
    here = os.path.dirname(os.path.abspath(__file__))
    meipass = getattr(sys, "_MEIPASS", None)
    candidates = [os.path.join(here, "webui")]
    if meipass:
        candidates += [os.path.join(meipass, "youthelper", "webui"),
                       os.path.join(meipass, "webui")]
    for c in candidates:
        if c and os.path.isdir(c) and os.path.isfile(os.path.join(c, "index.html")):
            return os.path.abspath(c)
    return os.path.join(here, "webui")


WEBUI_DIR = _find_webui()


APP_VERSION = "1.7.1"

_state = {"api": None, "cfg": None, "lock": threading.Lock()}

# 多人会话：每个浏览器一份自己的优题网账号。
# 会话只放内存（服务器不落盘），浏览器那边存自己的凭证。
# 本机 127.0.0.1 打开时仍可用配置里的主人账号，局域网里来的访客必须自己登录。
_SESSIONS = {}
_SESSION_LOCK = threading.Lock()
_ctx = threading.local()

# 服务访问令牌：给「放到家里常开设备 / 暴露到局域网」的部署用。
# 没设置就完全不校验（本机默认行为一个字都不变）；
# 设置后所有 /api/action 都必须带上令牌，否则任何人都能用你的账号交作业。
_SERVICE_TOKEN = {"value": ""}

# 后台提交任务：solve_start 起一个线程跑，solve_status 轮询进度。
_jobs = {}
_job_lock = threading.Lock()

# 这些动作自己管线程、不碰共享会话，绝不能占着全局锁，
# 否则「查进度」会被正在跑的提交堵死，界面就永远转圈。
_UNLOCKED = {"solve", "solve_start", "solve_status", "solve_cancel"}

# 只读动作：允许放在网址里用 GET 直接打开。
# 改数据的（登录、提交、退出等）必须 POST —— 别的网站没法拿一个
# 随手做的链接，借别人的浏览器偷偷替他提交作业。
_READONLY_ACTIONS = {"ping", "session", "profile", "homework", "library",
                     "paper", "report", "info", "doctor", "share"}


class _JobCancelled(Exception):
    """用户在提交阶段之前主动取消。"""


def _log(msg):
    """写日志到桌面版的日志文件，方便事后排查。"""
    try:
        from .desktop import log
        log(msg)
    except Exception:
        pass


def _num(v):
    """尽量转成整数；转不了就原样返回（作业 id 可能是非数字串）。"""
    if v in (None, "", 0, "0"):
        return None
    try:
        return int(v)
    except (TypeError, ValueError):
        return v


def app_info():
    """供界面显示的运行时信息。"""
    import platform
    import sys as _sys
    frozen = bool(getattr(_sys, "frozen", False))
    return {
        "version": APP_VERSION,
        "python": platform.python_version(),
        "platform": platform.system(),
        "frozen": frozen,
        "can_shutdown": frozen or bool(os.environ.get("YOUTHELPER_SHUTDOWN")),
    }



def _get_api(require_login=True):
    # 访客自己的会话优先：它是这个人自己的优题网账号
    api = getattr(_ctx, "api", None)
    if api is not None:
        return api
    # 局域网来的访客绝不能借用主人账号：必须先用自己的账号登录
    if not _is_local_ctx():
        raise APIError("尚未登录，请先用你自己的优题网账号登录")
    cfg = _state["cfg"] or Config()
    _state["cfg"] = cfg
    if _state["api"] is None:
        _state["api"] = YouTiAPI(base=cfg.get("base_url"))
    api = _state["api"]
    if require_login:
        if not (cfg.get("authorization") or cfg.can_auto_login):
            raise APIError("尚未登录")
        if cfg.get("authorization"):
            api.login_by_token(cfg["authorization"])
            api.set_credentials(cfg.get("account"), cfg.get("password"))
            try:
                api.profile()
                return api
            except APIError:
                pass
        if cfg.can_auto_login:
            data = api.login(cfg["account"], cfg["password"])
            cfg["authorization"] = data.get("authorization") or ""
            cfg["student_id"] = data.get("student_id")
            cfg["name"] = data.get("name") or ""
            cfg.save()
            return api
        raise APIError("尚未登录")
    return api


# ------------------------------------------------------------------ 会话
# 每个浏览器一份自己的优题网账号。
# 会话只放在内存里（服务器不落盘、不写进配置文件），
# 账号口令由浏览器自己保管；主人账号的配置只对本机生效。


_OWN_IPS = set()


def _own_ips():
    """本机自己的地址（127.0.0.1 + 本机出网用的局域网 IP）。

    主人从局域网地址打开自己的服务时，请求的来源 IP 就是本机的局域网 IP，
    也算「本机」；同学从别的机器来，来源 IP 不同，照样得自己登录。
    """
    if _OWN_IPS:
        return _OWN_IPS
    ips = {"127.0.0.1", "::1", "localhost"}
    try:
        import socket
        host = socket.gethostname()
        # 本机各网卡上的地址（无线、有线、虚拟机网卡都可能不止一个）
        try:
            ips.update(socket.gethostbyname_ex(host)[2])
        except Exception:
            pass
        try:
            for info in socket.getaddrinfo(host, None, socket.AF_INET):
                ips.add(info[4][0])
        except Exception:
            pass
        # 出网用的地址（有时和上面列的不一样）
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(("8.8.8.8", 80))
                ips.add(s.getsockname()[0])
            finally:
                s.close()
        except Exception:
            pass
    except Exception:
        pass
    _OWN_IPS.update(ips)
    return _OWN_IPS


def _is_local_addr(ip):
    """这个请求是不是从本机发出来的。"""
    ip = (ip or "").strip().lower()
    if not ip or ip in ("127.0.0.1", "::1", "localhost"):
        return True
    if ip.startswith("127."):
        return True
    return ip in _own_ips()


def _is_local_ctx():
    """当前请求是否来自本机（本机才允许动用主人账号与主人配置）。"""
    return bool(getattr(_ctx, "local", False))


def _cookie_value(header, name):
    """从 Cookie 头里取一个值（自己解析，免得和本项目的 http 模块重名）。"""
    for part in (header or "").split(";"):
        key, _, val = part.strip().partition("=")
        if key.strip() == name:
            return val.strip()
    return ""


def _new_sid():
    return secrets.token_urlsafe(24)


def _prune_sessions():
    """清掉很久没用的会话，别让内存越堆越多。"""
    now = time.time()
    for sid, s in list(_SESSIONS.items()):
        if now - (s.get("last") or 0) > 12 * 3600:
            _SESSIONS.pop(sid, None)
    if len(_SESSIONS) > 60:
        for sid, s in sorted(_SESSIONS.items(),
                             key=lambda kv: kv[1].get("last") or 0)[:-60]:
            _SESSIONS.pop(sid, None)


def _create_session(api, account, password, authorization, name, student_id):
    """登记一个访客会话。**只放内存**：服务器不会为任何人保存账号文件。"""
    sid = _new_sid()
    sess = {
        "sid": sid, "api": api,
        "account": account or "", "password": password or "",
        "authorization": authorization or "", "name": name or "",
        "student_id": student_id, "created": time.time(), "last": time.time(),
    }
    with _SESSION_LOCK:
        _SESSIONS[sid] = sess
        _prune_sessions()
    return sess


def _destroy_session(sid):
    with _SESSION_LOCK:
        return _SESSIONS.pop(sid, None)


def _session_from_request(handler):
    """按请求里带的会话标识，找到这个人的会话。"""
    sid = (handler.headers.get("X-YH-Sid") or "").strip()
    if not sid:
        sid = _cookie_value(handler.headers.get("Cookie") or "", "yh_sid")
    if not sid:
        return None
    with _SESSION_LOCK:
        return _SESSIONS.get(sid)


def _bind_session(handler):
    """每个请求进来先认人：认出这是谁、是不是本机。"""
    _ctx.session = None
    _ctx.api = None
    try:
        ip = handler.client_address[0] if handler.client_address else ""
    except Exception:
        ip = ""
    _ctx.local = _is_local_addr(ip)
    sess = _session_from_request(handler)
    if sess is not None:
        sess["last"] = time.time()
        _ctx.session = sess
        _ctx.api = sess.get("api")
    return sess


# ---------------------------------------------------------------- 业务动作
def action_login(account, password, remember=False, authorization="", persist=None):
    """用自己的优题网账号登录。

    每个浏览器一份自己的账号：会话只存在服务器内存里（不落盘），
    凭证由浏览器自己保管；本机登录还可以顺手写进配置，命令行照常可用。
    """
    cfg = _state["cfg"] or Config()
    _state["cfg"] = cfg
    api = YouTiAPI(base=cfg.get("base_url"))
    name = ""
    student_id = None
    mode = "password"
    if authorization:
        api.login_by_token(authorization)
        try:
            prof = api.profile()
        except APIError as e:
            raise APIError("登录令牌无效或已过期（换个地方重新登录就会失效）：%s" % e)
        name = prof.get("name") or ""
        student_id = prof.get("student_id")
        account = account or _account_from_token(authorization) or ""
        mode = "token"
    else:
        if not account or not password:
            raise APIError("请填写账号和密码")
        data = api.login(account, password)
        authorization = data.get("authorization") or ""
        name = data.get("name") or ""
        student_id = data.get("student_id")
    api.set_credentials(account, password)

    sess = _create_session(api, account, password, authorization, name, student_id)

    # 只有本机登录才允许改写主人配置；访客的账号绝不写进服务器
    if persist is None:
        persist = _is_local_ctx()
    if persist:
        cfg["account"] = account
        cfg["authorization"] = authorization
        cfg["name"] = name
        if student_id:
            cfg["student_id"] = student_id
        if remember and password:
            cfg["password"] = password
            cfg["remember_password"] = True
        cfg.save()
        _state["api"] = api
    return {"ok": True, "name": name, "student_id": student_id,
            "sid": sess["sid"], "mode": mode, "local": _is_local_ctx(),
            "persisted": bool(persist)}


def action_session():
    """前端启动时问一句：这个人现在能用吗？"""
    sess = getattr(_ctx, "session", None)
    local = _is_local_ctx()
    if sess is not None:
        return {"ok": True, "logged_in": True,
                "account": sess.get("account") or "", "name": sess.get("name") or "",
                "remember": bool(sess.get("password")),
                "mode": "session", "local": local, "owner": False}
    cfg = _state["cfg"] or Config()
    _state["cfg"] = cfg
    if local and (cfg.get("authorization") or cfg.can_auto_login):
        return {"ok": True, "logged_in": True,
                "account": cfg.get("account") or "", "name": cfg.get("name") or "",
                "remember": bool(cfg.get("password")),
                "mode": "owner", "local": True, "owner": True}
    return {"ok": True, "logged_in": False, "local": local, "owner": False}


def action_logout():
    """退出登录：清掉这个浏览器的会话；本机顺带清掉主人配置。"""
    sess = getattr(_ctx, "session", None)
    if sess is not None:
        _destroy_session(sess["sid"])
        _ctx.session = None
        _ctx.api = None
    if _is_local_ctx():
        cfg = _state["cfg"] or Config()
        _state["cfg"] = cfg
        cfg["authorization"] = ""
        cfg["password"] = ""
        cfg["remember_password"] = False
        # 密文也要一起清：只清明文的话，save() 会把旧的 *_enc 留在文件里，
        # 下次启动又把它解出来 —— 界面说「清除了登录信息」，磁盘上其实没清。
        cfg["authorization_enc"] = ""
        cfg["password_enc"] = ""
        cfg.save()
        _state["api"] = None
    return {"ok": True}


def action_profile():
    api = _get_api()
    p = api.profile()
    return {
        "ok": True,
        "profile": {
            "name": p.get("name"), "phone": p.get("phone"), "school": p.get("school"),
            "classes": p.get("classes"), "homework_number": p.get("homework_number"),
            "exam_number": p.get("exam_number"), "wrongnote_number": p.get("wrongnote_number"),
        },
    }


# 官方 App 的三个页签就是接口路径参数：1=未完成 2=已完成 3=已过期
HOMEWORK_TYPES = ((1, "todo"), (2, "done"), (3, "expired"))


def action_homework(cat="homework"):
    """一次取回所有状态页签：未完成 / 已完成 / 已过期（+ 补交由 make_up 标记）。"""
    api = _get_api()
    out = {}
    errors = {}
    for t, key in HOMEWORK_TYPES:
        try:
            out[key] = homework_rows(api.homework_list(type_=t, cat=cat))
        except APIError as e:
            out[key] = []
            errors[key] = str(e)
    # 「补交」= 未完成里老师允许补交（make_up）的作业
    out["makeup"] = [r for r in out.get("todo", []) if r.get("make_up")]
    out["cat"] = cat
    if errors:
        out["errors"] = errors
    return {"ok": True, "buckets": out}



def action_library(versionset=None):
    api = _get_api(require_login=False)
    vsets = api.library_versionsets()
    papers = []
    if versionset:
        papers = api.library_papers(versionset)
    elif vsets:
        papers = api.library_papers(vsets[0].get("id"))
    return {
        "ok": True,
        "versionsets": [{"id": v.get("id"), "name": v.get("name"), "level": v.get("level")}
                        for v in (vsets or [])],
        "papers": [{"id": p.get("id"), "name": p.get("name"), "grade": p.get("grade"),
                    "cat": p.get("cat")} for p in (papers or [])],
    }


def action_paper(paper_id, source="auto", homework_id=None):
    api = _get_api(require_login=False)
    paper = load_paper(api, paper_id, source, homework_id)
    return {"ok": True, "paper": _paper_payload(paper, homework_id)}


def _paper_payload(paper, homework_id=None):
    plan = SolvePlan(paper, homework_id)
    groups = []
    for q in paper.questions:
        infos = []
        for info in q.infos:
            items = []
            for it in info.items:
                items.append({
                    "sort": it.sort,
                    "content": it.content,
                    "score": it.score,
                    "answers": [{"content": a.content, "is_right": a.is_right,
                                 "letter": a.letter} for a in it.answers],
                    "standard": "、".join(it.right_letters),
                    "reference": it.references[0] if it.references else "",
                })
            infos.append({
                "info_id": info.info_id, "sort": info.sort, "type": info.type,
                "type_name": info.type_name, "content": info.content,
                "tapescripts": info.tapescripts, "ref_text": info.ref_text,
                "audio": info.audio, "items": items,
                "speak_text": info.speak_text if info.type in (4, 5, 6, 7, 8, 9, 10) else "",
                "core_type": info.core_type,
            })
        groups.append({"qs_id": q.qs_id, "sort": q.sort, "title": q.title,
                       "content": q.content, "infos": infos})
    outline = []
    n = 0
    for g in groups:
        n += 1
        outline.append({
            "id": f"g{n}", "title": g["title"] or "题组",
            "items": sum(len(i["items"]) for i in g["infos"]),
            "auto": sum(1 for i in g["infos"] for it in i["items"] if it["standard"]),
        })
    return {
        "paper_id": paper.paper_id,
        "paper_name": paper.paper_name,
        "cat": paper.cat,
        "source": paper.source,
        "total_score": paper.total_score,
        "groups": groups,
        "outline": outline,
        "sheet": answer_sheet(paper),
        "plan": plan.summary(),
    }


def _solve_payload(res):
    """把求解结果整理成前端要的形状。"""
    out = {"ok": True, "summary": res.summary(), "submitted": res.submitted,
           "errors": res.errors, "notes": res.notes,
           "voice": [t.summary() for t in res.voice_tasks],
           "records": res.records_detail,
           "verified": res.verified,
           "homework_check": res.homework_check,
           "report_error": res.report_error}
    if res.report:
        out["report"] = {"total": res.report["total"], "full": res.report["full"],
                         "types": res.report.get("types") or [],
                         "score_id": res.report.get("score_id"),
                         "time_start": res.report.get("time_start"),
                         "time_end": res.report.get("time_end")}
    return out


def _new_job_api(cfg, session=None):
    """给后台任务单独建一个 API 实例。

    任务会跑一两分钟，如果和前台请求共用 _state["api"]，
    令牌刷新／重登会互相干扰；单独实例最省心。

    多人模式下必须用**发起任务那个人**的账号，绝不能串到别人头上。
    """
    if session:
        account = session.get("account") or ""
        password = session.get("password") or ""
        auth = ""
        try:
            auth = (session.get("api").http.headers.get("Authorization") or "")
        except Exception:
            auth = ""
        auth = auth or session.get("authorization") or ""
        api = YouTiAPI(base=cfg.get("base_url"))
        if auth:
            api.login_by_token(auth)
            api.set_credentials(account, password)
            try:
                api.profile()
                return api
            except APIError:
                pass
        if account and password:
            api.login(account, password)
            return api
        raise APIError("登录状态已失效，请重新登录")
    api = YouTiAPI(base=cfg.get("base_url"))
    if cfg.get("authorization"):
        api.login_by_token(cfg["authorization"])
        api.set_credentials(cfg.get("account"), cfg.get("password"))
        try:
            api.profile()
            return api
        except APIError:
            pass
    if cfg.can_auto_login:
        data = api.login(cfg["account"], cfg["password"])
        with _state["lock"]:
            cfg["authorization"] = data.get("authorization") or ""
            cfg["student_id"] = data.get("student_id")
            cfg["name"] = data.get("name") or ""
            cfg.save()
        return api
    raise APIError("尚未登录")


_PHASE_RANGE = {"prepare": (0, 6), "check": (6, 10), "voice": (10, 68),
                "submit": (68, 86), "verify": (86, 94), "report": (94, 100)}


def _phase_percent(phase, cur, total):
    lo, hi = _PHASE_RANGE.get(phase, (0, 100))
    if not total:
        return int(lo)
    return int(lo + (hi - lo) * max(0.0, min(1.0, float(cur) / float(total))))


def _run_job(job, paper_id, homework_id, submit, use_voice, tts_backend, tts_cmd, voice,
              session=None):
    """后台线程：跑完整条链路，并持续更新 job 里的进度。"""
    from .engine import solve_paper

    cfg = _state["cfg"] or Config()
    _log(f"[solve] 开始 paper={paper_id} homework={homework_id} submit={submit} "
         f"voice={use_voice} engine={tts_backend or 'auto'}")

    def on_progress(msg):
        job["message"] = msg
        _log(f"[solve] {msg}")

    def on_step(phase, cur, total, msg):
        job["phase"] = phase
        job["cur"] = cur
        job["total"] = total
        job["message"] = msg
        job["percent"] = _phase_percent(phase, cur, total)
        # 只在「还没开始提交」时允许取消，避免提交到一半被掐断
        if job.get("cancel") and phase in ("prepare", "check", "voice"):
            raise _JobCancelled()

    try:
        api = _new_job_api(cfg, session)
    except Exception as e:
        job["state"] = "error"
        job["error"] = str(e)
        job["finished"] = time.time()
        _log(f"[solve] 登录失败：{e}")
        return

    try:
        res = solve_paper(api, paper_id, "auto", homework_id, submit=submit,
                          use_voice=use_voice, tts_backend=tts_backend, voice=voice,
                          tts_cmd=tts_cmd, on_progress=on_progress, on_step=on_step)
        if job.get("cancel"):
            job["state"] = "cancelled"
        else:
            job["result"] = _solve_payload(res)
            job["state"] = "done"
            job["percent"] = 100
        job["finished"] = time.time()
        _log(f"[solve] 结束 state={job['state']} 耗时 {int(job['finished'] - job['started'])}s "
             f"得分={(job.get('result') or {}).get('report', {}).get('total')}")
    except _JobCancelled:
        job["state"] = "cancelled"
        job["finished"] = time.time()
        _log("[solve] 已取消")
    except Exception as e:
        job["state"] = "error"
        job["error"] = f"{type(e).__name__}: {e}"
        job["finished"] = time.time()
        _log(f"[solve] 失败：{job['error']}")


def _start_job(paper_id, homework_id, submit, use_voice, tts_backend, tts_cmd, voice,
                session=None):
    job_id = uuid.uuid4().hex[:12]
    job = {"id": job_id, "state": "running", "phase": "start", "cur": 0, "total": 0,
           "percent": 0, "message": "正在启动…", "result": None, "error": "",
           "cancel": False, "started": time.time(), "finished": 0}
    with _job_lock:
        _jobs[job_id] = job
        if len(_jobs) > 20:                      # 只留最近的，别把内存堆满
            for k in sorted(_jobs, key=lambda x: _jobs[x]["started"])[:-20]:
                if _jobs[k]["state"] != "running":
                    _jobs.pop(k, None)
    threading.Thread(target=_run_job,
                     args=(job, paper_id, homework_id, submit, use_voice,
                           tts_backend, tts_cmd, voice, session),
                     daemon=True).start()
    return job


def _wait_job(job_id, timeout=1800):
    deadline = time.time() + timeout
    while time.time() < deadline:
        with _job_lock:
            job = _jobs.get(job_id)
            state = job["state"] if job else "error"
        if state in ("done", "error", "cancelled"):
            break
        time.sleep(0.3)
    with _job_lock:
        job = _jobs.get(job_id) or {}
    if job.get("state") == "done":
        return job.get("result") or {"ok": True}
    if job.get("state") == "cancelled":
        return {"ok": False, "error": "已取消提交"}
    return {"ok": False, "error": job.get("error") or "提交失败"}


def action_solve_start(paper_id, homework_id=None, submit=True, use_voice=True,
                       tts_backend=None, tts_cmd=None, voice=None):
    """起一个后台提交任务，立刻返回 job_id（网页版进度条用）。"""
    sess = getattr(_ctx, "session", None)
    if sess is None and not _is_local_ctx():
        raise APIError("尚未登录，请先登录")
    job = _start_job(paper_id, homework_id, bool(submit), bool(use_voice),
                     tts_backend, tts_cmd, voice, sess)
    return {"ok": True, "job_id": job["id"]}


def action_solve_status(job_id):
    """查任务进度 / 结果。"""
    with _job_lock:
        job = _jobs.get(job_id)
    if not job:
        return {"ok": False, "error": "任务不存在或已过期"}
    return {"ok": True, "job_id": job["id"], "state": job["state"],
            "phase": job["phase"], "cur": job["cur"], "total": job["total"],
            "percent": job["percent"], "message": job["message"],
            "error": job["error"],
            "elapsed": int(time.time() - job["started"]),
            "result": job["result"] if job["state"] == "done" else None}


def action_solve_cancel(job_id):
    """请求取消（只有还没进入提交阶段才有效）。"""
    with _job_lock:
        job = _jobs.get(job_id)
    if not job:
        return {"ok": False, "error": "任务不存在"}
    if job["state"] != "running":
        return {"ok": True, "accepted": False, "state": job["state"]}
    if job["phase"] in ("submit", "verify", "report"):
        return {"ok": True, "accepted": False, "state": job["state"],
                "error": "已进入提交阶段，无法取消"}
    job["cancel"] = True
    return {"ok": True, "accepted": True, "state": job["state"]}


def action_solve(paper_id, homework_id=None, submit=False, use_voice=True,
                 tts_backend=None, tts_cmd=None, voice=None):
    """同步跑完再返回（保留给旧的调用方；网页版改用 solve_start/solve_status）。"""
    sess = getattr(_ctx, "session", None)
    if sess is None and not _is_local_ctx():
        raise APIError("尚未登录，请先登录")
    job = _start_job(paper_id, homework_id, bool(submit), bool(use_voice),
                     tts_backend, tts_cmd, voice, sess)
    return _wait_job(job["id"])


def action_report(paper_id, homework_id=None):
    """单独取一次成绩（打开试卷时或提交后刷新用）。"""
    api = _get_api(require_login=False)
    try:
        rep, body, err = api.paper_report_best(int(paper_id), homework_id)
    except APIError as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, "report": {
        "total": rep.get("total"), "full": rep.get("full"),
        "types": rep.get("type_list") or [],
        "score_id": rep.get("score_id"),
        "time_start": rep.get("time_start"),
        "time_end": rep.get("time_end"),
    }}



def action_export_all(fmt="html", cat="homework"):
    """把我的作业试卷合并导出成一本答案册。"""
    api = _get_api()
    rows = []
    for t, _key in HOMEWORK_TYPES:
        try:
            rows.extend(homework_rows(api.homework_list(type_=t, cat=cat)))
        except APIError:
            continue
    papers, plans, skipped = [], {}, []
    for h in rows:
        pid = h.get("paper_id")
        hid = h.get("homework_id")
        if not pid:
            skipped.append({"name": h.get("name") or "(未命名)", "reason": "无关联试卷"})
            continue
        try:
            paper = load_paper(api, pid, "auto", hid)
        except APIError as e:
            skipped.append({"name": h.get("name") or str(pid), "reason": str(e)})
            continue
        papers.append(paper)
        plans[paper.paper_id] = SolvePlan(paper, hid)
    if not papers:
        return {"ok": False, "error": "没有可导出的作业试卷", "skipped": skipped}
    if fmt == "md":
        content = "\n\n\n".join(export(p, "md") for p in papers)
    elif fmt == "json":
        content = "[" + ",".join(export(p, "json") for p in papers) + "]"
    else:
        content = papers_html(papers, plans, "优题网作业答案册")
    return {"ok": True, "content": content, "format": fmt,
            "count": len(papers), "skipped": skipped}


def action_export(paper_id, fmt="html", homework_id=None):
    api = _get_api(require_login=False)
    paper = load_paper(api, paper_id, "auto", homework_id)
    plan = SolvePlan(paper, homework_id)
    content = export(paper, fmt, plan)
    return {"ok": True, "content": content, "format": fmt}


# ---------------------------------------------------------------------------
# 跨域
# ---------------------------------------------------------------------------
# 界面由 exe 自己提供：双击后浏览器打开的就是本机服务，同源，不需要跨域。
# 但本机服务能读作业、还能提交作业，所以**不能**对所有网站放开 CORS：
# 默认只放行本机地址；真要用别的站点托管界面时，用环境变量
# YOUTHELPER_ALLOWED_ORIGINS 追加（逗号分隔）。
GITHUB_PAGES_ORIGINS = ()


def _cors_origin(origin):
    """返回允许的 Origin；不在白名单里返回 None（浏览器会拦掉这次跨域响应）。"""
    if not origin:
        return None
    try:
        p = urlparse(origin)
    except Exception:
        return None
    host = (p.hostname or "").lower()
    if host in ("127.0.0.1", "localhost"):
        return origin
    extra = [x.strip().rstrip("/").lower() for x in
             os.environ.get("YOUTHELPER_ALLOWED_ORIGINS", "").split(",") if x.strip()]
    allowed = list(GITHUB_PAGES_ORIGINS) + extra
    if origin.rstrip("/").lower() in allowed:
        return origin
    for a in allowed:
        if (urlparse(a).hostname or "").lower() == host:
            return origin
    return None


# ---------------------------------------------------------------- HTTP 处理
class Handler(BaseHTTPRequestHandler):
    server_version = "YouTiHelper/1.0"

    def log_message(self, fmt, *args):
        pass

    # -- 工具 ----------------------------------------------------------
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        origin = _cors_origin(self.headers.get("Origin"))
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False), extra=extra)

    def _run_action(self, name, payload):
        """执行一个动作。

        有访客会话时不占主人账号的全局锁：每个人一份账号，谁也不卡谁；
        本机的主人账号仍然走锁，保证令牌刷新不打架。
        """
        if name in _UNLOCKED or getattr(_ctx, "session", None) is not None:
            return _dispatch(name, payload)
        with _state["lock"]:
            return _dispatch(name, payload)

    # -- 路由 ----------------------------------------------------------
    def do_OPTIONS(self):
        """跨域预检：只放行白名单里的来源。"""
        self.send_response(204)
        origin = _cors_origin(self.headers.get("Origin"))
        if origin:
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers",
                         "Content-Type, X-YH-Token, X-YH-Sid")
        self.send_header("Access-Control-Max-Age", "600")
        self.end_headers()

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            return self._static("index.html")
        if u.path.startswith("/static/"):
            return self._static(u.path[len("/static/"):])
        # 相对路径写法：前端文件也用相对路径引用，换个位置照样能用
        if u.path in ("/app.js", "/styles.css"):
            return self._static(u.path[1:])
        if u.path == "/api/ping":
            # 单实例探针：桌面版靠它判断「已经开着就只唤起浏览器」
            return self._json(_ping_payload(
                _is_local_addr(self.client_address[0] if self.client_address else "")))
        if u.path == "/api/action":
            q = parse_qs(u.query)
            name = (q.get("action") or [""])[0]
            # 改数据的动作必须 POST：别的网站不能拿一个随手做的链接，
            # 借别人的浏览器偷偷替他提交作业
            if name not in _READONLY_ACTIONS:
                return self._json({"ok": False, "error": "这个操作需要用 POST 方式发起"}, 405)
            if not _service_token_ok(self):
                return self._json({"ok": False, "error": "需要访问令牌"}, 401)
            _bind_session(self)
            try:
                data = self._run_action(name, q)
                return self._json(data)
            except APIError as e:
                return self._json({"ok": False, "error": str(e)}, 200)
            except Exception as e:
                return self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 200)
        self._send(404, "not found", "text/plain; charset=utf-8")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path != "/api/action":
            return self._send(404, "not found", "text/plain; charset=utf-8")
        n = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
        except Exception:
            payload = {}
        name = payload.get("action", "")
        if not _service_token_ok(self, str(payload.get("token") or "")):
            return self._json({"ok": False, "error": "需要访问令牌"}, 401)
        _bind_session(self)
        try:
            data = self._run_action(name, payload)
            extra = []
            if name == "login" and isinstance(data, dict) and data.get("sid"):
                # 会话标识放进浏览器自己的 Cookie（HttpOnly，网页脚本读不到）
                extra.append(("Set-Cookie",
                              "yh_sid=%s; Path=/; HttpOnly; SameSite=Lax" % data["sid"]))
            return self._json(data, extra=extra)
        except APIError as e:
            return self._json({"ok": False, "error": str(e)}, 200)
        except Exception as e:
            return self._json({"ok": False, "error": f"{type(e).__name__}: {e}"}, 200)

    def _static(self, rel):
        rel = rel.replace("\\", "/").lstrip("/")
        path = os.path.normpath(os.path.join(WEBUI_DIR, rel))
        if not path.startswith(WEBUI_DIR) or not os.path.isfile(path):
            return self._send(404, "not found", "text/plain; charset=utf-8")
        ctype = ("text/html; charset=utf-8" if path.endswith(".html") else
                 "text/css; charset=utf-8" if path.endswith(".css") else
                 "application/javascript; charset=utf-8")
        with open(path, "rb") as f:
            self._send(200, f.read(), ctype)


def _dispatch(name, payload):
    def arg(k, default=None):
        v = payload.get(k, default)
        if isinstance(v, list):
            return v[0] if v else default
        return v

    if name == "ping":
        return {"ok": True, "app": "youthelper", "pid": os.getpid(), **app_info()}
    if name == "session":
        # 前端启动时问一句：「这个人现在能不能直接用」
        return action_session()
    if name == "login":
        return action_login(arg("account", ""), arg("password", ""),
                            bool(arg("remember", False)),
                            arg("authorization", "") or "",
                            arg("persist", None))
    if name == "profile":
        return action_profile()
    if name == "homework":
        return action_homework(arg("cat") or "homework")
    if name == "library":
        return action_library(arg("versionset"))
    if name == "paper":
        return action_paper(_num(arg("paper_id")), arg("source", "auto"),
                            arg("homework_id") or None)

    if name == "solve":
        return action_solve(_num(arg("paper_id")),
                            arg("homework_id") or None,
                            bool(arg("submit", False)),
                            bool(arg("use_voice", True)),
                            arg("tts_backend") or None,
                            arg("tts_cmd") or None,
                            arg("voice") or None)
    if name == "solve_start":
        return action_solve_start(_num(arg("paper_id")),
                                  arg("homework_id") or None,
                                  bool(arg("submit", True)),
                                  bool(arg("use_voice", True)),
                                  arg("tts_backend") or None,
                                  arg("tts_cmd") or None,
                                  arg("voice") or None)
    if name == "solve_status":
        return action_solve_status(arg("job_id") or "")
    if name == "solve_cancel":
        return action_solve_cancel(arg("job_id") or "")
    if name == "report":
        return action_report(_num(arg("paper_id")), arg("homework_id") or None)
    if name == "info":
        return {"ok": True, **app_info()}

    if name == "export":
        return action_export(_num(arg("paper_id")), arg("format", "html"),
                             arg("homework_id") or None)

    if name == "export_all":
        return action_export_all(arg("format", "html"), arg("cat") or "homework")
    if name == "doctor":
        avail = detect_backends(arg("tts_cmd"))
        return {"ok": True, "engines": [
            {"name": b.name, "label": b.label, "hint": b.hint,
             "available": b.available(), "detail": b.detail() if b.available() else ""}
            for b in BACKENDS],
            "active": avail[0].name if avail else "",
            "ffmpeg": bool(ffmpeg_path()),
            "cmd": bool(arg("tts_cmd"))}
    if name == "share":
        # 「分享给同学」需要的信息：局域网地址、分享链接、访问令牌
        cfg = _state["cfg"] or Config()
        _state["cfg"] = cfg
        ip = lan_ip()
        port = _state.get("port") or 8770
        host = _state.get("host") or "127.0.0.1"
        tok = _SERVICE_TOKEN.get("value") or str(cfg.get("share_token") or "")
        links = []
        for h in (ip, host):
            if h and h != "0.0.0.0" and h not in [x.split("//")[-1].split("/")[0] for x in links]:
                links.append("http://%s:%d/" % (h, port))
        share = ""
        if links and tok:
            share = links[0] + "?token=" + tok
        return {
            "ok": True,
            "host": host,
            "port": port,
            "lan_ip": ip,
            "links": links,
            "token": tok,
            "token_required": bool(tok),
            "share_link": share,
            "public_hint": "同一局域网里的同学可以直接打开上面的地址；"
                           "异地访问需要 HTTPS 隧道（否则浏览器会拦下 http 请求）。",
        }
    if name == "logout":
        return action_logout()
    if name == "shutdown":
        if not app_info()["can_shutdown"]:
            return {"ok": False, "error": "网页模式下无法关闭服务"}
        _schedule_shutdown()
        return {"ok": True}
    return {"ok": False, "error": f"未知操作：{name}"}



def _schedule_shutdown():
    """延迟关闭服务（先把响应发出去，再停）。"""
    def _stop():
        import time
        time.sleep(0.6)
        srv = _state.get("srv")
        if srv:
            threading.Thread(target=srv.shutdown, daemon=True).start()
    threading.Thread(target=_stop, daemon=True).start()


def _account_from_token(token):
    """从登录令牌里解出账号（令牌是 base64(身份:账号:口令:方式:时间戳)）。"""
    try:
        from .http import parse_token
        return parse_token(token).get("account", "")
    except Exception:
        return ""


def _ping_payload(local=False):
    """单实例探针的返回内容。

    只有**从本机发来的**请求才附带访问令牌：主人双击 exe 后不用手工填令牌；
    局域网/公网的访客拿不到。跨站网页读不到这个响应（CORS 只放行本机来源），
    所以不构成泄露 —— 令牌依然是防「别的网站借你的浏览器提交作业」的关键。
    """
    info = {"app": "youthelper", "pid": os.getpid(), **app_info()}
    if local:
        tok = _SERVICE_TOKEN.get("value") or ""
        if tok:
            info["token"] = tok
    return info


def _service_token_ok(handler, extra=""):
    """校验服务访问令牌。没配置令牌 → 一律放行（本机默认行为不变）。"""
    want = _SERVICE_TOKEN.get("value") or ""
    if not want:
        return True
    got = handler.headers.get("X-YH-Token") or ""
    if not got:
        try:
            q = parse_qs(urlparse(handler.path).query)
            got = (q.get("token") or [""])[0]
        except Exception:
            got = ""
    if not got:
        got = extra or ""
    return got == want


def lan_ip():
    """本机在局域网里的 IP（只做一次 UDP connect，不发任何数据）。"""
    try:
        import socket
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
        finally:
            s.close()
    except Exception:
        return ""


def serve(host="127.0.0.1", port=8770, open_browser=True, token=None):
    _state["cfg"] = Config()
    _state["host"] = host
    _state["port"] = port
    tok = str(token or os.environ.get("YOUTHELPER_TOKEN", "") or "").strip()
    if not tok:
        tok = str(_state["cfg"].get("share_token") or "").strip()
    if not tok and host not in ("127.0.0.1", "localhost", "::1"):
        # 对外监听时必须要有令牌：本地服务本身不做鉴权，
        # 谁拿到端口就能用你的账号拉作业、交作业。
        tok = secrets.token_urlsafe(18)
        _state["cfg"]["share_token"] = tok
        _state["cfg"].save()
        print("已自动生成访问令牌（对外监听必须带令牌）。")
    _SERVICE_TOKEN["value"] = tok
    srv = ThreadingHTTPServer((host, port), Handler)
    _state["srv"] = srv
    url = f"http://{host}:{port}/"
    print(f"优题助手已启动 → {url}")
    if _SERVICE_TOKEN.get("value"):
        print("已启用访问令牌：调用接口需要带上 X-YH-Token。")
    print("按 Ctrl+C 结束。")
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止。")
    finally:
        srv.server_close()

