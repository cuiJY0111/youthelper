# 优题助手 · 新版（Electron + Android）

这一版把原来的 Python 程序重写成 **一套 TypeScript 核心 + 两个壳**：

- **桌面版**：Electron，打包成可安装的 `优题助手-Setup-1.9.0.exe`；
- **安卓版**：Capacitor，打包成 `优题助手-1.9.0.apk`。

界面还是原来那份（`webui/`），只换了数据传输方式，所以两边看起来一模一样。

**两个下载源**（内容完全一致，GitHub 打不开就换 Gitee）：

| 下载源 | 地址 |
|---|---|
| GitHub 主仓库 | https://github.com/cuiJY0111/youthelper |
| Gitee 镜像 | https://gitee.com/cuijyworkspace/youthelper |

---

## 下载

| 平台 | 文件 | 说明 |
|---|---|---|
| Windows 10/11 | `优题助手-Setup-1.9.0.exe` | 116MB；安装时若弹「Windows 已保护我们的电脑」，点「更多信息 → 仍要运行」 |
| Android 8.0+ | `优题助手-1.9.0.apk` | 1.2MB；允许「安装未知来源」即可；新版本可直接覆盖旧版本 |
| 两个平台 | `优题助手-1.9.0-分发包.zip` | 微信 / QQ 直接发 exe、apk 会被拦，发这个 zip |

### 直接下载（v1.9.0）

| 文件 | 大小 | 链接 |
|---|---|---|
| 安卓安装包 `优题助手-1.9.0.apk` | 1.2MB | [Gitee Release](https://gitee.com/cuijyworkspace/youthelper/releases/download/v1.9.0/%E4%BC%98%E9%A2%98%E5%8A%A9%E6%89%8B-1.9.0.apk) |
| 宣传片 横版 16:9 `优题助手-宣传片-横版.mp4` | 11MB | [Gitee Release](https://gitee.com/cuijyworkspace/youthelper/releases/download/v1.9.0/%E4%BC%98%E9%A2%98%E5%8A%A9%E6%89%8B-%E5%AE%A3%E4%BC%A0%E7%89%87-%E6%A8%AA%E7%89%88.mp4) |
| 宣传片 竖屏 9:16 `优题助手-宣传片-竖屏.mp4` | 11MB | [Gitee Release](https://gitee.com/cuijyworkspace/youthelper/releases/download/v1.9.0/%E4%BC%98%E9%A2%98%E5%8A%A9%E6%89%8B-%E5%AE%A3%E4%BC%A0%E7%89%87-%E7%AB%96%E5%B1%8F.mp4) |
| Windows 安装包 `优题助手-Setup-1.9.0.exe` | 116MB | GitHub Releases（体积超 Gitee 附件上限，只放 GitHub） |
| 两个平台 `优题助手-1.9.0-分发包.zip` | 117MB | GitHub Releases（同上） |

> Gitee Release 页面：https://gitee.com/cuijyworkspace/youthelper/releases

> 安装包本体不放进仓库（exe 116MB，超过 GitHub 单文件 100MB 上限），单独发。
> 仓库地址：https://github.com/cuiJY0111/youthelper
>
> 安卓安装包例外，已经放在仓库里：`assets.b64/release__优题助手-1.9.0.apk.part*.b64`（base64 分段）。
> 克隆后执行 `node scripts/restore-binary-assets.mjs` 会自动合并还原成 `release/优题助手-1.9.0.apk`；
> 只想拿安装包的话，下载全部分段拼起来再做一次 base64 解码即可。

---

## 仓库里有什么

- 当前版（TypeScript + Electron + Capacitor）：`src/`、`webui/`、`android/`、`scripts/`、`build/`、`resources/`
- 仓库根目录下的 `youthelper/`、`*.py`、`启动网页版.*`、`deploy/` 是 **1.0 旧版（Python）**，留着作参考，不再维护
- `项目记忆.md`：这个项目的开发档案，改了什么、踩过什么坑都在里面
- `assets.b64/`：图标、启动图、gradle wrapper 等二进制资源（base64），克隆后执行 `node scripts/restore-binary-assets.mjs` 还原
- `scripts/make_promo.py`：宣传片渲染脚本（Pillow 逐帧排版 → ffmpeg 合成），改文案/画面后重跑即可出新片
  - `python scripts/make_promo.py` 出横版 16:9；`--vertical` 出竖版 9:16；`--cover` 出封面图；`--audio` 只出音轨；`--test` 只出关键帧用来核对排版
  - 片子 47.5 秒、八幕（末幕含下载地址与使用声明），edge-tts 神经网络配音 + numpy 合成音乐，整条按 -16 LUFS 响度归一

---

## 新功能（v1.9.0 之后追加）

| 功能 | 在哪用 | 说明 |
|---|---|---|
| **本机答案库** | 打开试卷时自动生效；设置页可查看/清空 | 做过的题会把「题目 → 答案」记在这台电脑上；以后遇到**题目完全相同**的题直接复用记住的答案，**换账号也能用**（答案库不分账号）。选项顺序变了也不影响，按选项文字匹配。 |
| **交白卷（0 分）** | 试卷页右上角「交白卷（0 分）」，或在作答弹窗里选「交白卷」 | 所有题的作答接口一律传空，服务端记 0 分。 |
| **压分作答** | 作答弹窗里选「压分作答」 | **按分数压**：可以填「少拿 N 分」或「压到 N 分」，程序按各题分值用 0/1 背包算出该留空哪几道题（口语题则是不录音），成绩就落在目标附近。 |

> 作答弹窗里的三种方式：正常作答 / 压分作答（按分）/ 交白卷。

---

## 本轮修掉的毛病

| 原来的现象 | 原因 | 怎么修的 |
|---|---|---|
| 同一道题在别的卷子里复用不上答案 | 题号被算进了指纹，选项还带着「A.」前缀 | 指纹去掉题号；存和比都用去掉字母前缀的选项文字 |
| 跨卷复用答案偶尔套错 | 同一个题干在两份卷子里其实是两段不同录音 | 指纹再加上「这段录音」的身份（优先比对整段听力原文） |
| 口语题回填后朗读跑题，分数反而更低 | 参考答案取成了整段听力原文 | 口语题只存真正的参考答案，取不到就不存 |
| 界面看得到答案，导出却是空的 | 导出没走答案库 | 导出单份和全部都先套用答案库 |
| 没勾「记住我」时登录页不显示账号 | 取账号要求账号和口令同时存在 | 只要有账号就预填 |
| 退出登录后账号也没了，下次要重打一遍 | 退出登录把整个配置文件删了 | 只清令牌和口令，账号保留 |
| 「复制全部答案」提示复制失败 | 桌面版是本地页面，浏览器的剪贴板接口用不了 | 改由主进程写入系统剪贴板 |
| 设置页写着「存在浏览器本地存储里」 | 沿用了网页版的说法 | 桌面版改成「经系统加密后保存在本机」 |
| 自检只挑到 1 道题的卷子，压分和白卷测不出来 | 遇到第一份带口语的卷子就停 | 按题量择优加限时扫描，至少挑 12 道题 |
| 安装时提示「无法关闭优题助手」，装不上 | 安装包里混进了安卓的构建产物，295 个文件路径超过 260 字符，Windows 写不进去，安装器试几次后就用这句英文报错 | 桌面版安装包剔掉安卓那部分文件；安装包也从 127MB 缩到 116MB |
| 旧版本删不掉，报「Failed to uninstall old application files」 | 同样的超长路径，旧卸载器搬不动文件 | 新版安装包不再带这些文件，以后升级能正常覆盖 |
| 安装时程序还开着，文件被占着 | 安装器只会温和地关，关不掉就一直重试 | 改成先请程序自己退出，再按安装目录把残留进程连同子进程一起结束；还关不掉就用中文提示你手动关 |
| 安卓上自动作答一直卡在 10% 不动 | 原生语音插件一旦抛异常，Capacitor 只打日志不回调，前端就一直等下去 | 插件改成任何情况都一定回话；前端再加一道 40 秒看门狗；设置页可以「试一下能不能合成语音」，当场知道通不通 |


---

## 目录

```
app/
├─ src/core/          两边共用的核心（纯 TypeScript，不依赖任何平台）
│  ├─ models.ts       题目/试卷数据结构
│  ├─ net.ts          HTTP、Cookie、令牌
│  ├─ api.ts          优题网接口
│  ├─ solver.ts       自动作答策略
│  ├─ engine.ts       取卷 → 作答 → 提交 → 评分
│  ├─ drm.ts          在线语音的令牌算法（逐位复刻 edge-tts）
│  ├─ edgeTts.ts      微软 Edge 在线语音协议
│  ├─ edgeTtsNative.ts 安卓端走原生 WebSocket 的封装
│  ├─ voice.ts        语音合成（在线 → 系统语音 兜底）
│  ├─ audio.ts        重采样 / WAV 编码 / base64
│  ├─ exporter.ts     导出答案（HTML / Markdown / JSON / CSV）
│  └─ dispatch.ts     前端调用的动作入口
├─ src/electron/      桌面版壳（主进程 + preload）
├─ src/renderer/      界面装配层（只做平台适配）
├─ webui/             界面本体（index.html / styles.css / app.js）
├─ android/           安卓工程（含原生语音插件 EdgeTtsPlugin.java）
├─ scripts/build.mjs  esbuild 打包 + 前端传输层补丁
└─ release/           桌面版安装包输出
```

---

## 桌面版构建

```powershell
cd C:\Users\Work\Desktop\youtiwang\app
npm install
npm run pack        # 输出 release\优题助手-Setup-1.9.0.exe
```

跑一遍自检（会用真实账号登录，只作答不提交）：

```powershell
$env:YH_TEST_ACCOUNT='账号'; $env:YH_TEST_PASSWORD='口令'
$env:YH_SELFTEST_OUT='C:\temp\selftest.txt'
.\release\win-unpacked\优题助手.exe --selftest
```

> 打包后是图形程序，控制台接不到输出，所以自检结果写到 `YH_SELFTEST_OUT` 指定的文件里。
>
> 若 `npm run pack` 报 `EBUSY ... app.asar`（旧 `release\win-unpacked` 被占用），
> 可改用 `npx electron-builder --win --x64 --config.directories.output=release2` 输出到新目录，
> 再把 `release2\优题助手-Setup-1.9.0.exe` 复制覆盖回 `release\`。

---

## 安卓版构建

需要 JDK 21+、Android SDK。本机已经装好：

- JDK：`C:\Program Files\Java\jdk-23`
- Android SDK：`C:\Users\Work\Desktop\youtiwang\toolchain\android-sdk`

```powershell
cd C:\Users\Work\Desktop\youtiwang\app
node scripts\build.mjs                 # 先构建界面
.\node_modules\.bin\cap.cmd sync android   # 把界面同步进安卓工程
cd android
$env:JAVA_HOME='C:\Program Files\Java\jdk-23'
$env:ANDROID_HOME='C:\Users\Work\Desktop\youtiwang\toolchain\android-sdk'
.\gradlew.bat assembleRelease
```

产物：`android\app\build\outputs\apk\release\app-release.apk`

签名用的密钥库在 `android\keystore\youthelper.jks`，口令写在 `android\keystore.properties`。
**这两个文件都不进仓库**（`.gitignore` 里排掉了），自己编译的人请自己备一份：

```properties
storeFile=keystore/youthelper.jks
storePassword=你的口令
keyAlias=你的别名
keyPassword=你的口令
```

`build.gradle` 的取值顺序是：先读 `keystore.properties`，再读同名环境变量
（`YH_KEYSTORE_FILE` / `YH_KEYSTORE_PASSWORD` / `YH_KEYSTORE_ALIAS`），都没有就退回 debug 签名。
以后出新版本必须用同一个密钥签名，否则手机认不出是同一个应用、只能先卸载再装。

---

## 两边不一样的三处

| | 桌面版 | 安卓版 |
|---|---|---|
| 网络 | 浏览器 fetch（主进程放开跨域、改 UA） | 原生 HTTP（CapacitorHttp，不受跨域限制） |
| 在线语音 | 主进程 `ws`，能自定义请求头 | 原生 OkHttp WebSocket（`EdgeTtsPlugin`） |
| 账号保存 | 系统钥匙串（safeStorage 加密） | 应用本地存储 |

安卓端不能用浏览器自带的 WebSocket：它不允许自定义请求头，微软那边会直接拒掉。
所以安卓端写了一个原生插件 `EdgeTtsPlugin.java` 负责握手，协议内容仍由 TS 核心生成。

---

## 实测结果

桌面版（打包后的 exe，`--selftest`）：

```
SELFTEST {"ok":true,"steps":[
  {"step":"login","ok":true,"name":"崔景轶"},
  {"step":"homework","ok":true,"count":45},
  {"step":"paper","ok":true,"paper_id":69450},
  {"step":"voice","ok":true,"engine":"edge","score":2,"error":""},
  {"step":"solve","ok":true,"summary":{"total_items":14,"auto_items":6,
    "manual_items":8,"voice_items":8,"voice_done":8,"voice_total":8,"engine":"edge"},
  "voice":8,"errors":[]}]}
```

安卓版：**验证到「构建成功 + 包内容正确 + 签名一致」**（清单、插件类、界面资源都在包里；
`versionCode=2`，与已发布的旧包是同一把密钥，可以直接覆盖安装）。
本机没有安卓手机也没有模拟器，真机运行没测过；本轮修的「卡在 10%」属于机制性修复，
单测验证了「插件不回话时前端 400 毫秒内自己判失败、不再挂死」。
