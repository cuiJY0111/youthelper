"""试卷数据结构与解析。

优题网的试卷 JSON 结构：

    paper
      └ questions[]            题组（一个题组 = 一大题，如"一、听后选择"）
          ├ content            题组说明（"一、听后选择（共9分，每小题1.5分）…"）
          ├ sound_source       整段音频
          └ infos[]            小题组（一段对话 / 一个任务）
              ├ type           题型编码：1=选择 4=回答 5=转述 6=朗读 …
              ├ tapescripts     听力原文
              ├ sound_parm.refText  朗读/参考文本
              ├ content_source_sound 题目音频
              └ items[]         小题
                  ├ content     题干
                  ├ score       分值
                  └ answers[]   选项（选择题）或参考答案（口语题）
                      ├ content   "A. At 7:00."
                      ├ is_right   是否为标准答案
"""
import re
from dataclasses import dataclass, field

# 题型编码 → 名称（仅列出有实测依据的，其余按题组标题推断）
TYPE_NAMES = {
    1: "听后选择",
    2: "听判断",
    3: "听选信息",
    4: "听后回答",
    5: "听后转述",
    6: "朗读短文",
    7: "模仿朗读",
    8: "句子朗读",
    9: "单词朗读",
    10: "短文朗读",
}

# 属于"客观题"（可直接用标准答案作答提交）的题型
OBJECTIVE_TYPES = {1, 2, 3}
# 属于"口语/朗读题"（必须真人录音，只能提供参考文本）的题型
ORAL_TYPES = {4, 5, 6, 7, 8, 9, 10}

_SECTION_RE = re.compile(r"^\s*[（(]?[一二三四五六七八九十]+\s*[、,.．]\s*([^（(，,]{2,20})")
_LEADING_NUM_RE = re.compile(r"^\s*\d+\s*[.、．)]")


def _text(v):
    if v is None:
        return ""
    if isinstance(v, str):
        return v.replace("\u200b", "").strip()
    return str(v)


def stem_of(item):
    """题干文本；题干自带题号时不再重复加序号。"""
    content = (item.content or "").strip()
    if not content:
        return f"{item.sort}."
    if _LEADING_NUM_RE.match(content):
        return content
    return f"{item.sort}. {content}"


@dataclass
class Answer:
    answer_id: int = 0
    content: str = ""
    is_right: bool = False
    sort: int = 0
    type: int = 0

    @property
    def letter(self):
        """选择题选项字母（A/B/C…）。"""
        c = self.content.strip()
        return c[0].upper() if c and c[0].isalpha() else ""

    @property
    def text(self):
        """去掉 "A. " 前缀后的正文。"""
        return re.sub(r"^[A-Za-z][\.、．)）]\s*", "", self.content).strip()


@dataclass
class Item:
    """一个小题。"""
    item_id: int = 0
    sort: int = 0
    content: str = ""
    score: float = 0.0
    answers: list = field(default_factory=list)
    had_do: bool = False
    answered: str = ""

    @property
    def right_answers(self):
        """标准答案（选择题）。"""
        return [a for a in self.answers if a.is_right]

    @property
    def right_letters(self):
        """标准答案字母，如 ["A"]。"""
        return [a.letter for a in self.right_answers if a.letter]

    @property
    def is_objective(self):
        return bool(self.right_answers) and all(
            a.letter for a in self.right_answers)

    @property
    def references(self):
        """参考答案（口语题给的是多组参考表述）。"""
        return [a.content for a in self.answers if a.content]


@dataclass
class Info:
    """一个小题组（通常对应一段听力材料或一个任务）。"""
    info_id: int = 0
    sort: int = 0
    type: int = 0
    content: str = ""
    tapescripts: str = ""
    ref_text: str = ""
    sound_source: str = ""
    content_source_sound: str = ""
    items: list = field(default_factory=list)
    score: float = 0.0
    sound_parm: dict = field(default_factory=dict)   # 原始评测参数（语音评分接口要用）

    @property
    def type_name(self):
        return TYPE_NAMES.get(self.type, f"题型{self.type}")

    @property
    def is_oral(self):
        return self.type in ORAL_TYPES or not any(i.is_objective for i in self.items)

    @property
    def audio(self):
        """优先用题目自身音频，否则用所在段落音频。"""
        return self.content_source_sound or self.sound_source

    @property
    def core_type(self):
        """语音评测类型，如 en.pred.score / en.pqan.score / en.retell.score。"""
        return (self.sound_parm or {}).get("coreType") or ""

    @property
    def speak_text(self):
        """这段题需要「读出来」的文本。

        朗读类题 = 原文；回答/转述类题 = 参考答案。
        """
        if self.ref_text:
            return self.ref_text
        for it in self.items:
            refs = it.references
            if refs:
                return max(refs, key=len)
        return self.tapescripts


@dataclass
class Question:
    """一个题组（试卷里的大题）。"""
    qs_id: int = 0
    sort: int = 0
    content: str = ""
    title: str = ""
    sound_source: str = ""
    infos: list = field(default_factory=list)

    @property
    def items(self):
        out = []
        for info in self.infos:
            out.extend(info.items)
        return out

    @property
    def total_score(self):
        return sum(i.score or 0 for i in self.items)


@dataclass
class Paper:
    paper_id: int = 0
    paper_name: str = ""
    cat: str = ""
    source: str = ""
    questions: list = field(default_factory=list)

    @property
    def items(self):
        out = []
        for q in self.questions:
            out.extend(q.items)
        return out

    @property
    def infos(self):
        out = []
        for q in self.questions:
            out.extend(q.infos)
        return out

    @property
    def total_score(self):
        return sum(i.score or 0 for i in self.items)

    @property
    def objective_count(self):
        return sum(1 for i in self.items if i.is_objective)

    @property
    def oral_count(self):
        return len(self.items) - self.objective_count


def _parse_answers(raw):
    out = []
    for a in raw or []:
        if not isinstance(a, dict):
            continue
        out.append(Answer(
            answer_id=a.get("answer_id") or 0,
            content=_text(a.get("content")),
            is_right=bool(a.get("is_right")),
            sort=a.get("sort") or 0,
            type=a.get("type") or 0,
        ))
    return out


def parse_paper(data, paper_id=None, source=""):
    """把接口返回的试卷 JSON 解析成 Paper 对象。

    兼容三种外壳：
      · 公开试卷  {"paper_id":..,"questions":[..]}
      · 做题接口  {"paper_id":..,"data":{"questions":[..]}}
      · 成绩详情  {"paper_id":..,"data":{"questions":[..]}}
    """
    if not isinstance(data, dict):
        return Paper(paper_id=paper_id or 0, source=source)

    inner = data
    if isinstance(data.get("data"), dict):
        inner = data["data"]
    if "questions" not in inner and isinstance(inner.get("data"), dict):
        inner = inner["data"]

    paper = Paper(
        paper_id=inner.get("paper_id") or data.get("paper_id") or paper_id or 0,
        paper_name=_text(inner.get("paper_name") or data.get("paper_name")),
        cat=_text(inner.get("cat")),
        source=source,
    )

    for q in (inner.get("questions") or []):
        if not isinstance(q, dict):
            continue
        content = _text(q.get("content"))
        m = _SECTION_RE.match(content)
        question = Question(
            qs_id=q.get("qs_id") or 0,
            sort=q.get("sort") or 0,
            content=content,
            title=m.group(1).strip() if m else "",
            sound_source=q.get("sound_source") or "",
        )
        for info in (q.get("infos") or []):
            if not isinstance(info, dict):
                continue
            sp = info.get("sound_parm") or {}
            i = Info(
                info_id=info.get("info_id") or 0,
                sort=info.get("sort") or 0,
                type=info.get("type") or 0,
                content=_text(info.get("content")),
                tapescripts=_text(info.get("tapescripts")),
                ref_text=_text(sp.get("refText")),
                sound_source=info.get("sound_source") or "",
                content_source_sound=info.get("content_source_sound") or "",
                sound_parm=sp if isinstance(sp, dict) else {},
            )
            for it in (info.get("items") or []):
                if not isinstance(it, dict):
                    continue
                i.items.append(Item(
                    item_id=it.get("item_id") or 0,
                    sort=it.get("sort") or 0,
                    content=_text(it.get("content")),
                    score=it.get("score") or 0,
                    answers=_parse_answers(it.get("answers")),
                    had_do=bool(it.get("had_do")),
                    answered=it.get("answered") or "",
                ))
            question.infos.append(i)
        paper.questions.append(question)

    return paper
