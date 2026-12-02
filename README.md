# 优题助手 · Youthelper

> 优题网（youti99.com）学生端的**作业答案提取与自动作答**工具。
> 对标你在视频号上看到的那个 e听说 自动作业软件（Fe / Fuck_ets100），但适配优题网。

---

## 🖥️ 一件事：双击 exe 就能用

**`优题助手.exe` 就是全部。** 界面、后端、图标、语音引擎、英文语音模型、音频转换工具
全打在这一个文件里，**不用装 Python，不用联网下载任何东西**。

- 双击 → 自动起本机服务 → 浏览器自动打开界面 → 登录 → 干活；
- 已经在跑的时候再双击，只会唤起浏览器，不会起第二个进程；
- 界面上点「退出程序」就彻底关掉。

口令用 Windows DPAPI 加密后存在 `~/.youthelper/config.json`（只有你这个 Windows 账号能解开），
作业数据、口令、令牌**一个字节都不会离开这台电脑**。

### 开机自动启动

```powershell
powershell -ExecutionPolicy Bypass -File deploy\安装开机自启.ps1
```

它会把 exe 装到 `%LOCALAPPDATA%\Programs\优题助手\`，并在「启动」文件夹放一个快捷方式
（参数 `--no-browser --host 127.0.0.1`），开机登录后自动起服务、不弹浏览器。

**只监听本机**：同一个局域网里的其他电脑访问不到，账号只在这台电脑上用。
取消自启 = 删掉那个快捷方式就行。

### 语音功能也是内置的

口语题（听后回答 / 听后转述 / 朗读短文）要把参考文本合成音频，再交给优题网官方评分服务打分。
**合成引擎、英文语音模型、音频转换工具全部打进 exe 里**，同学拿到就能用：

- 有网时用在线语音（音质最好），断网或被墙时自动换成本地语音（完全离线）；
- 某个引擎临时抽风会自动换下一个重试，不会整份作业卡住；
- 界面上只有一个「自动合成语音并提交」的开关，不出现引擎名、安装命令、命令行参数。

### 给同学用：每人一份 exe

把这一个 `优题助手.exe` 发给同学，他自己存一份、自己双击、自己用。
**不用装 Python，不用装语音相关的东西，也不用连你的电脑。**

- 每个人用他自己的优题网账号登录，账号信息只存在他自己那台设备的浏览器里；
- 你的作业、你的口令，一个字节都不会到他那边；
- 他那份程序默认也只监听本机。

> 优题网同一账号同时只允许一个会话，所以「每人一个账号」是前提，不是可选项。

### 电脑关机也能用

真正干活的程序得跑在一台**常开的机器**上（NAS / 软路由 / 小主机 / 云服务器）。
部署包和完整步骤见 **[docs/部署到常开设备.md](docs/部署到常开设备.md)**，最短路径：

```bash
cd deploy
cat > .env <<EOF
YOUTHELPER_PASSWORD=你的优题网口令
YOUTHELPER_TOKEN=自己编一串访问令牌
EOF
docker compose up -d --build
```

顺带说明一件容易被误解的事：优题网**没有 cookie**。它的登录令牌就是
`base64(身份:账号:口令:方式:时间戳)`，里面就是明文口令，base64 不是加密。
所以「存 cookie」和「存口令」是同一个安全等级。我们真正做的是
**磁盘上不留明文**（Windows DPAPI 加密 / Linux 环境变量注入），
以及**给服务加访问令牌**（暴露出去前必做）。

---

## 📌 先看这个


| 文档 | 什么时候看 |
|---|---|
| **[项目记忆.md](项目记忆.md)** | ★ **接手/继续开发前先读这个** —— 协议结论、踩过的坑、修过的 bug、逆向证据、配色令牌、环境 workaround、未完成的事，全在里面 |
| [PROTOCOL.md](PROTOCOL.md) | 要对接接口 / 二次开发时看，字段级详版 |
| [research/evidence_homework_tabs.md](research/evidence_homework_tabs.md) | 想搞明白「未完成/补交/已完成/已过期」是怎么来的 |

---

## 它能做什么

| 能力 | e听说 的 Fe | 本工具 |
|---|---|---|
| 学生账号直连（免 Root、不装 App） | ✅ 云端直连 | ✅ 同款直连 |
| 拉取「我的作业」列表 | ✅ | ✅ **未完成 / 补交 / 已完成 / 已过期 四个页签 + 作业·模拟考试切换** |
| 一键提取**试题 + 听力原文 + 标准答案** | ✅ 全题型 | ✅ 全题型 |
| 客观题自动作答并提交 | 部分 | ✅ |
| 口语 / 朗读题 | 给参考文本，人工录音 | ✅ **TTS 合成录音 → 官方语音引擎评分** |
| 答案册导出 | 网页查看 | ✅ HTML / Markdown / JSON / CSV / 终端 |
| 本地网页界面 | ✅ Fe Web | ✅ **优题网配色（#00d3ce 青绿渐变 + 顶部导航）** |

**一句话**：优题网老师布置的听说作业，工具直接把题目、听力原文、**标准答案**和范文音频扒下来，
客观题自动勾选提交，口语题用 **TTS 把参考文本合成标准音频**、交给优题网官方语音引擎评分——
整卷 40 分可以一路跑到满分。

---

## 快速开始

无需安装任何第三方库，Python 3.8+ 即可。

### 方式一：本地界面（推荐）

```bash
cd youthelper
python3 -m youthelper web
```

浏览器会自动打开 `http://127.0.0.1:8770`：
登录 → 看「我的作业」/「题库试卷」→ 点「看答案」→ 需要时点「自动作答并提交」。

界面按 **优题网官网的视觉基调**做的：**顶部横向导航**（叶片 logo +「用优题 · 考优务！」标语）、
首页青绿渐变横幅、胶囊按钮与大圆角卡片、白底浅色为默认，右上角可切深色主题。

> 本机已经登录过的话，打开界面会**直接进首页**，不用再登一次；
> 退出登录后回到登录页，手机号会自动填好。

「我的作业」页照搬了官方 App 的四个页签，页签上带条数：

| 页签 | 含义 | 数据来源 |
|---|---|---|
| **未完成** | 老师布置、还没交 | `homework/list/1` |
| **补交** | 老师开放了补交的作业 | `homework/list/1` 里 `make_up=true` 的部分 |
| **已完成** | 已经交过的 | `homework/list/2` |
| **已过期** | 超期未交 | `homework/list/3` |

顶部还能在 **作业 / 模拟考试**（官方 App 的 `cat` 参数）之间切换，
可补交的作业行上会挂一个橙色的「可补交」标签，右侧显示截止时间。

命令行同样按三段打印，可补交的条目标 `[可补交]`：

```bash
python3 -m youthelper homework            # 作业
python3 -m youthelper homework --cat exam # 模拟考试
```

### 先体检（推荐第一次先跑这个）

```bash
python3 -m youthelper doctor
```

会检查本机的 TTS 引擎与音频工具链：

```
语音引擎（按优先级）：
  ✔ 可用  edge-tts（微软 Edge 语音，需联网）  (voice=en-US-BrianNeural)
  ✘ 不可用  piper（本地离线，需语音模型）  → pip install piper-tts …
  ✔ 可用  系统语音（零安装，音质一般）  (Windows SAPI（System.Speech）)

音频转换 ffmpeg：✘ 未安装（可选，不影响 edge-tts）
音频解码 miniaudio：✔ 可用（纯 Python 解 mp3，无需 ffmpeg）
```

**至少要有一个可用引擎**。推荐直接装 edge-tts（免费、无需 API Key、音质最好）：

```bash
pip install edge-tts miniaudio
```

**miniaudio 是必须的**：edge-tts 输出的是 MP3，而服务端要 16kHz 单声道 WAV。
装了 miniaudio（纯 Python，自带 libmpg123）就能直接解码，**完全不需要 ffmpeg**。
没装的话就得另外装 ffmpeg，否则 edge-tts 会在转码这一步失败。

### 方式二：命令行

```bash
# 1. 登录（手机号 + 密码，加 --remember 可记住口令）
python3 -m youthelper login --remember

# 2. 看自己是谁、有多少待办
python3 -m youthelper whoami

# 3. 列出我的作业（按 未完成 / 已完成 / 已过期 分段，可补交的条目标 [可补交]）
python3 -m youthelper homework
python3 -m youthelper homework --cat exam     # 模拟考试
python3 -m youthelper homework --type 2       # 只看「已完成」

# 4. 浏览公开题库（无需作业权限，直接带标准答案）
python3 -m youthelper library

# 5. 在终端查看某份试卷的题目与标准答案
python3 -m youthelper paper 37851

# 6. 导出答案册
python3 -m youthelper extract 37851 -o 答案册.html
python3 -m youthelper extract 37851 -o 答案册.md  -f md
python3 -m youthelper extract 37851 -o 答案册.json -f json
python3 -m youthelper extract 37851 -o 答案册.csv  -f csv

# 7. 自动作答（默认「演练模式」，只打印方案不提交）
python3 -m youthelper solve 37851
python3 -m youthelper solve 37851 --submit          # 真正提交（含 TTS 语音）
python3 -m youthelper solve 37851 --submit --dump   # 打印将要提交的载荷

# 8. 单独测试语音链路（合成 + 官方评分，不提交）
python3 -m youthelper voice 37851

# 9. 自检（不联网，跑核心逻辑单元测试）
python3 -m youthelper selftest

# 可选参数
#   --no-voice          不合成语音，只自动作答客观题
#   --tts edge|piper|system|cmd   强制指定引擎
#   --tts-cmd "..."     自定义 TTS 命令（占位符 {text_file} {out}）
#   --voice en-US-AriaNeural       覆盖音色
```

### 方式三：打包成 Windows 单文件 exe

包内带 `build_exe.bat`。在 **Windows** 上双击它即可，
只需要装好 Python 3.8+（安装时勾选 "Add python.exe to PATH"）：

```
双击 build_exe.bat  →  自动装 PyInstaller →  产出 dist\优题助手.exe
```

生成的 `优题助手.exe` **不需要装 Python**，双击即用：
自动启动本地服务、打开浏览器；已在运行时再次双击只会唤起浏览器；
界面上点「退出程序」即可彻底关闭。

> Linux / macOS 上也可以交叉打包：`bash build_exe.sh`（需要 wine + wine32）。

### 提交之后：会告诉你到底交没交上、得了多少分

优题网的提交接口 `paper/record` **永远只返回 `{"code":200,"data":{}}`，没有任何回执**，
成绩接口失败时也容易被静默忽略。所以工具补了三件事：

1. **逐题组回执** —— 提交面板里列出每个题组是「有答案 / 有录音 / 空白」以及提交状态；
2. **回读复查** —— 提交后重新读一次服务端作答记录，统计「已记录 N/M 题」；
   公开题库卷没有做题权限时会明说「无法复查，请以成绩为准」；
3. **成绩可见** —— 提交后直接弹出总分 / 满分 / 分题型得分 / 成绩单号 / 交卷时间；
   取不到成绩会显示具体原因而不是默默吞掉。试卷页也常驻一张成绩卡，
   随时可以点「查看成绩」刷新。

另外提交前会自动核对「这份作业关联的试卷」和「当前打开的试卷」是不是同一份，
不一致会直接拦下并说明——否则服务端不会报错，只会静默丢分。

### 口语题是怎么拿到分的

```
参考文本 ──TTS──► 16kHz 单声道 WAV ──► POST /api/homework/v1/sound/score
                                              │
                    ◄── {score, sound_id, sound_url} ──┘
                                              │
                          塞进 paper/record 载荷的 items[].sound
                                              │
                                        卷面得分结算
```

- **朗读短文**：读 `sound_parm.refText`（原文），得分最接近真人朗读
- **听后回答 / 听后转述**：读 `item.answers` 里的参考表述，每题最多试 3 种说法，取分最高的
- 音频格式：**16kHz、单声道、PCM 16bit WAV**（服务端评测采样率）
- 评测走的是优题网**自己的**讯飞语音引擎，工具不参与打分判定

### 对具体的作业作答

作业卷需要 `homework_id` 才能取到（作业卷不在公开题库里）：

```bash
python3 -m youthelper solve <paper_id> --homework-id <homework_id> --submit
```

网页界面里点「我的作业 → 看答案」会自动带上 `homework_id`，不用手动填。

---

## 样例产物

- `samples/示例答案册-第一轮考前冲刺(1).html` —— 用公开试卷 paper_id=37851 生成的答案册，
  双击即可在浏览器里看效果（题目、听力原文、标准答案、范文音频）。
- `samples/截图-*.png` —— 网页界面各页面截图。

## 实测成绩（公开试卷 paper_id=37851，满分 40）

| 题型 | 得分 | 满分 | 来源 |
|---|---|---|---|
| 听后选择 | 9.0 | 9.0 | 客观题自动作答 |
| 听后回答 | 12.0 | 12.0 | TTS 语音 |
| 听后转述 | 9.9 | 10.0 | TTS 语音 |
| 短文朗读 | 8.8 | 9.0 | TTS 语音 |
| **合计** | **39.7** | **40.0** | edge-tts（`en-US-BrianNeural`） |

差的那 0.3 分是 TTS 音色与真人朗读的细微差距。

> 2026-11-30 在 Windows 上重测过：**系统自带语音（SAPI）和 edge-tts 口语题同分 30.6/31**，
> 1.9 分的差距是 **Linux espeak-ng** 对比出来的，SAPI 本身并不弱。
> 音色之间仍有稳定的 0.1 分差（短文朗读 8.7 → 8.8），所以默认音色取 `en-US-BrianNeural`；
> `--voice` 可以换成别的（`en-GB-SoniaNeural` 同分）。语速/音调对分数实测**无效**，不用折腾。
>
> 打分一律由优题网自己的讯飞引擎完成。

> 顺带一个实测结论：**关掉语音只会得到客观题的 9 分**。
> 口语题没有真实录音就一定是 0 分（提交文本答案服务端不认），所以想要高分就别关语音。

## 目录结构

```
youthelper/
├── youthelper/
│   ├── http.py        HTTP 底层（标准库实现，自动重试 / gzip / Cookie）
│   ├── api.py         优题网 API 客户端 + 取卷策略 + 作业列表归一化
│   ├── models.py      试卷数据结构与解析（题型识别、标准答案提取）
│   ├── solver.py      自动作答器：标准答案 → 官方提交载荷
│   ├── voice.py       TTS 引擎层（edge-tts / piper / 系统语音 / 自定义命令）+ 音频转码
│   ├── voice_solver.py 口语题：合成录音 → 官方语音评分 → 回填分数
│   ├── engine.py      高层流程：取卷 → 方案 → 语音 → 提交 → 取分
│   ├── exporter.py    答案册导出（HTML / MD / JSON / CSV / 终端）
│   ├── config.py      本地配置（账号、口令、令牌）
│   ├── cli.py         命令行
│   ├── selftest.py    核心逻辑自检（不联网，111 项断言）
│   ├── webapp.py      本地网页界面
│   └── webui/         网页界面前端（index.html / styles.css / app.js）
├── research/          协议逆向过程与验证脚本（见 PROTOCOL.md）
│   ├── oldapk_build/  ★ 旧版官方 APK 的学生端前端源码（协议权威来源）
│   └── evidence_*.md  ★ 作业分类 / make_up 字段的源码证据
├── samples/           界面截图样例（优题网配色版）
├── build_exe.bat      Windows 一键打包成单文件 exe
├── PROTOCOL.md        优题网学生端接口协议说明
├── 项目记忆.md         ★ 项目记忆与交接文档（接手前先读）
└── README.md
```

---

## 使用须知

- **口令只存在本机** `~/.youthelper/config.json`（权限 600），仅用于向优题网官方接口登录，
  不会发给任何第三方。不加 `--remember` 则完全不落盘。
- 工具**只与优题网官方服务器通信**，是纯客户端，不修改官方 App。
- `solve` 默认是**演练模式**，只有显式加 `--submit` 才会真正提交，且提交前会二次确认。
- 口语 / 朗读题通过 **TTS 合成录音**完成，走的是优题网官方语音评分接口，工具不做任何打分判定。
  如果你更想自己读，关掉「自动合成语音」或命令行加 `--no-voice`，工具会把参考文本和范文音频给你。
- 用途上请自行把握：把它当成「复习提纲 + 查答案」，比直接抄更有价值。

---

## 常见问题

**Q：登录报「账号不存在」？**
A：优题网学生账号用**手机号**登录；老师发的初始密码若被改过，用新密码。

**Q：登录报「因新版本升级」？**
A：接口会校验客户端标识，工具内部已用 App 的 UA 处理。若仍报错，多半是账号本身被停用。

**Q：我的作业列表是空的？**
A：先在官方 App 里刷新一次，确认作业确实下发了；工具读的也是同一份数据。

**Q：某份作业取不到？**
A：作业卷只能带 `homework_id` 取。网页界面从「我的作业」进入会自动带上；命令行记得加
`--homework-id`。

**Q：口语题也能自动做吗？**
A：能。工具用 TTS 把参考文本合成成 16kHz 单声道 WAV，上传到官方语音评分接口，
由讯飞引擎打分，分数会正常结算到卷面。前提是本机装了至少一个 TTS 引擎——先跑 `doctor` 看看。

**Q：TTS 念出来的声音会不会分很低？**
A：朗读题念原文，分数通常很接近真人；回答/转述题是内容匹配 + 发音，念参考答案效果更好。
工具对回答题会试多种表述取最高分。

**Q：没有 ffmpeg 能用吗？**
A：能，只要 TTS 引擎直接输出 WAV（piper、Windows 系统语音都支持），
工具会用纯 Python 重采样到 16kHz。只有引擎输出 mp3/aiff 时才需要 ffmpeg 转换。

---

## 致谢与说明

- 优题网由北京啊哟科技有限公司运营，本工具通过其**公开的学生端接口**工作，
  未修改官方应用、未绕过任何权限控制。
- 接口协议整理过程见 [PROTOCOL.md](PROTOCOL.md)，验证脚本在 `research/`。
- 仅供个人学习与复习使用，请遵守优题网的用户协议。
