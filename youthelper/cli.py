"""优题助手 · 命令行入口。

    python -m youthelper login
    python -m youthelper whoami
    python -m youthelper homework
    python -m youthelper library
    python -m youthelper paper 37851
    python -m youthelper extract 37851 -o 答案册.html
    python -m youthelper solve 37851 --submit
    python -m youthelper web
"""
import argparse
import getpass
import json
import os
import sys
import time

from .api import APIError, YouTiAPI, homework_rows, load_paper
from .engine import solve_paper
from .config import Config
from .exporter import export, paper_text
from .solver import SolvePlan
from .voice import BACKENDS, detect_backends, ffmpeg_path, miniaudio_available

C = {"g": "\033[32m", "y": "\033[33m", "r": "\033[31m", "b": "\033[36m",
     "d": "\033[90m", "x": "\033[0m", "B": "\033[1m"}


def _c(text, color):
    if not sys.stdout.isatty() or color not in C:
        return text
    return f"{C[color]}{text}{C['x']}"


def info(msg):
    print(_c("• ", "b") + msg)


def ok(msg):
    print(_c("✔ ", "g") + msg)


def warn(msg):
    print(_c("! ", "y") + msg)


def err(msg):
    print(_c("✘ ", "r") + msg, file=sys.stderr)


# --------------------------------------------------------------------- 登录
def api_from_config(cfg, require_login=True):
    """按配置构造已登录的 API 对象。"""
    api = YouTiAPI(base=cfg.get("base_url"))

    if cfg.get("authorization"):
        api.login_by_token(cfg["authorization"])
        api.set_credentials(cfg.get("account"), cfg.get("password"))
        try:
            api.profile()
            return api
        except APIError:
            pass  # 令牌失效，走口令重新登录

    if cfg.can_auto_login:
        data = api.login(cfg["account"], cfg["password"])
        _save_session(cfg, api, data)
        return api

    if require_login:
        raise APIError("尚未登录，请先执行： python -m youthelper login")
    return api


def _save_session(cfg, api, data):
    cfg["authorization"] = data.get("authorization") or ""
    cfg["student_id"] = data.get("student_id")
    cfg["name"] = data.get("name") or ""
    cfg["last_login"] = int(time.time())
    cfg.save()


def cmd_login(args):
    cfg = Config()
    # 只给登录令牌：不需要口令，也不必知道口令
    token = getattr(args, "authorization", "") or ""
    if token:
        from .http import parse_token
        api = YouTiAPI(base=cfg.get("base_url"))
        api.login_by_token(token)
        try:
            prof = api.profile()
        except APIError as e:
            err("登录令牌无效或已过期（别处重新登录就会失效）：%s" % e)
            return 1
        cfg["authorization"] = token
        cfg["account"] = (args.account or parse_token(token).get("account")
                          or cfg.get("account") or "")
        cfg["name"] = prof.get("name") or ""
        cfg.save()
        ok("已用登录令牌登录：%s" % (cfg["name"] or cfg["account"]))
        return 0
    account = args.account or cfg.get("account")
    if not account:
        account = input("手机号：").strip()
    password = args.password
    if not password:
        if cfg.get("account") == account and cfg.get("password") and \
                not args.no_saved_password:
            password = cfg["password"]
            info("使用已保存的口令")
        else:
            password = getpass.getpass("密码：")
    api = YouTiAPI(base=cfg.get("base_url"))
    try:
        data = api.login(account, password)
    except APIError as e:
        err(str(e))
        return 1
    _save_session(cfg, api, data)
    cfg["account"] = account
    if args.remember or args.password:
        cfg["password"] = password
        cfg["remember_password"] = True
    cfg.save()
    ok(f"登录成功：{data.get('name') or account}  (student_id={data.get('student_id')})")
    if not cfg.get("password"):
        info("提示：加 --remember 可保存口令，下次免输入（口令仅保存在本机 ~/.youthelper/config.json）")
    return 0


def cmd_whoami(args):
    cfg = Config()
    api = api_from_config(cfg)
    p = api.profile()
    ok(f"{p.get('name')}  手机号 {p.get('phone')}  student_id={p.get('id')}")
    info(f"学校：{p.get('school') or '—'}   班级：{p.get('classes') or '—'}")
    info(f"待办作业 {p.get('homework_number')} ｜ 待考模拟 {p.get('exam_number')} "
         f"｜ 错题 {p.get('wrongnote_number')}")
    return 0


# ----------------------------------------------------------------- 作业列表
def cmd_homework(args):
    cfg = Config()
    api = api_from_config(cfg)
    cat = args.cat or "homework"
    # 官方 App 的页签：1=未完成 2=已完成 3=已过期
    labels = {1: "未完成", 2: "已完成", 3: "已过期"}
    try:
        only = int(args.type) if args.type else None
    except (TypeError, ValueError):
        only = None
    types = (only,) if only in (1, 2, 3) else (1, 2, 3)
    total = 0
    makeup = 0
    for t in types:
        try:
            data = api.homework_list(type_=t, cat=cat)
        except APIError as e:
            err(f"{labels[t]}：{e}")
            continue
        rows = homework_rows(data)
        if not rows:
            continue
        print(_c(f"\n▌ {labels[t]}（{len(rows)}）", "B"))
        for h in rows:
            total += 1
            if h.get("make_up"):
                makeup += 1
                print(_c(f"  · {h['name']}　[可补交]", "y"))
            else:
                print(f"  · {h['name']}")
            if h.get("copy_time"):
                print(_c(f"      截止 {h['copy_time']}", "d"))
    if not total:
        info("当前账号没有作业。")
        return 0
    ok(f"共 {total} 条" + (f"，其中 {makeup} 条可补交" if makeup else ""))
    return 0


def _print_homework(h):
    if not isinstance(h, dict):
        return
    name = h.get("paper_name") or h.get("name") or h.get("homework_name") or "(未命名)"
    hid = h.get("homework_id") or h.get("id") or ""
    pid = h.get("paper_id") or ""
    status = h.get("status") or h.get("homework_status") or ""
    start = h.get("start_time") or ""
    end = h.get("end_time") or ""
    line = f"  • [{hid}] {name}"
    if pid:
        line += f"  (paper_id={pid})"
    print(line)
    bits = [b for b in (status, f"{start} ~ {end}" if start and end else start) if b]
    if bits:
        print(_c("      " + " ｜ ".join(bits), "d"))


# ----------------------------------------------------------------- 题库浏览
def cmd_library(args):
    cfg = Config()
    api = api_from_config(cfg, require_login=False)
    vsets = api.library_versionsets()
    if not vsets:
        warn("公开题库为空")
        return 0
    if args.versionset:
        target = args.versionset
    else:
        for v in vsets:
            print(f"  [{v.get('id')}] {v.get('name')}  ({v.get('level')}, {v.get('time')})")
        target = vsets[0].get("id")
        info(f"默认展示版本集 {target} 的试卷（可用 --versionset 切换）")
    papers = api.library_papers(target)
    for p in papers:
        print(f"  [{p.get('id')}] {p.get('name')}  · {p.get('grade')} · {p.get('cat')}")
    ok(f"共 {len(papers)} 份试卷")
    return 0


# ----------------------------------------------------------------- 试卷读取
def cmd_paper(args):
    cfg = Config()
    api = api_from_config(cfg, require_login=False)
    paper = load_paper(api, args.paper_id, args.source, args.homework_id,
                       warn=lambda m: warn(m + "，尝试下一种方式"))
    print(paper_text(paper))
    return 0


# ----------------------------------------------------------------- 导出
def cmd_extract(args):
    cfg = Config()
    api = api_from_config(cfg, require_login=False)
    paper = load_paper(api, args.paper_id, args.source, args.homework_id,
                       warn=lambda m: warn(m + "，尝试下一种方式"))
    plan = SolvePlan(paper, args.homework_id)
    content = export(paper, args.format, plan)
    if args.output:
        path = os.path.abspath(args.output)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        ok(f"已导出 {args.format.upper()} → {path}")
        info(f"标准答案覆盖：客观题 {plan.auto_count} 道，需真人录音 {plan.manual_count} 道")
    else:
        print(content)
    return 0


# ----------------------------------------------------------------- 自动作答
def cmd_solve(args):
    cfg = Config()
    api = api_from_config(cfg)
    use_voice = not args.no_voice

    def progress(msg):
        print(_c("  · ", "d") + msg)

    try:
        res = solve_paper(api, args.paper_id, args.source, args.homework_id,
                           submit=args.submit, use_voice=use_voice,
                           tts_backend=args.tts, voice=args.voice, on_progress=progress,
                           tts_cmd=getattr(args, 'tts_cmd', None))
    except APIError as e:
        err(str(e))
        return 2

    paper, plan = res.paper, res.plan
    print(_c(f"\n《{paper.paper_name}》 自动作答方案", "B"))
    info(f"题目 {len(paper.items)} 道 ｜ 客观题自动作答 {plan.auto_count} 道 ｜ "
         f"口语题合成录音 {len(res.voice_tasks)} 道")
    if res.engine:
        info(f"语音引擎：{res.engine}")
    voice_failed = False
    for t in res.voice_tasks:
        if t.ok:
            print(_c(f"  · {t.info.type_name}：语音评分 {t.score}", "g"))
        else:
            voice_failed = True
            first = (t.error or "未完成").split("\n")[0]
            print(_c(f"  · {t.info.type_name}：{first}", "y"))
    if voice_failed:
        print(_c("    └ 装好 TTS 引擎后重跑即可（python3 -m youthelper doctor 查看安装建议）", "d"))
    for q, i in plan.skipped:
        print(_c(f"  · {i.type_name}：该题型无标准答案，已跳过", "d"))

    if not args.submit:
        warn("当前为「演练模式」，不会向服务器提交任何作答。")
        info("确认无误后加 --submit 真正提交。")
        if args.dump:
            print(json.dumps(plan.records, ensure_ascii=False, indent=2))
        return 0

    if not args.yes:
        ans = input(_c("确认提交到优题网？(yes/no) ", "y")).strip().lower()
        if ans not in ("y", "yes"):
            info("已取消。")
            return 0

    ok(f"已提交 {res.submitted}/{len(plan.records)} 个题组")
    for x in res.records_detail:
        if not x["ok"]:
            err(f"  · {x.get('group', '')} {x.get('type', '')}：{x.get('error')}")
    ver = res.verified or {}
    if ver.get("checked"):
        ok(f"服务端复查：{ver['done']}/{ver['total']} 题已记录为已作答")
    elif ver.get("note"):
        info(f"复查：{ver['note']}")
    if res.report:
        ok(f"成绩：{res.report['total']} / {res.report['full']}")
        for t in res.report.get("types") or []:
            print(_c(f"    {t.get('name'):<10} {t.get('total')}/{t.get('full')}", "d"))
        if res.report.get("score_id"):
            info(f"成绩单号 {res.report['score_id']}　交卷时间 {res.report.get('time_end')}")
    elif res.report_error:
        err(f"获取成绩失败：{res.report_error}")
    for n in res.notes:
        info(f"提示：{n}")
    for e in res.errors:
        err(e)
    return 0


def cmd_voice(args):
    """单独测试语音链路：合成 + 评分。"""
    cfg = Config()
    api = api_from_config(cfg)
    paper = load_paper(api, args.paper_id, args.source, args.homework_id)
    from .voice_solver import collect_tasks, run_task

    tasks = collect_tasks(paper)
    if not tasks:
        warn("这份试卷没有需要录音的题。")
        return 0
    import tempfile
    tmp = tempfile.mkdtemp(prefix="youthelper-voice-")
    for t in tasks:
        info(f"{t.info.type_name}：文本 {len(t.text)} 字")
        print(_c(f"    {t.text[:120]}", "d"))
        run_task(api, t, backend=args.tts, voice=args.voice, workdir=tmp,
                   cmd=getattr(args, 'tts_cmd', None))
        if t.ok:
            ok(f"    语音评分：{t.score}  (engine={t.engine})")
        else:
            err(f"    失败：{t.error}")
    return 0


def cmd_selftest(args):
    """跑一遍不联网的核心逻辑单元测试。"""
    from . import selftest

    rc = selftest.main()
    return rc


def cmd_doctor(args):
    """体检：检查 TTS 引擎与音频工具链。"""
    print(_c("优题助手 · 环境体检", "B"))
    print()
    print("语音引擎（按优先级）：")
    avail = detect_backends()
    for b in BACKENDS:
        mark = _c("✔ 可用", "g") if b in avail else _c("✘ 不可用", "r")
        extra = f"  ({b.detail()})" if b.available() else f"  → {b.hint}"
        print(f"  {mark}  {b.label}{extra}")
    if not avail:
        print()
        print(_c("  没有任何可用引擎，安装其中之一即可：", "y"))
        from .voice import install_hint
        print(install_hint())
    print()
    ff = ffmpeg_path()
    if ff:
        print(f"音频转换 ffmpeg：{_c('✔ ' + ff, 'g')}")
    else:
        print(f"音频转换 ffmpeg：{_c('✘ 未安装（可选，不影响 edge-tts）', 'y')}")
        print("     Windows: winget install ffmpeg    macOS: brew install ffmpeg")
        print("     Debian/Ubuntu: apt install ffmpeg")
    if miniaudio_available():
        print(f"音频解码 miniaudio：{_c('✔ 可用（纯 Python 解 mp3，无需 ffmpeg）', 'g')}")
    else:
        print(f"音频解码 miniaudio：{_c('✘ 未安装', 'y')}  → pip install miniaudio")
    print()
    import shutil
    print(f"Python：{sys.version.split()[0]}  ({sys.executable})")
    print(f"配置目录：{Config().path}")
    return 0


# ----------------------------------------------------------------- Web UI
def cmd_web(args):
    from .webapp import serve
    serve(host=args.host, port=args.port, open_browser=not args.no_browser,
          token=getattr(args, "token", None))
    return 0


def cmd_logout(args):
    cfg = Config()
    cfg["authorization"] = ""
    cfg["password"] = ""
    cfg["remember_password"] = False
    cfg.save()
    ok("已退出登录（本地令牌与口令已清除）。")
    return 0


# --------------------------------------------------------------------- 解析
def build_parser():
    p = argparse.ArgumentParser(
        prog="youthelper",
        description="优题助手 —— 优题网（youti99.com）作业答案提取与自动作答工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="示例：\n"
               "  python -m youthelper login --remember\n"
               "  python -m youthelper homework\n"
               "  python -m youthelper extract 37851 -o 答案册.html\n"
               "  python -m youthelper solve 37851 --submit\n"
               "  python -m youthelper web\n")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("login", help="登录学生账号")
    s.add_argument("--account", help="手机号")
    s.add_argument("--password", help="口令（不传则交互输入）")
    s.add_argument("--remember", action="store_true", help="记住口令")
    s.add_argument("--no-saved-password", action="store_true", help="忽略已保存的口令")
    s.add_argument("--authorization", help="直接用登录令牌登录（不需要口令）")
    s.set_defaults(func=cmd_login)

    s = sub.add_parser("whoami", help="查看当前账号与待办统计")
    s.set_defaults(func=cmd_whoami)

    s = sub.add_parser("homework", help="列出我的作业（未完成 / 已完成 / 已过期，可补交条目标 [可补交]）")
    s.add_argument("--type", type=int, default=0,
                   help="只看某一页签：1=未完成 2=已完成 3=已过期（默认全部）")
    s.add_argument("--cat", default="", help="来源分类：homework=作业（默认） / exam=模拟考试")
    s.set_defaults(func=cmd_homework)

    s = sub.add_parser("library", help="浏览公开题库")
    s.add_argument("--versionset", type=int, help="版本集 id")
    s.set_defaults(func=cmd_library)

    s = sub.add_parser("paper", help="在终端查看试卷与标准答案")
    s.add_argument("paper_id", type=int)
    s.add_argument("--source", choices=["auto", "public", "homework"], default="auto")
    s.add_argument("--homework-id", dest="homework_id")
    s.set_defaults(func=cmd_paper)

    s = sub.add_parser("extract", help="导出答案册")
    s.add_argument("paper_id", type=int)
    s.add_argument("-o", "--output", help="输出文件（缺省打印到屏幕）")
    s.add_argument("-f", "--format", default="html",
                   choices=["html", "md", "json", "csv", "txt"])
    s.add_argument("--source", choices=["auto", "public", "homework"], default="auto")
    s.add_argument("--homework-id", dest="homework_id")
    s.set_defaults(func=cmd_extract)

    s = sub.add_parser("solve", help="自动作答（默认演练模式）")
    s.add_argument("paper_id", type=int)
    s.add_argument("--submit", action="store_true", help="真正提交")
    s.add_argument("-y", "--yes", action="store_true", help="跳过确认")
    s.add_argument("--dump", action="store_true", help="打印提交载荷 JSON")
    s.add_argument("--no-voice", action="store_true",
                   help="不合成语音（只自动作答客观题，口语题留空）")
    s.add_argument("--tts", help="强制指定 TTS 引擎（edge / piper / system / cmd）")
    s.add_argument("--tts-cmd", dest="tts_cmd",
                   help="自定义 TTS 命令模板，占位符 {text_file} {out}")
    s.add_argument("--voice", help="覆盖音色，如 en-US-AriaNeural")
    s.add_argument("--source", choices=["auto", "public", "homework"], default="auto")
    s.add_argument("--homework-id", dest="homework_id")
    s.set_defaults(func=cmd_solve)

    s = sub.add_parser("voice", help="测试语音链路（合成 + 评分），不提交")
    s.add_argument("paper_id", type=int)
    s.add_argument("--tts", help="强制指定 TTS 引擎（edge / piper / system / cmd）")
    s.add_argument("--tts-cmd", dest="tts_cmd",
                   help="自定义 TTS 命令模板，占位符 {text_file} {out}")
    s.add_argument("--voice", help="覆盖音色，如 en-US-AriaNeural")
    s.add_argument("--source", choices=["auto", "public", "homework"], default="auto")
    s.add_argument("--homework-id", dest="homework_id")
    s.set_defaults(func=cmd_voice)

    s = sub.add_parser("doctor", help="体检：检查 TTS 引擎与音频工具链")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("selftest", help="自检：跑一遍不联网的核心逻辑单元测试")
    s.set_defaults(func=cmd_selftest)

    s = sub.add_parser("web", help="启动本地网页界面")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8770)
    s.add_argument("--token", default="", help="访问令牌：设了之后所有接口都要带这个令牌")
    s.add_argument("--no-browser", action="store_true")
    s.set_defaults(func=cmd_web)

    s = sub.add_parser("logout", help="清除本地登录信息")
    s.set_defaults(func=cmd_logout)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    try:
        return args.func(args) or 0
    except APIError as e:
        err(str(e))
        return 2
    except KeyboardInterrupt:
        print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
