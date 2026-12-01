# 优题网学生端接口协议（实测整理）

本文件记录「优题助手」所依赖的优题网接口。全部通过公开的客户端行为逆向得到，
并已对线上服务逐条实测验证。

- 服务域名：`https://api.youti99.com`（与 `https://www.youti99.com` 同一套后端，均可用）
- 鉴权：请求头 `Authorization: <token>`
- 令牌格式：`base64(身份:账号:密码:登录方式:时间戳)`

  例：`student:16619734157:******:phone:1795942966` → `c3R1ZGVudDoxNjYxOTczNDE1NzoxMjM0NTY6cGhvbmU6MTc5NTk0Mjk2Ng==`

- 令牌签发：`POST /api/edu/v1/student/login` 成功时由服务端返回 `authorization` 字段。
  每次重新登录会签发新的时间戳，旧令牌随之失效。

## 关键坑点：客户端标识校验

服务端会用 `User-Agent` 判断"客户端版本"。用浏览器 UA 调用学生端登录会返回：

```
400 因新版本升级，请复制 https://www.youti99.com/#/pcDownload 前往浏览器下载最新版本
```

把 UA 换成原生 App 的 `okhttp/3.12.0` 即可放行（随即返回真实业务错误，如"账号不存在"）。

## 接口清单

| 用途 | 方法 | 路径 | 关键参数 |
|---|---|---|---|
| 学生登录 | POST | `/api/edu/v1/student/login` | `account` / `phone` / `passwd` / `entrance=1` |
| 学生资料与首页统计 | GET | `/api/edu/v1/student/message/detail` | — |
| 我的班级 | POST | `/api/edu/v1/student/teacher/class/list` | `{"data":{}}` |
| 作业列表 | GET | `/api/homework/v1/student/homework/list/{type}` | `type`（1=未完成 2=已完成 3=已过期）、`cat`（`homework`=作业 / `exam`=模拟考试） |
| 加载试卷（做题页） | POST | `/api/homework/v1/student/paper/do` | `paper_id` / `choice` / `homework_id?` |
| 提交作答 | POST | `/api/homework/v1/student/paper/record` | 见下 |
| 成绩 / 报告 | POST | `/api/homework/v1/student/paper/report` | `paper_id` / `homework_id?` |
| 语音评分 | POST | `/api/homework/v1/sound/score` | `audio`(base64 WAV) / `sound_parm` |
| 公开题库版本集 | GET | `/api/app/v1/show/versionsets` | — |
| 公开题库试卷列表 | GET | `/api/app/v1/show/papers` | `versionset_id` |
| 公开试卷详情 | GET | `/api/app/v1/show/preview` | `identity` / `time` / `message` / `paper_id` |
| 题库试卷列表 | GET | `/api/paper/v1/paper/list/{type}/{level}` | — |
| 作业详情 | GET | `/api/homework/v1/homework/info/{id}` | — |
| 成绩详情（含完整试卷与标准答案） | GET | `/api/homework/v1/score/detail/{score_id}` | — |
| 作业完成情况（按学生） | GET | `/api/homework/v1/score/student/v2_list/{homework_id}` | — |

### 公开试卷的签名

`/api/app/v1/show/preview` 需要一个签名：

```
message = md5("youti" + identity + str(time_ms))
identity = "show"     →  md5("youtishow" + ts)
time     = 毫秒时间戳
```

签名正确时，返回的试卷**自带标准答案**（每个选项的 `is_right` 字段）、听力原文与音频。

### 提交作答的载荷

官方 App 的 `paper/record` 每个「小题组」提交一次：

```jsonc
{
  "paper_id": 37851,
  "info_id": 426891,
  "sort_info": 1,
  "sort_question": 1,
  "status": 1,          // 1 = 还有后续题组，2 = 本次作答结束
  "homework_id": 12345, // 来自老师布置的作业时必带
  "items": [
    {
      "sort": 1,
      "item_id": 400948,
      "sound": {},       // 口语题录音结果 {score, sound_id, sound_url}
      "answers": [      // 选择题
        {"answer_id": 1194857, "content": "A. At 7:00."}
      ]
    }
  ]
}
```

填空题（`type=3`）的 `answers` 为
`[{"answer_id":…, "sort":…, "answer":"标准答案", "content":"标准答案"}]`。

## 作业分类协议（未完成 / 补交 / 已完成 / 已过期）

官方 App 的「我的作业」页有四个页签，**页签本身就是接口路径参数**，
来源：2018 Cordova 版 APK 的 `oldapk/assets/www/build/4.js`（`HomeworkPage.getData(type, cat)`，
切换页签时 `slideChange` 触发 `getData(navIndex + 1)`）。

| 页签 | 请求 | 说明 |
|---|---|---|
| 未完成 | `GET /api/homework/v1/student/homework/list/1?cat=homework` | 待办作业 |
| 已完成 | `GET /api/homework/v1/student/homework/list/2?cat=homework` | 已交过的作业 |
| 已过期 | `GET /api/homework/v1/student/homework/list/3?cat=homework` | 超期未交 |
| 补交 | 同 `list/1`，再筛 `make_up == true` | 老师开放补交的作业 |

### `cat` 参数：作业 / 模拟考试

同一个 `type` 配不同的 `cat` 就是两类来源：

- `cat=homework` → 老师布置的**作业**
- `cat=exam` → **模拟考试**（机考模考系统，见官网首页轮播）

### 「补交」是字段筛出来的，不是独立接口

列表返回的每条作业上有布尔字段 `make_up`，教师端表格把它渲染成一列「补交」（是/否）：

```js
// 教师端作业列表表头
{ title: "补交", key: "make_up" }
```

学生端的「补交」页签 = `type=1` 的结果里 `make_up` 为真的那些。
本项目因此把一次拉取拆成：`todo` / `done` / `expired` 三组接口，
再在前端/后端派生出 `makeup = [r for r in todo if r["make_up"]]`。

### 实测说明（诚实记录）

演示账号（`student_id=296675`）**没有任何班级与作业**，
`type × cat` 六种组合（1/2/3 × homework/exam）全部返回空数组 `[]`，
所以「补交 / 已完成 / 已过期」三个页签的**真实响应体未能端到端实测**，
上面的字段与分组规则来自官方 App 与教师端源码的逆向结论。
接入真实有作业的账号后无需改代码即可直接生效。

另外，不同分组的外壳不一致（有的是 `{data: [...]}`，有的是 `{data: {list: [...]}}`，
分组作业还多一层班级信息），因此服务端用 `youthelper/api.py` 的
`homework_rows()` 把两种外壳统一拍平成扁平行，字段名保持服务端原样。

## 提交与成绩的真实行为（2026-11 实测补记）

这几个行为是排查「提交了却看不到分数、也不确定有没有交上去」时打接口测出来的，
**写在这里以免再踩**：

### 1. `paper/record` 永远没有回执

无论载荷是对是错、是空是满，服务端一律返回：

```json
{"meta": {}, "code": 200, "data": {}, "msg": "", "errors": ""}
```

`data` 恒为空对象。**不能靠返回值判断提交是否生效**，
唯一的办法是回读（见第 4 点）或看成绩变化。

### 2. 空载荷会覆盖已有成绩

对同一个 `info_id` 再次提交，`items[].sound` 为空时，该题组之前的分数会被**清零**。
实测：先提交带录音的作答（短文朗读 7.4/9.0），再提交一条 `answers: ""` 的空白记录，
成绩立刻掉到 0.0/9.0。

→ 口语题如果 TTS 合成失败又提交了空白记录，等于把这一题的分清掉。
→ 重复点击「自动作答并提交」前要先想清楚。

### 3. 口语题只认真实音频，文本答案不计分

试过把参考文本塞进 `answers[].content` 提交，服务端接受但**不产生任何分数**
（朗读题始终 0.0/9.0）。口语题的唯一得分途径是 `items[].sound` 里带
`sound_id` 的真实录音 —— 也就是先走 `sound/score` 再回填。

### 4. 能不能确认「真的交上去了」：回读做题接口

`POST /api/homework/v1/student/paper/do`（`choice=0`，作业卷带 `homework_id`）
返回的每个 item 上有 `had_do` / `answered` 字段，标记服务端是否记录了该题作答。
提交后回读一次，数一下 `had_do=True` 的题数，就能确认落库情况。

公开题库卷没有做题权限（会返回「请购买该教材版本」），回读不了，只能看成绩。

### 5. 成绩接口对 `homework_id` 敏感

`paper/report` 在作业卷上可能"带 homework_id 取不到、不带反而取到"，
所以工具的做法是阶梯回退：

```
{paper_id, homework_id} → {paper_id, homework_id: str} → {paper_id} → {paper_id, homework_id: 0}
```

全部失败时把错误原因显示出来，**不再静默吞掉**。

### 6. 作业归属必须自己核对

`paper/record` 传错 `homework_id`（或试卷 id 对不上）不会报错，只是不计分。
工具在提交前会调 `GET /api/homework/v1/homework/info/{id}` 取作业详情，
比对其 `paper_id` 与当前试卷是否一致，不一致直接拦下并说明原因。

### 7. `status=2` 是收尾标记

官方 App 每答完一个题组提交一次 `status=1`（还有后续），
最后那个题组提交 `status=2`（本次作答结束）。工具沿用同样规则：
按题组顺序提交，最后提交的题组带 `status=2`。

## 语音评分协议

口语题（听后回答 / 听后转述 / 朗读短文）必须上传录音，由讯飞语音引擎打分。

```
POST /api/homework/v1/sound/score
{
  "audio": "<base64 的 WAV>",     // 16kHz / 单声道 / PCM 16bit
  "sound_parm": { ...原样回传题目里的 sound_parm... }
}
→ {
  "code": 200,
  "data": {
    "score": 8.6,                 // 直接是该题组满分口径的分数
    "sound_id": "11f1ebdb…",
    "sound_url": "http://aykt.atuple.com/static/record/….wav",
    "details": [ …逐句 / 逐字评测明细… ]   // 仅朗读题返回
  }
}
```

评分结果要原样塞进提交载荷的 `items[].sound`：

```jsonc
"sound": {"score": 8.6, "sound_id": "11f1ebdb…", "sound_url": "http://…/….wav"}
```

### 各题型的「要读什么」

| 题型 | coreType | 待读文本来源 |
|---|---|---|
| 朗读短文 (6) | `en.pred.score` | `sound_parm.refText`（原文） |
| 听后回答 (4) | `en.pqan.score` | `item.answers[].content`（参考表述，多种） |
| 听后转述 (5) | `en.retell.score` | `item.answers[].content`（参考表述） |

实测：朗读题 TTS 念原文可拿 8.6/9；回答题念参考表述可拿满分 2/2；
转述题念参考表述可拿 9.9/10。

### 会话注意事项

优题网**同一账号同时只允许一个会话**：在别处（另一个终端 / 另一个浏览器标签页 / 网页版与 CLI
同时登录）重新登录会让旧令牌立刻失效，接口返回 `code=600`「您的账号在另一个地方登录」。

对策：

- 工具在检测到 `600` 时，用记住的口令自动重新登录并重试一次（`YouTiAPI._call`）
- 同一台机器上不要同时开网页版和 CLI 跑提交
- 提交前尽量把语音合成与提交放在同一次会话里完成

## 试卷数据结构

```
paper
├─ paper_id / paper_name / cat
└─ questions[]                 题组（试卷大题）
   ├─ content                   题组说明，如"一、听后选择（共9分，每小题1.5分）"
   └─ infos[]                   小题组（通常一段听力材料 / 一个任务）
      ├─ type                   题型编码
      ├─ tapescripts            听力原文
      ├─ sound_parm.refText     朗读 / 参考文本
      ├─ content_source_sound   题目音频
      └─ items[]                小题
         ├─ content             题干
         ├─ score               分值
         └─ answers[]           选项（选择题）或参考答案（口语题）
            ├─ content          "A. At 7:00."
            └─ is_right         是否标准答案
```

### 题型编码

| type | 题型 | 作答方式 | 工具的处理 |
|---|---|---|---|
| 1 | 听后选择 | radio 单选，可自动作答 | 按标准答案勾选 |
| 2 | 听判断 | radio，可自动作答 | 按标准答案勾选（早期版本误按"无作答"提交，会得 0 分，已修） |
| 3 | 听选信息 / 填空 | fill 填空，可自动作答 | 填标准答案 |
| 4 | 听后回答 | record 口语，需真人录音 | TTS 合成 → 官方评分 |
| 5 | 听后转述 | record 口语，需真人录音 | TTS 合成 → 官方评分 |
| 6 | 朗读短文 | record 朗读，需真人录音 | TTS 合成 → 官方评分 |
| 7 / 8 / 9 / 10 | 模仿朗读 / 句子朗读 / 单词朗读 / 短文朗读 | record，需真人录音 | TTS 合成 → 官方评分 |

官方 App 的判定逻辑（来自其前端源码）：

```js
if (info.type > 3 && info.type < 7) { 走录音流程 } else { 直接提交答案 }
```

注意这条只覆盖 4~6；7~10 同样是录音题（`sound_parm.coreType` 为
`en.pred.score` 等），工具按数据判断而不是按这段源码硬编码。

## 逆向过程

1. **Web 端**：抓取 `www.youti99.com` 的 Vue SPA（`app.js` + 65 个按需 chunk），
   拿到教师端完整接口与公开题库接口，以及 `show/preview` 的签名算法
   `md5("youtishow" + ts)`。
2. **加固 APK**：`com.ytw.app`（2022 版）使用 360 加固，dex 已加密，无法直接提取字符串。
3. **旧版 APK**：`io.ionic.starter`（2018 Cordova/Angular 版）**未加固**，
   `assets/www/build/*.js` 里完整保留了学生端接口与提交载荷构造逻辑 —— 这是协议的关键来源。
4. **实测**：对登录、作业列表、加载试卷、提交作答、成绩报告逐条打线上接口验证。

`research/` 下保留了各阶段的可执行验证脚本（`probe_*.py`、`dexstrings.py`）。
