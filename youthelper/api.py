"""优题网 API 客户端。

协议要点（均已对线上服务实测验证）：

| 用途             | 方法 | 路径                                                  | 参数                                   |
|------------------|------|-------------------------------------------------------|----------------------------------------|
| 学生登录         | POST | /api/edu/v1/student/login                             | account/phone/passwd/entrance          |
| 学生信息 & 首页  | GET  | /api/edu/v1/student/message/detail                    | -                                      |
| 我的班级         | POST | /api/edu/v1/student/teacher/class/list                | {data}                                 |
| 作业列表         | GET  | /api/homework/v1/student/homework/list/{type}?cat=   | type / cat                             |
| 加载试卷(做题)   | POST | /api/homework/v1/student/paper/do                     | paper_id / choice / homework_id?       |
| 提交作答         | POST | /api/homework/v1/student/paper/record                 | paper_id/info_id/sort_*/status/items[]  |
| 成绩 / 报告      | POST | /api/homework/v1/student/paper/report                 | paper_id / homework_id?                |
| 语音评分         | POST | /api/homework/v1/sound/score                          | audio(base64) / sound_parm             |
| 公开题库版本集   | GET  | /api/app/v1/show/versionsets                          | -                                      |
| 公开题库试卷     | GET  | /api/app/v1/show/papers?versionset_id=               | versionset_id                         |
| 公开试卷详情     | GET  | /api/app/v1/show/preview                              | identity/time/message/paper_id         |
| 题库试卷列表     | GET  | /api/paper/v1/paper/list/{type}/{level}               | type / level                           |
| 作业详情         | GET  | /api/homework/v1/homework/info/{id}                   | -                                      |
| 成绩详情(含答案) | GET  | /api/homework/v1/score/detail/{score_id}              | -                                      |
"""
import time

from .http import APP_UA, DEFAULT_BASE, Http, make_token, show_signature


class APIError(Exception):
    def __init__(self, message, code=None, payload=None):
        super().__init__(message)
        self.code = code
        self.payload = payload


class YouTiAPI:
    """学生端 API 封装。登录后自动带上 Authorization 头。"""

    def __init__(self, base=DEFAULT_BASE, ua=APP_UA):
        self.http = Http(base, ua=ua)
        self.base = base
        self.account = ""
        self.student_id = None
        self.name = ""
        self._passwd = ""

    # ------------------------------------------------------------------ #
    # 会话自愈
    # ------------------------------------------------------------------ #
    def _can_relogin(self):
        return bool(self.account and self._passwd)

    def _relogin(self):
        """令牌失效时用记住的口令重新登录。

        优题网同一账号同时只允许一个会话：在别处重新登录会让旧令牌立刻失效，
        因此每次写操作都要能自愈重试一次。
        """
        if not self._can_relogin():
            raise APIError("登录状态已失效，请重新登录", code=600)
        data = self.login(self.account, self._passwd)
        return data

    def _call(self, fn, retries=2):
        """执行请求；遇到 600 自动重登重试。"""
        last = None
        for i in range(retries + 1):
            try:
                return fn()
            except APIError as e:
                last = e
                if e.code == 600 and self._can_relogin():
                    try:
                        self._relogin()
                        continue
                    except APIError:
                        raise last
                raise
        raise last

    # ------------------------------------------------------------------ #
    # 内部工具
    # ------------------------------------------------------------------ #
    @staticmethod
    def _unwrap(resp, what):
        if not isinstance(resp, dict):
            raise APIError(f"{what}：返回格式异常")
        code = resp.get("code")
        if code == 200:
            return resp.get("data")
        if code == 600:
            raise APIError("登录状态已失效，请重新登录", code=600, payload=resp)
        raise APIError(f"{what} 失败：{resp.get('errors') or resp}", code=code, payload=resp)

    # ------------------------------------------------------------------ #
    # 账号
    # ------------------------------------------------------------------ #
    def login(self, account, passwd, entrance=1):
        """学生账号登录，返回登录信息（authorization / student_id / name）。"""
        resp = self.http.jpost("/api/edu/v1/student/login", json_body={
            "account": account, "phone": account, "passwd": passwd, "entrance": entrance,
        })
        data = self._unwrap(resp, "登录")
        self.http.set_auth(data.get("authorization"))
        self.account = account
        self._passwd = passwd
        self.student_id = data.get("student_id")
        self.name = data.get("name") or ""
        return data

    def login_by_token(self, token):
        """直接使用已有 Authorization 令牌（不含明文口令）。"""
        self.http.set_auth(token)
        self.account = ""
        return token

    def set_credentials(self, account, passwd):
        """补上口令，让令牌失效时能自动重登。"""
        if account:
            self.account = account
        if passwd:
            self._passwd = passwd
        return self

    def profile(self):
        """学生资料 + 首页统计（作业数 / 考试数 / 错题数 / 班级）。"""
        return self._unwrap(self.http.jget("/api/edu/v1/student/message/detail"), "获取学生信息")

    def classes(self):
        """我的班级列表。"""
        return self._unwrap(
            self.http.jpost("/api/edu/v1/student/teacher/class/list", json_body={"data": {}}),
            "获取班级列表")

    # ------------------------------------------------------------------ #
    # 作业
    # ------------------------------------------------------------------ #
    def homework_list(self, type_=1, cat="", page=None):
        """我的作业列表。type_: 1=作业；cat: 题型/分类筛选。"""
        params = {"cat": cat}
        if page:
            params["page"] = page
        def _do():
            resp = self.http.jget(f"/api/homework/v1/student/homework/list/{type_}", params=params)
            return self._unwrap(resp, "获取作业列表")
        return self._call(_do)

    def paper_do(self, paper_id, choice=1, homework_id=None):
        """加载一份试卷（做题页数据）。

        choice: 0=查看 / 1=首次作答 / 2=重做。
        homework_id: 若来自老师布置的作业，需一并带上才会放行。
        """
        def _do():
            body = {"paper_id": paper_id, "choice": choice}
            if homework_id:
                body["homework_id"] = homework_id
            return self._unwrap(
                self.http.jpost("/api/homework/v1/student/paper/do", json_body=body), "加载试卷")
        return self._call(_do)

    def paper_record(self, payload):
        """提交一份题组的作答记录。"""
        def _do():
            return self._unwrap(
                self.http.jpost("/api/homework/v1/student/paper/record", json_body=payload),
                "提交作答")
        return self._call(_do)

    def paper_report(self, paper_id, homework_id=None):
        """取成绩 / 报告。"""
        def _do():
            body = {"paper_id": paper_id}
            if homework_id:
                body["homework_id"] = homework_id
            return self._unwrap(
                self.http.jpost("/api/homework/v1/student/paper/report", json_body=body), "获取成绩")
        return self._call(_do)

    def paper_report_best(self, paper_id, homework_id=None):
        """依次尝试多种载荷取成绩，返回 (report, used_body, error)。

        服务端对 homework_id 的类型/存在与否比较敏感：
        作业卷有时必须带、带了取不到时不带反而能取到，因此做阶梯回退。
        """
        variants = []
        if homework_id not in (None, "", 0, "0"):
            variants.append({"paper_id": paper_id, "homework_id": homework_id})
            variants.append({"paper_id": paper_id, "homework_id": str(homework_id)})
        variants.append({"paper_id": paper_id})
        variants.append({"paper_id": paper_id, "homework_id": 0})

        last = None
        for body in variants:
            try:
                data = self._unwrap(
                    self.http.jpost("/api/homework/v1/student/paper/report", json_body=body),
                    "获取成绩")
                if isinstance(data, dict) and data.get("full") is not None:
                    return data, body, ""
                last = APIError("成绩接口返回为空")
            except APIError as e:
                last = e
        raise last or APIError("获取成绩失败")

    def sound_score(self, audio_b64, sound_parm, retries=2):
        """上传录音做语音评分，返回 score / sound_url。

        语音评分接口偶尔会返回空响应，这里带重试。
        """
        last = None
        for i in range(retries + 1):
            try:
                return self._call(lambda: self._unwrap(
                    self.http.jpost("/api/homework/v1/sound/score",
                                    json_body={"audio": audio_b64, "sound_parm": sound_parm}),
                    "语音评分"))
            except APIError as e:
                last = e
                if "返回非 JSON" in str(e) and i < retries:
                    time.sleep(1.5 * (i + 1))
                    continue
                raise
        raise last

    # ------------------------------------------------------------------ #
    # 题库 / 试卷
    # ------------------------------------------------------------------ #
    def library_versionsets(self):
        """公开题库的版本集（教材版本）。"""
        return self._unwrap(self.http.jget("/api/app/v1/show/versionsets"), "获取版本集")

    def library_papers(self, versionset_id):
        """某个版本集下的试卷列表。"""
        return self._unwrap(
            self.http.jget("/api/app/v1/show/papers", params={"versionset_id": versionset_id}),
            "获取试卷列表")

    def library_paper(self, paper_id):
        """公开试卷详情（含题目、听力原文与标准答案）。"""
        resp = self.http.jget("/api/app/v1/show/preview", params=show_signature(paper_id))
        return self._unwrap(resp, "获取试卷")

    def paper_list(self, type_, level):
        """题库试卷列表（type/level 由 App 端约定）。"""
        resp = self.http.jget(f"/api/paper/v1/paper/list/{type_}/{level}")
        return self._unwrap(resp, "获取题库列表")

    def homework_info(self, homework_id):
        """作业详情（教师端同一接口，学生令牌也可读）。"""
        return self._unwrap(
            self.http.jget(f"/api/homework/v1/homework/info/{homework_id}"), "获取作业详情")

    def score_detail(self, score_id):
        """成绩详情（含完整试卷与标准答案）。"""
        return self._unwrap(
            self.http.jget(f"/api/homework/v1/score/detail/{score_id}"), "获取成绩详情")

    def score_students(self, homework_id):
        """某份作业下各学生的完成情况与 score_id。"""
        resp = self.http.jget(f"/api/homework/v1/score/student/v2_list/{homework_id}")
        return self._unwrap(resp, "获取作业完成情况")

    # ------------------------------------------------------------------ #
    # 其他
    # ------------------------------------------------------------------ #
    def build_token(self, identity, account, passwd, mode="phone"):
        """离线构造 Authorization 令牌（用于无需交互的场景）。"""
        return make_token(identity, account, passwd, mode)


# `make_up` 的假值集合：接口可能回布尔，也可能在别的接口回「是/否」中文字符串。
# 直接 bool("否") 会得到 True → 误判成「可补交」，必须显式排除。
_FALSEY_TEXT = {"", "0", "no", "false", "否", "不可补交", "不允许", "n"}


def _truthy(v):
    """把接口里五花八门的真假表示统一成布尔。"""
    if v is None:
        return False
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    if isinstance(v, str):
        return v.strip().lower() not in _FALSEY_TEXT
    return bool(v)


def homework_rows(data):
    """把作业列表接口返回整理成扁平行列表。

    接口可能返回两种外壳：
      · [{name: 分组名, homework: [{...}]}, ...]   （按老师 / 批次分组）
      · [{...}, ...]                              （直接是作业列表）
    每条作业里 `make_up` 表示老师是否允许截止后补交。

    官方 App（4.js）的模板是 `*ngFor="let i of item.homework"`，
    说明学生端拿到的也是**分组外壳**。
    """
    rows = []
    groups = data if isinstance(data, list) else []
    for g in groups:
        if not isinstance(g, dict):
            continue
        head = g.get("name") or g.get("title") or ""
        items = g.get("homework")
        if not isinstance(items, list):
            items = [g]          # 不是分组结构，当作一条作业
            head = ""
        for h in items:
            if not isinstance(h, dict):
                continue
            rows.append({
                "group": head,
                "homework_id": h.get("homework_id") or h.get("id") or "",
                "paper_id": h.get("paper_id") or "",
                "name": h.get("paper_name") or h.get("name") or h.get("homework_name") or "(未命名)",
                "status": h.get("status_name") or h.get("homework_status") or h.get("status") or "",
                "status_code": h.get("status") if isinstance(h.get("status"), int) else None,
                "make_up": _truthy(h.get("make_up")),
                "copy_time": h.get("copy_time") or h.get("end_time") or "",
                "start_time": h.get("start_time") or "",
                "end_time": h.get("end_time") or "",
                "seconds": h.get("seconds") or 0,
            })
    return rows


# ---------------------------------------------------------------------- #
def load_paper(api, paper_id, source="auto", homework_id=None, warn=None):
    """按来源取试卷并解析成 Paper 对象。

    取卷顺序：
      · 给了 homework_id → 先带 homework_id 调做题接口（作业卷只有这样才放行）
      · 再试不带 homework_id（自主练习/模拟考）
      · 最后回退公开题库（公开试卷无需任何权限，且必带标准答案）
    """
    from .models import parse_paper

    attempts = []
    if source in ("auto", "homework"):
        if homework_id:
            attempts.append(("homework", homework_id))
        attempts.append(("homework", None))
    if source in ("auto", "public") or not attempts:
        attempts.append(("public", None))

    last = None
    for kind, hw in attempts:
        try:
            if kind == "homework":
                raw = api.paper_do(paper_id, choice=1, homework_id=hw)
                return parse_paper(raw, paper_id, source="homework")
            raw = api.library_paper(paper_id)
            return parse_paper(raw, paper_id, source="public")
        except APIError as e:
            last = e
            if warn:
                warn(f"{kind} 接口不可用（{e}）")
    raise last if last else APIError("无法获取试卷")
