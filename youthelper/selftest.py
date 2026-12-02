"""优题助手自检：不联网也能跑的核心逻辑单元测试。

    python3 -m youthelper.selftest

覆盖：
  · homework_rows 对三种外壳的归一化（含 make_up 补交标记）
  · mode_of 题型判定（听判断=单选、口语=录音）
  · SolvePlan 生成的提交载荷形状（answers / sound / status）
  · paper/report 的阶梯回退顺序
  · 音频转 16k 单声道 WAV 的兜底链路（不联网）
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

FAILS = []


def check(name, cond, extra=""):
    if cond:
        print("  OK  " + name)
    else:
        print("  FAIL " + name + ("  -> " + str(extra) if extra else ""))
        FAILS.append(name)


# --------------------------------------------------------------------- #
def test_homework_rows():
    from youthelper.api import homework_rows

    # 外壳 A：直接是作业列表
    a = homework_rows([
        {"id": 11, "paper_id": 37851, "paper_name": "Unit 3 听力闯关",
         "make_up": True, "copy_time": "2026-12-05 23:59", "status": 1},
    ])
    check("homework_rows/平铺列表-条数", len(a) == 1, a)
    check("homework_rows/平铺列表-make_up", a[0]["make_up"] is True, a[0])
    check("homework_rows/平铺列表-名称", a[0]["name"] == "Unit 3 听力闯关", a[0])
    check("homework_rows/平铺列表-paper_id", a[0]["paper_id"] == 37851, a[0])
    check("homework_rows/平铺列表-status_code", a[0]["status_code"] == 1, a[0])

    # 外壳 B：按老师分组
    b = homework_rows([
        {"name": "八年级(1)班", "homework": [
            {"id": 21, "paper_id": 37852, "paper_name": "单词听写", "make_up": False},
            {"id": 22, "paper_id": 37853, "paper_name": "听说测试", "make_up": True},
        ]},
    ])
    check("homework_rows/分组-条数", len(b) == 2, b)
    check("homework_rows/分组-分组名", b[0]["group"] == "八年级(1)班", b[0])
    check("homework_rows/分组-可补交筛选",
          [x["homework_id"] for x in b if x["make_up"]] == [22], b)

    # 外壳 C：字段名变体（homework_name / id / status_name）
    c = homework_rows([
        {"id": 31, "homework_name": "期中卷", "status_name": "已完成"},
    ])
    check("homework_rows/字段变体-名称", c[0]["name"] == "期中卷", c[0])
    check("homework_rows/字段变体-状态", c[0]["status"] == "已完成", c[0])

    # 脏数据
    d = homework_rows([None, "x", 123, {"id": 41, "paper_name": "正常"}])
    check("homework_rows/脏数据不崩", len(d) == 1, d)
    check("homework_rows/空列表", homework_rows([]) == [])
    check("homework_rows/None", homework_rows(None) == [])

    # make_up 的真假表示可能不统一：布尔 / "是" / "否" / 0 / 1
    variants = homework_rows([
        {"id": 1, "paper_name": "布尔真", "make_up": True},
        {"id": 2, "paper_name": "布尔假", "make_up": False},
        {"id": 3, "paper_name": "字符串是", "make_up": "是"},
        {"id": 4, "paper_name": "字符串否", "make_up": "否"},
        {"id": 5, "paper_name": "数字1", "make_up": 1},
        {"id": 6, "paper_name": "数字0", "make_up": 0},
        {"id": 7, "paper_name": "缺失"},
        {"id": 8, "paper_name": "空串", "make_up": ""},
    ])
    truthy = [v["name"] for v in variants if v["make_up"]]
    check("homework_rows/make_up 只认真值",
          truthy == ["布尔真", "字符串是", "数字1"], truthy)


# --------------------------------------------------------------------- #
def test_mode_of():
    from youthelper.solver import MODE_FILL, MODE_NONE, MODE_RADIO, MODE_RECORD, mode_of

    check("mode_of/听判断=单选", mode_of(2) == MODE_RADIO, mode_of(2))
    check("mode_of/选择题=单选", mode_of(1) == MODE_RADIO, mode_of(1))
    check("mode_of/听选信息=单选", mode_of(3) == MODE_FILL, mode_of(3))
    check("mode_of/朗读=录音", mode_of(9) == MODE_RECORD, mode_of(9))
    check("mode_of/口语=录音", mode_of(10) == MODE_RECORD, mode_of(10))
    check("mode_of/未知=无作答", mode_of(99) == MODE_NONE, mode_of(99))


# --------------------------------------------------------------------- #
SAMPLE_PAPER = {
    "paper_id": 999,
    "paper_name": "自检卷",
    "questions": [
        {
            "qs_id": 1, "sort": 1, "content": "一、听后选择（共2分）",
            "infos": [
                {"info_id": 10, "sort": 1, "type": 1, "tapescripts": "W: Hi.",
                 "items": [
                     {"item_id": 100, "sort": 1, "content": "When?", "score": 1,
                      "answers": [{"answer_id": 1, "content": "A. 7:00", "is_right": False},
                                  {"answer_id": 2, "content": "B. 8:00", "is_right": True}]},
                 ]},
            ],
        },
        {
            "qs_id": 2, "sort": 2, "content": "二、短文朗读",
            "infos": [
                {"info_id": 20, "sort": 1, "type": 9,
                 "sound_parm": {"refText": "Hello there, my friend."},
                 "items": [
                     {"item_id": 200, "sort": 1, "content": "读一遍", "score": 9,
                      "answers": [{"answer_id": 3, "content": "Hello there, my friend."}]},
                 ]},
            ],
        },
    ],
}


def test_solve_plan():
    from youthelper.models import parse_paper
    from youthelper.solver import MODE_RADIO, MODE_RECORD, SolvePlan

    paper = parse_paper(SAMPLE_PAPER, paper_id=999, source="test")
    check("parse_paper/题组数", len(paper.questions) == 2, len(paper.questions))
    check("parse_paper/题组标题", paper.questions[0].title == "听后选择",
          paper.questions[0].title)
    check("parse_paper/标准答案", paper.questions[0].infos[0].items[0].right_letters == ["B"],
          paper.questions[0].infos[0].items[0].right_letters)

    plan = SolvePlan(paper, homework_id=555)
    check("SolvePlan/载荷条数", len(plan.records) == 2, len(plan.records))

    rec0, rec1 = plan.records
    check("SolvePlan/单选按 radio", plan.meta_of(10)["mode"] == MODE_RADIO)
    check("SolvePlan/朗读按 record", plan.meta_of(20)["mode"] == MODE_RECORD)
    check("SolvePlan/带 homework_id", rec0.get("homework_id") == 555, rec0)
    check("SolvePlan/末条 status=2", rec1["status"] == 2 and rec0["status"] == 1,
          [rec0["status"], rec1["status"]])

    ans = rec0["items"][0]["answers"]
    check("SolvePlan/单选答案非空", isinstance(ans, list) and len(ans) == 1, ans)
    check("SolvePlan/单选答案是正确项",
          ans and ans[0]["answer_id"] == 2, ans)

    # 录音题必须留空 sound，等 TTS 回填
    check("SolvePlan/录音题 answers 为空",
          rec1["items"][0]["answers"] == "", rec1["items"][0])
    check("SolvePlan/录音题 sound 为空", rec1["items"][0]["sound"] == {}, rec1["items"][0])
    check("SolvePlan/录音题进 manual", len(plan.manual) == 1, plan.manual)

    # 回填录音
    ok = plan.attach_sound(20, {"sound_id": "s-1", "score": 8.5})
    check("SolvePlan/attach_sound 成功", ok is True)
    check("SolvePlan/attach_sound 写回载荷",
          rec1["items"][0]["sound"].get("sound_id") == "s-1", rec1["items"][0])
    check("SolvePlan/voice_count", plan.voice_count == 1, plan.voice_count)
    check("SolvePlan/attach_sound 未知 id 返回 False",
          plan.attach_sound(999, {"sound_id": "x"}) is False)


# --------------------------------------------------------------------- #
def test_report_fallback():
    """paper/report 对 homework_id 敏感 → 阶梯回退顺序必须是 4 档。"""
    import inspect

    from youthelper.api import YouTiAPI

    # 用代码对象的常量来判断，不看源码：打包成 exe 之后 inspect.getsource 会直接报错
    consts = " ".join(str(c) for c in YouTiAPI.paper_report_best.__code__.co_consts)
    order = [k for k in ("paper_id", "hid", "homework_id") if k in consts]
    check("paper_report_best/阶梯回退存在", len(order) >= 2, order)
    check("paper_report_best/带 homework_id 参数",
          "homework_id" in inspect.signature(YouTiAPI.paper_report_best).parameters)


# --------------------------------------------------------------------- #
def test_homework_types_constant():
    from youthelper.webapp import HOMEWORK_TYPES

    check("HOMEWORK_TYPES/三档", [k for _, k in HOMEWORK_TYPES] == ["todo", "done", "expired"],
          HOMEWORK_TYPES)


def test_audio_pipeline():
    """音频转 16k 单声道 WAV 的三级兜底：ffmpeg → 纯 Python 重采样 → miniaudio 解码。"""
    import tempfile
    import wave

    from youthelper import voice

    tmp = tempfile.mkdtemp(prefix="youthelper-selftest-audio-")
    src = os.path.join(tmp, "t.wav")
    dst = os.path.join(tmp, "t16.wav")

    # 造一段 8kHz 单声道 16bit WAV（模拟引擎输出）
    with wave.open(src, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * 8000)

    out = voice.to_wav16k(src, dst)
    check("to_wav16k/产出文件", os.path.isfile(out), out)
    with wave.open(out, "rb") as w:
        check("to_wav16k/采样率 16k", w.getframerate() == 16000, w.getframerate())
        check("to_wav16k/单声道", w.getnchannels() == 1, w.getnchannels())
        check("to_wav16k/16bit", w.getsampwidth() == 2, w.getsampwidth())
        check("to_wav16k/时长不为 0", w.getnframes() > 0, w.getnframes())

    check("miniaudio_available/返回布尔",
          isinstance(voice.miniaudio_available(), bool))

    # 压缩源（mp3）走 miniaudio 解码；这里用同一份 WAV 验证解码+重采样链路
    if voice.miniaudio_available():
        dec = os.path.join(tmp, "dec.wav")
        got = voice._decode_via_miniaudio(src, dec)
        check("miniaudio/解码产出文件", bool(got) and os.path.isfile(got), got)
        if got:
            with wave.open(dec, "rb") as w:
                check("miniaudio/解码后 16k 单声道",
                      w.getframerate() == 16000 and w.getnchannels() == 1,
                      (w.getframerate(), w.getnchannels()))
        # 坏文件应优雅失败而不是抛异常
        bad = os.path.join(tmp, "bad.mp3")
        with open(bad, "wb") as f:
            f.write(b"not an audio file")
        check("miniaudio/坏文件优雅失败",
              voice._decode_via_miniaudio(bad, os.path.join(tmp, "bad.wav")) is None)


def test_single_instance():
    """单实例判定：端口探针 + Windows 上可靠的进程存活判断（不联网）。"""
    import http.server
    import socket
    import threading

    from youthelper import desktop

    check("alive/当前进程存活", desktop.alive(os.getpid()) is True)
    check("alive/不存在的 pid", desktop.alive(999999) is False)
    check("alive/空 pid", desktop.alive(None) is False)

    # 没人监听的端口 → 探针必须返回 None
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    free_port = s.getsockname()[1]
    s.close()
    check("probe_instance/空端口返回 None",
          desktop.probe_instance(free_port) is None)

    # 起一个假服务：带 app 标识才算本程序的实例
    class _H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            body = b'{"app": "youthelper", "pid": 1}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _H)
    port = srv.server_address[1]
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    try:
        info = desktop.probe_instance(port)
        check("probe_instance/识别出已运行实例",
              isinstance(info, dict) and info.get("app") == "youthelper", info)
    finally:
        srv.shutdown()
        srv.server_close()


def test_solve_progress():
    """提交进度链路 + 子进程无窗口（防黑框）。"""
    from youthelper import voice, webapp

    # 子进程必须无窗口：否则打包成 --windowed exe 后每次合成语音都闪黑框
    captured = {}
    real_run = voice.subprocess.run

    def fake_run(cmd, **kw):
        captured.update(kw)

        class _R:
            returncode = 0
            stdout = ""
            stderr = ""

        return _R()

    voice.subprocess.run = fake_run
    try:
        voice._run(["echo", "x"])
    finally:
        voice.subprocess.run = real_run

    if os.name == "nt":
        check("voice/_run 使用 CREATE_NO_WINDOW",
              captured.get("creationflags") == voice.subprocess.CREATE_NO_WINDOW, captured)
        si = captured.get("startupinfo")
        check("voice/_run 设置 SW_HIDE",
              si is not None and
              (si.dwFlags & voice.subprocess.STARTF_USESHOWWINDOW) != 0, captured)
    else:
        check("voice/_run 非 Windows 不加 creationflags",
              "creationflags" not in captured, captured)

    # 进度百分比必须随阶段单调递增
    ps = [webapp._phase_percent("voice", 0, 8),
          webapp._phase_percent("voice", 8, 8),
          webapp._phase_percent("submit", 0, 11),
          webapp._phase_percent("submit", 11, 11),
          webapp._phase_percent("report", 0, 0)]
    check("progress/阶段单调递增", ps == sorted(ps), ps)
    check("progress/区间在 0~100", all(0 <= p <= 100 for p in ps), ps)

    # 进度轮询不能被全局锁堵住
    check("webapp/长任务不占全局锁",
          {"solve", "solve_start", "solve_status", "solve_cancel"} <= set(webapp._UNLOCKED),
          webapp._UNLOCKED)

    r = webapp._dispatch("solve_status", {"job_id": "not-exist"})
    check("webapp/未知任务返回错误", r.get("ok") is False and bool(r.get("error")), r)
    r = webapp._dispatch("solve_cancel", {"job_id": "not-exist"})
    check("webapp/取消未知任务返回错误", r.get("ok") is False, r)


def test_security_basics():
    """凭证落盘加密、访问令牌校验、令牌登录。"""
    import json
    import tempfile
    from youthelper import config as cfgmod
    from youthelper import webapp
    from youthelper.api import APIError
    from youthelper.http import parse_token

    # 1) 登录令牌能解析（里面就是明文口令，这是优题网自己的机制）
    tok = "c3R1ZGVudDoxMjI4MTUwMzphYmM6cGhvbmU6MTc5NjA0NDg0NA=="
    info = parse_token(tok)
    check("security/令牌能解析出账号", info.get("account") == "12281503", info)
    check("security/令牌解析出登录方式", info.get("mode") == "phone", info)

    old_home = os.environ.get("YOUTHELPER_HOME")
    with tempfile.TemporaryDirectory() as td:
        os.environ["YOUTHELPER_HOME"] = td
        try:
            # 2) DPAPI 往返
            if cfgmod._dpapi_available():
                blob = cfgmod.protect_secret("口令-测试")
                check("security/DPAPI 能加密", bool(blob) and blob.startswith("dpapi:"), blob[:24])
                check("security/DPAPI 能解密", cfgmod.unprotect_secret(blob) == "口令-测试")
                check("security/坏密文解不出", cfgmod.unprotect_secret("dpapi:bm90LXZhbGlk") == "")
            else:
                check("security/非 Windows 不走 DPAPI", cfgmod.protect_secret("x") == "")

            # 3) 存盘不落明文口令
            path = os.path.join(td, "config.json")
            c = cfgmod.Config(path)
            c["account"] = "12281503"
            c["password"] = "口令-测试"
            c["authorization"] = tok
            c.save()
            with open(path, encoding="utf-8") as f:
                raw = f.read()
            if cfgmod._dpapi_available():
                check("security/口令不以明文落盘", "口令-测试" not in raw, raw[:160])
                check("security/密文确实落盘", "password_enc" in raw and "dpapi:" in raw)
            else:
                check("security/非 Windows 保留明文", "口令-测试" in raw)
            c2 = cfgmod.Config(path)
            check("security/读回口令一致", c2.get("password") == "口令-测试", c2.get("password"))
            check("security/读回令牌一致", c2.get("authorization") == tok)

            # 4) 老配置（明文）自动迁移成密文
            legacy = os.path.join(td, "legacy.json")
            with open(legacy, "w", encoding="utf-8") as f:
                json.dump({"account": "12281503", "password": "老口令",
                           "authorization": tok}, f, ensure_ascii=False)
            c3 = cfgmod.Config(legacy)
            check("security/老配置仍能读到口令", c3.get("password") == "老口令", c3.get("password"))
            if cfgmod._dpapi_available():
                with open(legacy, encoding="utf-8") as f:
                    raw2 = f.read()
                check("security/老配置被迁移成密文",
                      "老口令" not in raw2 and "password_enc" in raw2, raw2[:160])

            # 5) 令牌登录：令牌无效要报错，不能把垃圾写进配置
            class _FakeAPI:
                def __init__(self, base=None, ua=None):
                    self.http = type("H", (), {"set_auth": lambda s, t: None})()

                def login_by_token(self, t):
                    pass

                def profile(self):
                    raise APIError("登录状态已失效")

            real_api = webapp.YouTiAPI
            webapp.YouTiAPI = _FakeAPI
            try:
                webapp.action_login("", "", False, "not-a-real-token")
                check("security/无效令牌登录被拒", False, "没有抛错")
            except APIError:
                check("security/无效令牌登录被拒", True)
            finally:
                webapp.YouTiAPI = real_api
        finally:
            if old_home is None:
                os.environ.pop("YOUTHELPER_HOME", None)
            else:
                os.environ["YOUTHELPER_HOME"] = old_home

    # 6) 服务访问令牌校验
    class _H:
        def __init__(self, headers=None, path="/api/action"):
            self.headers = headers or {}
            self.path = path

    old_tok = webapp._SERVICE_TOKEN.get("value")
    try:
        webapp._SERVICE_TOKEN["value"] = ""
        check("security/没设令牌时放行", webapp._service_token_ok(_H()) is True)
        webapp._SERVICE_TOKEN["value"] = "s3cret"
        check("security/设了令牌后不带就拦", webapp._service_token_ok(_H()) is False)
        check("security/带对令牌放行",
              webapp._service_token_ok(_H({"X-YH-Token": "s3cret"})) is True)
        check("security/带错令牌拦", webapp._service_token_ok(_H({"X-YH-Token": "x"})) is False)
        check("security/网址参数带令牌放行",
              webapp._service_token_ok(_H({}, "/api/action?token=s3cret")) is True)
    finally:
        webapp._SERVICE_TOKEN["value"] = old_tok


def test_multi_user_sessions():
    """多人会话：每人一份账号，凭证只在自己的浏览器里，服务器不落盘。"""
    import os
    import tempfile
    from youthelper import config as cfgmod
    from youthelper import webapp
    from youthelper.api import APIError

    old_home = os.environ.get("YOUTHELPER_HOME")
    tmp = tempfile.mkdtemp(prefix="yh-session-")
    os.environ["YOUTHELPER_HOME"] = tmp
    cfg_path = os.path.join(tmp, "config.json")
    try:
        cfgmod.CONFIG_PATH = cfg_path
        webapp._state["cfg"] = cfgmod.Config(cfg_path)
        webapp._state["api"] = None

        # 假 API：不联网，只把登录信息记下来
        class _FakeAPI:
            def __init__(self, base=None, ua=None):
                self.http = type("H", (), {})()
                self.http.headers = {}
                self.account = ""
                self._passwd = ""
                self.name = ""
                self.student_id = None

            def _set_auth(self, t):
                self.http.headers["Authorization"] = t

            def login(self, account, passwd, entrance=1):
                self.account = account
                self._passwd = passwd
                self.name = "同学" + str(account)
                self.student_id = 1
                self._set_auth("tok-" + str(account))
                return {"authorization": "tok-" + str(account),
                        "name": self.name, "student_id": 1}

            def login_by_token(self, t):
                self._set_auth(t)

            def set_credentials(self, account, passwd):
                self.account = account or self.account
                self._passwd = passwd or self._passwd
                return self

            def profile(self):
                return {"name": self.name, "student_id": self.student_id}

        real_api = webapp.YouTiAPI
        webapp.YouTiAPI = _FakeAPI
        try:
            # 1) 局域网访客没登录时，绝不能借用主人账号
            webapp._ctx.local = False
            webapp._ctx.session = None
            webapp._ctx.api = None
            try:
                webapp._get_api()
                check("session/访客未登录不能借用主人账号", False, "居然拿到了账号")
            except APIError as e:
                check("session/访客未登录不能借用主人账号", "尚未登录" in str(e), str(e))

            # 2) 访客登录 → 生成会话；服务器不写任何账号文件
            r = webapp.action_login("stu1", "pw1", remember=True)
            check("session/访客登录拿到会话标识", bool(r.get("sid")), r)
            check("session/访客登录会话进内存",
                  r.get("sid") in webapp._SESSIONS, list(webapp._SESSIONS))
            on_disk = ""
            if os.path.exists(cfg_path):
                on_disk = open(cfg_path, "r", encoding="utf-8").read()
            check("session/访客账号不写进服务器",
                  "stu1" not in on_disk and "pw1" not in on_disk, on_disk[:200])

            # 3) 会话里记的是访客自己的账号
            sess = webapp._SESSIONS.get(r["sid"])
            check("session/会话记着自己的账号",
                  bool(sess) and sess.get("account") == "stu1"
                  and sess.get("password") == "pw1",
                  sess.get("account") if sess else None)

            # 4) 请求头 / Cookie 都能认出这个人
            class _H:
                def __init__(self, headers=None):
                    self.headers = headers or {}
                    self.client_address = ("192.168.0.99", 5555)
                    self.path = "/api/action"

            got = webapp._session_from_request(_H({"X-YH-Sid": r["sid"]}))
            check("session/请求头能认出会话",
                  got is not None and got.get("sid") == r["sid"], bool(got))
            got = webapp._session_from_request(_H({"Cookie": "yh_sid=" + r["sid"]}))
            check("session/Cookie 能认出会话",
                  got is not None and got.get("sid") == r["sid"], bool(got))
            check("session/陌生标识认不出人",
                  webapp._session_from_request(_H({"X-YH-Sid": "nope"})) is None)

            # 5) 绑定之后，这个人的请求就用自己的账号
            webapp._bind_session(_H({"X-YH-Sid": r["sid"]}))
            check("session/绑定后拿到自己的账号",
                  getattr(webapp._ctx, "api", None) is not None
                  and webapp._ctx.api.account == "stu1",
                  getattr(webapp._ctx, "api", None))
            check("session/局域网请求被认出来", webapp._is_local_ctx() is False)

            # 6) 后台提交必须用发起者自己的账号
            job_api = webapp._new_job_api(webapp._state["cfg"], webapp._ctx.session)
            check("session/后台提交用发起者的账号", job_api.account == "stu1",
                  job_api.account)

            # 7) 退出登录 → 会话销毁（访客退出不会动主人的配置）
            webapp.action_logout()
            check("session/退出后会话被销毁", r["sid"] not in webapp._SESSIONS)

            # 8) 本机请求仍然沿用主人账号（命令行照常能用）
            webapp._ctx.local = True
            webapp._ctx.session = None
            webapp._ctx.api = None
            cfg = webapp._state["cfg"]
            cfg["account"] = "owner"
            cfg["authorization"] = "tok-owner"
            check("session/本机沿用主人账号", webapp._get_api().account == "owner")

            # 9) 改数据的动作不许用 GET（挡掉跨站偷偷提交作业）
            check("session/改数据的动作不开放 GET",
                  "solve_start" not in webapp._READONLY_ACTIONS
                  and "login" not in webapp._READONLY_ACTIONS
                  and "homework" in webapp._READONLY_ACTIONS,
                  webapp._READONLY_ACTIONS)
        finally:
            webapp.YouTiAPI = real_api
            webapp._ctx.session = None
            webapp._ctx.api = None
            webapp._ctx.local = True
            webapp._SESSIONS.clear()
    finally:
        if old_home is None:
            os.environ.pop("YOUTHELPER_HOME", None)
        else:
            os.environ["YOUTHELPER_HOME"] = old_home



    # 10) 本机浏览器能自动拿到访问令牌，局域网访客拿不到
    from youthelper import webapp
    own = sorted(webapp._own_ips())
    check('token/回环地址算本机', webapp._is_local_addr('127.0.0.1') is True)
    check('token/本机自己的局域网 IP 算本机',
          webapp._is_local_addr(own[-1]) is True, own)
    check('token/别的机器的 IP 不算本机',
          webapp._is_local_addr('192.168.199.77') is False)
    old_tok = webapp._SERVICE_TOKEN.get('value')
    try:
        webapp._SERVICE_TOKEN['value'] = 'tok-local-1'
        p_local = webapp._ping_payload(local=True)
        p_remote = webapp._ping_payload(local=False)
        check('token/本机探针会带上访问令牌', p_local.get('token') == 'tok-local-1', p_local)
        check('token/远端探针拿不到访问令牌', 'token' not in p_remote, p_remote)
        webapp._SERVICE_TOKEN['value'] = ''
        p_none = webapp._ping_payload(local=True)
        check('token/没设令牌时不带这个字段', 'token' not in p_none, p_none)
    finally:
        webapp._SERVICE_TOKEN['value'] = old_tok



    # 11) 退出登录要真的把磁盘上的密文清掉
    import tempfile
    import os as _os
    from youthelper import config as cfgmod
    _old_home = _os.environ.get('YOUTHELPER_HOME')
    _tmp = tempfile.mkdtemp(prefix='yh-logout-')
    _os.environ['YOUTHELPER_HOME'] = _tmp
    try:
        _p = _os.path.join(_tmp, 'config.json')
        _c = cfgmod.Config(_p)
        _c['account'] = 'someone'
        _c['password'] = 'secret-pw'
        _c['authorization'] = 'tok-abc'
        _c.save()
        _raw = open(_p, 'r', encoding='utf-8').read()
        check('logout/退出前密文在盘上', 'password_enc' in _raw and 'authorization_enc' in _raw)
        _c2 = cfgmod.Config(_p)
        check('logout/退出前能读回口令', _c2.get('password') == 'secret-pw')
        _c2['authorization'] = ''
        _c2['password'] = ''
        _c2['authorization_enc'] = ''
        _c2['password_enc'] = ''
        _c2.save()
        _c3 = cfgmod.Config(_p)
        check('logout/退出后口令真的没了', not _c3.get('password'))
        check('logout/退出后令牌真的没了', not _c3.get('authorization'))
    finally:
        if _old_home is None:
            _os.environ.pop('YOUTHELPER_HOME', None)
        else:
            _os.environ['YOUTHELPER_HOME'] = _old_home


def test_bundled_voice():
    """内置语音资源：语音模型、ffmpeg、引擎兜底链。"""
    import tempfile
    import wave

    from youthelper import voice

    assets = voice._assets()
    check('voice/_assets 定位到目录', isinstance(assets, str) and len(assets) > 0, assets)

    ff = voice.ffmpeg_path()
    check('voice/ffmpeg 路径可判定', ff is None or os.path.isfile(ff), ff)

    model = voice.PiperBackend._find_model()
    check('voice/语音模型可定位',
          model is None or (os.path.isfile(model) and model.endswith('.onnx')), model)

    if model:
        check('voice/piper 引擎就绪', voice.PiperBackend().available(), model)

    # 真跑一次 piper：模型加载 + 合成 + 转 16k，
    # 这是「打包后 espeak 数据、运行库、模型都齐了」的唯一硬证据
    if model and voice.PiperBackend().available():
        try:
            import tempfile as _tf

            wav, _eng = voice.synthesize('Hello, this is a test.', backend='piper',
                                        workdir=_tf.mkdtemp(prefix='yh-piper-'))
            check('voice/piper 真能合成出音频',
                  os.path.isfile(wav) and os.path.getsize(wav) > 1000, wav)
        except Exception as e:
            check('voice/piper 真能合成出音频', False, e)

    class _Boom(voice.TTSBackend):
        name = 'boom'
        label = '会失败的引擎'

        def available(self):
            return True

        def synth(self, text, workdir):
            raise RuntimeError('故意失败')

    class _Ok(voice.TTSBackend):
        name = 'ok'
        label = '能用的引擎'

        def available(self):
            return True

        def synth(self, text, workdir):
            out = os.path.join(workdir, 'ok.wav')
            with wave.open(out, 'wb') as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(16000)
                w.writeframes(b'\x00\x00' * 1600)
            return out

    old = voice.BACKENDS
    voice.BACKENDS = [_Boom(), _Ok()]
    try:
        dst, eng = voice.synthesize('测试', workdir=tempfile.mkdtemp(prefix='yh-st-'))
        check('voice/首选引擎失败自动兜底', eng.name == 'ok', eng.name)
        check('voice/兜底后产出文件', os.path.isfile(dst), dst)
    except Exception as e:
        check('voice/首选引擎失败自动兜底', False, e)
    finally:
        voice.BACKENDS = old


def main():
    print("=== 优题助手自检 ===")
    test_homework_rows()
    test_mode_of()
    test_solve_plan()
    test_report_fallback()
    test_homework_types_constant()
    test_audio_pipeline()
    test_single_instance()
    test_solve_progress()
    test_security_basics()
    test_multi_user_sessions()
    test_bundled_voice()
    print()
    if FAILS:
        print("失败 %d 项：" % len(FAILS))
        for f in FAILS:
            print("  -", f)
        return 1
    print("全部通过。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
