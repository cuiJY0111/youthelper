"""导出答案册：HTML / Markdown / JSON / CSV。"""
import csv
import html
import io
import json

from .models import stem_of
from .solver import mode_of


def script_label(info):
    """听力原文块的标题：朗读类题型的原文即朗读材料。"""
    return "朗读文本" if info.type == 6 else "听力原文"


# ---------------------------------------------------------------- 文本摘要
def paper_text(paper):
    """纯文本答案册（终端友好）。"""
    out = []
    out.append(f"《{paper.paper_name}》  paper_id={paper.paper_id}")
    if paper.cat:
        out.append(f"分类 {paper.cat}    题目 {len(paper.items)} 道 / 满分 {paper.total_score}")
    for q in paper.questions:
        title = q.title or (q.content.split("\n")[0][:30] if q.content else "")
        out.append("")
        out.append(f"── {title or '题组'} " + "─" * max(0, 46 - len(title)))
        for info in q.infos:
            if info.content:
                out.append(f"  ▸ {info.content[:80]}")
            if info.tapescripts:
                out.append(f"  【{script_label(info)}】")
                for line in info.tapescripts.split("\n"):
                    out.append(f"      {line}")
            if info.ref_text and info.ref_text != info.tapescripts:
                out.append(f"  【参考文本】 {info.ref_text[:120]}…")
            if info.audio:
                out.append(f"  【音频】 {info.audio}")
            for it in info.items:
                out.append("  " + stem_of(it))
                if it.is_objective:
                    right = "、".join(it.right_letters)
                    out.append(f"       ✔ 标准答案：{right}")
                    for a in it.answers:
                        mark = "★" if a.is_right else " "
                        out.append(f"       {mark} {a.content}")
                elif it.references:
                    out.append(f"       ▸ 参考答案：{it.references[0][:120]}")
    return "\n".join(out)


# ---------------------------------------------------------------- Markdown
def paper_markdown(paper):
    out = [f"# {paper.paper_name}", ""]
    if paper.cat:
        out.append(f"> 分类 {paper.cat} ｜ 题目 {len(paper.items)} 道 ｜ 满分 {paper.total_score}")
    out.append("")
    for q in paper.questions:
        title = q.title or (q.content.split("\n")[0][:30] if q.content else "题组")
        out.append(f"## {title}")
        if q.content:
            out.append("")
            out.append("```")
            out.append(q.content)
            out.append("```")
        for info in q.infos:
            if info.content:
                out.append(f"**{info.content}**")
            if info.tapescripts:
                out.append("")
                out.append("<details><summary>听力原文</summary>")
                out.append("")
                out.append("```")
                out.append(info.tapescripts)
                out.append("```")
                out.append("")
                out.append("</details>")
            if info.ref_text and info.ref_text != info.tapescripts:
                out.append("")
                out.append("<details><summary>参考文本</summary>")
                out.append("")
                out.append(info.ref_text)
                out.append("")
                out.append("</details>")
            if info.audio:
                out.append("")
                out.append(f"🔊 音频：{info.audio}")
            for it in info.items:
                out.append("")
                out.append(f"**{stem_of(it)}**")
                if it.is_objective:
                    out.append("")
                    out.append(f"- 答案：**{ '、'.join(it.right_letters) }**")
                    for a in it.answers:
                        mark = "✅" if a.is_right else "⬜"
                        out.append(f"  - {mark} {a.content}")
                elif it.references:
                    out.append("")
                    out.append(f"- 参考答案：{it.references[0]}")
            out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------- JSON
def paper_json(paper, plan=None):
    data = {
        "paper_id": paper.paper_id,
        "paper_name": paper.paper_name,
        "cat": paper.cat,
        "source": paper.source,
        "total_score": paper.total_score,
        "questions": [],
    }
    for q in paper.questions:
        qd = {"qs_id": q.qs_id, "sort": q.sort, "title": q.title,
              "content": q.content, "infos": []}
        for info in q.infos:
            idict = {
                "info_id": info.info_id, "sort": info.sort, "type": info.type,
                "type_name": info.type_name, "content": info.content,
                "tapescripts": info.tapescripts, "ref_text": info.ref_text,
                "audio": info.audio, "mode": mode_of(info.type), "items": [],
            }
            for it in info.items:
                idict["items"].append({
                    "item_id": it.item_id, "sort": it.sort, "content": it.content,
                    "score": it.score,
                    "answers": [{"answer_id": a.answer_id, "content": a.content,
                                 "is_right": a.is_right} for a in it.answers],
                    "standard_answer": "、".join(it.right_letters) if it.is_objective else "",
                    "reference": it.references[0] if it.references else "",
                })
            qd["infos"].append(idict)
        data["questions"].append(qd)
    if plan is not None:
        data["solve_plan"] = plan.summary()
    return json.dumps(data, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- CSV
def paper_csv(paper):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["题组", "小题组", "题号", "题干", "选项", "标准答案", "参考答案", "分值", "音频"])
    for q in paper.questions:
        for info in q.infos:
            for it in info.items:
                opts = " | ".join(a.content for a in it.answers)
                right = "、".join(it.right_letters)
                ref = it.references[0] if it.references else ""
                w.writerow([q.title, info.content, it.sort, it.content, opts, right, ref,
                            it.score, info.audio])
    return buf.getvalue()


# ---------------------------------------------------------------- HTML
_HTML_CSS = """
:root{--bg:#0f1420;--panel:#171d2b;--line:#26304a;--fg:#e8ecf6;--dim:#8b97b4;
--ok:#31d0aa;--warn:#ffb454;--accent:#4da3ff;--pink:#ff6b9d}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);
font:15px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:28px 20px 80px}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;margin-bottom:6px}
h1{font-size:22px;margin:0}
h2{font-size:18px;margin:26px 0 10px;padding-left:11px;border-left:3px solid var(--accent)}
h3{font-size:15px;margin:16px 0 8px;color:var(--dim);font-weight:600}
.meta{color:var(--dim);font-size:13px}
.pill{padding:3px 11px;border-radius:99px;font-size:12px;border:1px solid var(--line);
background:var(--panel);color:var(--dim)}
.pill.ok{color:var(--ok);border-color:#1d5c4e}
.pill.warn{color:var(--warn);border-color:#5c4a20}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;
padding:16px 18px;margin:12px 0}
.qtext{white-space:pre-wrap;background:#121828;border:1px solid var(--line);
border-radius:8px;padding:10px 12px;font-size:13px;color:var(--dim);margin:8px 0}
.script{white-space:pre-wrap;background:#101827;border-left:3px solid #2f6f5e;
padding:10px 14px;border-radius:0 8px 8px 0;margin:8px 0;font-size:14px}
.item{border:1px solid var(--line);border-radius:9px;padding:11px 14px;margin:9px 0;background:#141a29}
.item .stem{font-weight:600}
.opt{font-size:14px;color:var(--dim);margin:3px 0 3px 14px}
.opt.right{color:var(--ok);font-weight:600}
.ans{color:var(--ok);font-weight:700;margin-left:10px;font-size:14px}
audio{height:32px;vertical-align:middle;max-width:320px}
audio::-webkit-media-controls-panel{background:#1b2438}
a{color:var(--accent)}
code{background:#121828;padding:1px 6px;border-radius:4px;font-size:13px}
.ref{color:var(--pink);font-size:13.5px;white-space:pre-wrap}
.tag{font-size:11px;padding:1px 7px;border-radius:4px;background:#22304a;color:var(--dim);
margin-left:8px;vertical-align:2px}
footer{margin-top:40px;color:var(--dim);font-size:12px;border-top:1px solid var(--line);
padding-top:14px}
"""


def paper_html(paper, plan=None):
    e = html.escape
    out = io.StringIO()
    out.write("<!DOCTYPE html><html lang=zh-CN><head><meta charset=utf-8>")
    out.write(f"<title>{e(paper.paper_name)} · 优题答案册</title>")
    out.write("<style>" + _HTML_CSS + "</style></head><body><div class=wrap>")
    out.write(f"<header><h1>{e(paper.paper_name)}</h1>")
    out.write(f"<span class=pill>paper_id {paper.paper_id}</span>")
    if paper.cat:
        out.write(f"<span class=pill>{e(paper.cat)}</span>")
    out.write(f"<span class=pill>题目 {len(paper.items)} 道</span>")
    out.write(f"<span class=pill>满分 {paper.total_score}</span>")
    if plan:
        out.write(f"<span class=pill ok>可自动作答 {plan.auto_count}</span>")
        out.write(f"<span class=pill warn>需录音 {plan.manual_count}</span>")
    out.write("</header>")

    for q in paper.questions:
        title = q.title or (q.content.split("\n")[0][:30] if q.content else "题组")
        out.write(f"<h2>{e(title)}</h2>")
        if q.content:
            out.write(f"<div class=qtext>{e(q.content)}</div>")
        for info in q.infos:
            mode = mode_of(info.type)
            out.write("<div class=card>")
            head = info.content or info.type_name
            out.write(f"<h3>{e(head)} <span class=tag>{e(info.type_name)}</span>")
            if mode == "record":
                out.write("<span class=tag>需真人录音</span>")
            out.write("</h3>")
            if info.audio:
                out.write(f"<div>🔊 <audio controls preload=none src=\"{e(info.audio)}\"></audio></div>")
            if info.tapescripts:
                out.write(f"<details open><summary><b>{script_label(info)}</b></summary>")
                out.write(f"<div class=script>{e(info.tapescripts)}</div></details>")
            if info.ref_text and info.ref_text != info.tapescripts:
                out.write("<details><summary><b>参考文本</b></summary>")
                out.write(f"<div class=ref>{e(info.ref_text)}</div></details>")
            for it in info.items:
                out.write("<div class=item>")
                out.write(f"<div class=stem>{e(stem_of(it))}</div>")
                if it.is_objective:
                    out.write(f"<div class=ans>标准答案：{e('、'.join(it.right_letters))}</div>")
                    for a in it.answers:
                        cls = "opt right" if a.is_right else "opt"
                        mark = "★ " if a.is_right else "　"
                        out.write(f"<div class={cls}>{mark}{e(a.content)}</div>")
                elif it.references:
                    out.write(f"<div class=ref>参考答案：{e(it.references[0])}</div>")
                out.write("</div>")
            out.write("</div>")
    out.write("<footer>由「优题助手」生成 · 数据来源于优题网官方接口</footer>")
    out.write("</div></body></html>")
    return out.getvalue()


# ---------------------------------------------------------------- 合并答案册
def papers_html(papers, plans=None, title="优题网作业答案册"):
    """把多份试卷合并成一本带目录的答案册。"""
    plans = plans or {}
    e = html.escape
    out = io.StringIO()
    out.write("<!DOCTYPE html><html lang=zh-CN><head><meta charset=utf-8>")
    out.write(f"<title>{e(title)}</title><style>{_HTML_CSS}")
    out.write("""
.toc{background:#121826;border:1px solid #26304a;border-radius:12px;padding:16px 18px;margin:14px 0}
.toc a{display:block;color:#8b97b4;text-decoration:none;padding:5px 0;font-size:14px;
border-bottom:1px dashed #26304a}
.toc a:hover{color:#4da3ff}
.toc a:last-child{border-bottom:none}
.sheet{width:100%;border-collapse:collapse;font-size:13.5px;margin-top:8px}
.sheet th,.sheet td{border:1px solid #26304a;padding:6px 9px;text-align:left}
.sheet th{background:#1a2236;color:#8b97b4;font-weight:600}
.sheet td.k{font-family:ui-monospace,Menlo,Consolas,monospace;color:#4da3ff;width:120px}
""")
    out.write("</style></head><body><div class=wrap>")
    out.write(f"<header><h1>{e(title)}</h1>")
    out.write(f"<span class=pill>共 {len(papers)} 份试卷</span>")
    total = sum(len(p.items) for p in papers)
    out.write(f"<span class=pill>题目 {total} 道</span></header>")

    out.write("<div class=toc><b>目录</b>")
    for p in papers:
        out.write(f"<a href=\"#p{p.paper_id}\">{e(p.paper_name)}</a>")
    out.write("</div>")

    for p in papers:
        plan = plans.get(p.paper_id)
        out.write(f"<h2 id=\"p{p.paper_id}\">{e(p.paper_name)}</h2>")
        out.write(f"<div class=qtext>paper_id {p.paper_id}"
                  + (f" ｜ 分类 {e(p.cat)}" if p.cat else "")
                  + f" ｜ 题目 {len(p.items)} 道 ｜ 满分 {p.total_score}")
        if plan:
            out.write(f" ｜ 可自动作答 {plan.auto_count} ｜ 需录音 {plan.manual_count}")
        out.write("</div>")
        out.write(_paper_body(p))
    out.write("<footer>由「优题助手」生成 · 数据来源于优题网官方接口</footer>")
    out.write("</div></body></html>")
    return out.getvalue()


def _paper_body(paper):
    """单份试卷的正文部分（供单份/合并两种导出复用）。"""
    e = html.escape
    out = io.StringIO()
    for q in paper.questions:
        title = q.title or (q.content.split("\n")[0][:30] if q.content else "题组")
        out.write(f"<h3>{e(title)}</h3>")
        if q.content:
            out.write(f"<div class=qtext>{e(q.content)}</div>")
        for info in q.infos:
            out.write("<div class=card>")
            head = info.content or info.type_name
            out.write(f"<h4>{e(head)} <span class=tag>{e(info.type_name)}</span>")
            if mode_of(info.type) == "record":
                out.write("<span class=tag>需真人录音</span>")
            out.write("</h4>")
            if info.audio:
                out.write(f"<div>🔊 <audio controls preload=none src=\"{e(info.audio)}\"></audio></div>")
            if info.tapescripts:
                out.write(f"<details open><summary><b>{script_label(info)}</b></summary>")
                out.write(f"<div class=script>{e(info.tapescripts)}</div></details>")
            if info.ref_text and info.ref_text != info.tapescripts:
                out.write("<details><summary><b>参考文本</b></summary>")
                out.write(f"<div class=ref>{e(info.ref_text)}</div></details>")
            for it in info.items:
                out.write("<div class=item>")
                out.write(f"<div class=stem>{e(stem_of(it))}</div>")
                if it.is_objective:
                    out.write(f"<div class=ans>标准答案：{e('、'.join(it.right_letters))}</div>")
                    for a in it.answers:
                        cls = "opt right" if a.is_right else "opt"
                        mark = "★ " if a.is_right else "　"
                        out.write(f"<div class={cls}>{mark}{e(a.content)}</div>")
                elif it.references:
                    out.write(f"<div class=ref>参考答案：{e(it.references[0])}</div>")
                out.write("</div>")
            out.write("</div>")
    return out.getvalue()


# ---------------------------------------------------------------- 答案速查表
def answer_sheet(paper):
    """紧凑答案表：全局连续题号 → 标准答案/参考答案。"""
    rows = []
    n = 0
    for q in paper.questions:
        for info in q.infos:
            for it in info.items:
                n += 1
                if it.is_objective:
                    ans = "、".join(it.right_letters)
                elif it.references:
                    ans = it.references[0]
                else:
                    ans = ""
                rows.append({
                    "group": q.title or info.type_name,
                    "type": info.type_name,
                    "no": n,
                    "origin_no": it.sort,
                    "stem": stem_of(it),
                    "answer": ans,
                })
    return rows


# ---------------------------------------------------------------- 入口
def export(paper, fmt="html", plan=None):
    fmt = (fmt or "html").lower()
    if fmt == "html":
        return paper_html(paper, plan)
    if fmt in ("md", "markdown"):
        return paper_markdown(paper)
    if fmt == "json":
        return paper_json(paper, plan)
    if fmt == "csv":
        return paper_csv(paper)
    if fmt == "txt":
        return paper_text(paper)
    raise ValueError(f"不支持的导出格式：{fmt}")
