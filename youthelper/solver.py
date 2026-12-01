"""自动作答：把标准答案翻译成优题网的提交载荷。

提交协议（逆向自官方 App 的 `paper/record` 调用）：

    POST /api/homework/v1/student/paper/record
    {
      "paper_id":  试卷 id,
      "info_id":   小题组 id,
      "sort_info": 小题组序号,
      "sort_question": 题组序号,
      "status":    1=还有后续 2=本次作答结束,
      "homework_id": 作业 id（来自老师布置的作业时必带）,
      "items": [
        {"sort": 题号, "item_id": 小题 id, "sound": {}, "answers": [...]}
      ]
    }

其中：
  · 选择题(type=1) answers = [{"answer_id":…, "content":"A. At 7:00."}]
  · 填空题(type=3) answers = [{"answer_id":…, "sort":…, "answer":"标准答案", "content":"标准答案"}]
  · 口语题(type=4/5/6) 必须真人录音，自动作答只能给出参考文本与音频，
    sound 留空 {}，由 App 侧录音后补齐。
"""

# 题型 → 作答方式
MODE_RADIO = "radio"     # 单选 / 判断（选项里有标准答案）
MODE_FILL = "fill"       # 填空
MODE_RECORD = "record"   # 口语/朗读（需录音）
MODE_NONE = "none"       # 无作答交互，直接提交

# 口语 / 朗读类题型：必须真人录音（或 TTS 录音）才有分
ORAL_TYPES = (4, 5, 6, 7, 8, 9, 10)


def mode_of(info_type):
    """题型编码 → 作答方式。

    实测修正：
      · type=2（听判断）同样有 A/B/对错 选项，必须按选择题提交，
        否则会提交空白 → 该题 0 分。
      · type=7~10（模仿/句子/单词/短文朗读）同样是录音题，
        不能当成「无作答」，否则统计口径与提交顺序都会错。
    """
    if info_type == 3:
        return MODE_FILL
    if info_type in (1, 2):
        return MODE_RADIO
    if info_type in ORAL_TYPES:
        return MODE_RECORD
    return MODE_NONE



class SolvePlan:
    """一份试卷的作答计划。"""

    def __init__(self, paper, homework_id=None):
        self.paper = paper
        self.homework_id = homework_id
        self.records = []      # 可直接提交的载荷（结构与官方 App 一致，不含任何额外字段）
        self.record_meta = []  # 与 records 一一对应的说明信息
        self.manual = []       # 需要真人录音的题组
        self.skipped = []      # 无标准答案、无法自动作答的题组
        self.sounds = {}       # info_id -> sound 对象（语音评分结果）
        self._build()

    def meta_of(self, info_id):
        """按 info_id 取该题组的元信息。"""
        for m in self.record_meta:
            if m["info_id"] == info_id:
                return m
        return {}

    def attach_sound(self, info_id, sound):
        """把语音评分结果填进对应的提交载荷。"""
        self.sounds[info_id] = sound
        for rec in self.records:
            if rec["info_id"] == info_id:
                for it in rec["items"]:
                    if not it.get("sound"):
                        it["sound"] = sound
                return True
        return False


    # ------------------------------------------------------------------ #
    def _build(self):
        qs_list = self.paper.questions
        last_q = len(qs_list) - 1
        for qi, q in enumerate(qs_list):
            infos = q.infos
            last_i = len(infos) - 1
            for ii, info in enumerate(infos):
                mode = mode_of(info.type)
                is_last = (qi == last_q and ii == last_i)
                rec = {
                    "paper_id": self.paper.paper_id,
                    "info_id": info.info_id,
                    "sort_info": info.sort,
                    "sort_question": q.sort,
                    "status": 2 if is_last else 1,
                    "items": [],
                }
                if self.homework_id:
                    rec["homework_id"] = self.homework_id
                meta = {
                    "info_id": info.info_id, "mode": mode, "type": info.type,
                    "type_name": info.type_name, "group": q.title or "",
                    "sort_info": info.sort, "sort_question": q.sort,
                    "items": len(info.items),
                }

                if mode == MODE_RECORD:
                    self.manual.append((q, info))
                    rec["items"] = [self._blank_item(it) for it in info.items]
                    self.records.append(rec)
                    self.record_meta.append(meta)
                    continue

                if mode == MODE_NONE:
                    if info.items and not any(it.answers for it in info.items):
                        self.skipped.append((q, info))
                    rec["items"] = [self._blank_item(it) for it in info.items]
                    self.records.append(rec)
                    self.record_meta.append(meta)
                    continue

                # 选择 / 填空：有标准答案 → 自动作答
                items = []
                for it in info.items:
                    items.append(self._answered_item(it, mode))
                rec["items"] = items
                self.records.append(rec)
                self.record_meta.append(meta)


    # ------------------------------------------------------------------ #
    @staticmethod
    def _blank_item(item):
        return {"sort": item.sort, "item_id": item.item_id, "sound": {}, "answers": ""}

    @staticmethod
    def _answered_item(item, mode):
        out = {"sort": item.sort, "item_id": item.item_id, "sound": {}, "answers": []}
        if mode == MODE_RADIO:
            right = item.right_answers
            if right:
                out["answers"] = [{"answer_id": a.answer_id, "content": a.content} for a in right]
        elif mode == MODE_FILL:
            fills = []
            for a in item.answers:
                text = a.text or a.content
                fills.append({"answer_id": a.answer_id, "sort": a.sort,
                              "answer": text, "content": text})
            out["answers"] = fills
        return out

    # ------------------------------------------------------------------ #
    @property
    def auto_count(self):
        return sum(1 for r in self.records
                   for it in r["items"] if isinstance(it["answers"], list) and it["answers"])

    @property
    def manual_count(self):
        return sum(len(info.items) for _, info in self.manual)

    @property
    def voice_count(self):
        return len([s for s in self.sounds.values() if s])

    def summary(self):
        return {
            "paper_id": self.paper.paper_id,
            "paper_name": self.paper.paper_name,
            "total_items": len(self.paper.items),
            "auto_items": self.auto_count,
            "manual_items": self.manual_count,
            "voice_items": self.voice_count,
            "records": len(self.records),
        }
