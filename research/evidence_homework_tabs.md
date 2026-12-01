# 作业分类（未完成 / 补交 / 已完成 / 已过期）协议证据

来源：**2018 Cordova/Angular 版官方 APK**（包名 `io.ionic.starter`，**未加固**）
的 `assets/www/build/4.js`。这份文件是「页签 = 接口路径参数」这一结论的权威来源。

> 新版 APK（`com.ytw.app`）是 360 加固的，dex 加密，字符串提不出来 —— 死路。
> 突破口就是这版旧的。完整源码已随包：`research/oldapk_build/`。

---

## 证据 1：接口 URL 的构造 —— `type` 和 `cat` 都是路径/查询参数

```js
var HomeworkService = /** @class */ (function () {
    function HomeworkService(h) {
        this.h = h;
        this.loaded = false;
    }
    HomeworkService.prototype.getData = function (type, cat) {
        var _this = this;
        this.loaded = false;
        return this.h
            .req({
            type: "get",
            url: "/api/homework/v1/student/homework/list/" + type + "?cat=" + cat
        })
            .then(function (res) {
            _this.loaded = true;
            return Object(__WEBPACK_IMPORTED_MODULE_2_rxjs_observable_of__["of"])(res);
        });
    };
```

→ `GET /api/homework/v1/student/homework/list/{type}?cat={cat}`

---

## 证据 2：三个数据槽 = 三个页签，切页签时按 index+1 取数

```js
    function HomeworkPage(...) {
        ...
        this.navIndex = 0;
        this.data_1 = [];
        this.data_2 = [];
        this.data_3 = [];
        this.cat = this.navParams.data.cat;
    }
    HomeworkPage.prototype.ionViewWillEnter = function () {
        this.data_1 = [];
        this.data_2 = [];
        this.data_3 = [];
        this.getData(this.slides.getActiveIndex() + 1);
    };
    ...
    HomeworkPage.prototype.getData = function (type) {
        var _this = this;
        this.homeworkService.getData(type, this.cat).then(function (res) {
            res.subscribe(function (data) {
                _this["data_" + type] = data.data;
            });
        });
    };
    HomeworkPage.prototype.slideChange = function () {
        this.navIndex = this.slides.getActiveIndex();
        this.getData(this.navIndex + 1);      // ← index+1 就是 type
    };
```

→ `type = 1 / 2 / 3` 三个页签，分别对应 未完成 / 已完成 / 已过期。

---

## 证据 3：`cat` 区分「作业」与「模拟考试」

```js
        this.cat = this.navParams.data.cat;
        ...
        this.navCtrl.push("page-detail", {
            id: item.paper_id,
            status: 1,
            homeworkId: item.homework_id,
            exam: this.cat === "exam" ? true : false
        });
```

→ `cat === "exam"` 就是模拟考试，其余（`homework`）是老师布置的作业。
→ 这就是优题助手作业页顶部「作业 / 模拟考试」切换开关的来源。

---

## 证据 4：学生端拿到的也是**分组外壳**

模板（同一文件的 `homework.html` 内联）：

```html
<div class="items">
  <div class="item" *ngFor="let i of item.homework" (click)="onClick(i)">
    <div class="des">
      <div class="name">{{ i.paper_name }}</div>
      <div class="type">
        <span>{{ i.cat }}</span>
      </div>
      <div class="status">
        <span>{{ i.homework_status }}</span>
      </div>
    </div>
    <div class="score">
      <span class="n">{{ i.score }}分</span>
      ...
    </div>
  </div>
</div>
```

→ 外层是分组（`item.homework` 是数组），内层每条作业有
  `paper_name` / `cat` / `homework_status` / `score` / `star` / `end_time` / `homework_id` / `paper_id`。
→ 优题助手的 `api.homework_rows()` 就是照这个结构做归一化的。

---

## 证据 5：「补交」不是独立接口，是 `make_up` 字段筛选

学生端旧 APK 里**没有** `make_up`（那是教师端才有的字段）。
`make_up` 的直接证据在**教师端**官网前端，见
[`evidence_make_up.md`](evidence_make_up.md)。

结论：

> 「补交」页签 = `type=1`（未完成）的结果里，`make_up` 为真的那些。
> 优题助手后端 `action_homework()` 就是这么派生的：
> `out["makeup"] = [r for r in out["todo"] if r.get("make_up")]`。

---

## 怎么自己复核

```bash
cd research/oldapk_build

# 看接口 URL 的构造
grep -n "homework/list" 4.js

# 看三个数据槽与页签切换
grep -n "data_1\|slideChange\|getActiveIndex" 4.js

# 看 cat 与 exam 的关系
grep -n 'cat === "exam"' 4.js

# 看分组外壳的模板
grep -n "item.homework" 4.js
```

直接看原文也可以（文件不大，17KB）：

```bash
less research/oldapk_build/4.js
```

---

## 已知未闭环项

演示账号（`16619734157`）**没有班级也没有作业**，
`type × cat` 六种组合（1/2/3 × homework/exam）实测**全部返回 `[]`**。
所以三个非「未完成」页签的**真实响应体没能端到端实测**，
上面的规则来自源码逆向。换成有作业的账号跑一次 `youthelper homework` 即可闭环。
