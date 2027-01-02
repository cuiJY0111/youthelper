# -*- coding: utf-8 -*-
'''优题助手宣传片 v3（40 秒 · 代码渲染 · 真后期管线）。

按「Claude 那种 code-to-video 片」的规律重做，而不是 AI 生成像素：
  * 第一帧就是产品在干活（不要 logo 开场），钩子落在前 3 秒
  * 40 秒讲一个完整故事：钩子 -> 痛点 -> 转折 -> 演示 -> 得分 -> 双端 -> 收尾
  * 配音换微软神经网络语音（edge-tts），双声线对撞；音乐分段落；音效铺满
  * 整条混音走 EBU R128 响度归一（-16 LUFS），手机外放也听得清
  * 底部字幕：中文大字 + 英文小字，跟着旁白走

画面全是代码画的（真实界面截图 + 程序动画），逐帧喂给 ffmpeg。

用法：
  python scripts/make_promo.py              # 横版 1920x1080
  python scripts/make_promo.py --vertical   # 竖版 1080x1920
  python scripts/make_promo.py --cover      # 封面图
  python scripts/make_promo.py --audio      # 只出音轨
  python scripts/make_promo.py --test       # 只出关键帧
'''
import asyncio
import json
import math
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / 'release' / '宣传片'
UI = ROOT / 'research' / 'ui'
ICON = ROOT / 'android' / 'app' / 'src' / 'main' / 'res' / 'mipmap-xxxhdpi' / 'ic_launcher.png'
VDIR = ROOT / '.cache' / 'promo_voice'

W, H, FPS, DUR = 1920, 1080, 30, 47.5
VERT = False
NFRAMES = int(FPS * DUR)
FONT_B = 'C:/Windows/Fonts/msyhbd.ttc'
FONT_R = 'C:/Windows/Fonts/msyh.ttc'

C_BG_TOP = (26, 21, 62)
C_BG_BOT = (9, 33, 74)
C_TEAL = (22, 193, 200)
C_CYAN = (96, 205, 250)
C_WHITE = (255, 255, 255)
C_YELLOW = (255, 206, 84)
C_GREEN = (34, 197, 94)

SLOGAN = '用优题 · 考优劣'

# 七幕：钩子 / 痛点 / 转折 / 演示 / 得分 / 双端 / 收尾
S = [0.0, 4.6, 10.4, 16.0, 24.5, 30.0, 34.0, 39.5, 47.5]

# 旁白：(开始秒, 台词, 音色, 语速, 音调, 音量, 中文字幕, 英文字幕)
# 时间点按每句实际语音长度排过，前后不叠话。
LINES = [
    (0.40, '英语听说作业，最烦的从来不是不会做。', 'zh-CN-XiaoxiaoNeural', '+8%', '+0Hz', '+0%',
     '英语听说作业，最烦的从来不是不会做。', "It's never the questions you can't do."),
    (4.75, '录一遍语音，提交，再等批改，两小时就没了。', 'zh-CN-YunxiNeural', '+0%', '-4Hz', '+0%',
     '录一遍语音，提交，再等批改，两小时就没了。', 'Record, submit, wait. Two hours gone.'),
    (10.55, '现在交给优题助手：语音自动合成，作答一键提交。', 'zh-CN-XiaoxiaoNeural', '+8%', '+0Hz', '+0%',
     '语音自动合成，作答一键提交。', 'Voice auto-synthesized, one-tap submit.'),
    (16.40, '题目自己答，口语自己念，分数当场就出来。', 'zh-CN-XiaoxiaoNeural', '+4%', '+0Hz', '+0%',
     '题目自己答，口语自己念，分数当场出来。', 'Answers, speaks, scores — on the spot.'),
    (24.60, '这次，九十六分。', 'zh-CN-XiaoxiaoNeural', '+0%', '+0Hz', '+0%',
     '这次，九十六分。', 'Ninety-six out of a hundred.'),
    (27.10, 'Ninety-six!', 'en-US-JennyNeural', '-4%', '+0Hz', '+0%', '', ''),
    (30.30, '电脑能用，手机也能用。', 'zh-CN-XiaoyiNeural', '+0%', '+0Hz', '+0%',
     '电脑能用，手机也能用。', 'Works on PC and phone.'),
    (34.40, '用优题，考优劣。', 'zh-CN-YunyangNeural', '-10%', '+0Hz', '+0%',
     '用优题，考优劣。', 'Your homework, handled.'),
    (39.70, '下载地址在简介里，GitHub 和 Gitee 都有。', 'zh-CN-XiaoyiNeural', '+4%', '+0Hz', '+0%',
     '下载地址在简介里，GitHub 和 Gitee 都有。', 'Download link in the description.'),
    (44.20, '仅供个人学习，请遵守学校规定。', 'zh-CN-YunyangNeural', '-6%', '+0Hz', '+0%',
     '仅供个人学习，请遵守学校规定。', 'For personal study only. Follow your school rules.'),
]


def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def F(path, size):
    return ImageFont.truetype(path, max(8, int(size)))


def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out(t):
    t = clamp01(t)
    return 1.0 - pow(1.0 - t, 3)


def ease_io(t):
    t = clamp01(t)
    return 3 * t * t - 2 * t * t * t


def U():
    '''排版缩放单位：横竖版共用一套比例；竖版在手机上要更大一点才抓眼。'''
    return min(W, H) / 1080.0 * (1.15 if VERT else 1.0)


# ---------------------------------------------------------------- 背景 / 粒子

_BG = {}


def grad_bg(w, h, top, bot, glow=None):
    key = (w, h, top, bot, glow)
    if key in _BG:
        return _BG[key].copy()
    y = np.linspace(0.0, 1.0, h)[:, None]
    arr = (np.array(top, dtype=float) * (1 - y) + np.array(bot, dtype=float) * y).astype(np.uint8)
    arr = np.repeat(arr[:, None, :], w, axis=1)
    img = Image.fromarray(arr, 'RGB')
    if glow:
        gx, gy, gr, ga = glow
        m = Image.new('L', (w, h), 0)
        ImageDraw.Draw(m).ellipse([gx - gr, gy - gr, gx + gr, gy + gr], fill=ga)
        m = m.filter(ImageFilter.GaussianBlur(int(gr * 0.5)))
        col = Image.new('RGB', (w, h), C_CYAN)
        img = ImageChops.screen(img, Image.composite(col, Image.new('RGB', (w, h), (0, 0, 0)), m))
    _BG[key] = img
    return img.copy()


def alpha_layer(size):
    return Image.new('RGBA', size, (0, 0, 0, 0))


def over(base, layer):
    return Image.alpha_composite(base.convert('RGBA'), layer).convert('RGB')


_PARTS = {}


def get_parts():
    key = (W, H)
    if key not in _PARTS:
        rng = np.random.default_rng(7)
        _PARTS[key] = [(float(rng.uniform(0, W)), float(rng.uniform(0, H)),
                        float(rng.uniform(2, 6)), float(rng.uniform(8, 34)),
                        int(rng.uniform(40, 150))) for _ in range(46)]
    return _PARTS[key]


def draw_parts(img, t):
    ov = alpha_layer(img.size)
    d = ImageDraw.Draw(ov)
    for (x, y, r, sp, a) in get_parts():
        yy = (y - t * sp) % (H + 120) - 60
        d.ellipse([x - r, yy - r, x + r, yy + r], fill=(170, 225, 255, a))
    return over(img, ov)


def draw_parts_size(img, t, w, h):
    ov = alpha_layer(img.size)
    d = ImageDraw.Draw(ov)
    rng = np.random.default_rng(7)
    for _ in range(46):
        x = float(rng.uniform(0, w))
        y = float(rng.uniform(0, h))
        r = float(rng.uniform(2, 6))
        sp = float(rng.uniform(8, 34))
        a = int(rng.uniform(40, 150))
        yy = (y - t * sp) % (h + 120) - 60
        d.ellipse([x - r, yy - r, x + r, yy + r], fill=(170, 225, 255, a))
    return over(img, ov)


def cam(img, zoom):
    '''镜头推近：裁一块再放大回画布，让整片有呼吸感。'''
    if zoom <= 1.0005:
        return img
    cw = int(W / zoom)
    chh = int(H / zoom)
    x0 = (W - cw) // 2
    y0 = (H - chh) // 2
    return img.crop((x0, y0, x0 + cw, y0 + chh)).resize((W, H), Image.BILINEAR)


# ---------------------------------------------------------------- 真实界面

_UI_BASE = None
_UI_SIZED = {}
UI_CROP = 382          # 真实截图下面全是空白，裁到内容底部


def load_ui():
    global _UI_BASE
    if _UI_BASE is not None:
        return _UI_BASE
    im = Image.open(UI / 'first-03-homework.png').convert('RGB')
    # 真实数据不出镜：右上角姓名、作业卡里的作业号/截止时间都处理掉
    im.paste(im.crop((955, 4, 1045, 56)).filter(ImageFilter.GaussianBlur(9)), (955, 4))
    x0, y0, x1, y1 = 36, 337, 484, 357
    im.paste(im.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(6)), (x0, y0))
    wash = Image.new('RGB', (x1 - x0, y1 - y0), (240, 244, 250))
    im.paste(wash, (x0, y0), Image.new('L', (x1 - x0, y1 - y0), 120))
    im = im.crop((0, 0, im.width, UI_CROP))
    _UI_BASE = im
    return im


def ui_scaled(uw):
    if uw not in _UI_SIZED:
        ui = load_ui()
        uh = max(1, int(ui.height * uw / ui.width))
        _UI_SIZED[uw] = (ui.resize((uw, uh), Image.LANCZOS), uw, uh)
    return _UI_SIZED[uw]


def window_fit(max_w):
    '''按宽度做一张浏览器窗口（标题栏 + 真实界面截图）。'''
    ui = load_ui()
    uw = max(1, int(max_w) - 56)
    ui_img, uw2, uh = ui_scaled(uw)
    w = uw2 + 56
    ch = 70 + uh + 28
    card = Image.new('RGB', (w, ch), (238, 243, 248))
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, w - 1, ch - 1], radius=max(8, int(24 * U())), outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        d.ellipse([26 + i * 30, 26, 46 + i * 30, 46], fill=c)
    card.paste(ui_img, (28, 70))
    return card, w, ch


def load_icon(px):
    return Image.open(ICON).convert('RGBA').resize((max(8, int(px)), max(8, int(px))), Image.LANCZOS)


def soft_shadow(img, box, radius, blur=26, alpha=110, off=(0, 14)):
    m = Image.new('L', img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([box[0] + off[0], box[1] + off[1], box[2] + off[0], box[3] + off[1]],
                                        radius=radius, fill=alpha)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    img.paste(Image.new('RGB', img.size, (0, 0, 0)), (0, 0), m)
    return img


# ---------------------------------------------------------------- 画面零件

def txt(d, xy, s, size, color, anchor='mm', alpha=255, bold=True):
    f = F(FONT_B if bold else FONT_R, size)
    d.text(xy, s, font=f, fill=color + (alpha,) if len(color) == 3 else color, anchor=anchor)


def progress_bar(d, x, y, w, p, label=None, size=None):
    '''进度条画在深色背景上，标签用亮色，别压在白窗口里看不见。'''
    size = size or int(30 * U())
    if label:
        txt(d, (x, y - int(34 * U())), label, size, (236, 246, 255), anchor='lm', alpha=240, bold=False)
    d.rounded_rectangle([x, y, x + w, y + max(2, int(14 * U()))], radius=int(7 * U()), fill=(255, 255, 255, 70))
    d.rounded_rectangle([x, y, x + max(2, int(w * p)), y + max(2, int(14 * U()))], radius=int(7 * U()), fill=C_TEAL + (240,))


def caption(d, g):
    '''底部字幕条：中文大字 + 英文小字，跟着旁白走（g 是全片时间）。'''
    cur = None
    for i, L in enumerate(LINES):
        st = L[0]
        nxt = LINES[i + 1][0] if i + 1 < len(LINES) else st + 4.0
        end = min(nxt, st + 4.2)
        if L[6] and st <= g < end:
            cur = (L, st, end)
            break
    if not cur:
        return
    L, st, end = cur
    a = int(255 * clamp01((g - st) / 0.25) * clamp01((end - g) / 0.3))
    if a <= 0:
        return
    cn = int(W * (0.042 if VERT else 0.029))
    bar_h = int(H * (0.115 if VERT else 0.115))
    y0 = H - bar_h
    d.rectangle([0, y0, W, H], fill=(6, 12, 32, 180))
    d.rectangle([0, y0, W, y0 + max(1, int(3 * U()))], fill=C_TEAL + (140,))
    txt(d, (W // 2, y0 + int(bar_h * 0.32)), L[6], cn, (255, 255, 255), alpha=a)
    if L[7]:
        txt(d, (W // 2, y0 + int(bar_h * 0.68)), L[7], int(cn * 0.60), (172, 202, 242),
            anchor='mm', alpha=int(a * 0.92), bold=False)


def confetti(d, t, n=46):
    rng = np.random.default_rng(11)
    for _ in range(n):
        x = float(rng.uniform(0, W))
        y = (float(rng.uniform(0, H)) - t * float(rng.uniform(120, 330))) % (H + 120) - 60
        w = float(rng.uniform(6, 13)) * U()
        h = float(rng.uniform(12, 26)) * U()
        c = tuple(int(v) for v in rng.choice([[255, 99, 110], [255, 196, 64], [60, 205, 180],
                                              [120, 160, 255], [255, 255, 255]], 1)[0])
        d.rectangle([x, y, x + w, y + h], fill=c + (int(rng.uniform(160, 235)),))


def window_card(img, wx, wy, ww, wh):
    img = soft_shadow(img, [wx, wy, wx + ww, wy + wh], int(26 * U()), blur=int(34 * U()), alpha=125)
    return img


# ---------------------------------------------------------------- 七个场景

def sc1(t, g):
    # 钩子：第一帧就是产品在干活
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.5), int(H * 0.28), int(430 * U()), 115))
    img = draw_parts(img, g)
    win, ww, wh = window_fit(W * (0.66 if not VERT else 0.92))
    wx = (W - ww) // 2
    wy = int(H * (0.23 if not VERT else 0.24))
    img = window_card(img, wx, wy, ww, wh)
    img.paste(win, (wx, wy))
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = int(255 * clamp01((t - 0.12) / 0.4))
    txt(d, (W // 2, int(H * (0.11 if not VERT else 0.115))), '英语听说作业',
        int(86 * U()), (255, 255, 255), alpha=a)
    pb = ease_io(clamp01((t - 0.25) / 3.8))
    progress_bar(d, wx + int(10 * U()), wy + wh + int(56 * U()), ww - int(20 * U()), pb,
                 '正在自动作答 %d%%' % int(pb * 100), int(28 * U()))
    if VERT:
        b2 = int(255 * clamp01((t - 1.1) / 0.6))
        txt(d, (W // 2, int(H * 0.60)), '语音自动合成 · 一键提交 · 成绩当场出来',
            int(38 * U()), (226, 238, 255), alpha=b2, bold=False)
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.035 * ease_io(t / 4.6))


def sc2(t, g):
    # 痛点：题一条条堆上来，时钟在烧
    img = grad_bg(W, H, (18, 14, 40), (7, 18, 46), glow=(int(W * 0.5), int(H * 0.18), int(420 * U()), 80))
    img = draw_parts(img, g)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = int(255 * clamp01((t - 0.1) / 0.4))
    txt(d, (W // 2, int(H * (0.12 if not VERT else 0.13))), '从前 2 小时', int(84 * U()), (150, 168, 205), alpha=a)
    rows = 9
    x0 = int(W * 0.10)
    bw = int(W * 0.80)
    for i in range(rows):
        appear = clamp01((t - 0.35 - i * 0.32) / 0.3)
        if appear <= 0:
            continue
        yy = int(H * (0.26 if not VERT else 0.28)) + i * int(50 * U())
        if yy > H * 0.74:
            break
        col = (58, 68, 96) if i % 2 == 0 else (48, 58, 84)
        d.rounded_rectangle([x0, yy, x0 + bw, yy + int(34 * U())], radius=int(10 * U()),
                            fill=col + (int(230 * appear),))
        d.rounded_rectangle([x0 + int(18 * U()), yy + int(11 * U()), x0 + int(150 * U()), yy + int(23 * U())],
                            radius=int(6 * U()), fill=(150, 168, 205, int(150 * appear)))
        d.rounded_rectangle([x0 + int(170 * U()), yy + int(11 * U()), x0 + int(330 * U()), yy + int(23 * U())],
                            radius=int(6 * U()), fill=(120, 138, 178, int(120 * appear)))
        d.ellipse([x0 + bw - int(56 * U()), yy + int(7 * U()), x0 + bw - int(18 * U()), yy + int(27 * U())],
                  fill=(96, 110, 150, int(200 * appear)))
    # 这一幕里时间真的烧掉两小时
    secs = int(clamp01(t / 5.8) * 7200)
    hhmmss = '%02d:%02d:%02d' % (secs // 3600, (secs // 60) % 60, secs % 60)
    txt(d, (W // 2, int(H * (0.82 if not VERT else 0.80))), hhmmss, int(56 * U()), (255, 206, 84), alpha=int(235 * a))
    txt(d, (W // 2, int(H * (0.82 if not VERT else 0.80)) + int(52 * U())), '录一遍 · 提交 · 等批改',
        int(28 * U()), (170, 190, 225), alpha=int(200 * a), bold=False)
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.04 * ease_io(t / 5.8))


def sc3(t, g):
    # 转折：现在 3 分钟
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.5), int(H * 0.38), int(460 * U()), 125))
    img = draw_parts(img, g)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = int(255 * clamp01((t - 0.1) / 0.35))
    ty = int(H * (0.17 if not VERT else 0.15))
    txt(d, (W // 2, ty - int(84 * U())), '↓', int(52 * U()), C_TEAL, alpha=a)
    txt(d, (W // 2, ty), '现在 3 分钟', int(100 * U()), C_YELLOW, alpha=a)
    b = int(255 * clamp01((t - 0.5) / 0.5))
    txt(d, (W // 2, int(H * (0.30 if not VERT else 0.245))), '语音自动合成 · 作答一键提交',
        int(40 * U()), (222, 236, 255), alpha=b)
    win, ww, wh = window_fit(W * (0.46 if not VERT else 0.86))
    wx = (W - ww) // 2
    wy = int(H * (0.39 if not VERT else 0.30))
    img = window_card(img, wx, wy, ww, wh)
    img.paste(win, (wx, wy))
    pb = ease_io(clamp01((t - 0.7) / 2.4))
    progress_bar(d, wx + int(10 * U()), wy + wh + int(52 * U()), ww - int(20 * U()), pb,
                 '正在自动作答 %d%%' % int(pb * 100), int(26 * U()))
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.045 * ease_io(t / 5.6))


def sc4(t, g):
    # 演示：真实界面 + 进度 + 口语分 + 三条好处
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.22), int(H * 0.88), int(460 * U()), 90))
    img = draw_parts(img, g + 40)
    win, ww, wh = window_fit(W * (0.54 if not VERT else 0.92))
    wx = int(W * 0.035) if not VERT else (W - ww) // 2
    wy = int(H * (0.17 if not VERT else 0.15))
    img = window_card(img, wx, wy, ww, wh)
    img.paste(win, (wx, wy))
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    pb = ease_io(clamp01((t - 0.2) / 4.6))
    progress_bar(d, wx + int(10 * U()), wy + wh + int(54 * U()), ww - int(20 * U()), pb,
                 '正在自动作答 %d%%' % int(pb * 100), int(27 * U()))
    if t > 2.6:
        bk = ease_out((t - 2.6) / 0.45)
        fb = F(FONT_B, int(36 * U()))
        s = '口语 28/30'
        tw = d.textlength(s, font=fb)
        bw = int(tw + 76 * U())
        bh = int(84 * U())
        bx = wx + ww - int(40 * U()) - bw
        by = wy + wh - int(104 * U())
        d.rounded_rectangle([bx, by, bx + bw, by + bh], radius=int(bh * 0.5), fill=C_GREEN + (int(238 * bk),))
        d.text((bx + bw // 2, by + bh // 2), s, font=fb, fill=(255, 255, 255, int(255 * bk)), anchor='mm')
    if VERT:
        tx = int(W * 0.13)
        ty = int(H * 0.52)
    else:
        tx = int(W * 0.62)
        ty = int(H * 0.20)
    a = int(255 * clamp01((t - 0.3) / 0.5))
    txt(d, (tx, ty), '语音自动合成', int(70 * U()), (255, 255, 255), anchor='lm', alpha=a)
    txt(d, (tx, ty + int(96 * U())), '一键提交作答', int(70 * U()), C_YELLOW, anchor='lm', alpha=a)
    items = ['不用反复录音', '不用手动提交', '成绩当场出来']
    for i, it in enumerate(items):
        ia = int(235 * clamp01((t - 0.9 - i * 0.45) / 0.4))
        if ia <= 0:
            continue
        yy = ty + int(230 * U()) + i * int(74 * U())
        r = int(17 * U())
        d.ellipse([tx, yy - r, tx + r * 2, yy + r], fill=C_TEAL + (ia,))
        d.text((tx + r * 2 + int(22 * U()), yy), it, font=F(FONT_R, int(38 * U())),
               fill=(226, 238, 255, ia), anchor='lm')
        d.line([tx + r * 0.5, yy, tx + r * 0.95, yy + r * 0.55], fill=(255, 255, 255, ia), width=4)
        d.line([tx + r * 0.95, yy + r * 0.55, tx + r * 1.65, yy - r * 0.5], fill=(255, 255, 255, ia), width=4)
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.04 * ease_io(t / 8.5))


def sc5(t, g):
    # 得分：数字往上跳
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.5), int(H * 0.36), int(470 * U()), 110))
    img = draw_parts(img, g + 90)
    ovc = alpha_layer((W, H))
    dc = ImageDraw.Draw(ovc)
    rng = np.random.default_rng(11)
    for _ in range(46):
        x = float(rng.uniform(0, W))
        y = (float(rng.uniform(0, H)) - g * float(rng.uniform(120, 330))) % (H + 120) - 60
        w = float(rng.uniform(6, 13)) * U()
        h = float(rng.uniform(12, 26)) * U()
        c = tuple(int(v) for v in rng.choice([[255, 99, 110], [255, 196, 64], [60, 205, 180],
                                              [120, 160, 255], [255, 255, 255]], 1)[0])
        dc.rectangle([x, y, x + w, y + h], fill=c + (int(rng.uniform(160, 235)),))
    img = over(img, ovc)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    num = int(96 * ease_io(clamp01((t - 0.25) / 1.6)))
    fnum = F(FONT_B, int(176 * U()))
    txt(d, (W // 2, int(H * (0.19 if not VERT else 0.26))), '本次得分', int(42 * U()),
        (198, 218, 250), alpha=240, bold=False)
    txt(d, (W // 2 - int(26 * U()), int(H * (0.38 if not VERT else 0.42))), str(num), int(176 * U()), C_TEAL)
    nw = d.textlength(str(num), font=fnum)
    txt(d, (W // 2 - int(26 * U()) + nw / 2 + int(30 * U()), int(H * (0.41 if not VERT else 0.45))),
        '/ 100', int(46 * U()), (186, 206, 240), anchor='lm', alpha=235, bold=False)
    txt(d, (W // 2, int(H * (0.58 if not VERT else 0.60))), '英语听说 · 一次搞定',
        int(38 * U()), (226, 238, 255), alpha=int(230 * clamp01((t - 1.2) / 0.5)))
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.04 * ease_io(t / 5.5))


def sc6(t, g):
    # 双端：电脑手机都能用
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.5), int(H * 0.5), int(430 * U()), 100))
    img = draw_parts(img, g + 150)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = int(255 * clamp01((t - 0.1) / 0.45))
    if VERT:
        txt(d, (W // 2, int(H * 0.10)), '电脑 · 手机 都能用', int(56 * U()), (255, 255, 255), alpha=a)
        win, ww, wh = window_fit(W * 0.84)
        wx = (W - ww) // 2
        wy = int(H * 0.17)
        img = window_card(img, wx, wy, ww, wh)
        img.paste(win, (wx, wy))
        pw = int(W * 0.34)
        ph = int(W * 0.62)
        px, py = (W - pw) // 2, int(H * 0.48)
    else:
        txt(d, (W // 2, int(H * 0.13)), '电脑 · 手机 都能用', int(64 * U()), (255, 255, 255), alpha=a)
        win, ww, wh = window_fit(W * 0.42)
        wx = int(W * 0.06)
        wy = int(H * 0.30)
        img = window_card(img, wx, wy, ww, wh)
        img.paste(win, (wx, wy))
        pw = int(W * 0.15)
        ph = int(W * 0.29)
        px, py = int(W * 0.57), int(H * 0.28)
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=int(30 * U()), fill=(28, 34, 58, 255),
                        outline=(96, 126, 190, 255), width=3)
    txt(d, (px + pw // 2, py + int(ph * 0.80)), '安卓', int(28 * U()), (206, 224, 255), alpha=240)
    if not VERT:
        txt(d, (int(W * 0.06), int(H * 0.70)), '同一套账号，同一份成绩', int(34 * U()), (206, 224, 255),
            anchor='lm', alpha=int(230 * clamp01((t - 0.8) / 0.5)))
    caption(d, g)
    img = over(img, ov)
    # 图标要等合成层之后再贴，否则会被机身盖住
    ic = load_icon(int(pw * 0.42))
    img.paste(ic, (px + (pw - ic.width) // 2, py + int(ph * 0.16)), ic)
    return cam(img, 1.0 + 0.035 * ease_io(t / 4.0))


def sc7(t, g):
    # 收尾：口号
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(int(W * 0.5), int(H * 0.40), int(430 * U()), 115))
    img = draw_parts(img, g + 150)
    size = int(200 * U())
    ic = load_icon(size)
    img.paste(ic, (W // 2 - size // 2, int(H * (0.26 if not VERT else 0.28))), ic)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = int(255 * clamp01((t - 0.1) / 0.45))
    txt(d, (W // 2, int(H * (0.50 if not VERT else 0.48))), '优题助手', int(104 * U()), (255, 255, 255), alpha=a)
    txt(d, (W // 2, int(H * (0.63 if not VERT else 0.58))), SLOGAN, int(52 * U()), C_YELLOW, alpha=a)
    txt(d, (W // 2, int(H * (0.75 if not VERT else 0.68))), '英语听说作业 · 自动作答 · 一键提交',
        int(32 * U()), (190, 212, 246), alpha=int(220 * clamp01((t - 0.6) / 0.5)), bold=False)
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.03 * ease_io(t / 6.0))


def sc8(t, g):
    # 收尾：下载地址 + 使用声明
    img = grad_bg(W, H, (14, 18, 44), (6, 12, 30), glow=(int(W * 0.5), int(H * 0.22), int(420 * U()), 95))
    img = draw_parts(img, g + 200)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    size = int(120 * U())
    ic = load_icon(size)
    img.paste(ic, (W // 2 - size // 2, int(H * (0.05 if not VERT else 0.07))), ic)
    a = int(255 * clamp01((t - 0.1) / 0.45))
    txt(d, (W // 2, int(H * (0.19 if not VERT else 0.21))), '下载优题助手', int(58 * U()), (255, 255, 255), alpha=a)
    rows = [('GitHub', 'github.com/cuiJY0111/youthelper'), ('Gitee 镜像', '搜索仓库名 youthelper')]
    cw = int(W * (0.62 if not VERT else 0.88))
    ch = int(74 * U())
    x0 = (W - cw) // 2
    y0 = int(H * 0.30)
    for i, (k, v) in enumerate(rows):
        y = y0 + i * int(ch * 1.45)
        d.rounded_rectangle([x0, y, x0 + cw, y + ch], radius=int(14 * U()), fill=(255, 255, 255, 26),
                            outline=(120, 160, 220, 90), width=2)
        txt(d, (x0 + int(26 * U()), y + ch // 2), k, int(28 * U()), C_TEAL, anchor='lm', alpha=a)
        txt(d, (x0 + int(185 * U()), y + ch // 2), v, int(30 * U()), (236, 246, 255), anchor='lm', alpha=a, bold=False)
    ly = y0 + int(ch * 1.45) * 2 + int(54 * U())
    d.line([x0 + cw // 6, ly, x0 + cw - cw // 6, ly], fill=(120, 160, 220, 120), width=2)
    legal = ['本工具仅供个人学习参考使用，请遵守学校规定与相关法律法规',
             '不保证任何成绩，最终成绩以优题网为准；如与学校规定冲突，以学校规定为准']
    for i, s in enumerate(legal):
        txt(d, (W // 2, ly + int(46 * U()) + i * int(42 * U())), s, int(24 * U()),
            (178, 200, 234), anchor='mm', alpha=int(215 * a), bold=False)
    caption(d, g)
    img = over(img, ov)
    return cam(img, 1.0 + 0.02 * ease_io(t / 8.0))


def scene_at(g):
    for i in range(len(S) - 1):
        if S[i] <= g < S[i + 1]:
            return [sc1, sc2, sc3, sc4, sc5, sc6, sc7, sc8][i](g - S[i], g)
    return sc8(g - S[-2], g)


def blended(g):
    for c in S[1:]:
        if c <= g < c + 0.4:
            k = ease_io((g - c) / 0.4)
            a = scene_at(g - 0.001)
            b = scene_at(c + 0.001)
            return Image.blend(a, b, k)
    return scene_at(g)


# ---------------------------------------------------------------- 声音

def edge_tts(text, mp3_path, voice, rate='+0%', pitch='+0Hz', volume='+0%'):
    import edge_tts

    async def go():
        c = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, volume=volume)
        await c.save(str(mp3_path))

    asyncio.run(go())


def to_wav(src, dst, sr=44100):
    ff = ffmpeg_bin()
    cmd = [ff, '-y', '-i', str(src), '-ar', str(sr), '-ac', '1', '-sample_fmt', 's16', str(dst)]
    subprocess.run(cmd, check=True, capture_output=True)


def read_wav(path):
    with wave.open(str(path), 'rb') as w:
        n = w.getnframes()
        sr = w.getframerate()
        ch = w.getnchannels()
        raw = w.readframes(n)
    a = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        a = a.reshape(-1, ch).mean(axis=1)
    return a, sr


def rms(x):
    return float(np.sqrt(np.mean(np.square(x)))) or 1e-9


def prep(x, peak_target, rms_target, drive=2.0):
    '''把一段音频压到指定峰值/RMS：软限幅提密度，再按峰值定标。'''
    y = np.tanh(x * drive) / drive
    pk = float(np.max(np.abs(y))) or 1e-9
    y = y / pk * peak_target
    if rms(y) < rms_target:
        y = np.tanh(y * 2.4) / 2.4
        pk = float(np.max(np.abs(y))) or 1e-9
        y = y / pk * peak_target
    return y


def synth_music(dur, sr=44100):
    '''分段落音乐：稀疏起（钩子）-> 暗（痛点）-> 起鼓（转折）-> 稳（演示）-> 抬（得分）-> 收。'''
    n = int(dur * sr)
    t = np.arange(n) / sr
    bpm = 108.0
    beat = 60.0 / bpm
    seg = beat * 4
    prog = [(220.00, 261.63, 329.63), (196.00, 246.94, 293.66), (174.61, 220.00, 261.63),
            (261.63, 329.63, 392.00), (220.00, 261.63, 329.63), (246.94, 311.13, 369.99),
            (261.63, 329.63, 392.00), (293.66, 369.99, 440.00)]
    out = np.zeros(n)
    for b in range(int(math.ceil(dur / seg))):
        ch = prog[b % len(prog)]
        s0 = int(b * seg * sr)
        s1 = min(n, int((b + 1) * seg * sr))
        if s1 <= s0:
            continue
        tt = t[s0:s1] - t[s0]
        bar_t = b * seg
        if bar_t < 4.6:
            amp = 0.34 + 0.26 * (bar_t / 4.6)
        elif bar_t < 10.4:
            amp = 0.48
        elif bar_t < 16.0:
            amp = 0.88
        elif bar_t < 24.5:
            amp = 0.80
        elif bar_t < 30.0:
            amp = 0.95
        else:
            amp = 1.0
        env = np.clip(np.minimum(tt / 0.3, 1.0) * np.minimum((seg - tt) / 0.5, 1.0), 0, 1)
        pad = np.zeros_like(tt)
        for f in ch:
            pad += np.sin(2 * np.pi * f * tt) * 0.30 + np.sin(2 * np.pi * f * 2 * tt) * 0.06
        out[s0:s1] += pad * env * 0.16 * amp
        for k in range(8):
            idx = int(k * beat * 0.5 * sr)
            if s0 + idx >= s1:
                continue
            f = ch[0] * 0.5
            ln = int(0.26 * sr)
            lt = np.arange(ln) / sr
            e = min(s1 - (s0 + idx), ln)
            s = (np.sin(2 * np.pi * f * lt) + 0.25 * np.sin(2 * np.pi * f * 2 * lt)) * np.exp(-lt * 6.5) * 0.34
            out[s0 + idx:s0 + idx + e] += s[:e] * amp
        if bar_t >= 4.6:
            for k in range(4):
                idx = int(k * beat * sr)
                if s0 + idx >= s1:
                    continue
                ln = int(0.22 * sr)
                lt = np.arange(ln) / sr
                e = min(s1 - (s0 + idx), ln)
                s = np.sin(2 * np.pi * (58 - 22 * lt / 0.22) * lt) * np.exp(-lt * 16) * 0.58
                out[s0 + idx:s0 + idx + e] += s[:e] * min(1.0, amp + 0.15)
            for k in (1, 3):
                idx = int(k * beat * sr)
                if s0 + idx >= s1:
                    continue
                ln = int(0.16 * sr)
                rng = np.random.default_rng(100 + b * 8 + k)
                noise = rng.normal(0, 1, ln) * np.exp(-np.arange(ln) / sr * 22)
                e = min(s1 - (s0 + idx), ln)
                out[s0 + idx:s0 + idx + e] += noise[:e] * 0.18 * amp
        if bar_t >= 10.4:
            for k in range(8):
                idx = int(k * beat * 0.5 * sr)
                if s0 + idx >= s1:
                    continue
                f = ch[k % 3] * 2
                ln = int(0.16 * sr)
                lt = np.arange(ln) / sr
                e = min(s1 - (s0 + idx), ln)
                s = np.sin(2 * np.pi * f * lt) * np.exp(-lt * 13) * 0.12
                out[s0 + idx:s0 + idx + e] += s[:e] * amp
        if bar_t >= 16.0:
            rng2 = np.random.default_rng(b * 13 + 3)
            for k in range(8):
                idx = int(k * beat * 0.5 * sr)
                if s0 + idx >= s1:
                    continue
                ln = int(0.05 * sr)
                noise = rng2.normal(0, 1, ln) * np.exp(-np.arange(ln) / sr * 60)
                e = min(s1 - (s0 + idx), ln)
                out[s0 + idx:s0 + idx + e] += noise[:e] * 0.05 * amp
    out = np.convolve(out, np.ones(160) / 160.0, mode='same')
    fi = int(0.5 * sr)
    fo = int(1.6 * sr)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out * 0.9


def sfx_whoosh(sr=44100, dur=0.34):
    n = int(dur * sr)
    rng = np.random.default_rng(5)
    noise = np.diff(rng.normal(0, 1, n), prepend=0)
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return noise * env * 0.20


def sfx_chime(sr=44100):
    dur = 1.1
    n = int(dur * sr)
    t = np.arange(n) / sr
    out = np.zeros(n)
    for i, f in enumerate([1046.5, 1318.5, 1568.0, 2093.0]):
        st = int(i * 0.055 * sr)
        if st >= n:
            break
        e = n - st
        tt = t[:e]
        out[st:] += (np.sin(2 * np.pi * f * tt) * 0.5 + np.sin(2 * np.pi * f * 2 * tt) * 0.18) * np.exp(-tt * 3.4) * 0.22
    return out


def sfx_tick(sr=44100, dur=0.05):
    n = int(dur * sr)
    t = np.arange(n) / sr
    return np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 95) * 0.24


def sfx_type(sr=44100, dur=0.045):
    n = int(dur * sr)
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 1, n) * np.exp(-np.arange(n) / sr * 70)
    return noise * 0.12


def sfx_riser(sr=44100, dur=1.2):
    n = int(dur * sr)
    t = np.arange(n) / sr
    rng = np.random.default_rng(13)
    noise = rng.normal(0, 1, n)
    env = (t / dur) ** 2
    hp = np.diff(noise, prepend=0) * (1 + t * 40)
    hp = hp * (env / max(1e-9, float(np.max(np.abs(hp)))))
    return hp * 0.14


def build_audio():
    OUT.mkdir(parents=True, exist_ok=True)
    VDIR.mkdir(parents=True, exist_ok=True)
    sr = 44100
    total = int(DUR * sr)
    voice = np.zeros(total)
    for idx, (st, text, v, rate, pitch, vol, zh, en) in enumerate(LINES):
        mp3 = VDIR / ('v3_line%02d.mp3' % idx)
        wav = VDIR / ('v3_line%02d.wav' % idx)
        if not wav.exists():
            if not mp3.exists():
                edge_tts(text, mp3, v, rate, pitch, vol)
            to_wav(mp3, wav, sr)
        a, asr = read_wav(wav)
        if asr != sr:
            idxs = np.linspace(0, len(a) - 1, int(len(a) * sr / asr)).astype(int)
            a = a[idxs]
        i = int(st * sr)
        e = min(len(a), total - i)
        if e > 0:
            voice[i:i + e] += a[:e]
    # 电平标定：旁白 RMS -21dB，音乐 RMS -24dB（说话时再压 7dB）
    voice = prep(voice, 0.72, 0.088, drive=1.0)
    music = prep(synth_music(DUR, sr), 0.40, 0.062, drive=2.2)
    # 有人说话时音乐自动让位
    env = np.abs(voice)
    k = int(0.22 * sr)
    env = np.convolve(env, np.ones(k) / k, mode='same')
    gate = np.clip((env > 0.012).astype(np.float32) * 2.2, 0, 1)
    gate = np.convolve(gate, np.ones(k) / k, mode='same')
    duck = 1.0 - 0.55 * gate
    track = music * duck + voice
    # 音效
    for c in S[1:]:
        i = int((c - 0.18) * sr)
        snd = sfx_whoosh(sr)
        e = min(len(snd), total - i)
        if e > 0:
            track[i:i + e] += snd[:e]
    i = int(24.4 * sr)
    snd = sfx_chime(sr)
    e = min(len(snd), total - i)
    if e > 0:
        track[i:i + e] += snd[:e]
    for k in range(16):
        i = int((16.6 + k * 0.26) * sr)
        snd = sfx_tick(sr)
        e = min(len(snd), total - i)
        if e > 0:
            track[i:i + e] += snd[:e]
    for k in range(18):
        i = int((5.4 + k * 0.28) * sr)
        snd = sfx_type(sr)
        e = min(len(snd), total - i)
        if e > 0:
            track[i:i + e] += snd[:e]
    i = int(9.6 * sr)
    snd = sfx_riser(sr)
    e = min(len(snd), total - i)
    if e > 0:
        track[i:i + e] += snd[:e]
    # 软拐点限幅：只压过高的样本，不要整条缩放（否则一个尖峰就把全场压没）
    hot = np.abs(track) > 0.95
    if hot.any():
        over = np.abs(track[hot])
        track[hot] = np.sign(track[hot]) * (0.95 + 0.05 * np.tanh((over - 0.95) * 4.0))
    st = np.stack([track, track], axis=1)
    wav = OUT / '_mix.wav'
    with wave.open(str(wav), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes())
    return wav


def loudnorm(wav_path):
    '''EBU R128 两遍归一到 -16 LUFS，手机外放也听得清。'''
    ff = ffmpeg_bin()
    cmd = [ff, '-hide_banner', '-i', str(wav_path), '-af',
           'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json', '-f', 'null', 'NUL']
    p = subprocess.run(cmd, capture_output=True)
    out_txt = p.stderr.decode('utf-8', 'ignore')
    i = out_txt.rfind('{')
    j = out_txt.rfind('}')
    meas = {}
    if i >= 0 and j > i:
        try:
            meas = json.loads(out_txt[i:j + 1])
        except Exception:
            meas = {}
    out = wav_path.with_name('_mix_norm.wav')
    af = 'loudnorm=I=-16:TP=-1.5:LRA=11'
    if meas:
        af += (':measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true'
               % (meas.get('input_i', -16), meas.get('input_tp', -1.5), meas.get('input_lra', 11),
                  meas.get('input_thresh', -26), meas.get('target_offset', 0)))
    cmd2 = [ff, '-y', '-i', str(wav_path), '-af', af, '-ar', '44100', '-ac', '2', str(out)]
    subprocess.run(cmd2, check=True, capture_output=True)
    return out


def render_video(audio_wav, mp4_path):
    ff = ffmpeg_bin()
    vf = 'fade=t=in:st=0:d=0.6,fade=t=out:st=%.2f:d=1.0' % (DUR - 1.0)
    cmd = [ff, '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
           '-r', str(FPS), '-i', 'pipe:0', '-i', str(audio_wav),
           '-vf', vf, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100', '-shortest', str(mp4_path)]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for i in range(NFRAMES):
            p.stdin.write(blended(i / float(FPS)).tobytes())
    finally:
        p.stdin.close()
    err = p.stderr.read().decode('utf-8', 'ignore')
    p.wait()
    if p.returncode != 0:
        raise RuntimeError('ffmpeg 失败：' + err[-2000:])


def make_cover():
    ow, oh = 1280, 720
    img = grad_bg(ow, oh, C_BG_TOP, C_BG_BOT, glow=(ow // 2, oh // 2, 400, 105))
    img = draw_parts_size(img, 0.0, ow, oh)
    win, ww, wh = window_fit(520)
    cx0, cy0 = 720, (oh - wh) // 2
    img = soft_shadow(img, [cx0, cy0, cx0 + ww, cy0 + wh], 20, blur=28, alpha=120)
    img.paste(win, (cx0, cy0))
    ic = load_icon(130)
    img.paste(ic, (92, 150), ic)
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    txt(d, (250, 190), '英语听说作业', 72, (255, 255, 255), anchor='lm')
    txt(d, (250, 296), '从前 2 小时  →  现在 3 分钟', 42, C_YELLOW, anchor='lm')
    txt(d, (250, 392), '语音自动合成 · 一键提交 · 成绩当场出来', 26, (206, 224, 255), anchor='lm', bold=False)
    txt(d, (250, 486), '优题助手 · ' + SLOGAN, 38, C_TEAL, anchor='lm')
    txt(d, (92, 648), '下载地址：github.com/cuiJY0111/youthelper', 26, (170, 196, 234), anchor='lm', bold=False)
    over(img, ov).save(str(OUT / '优题助手-封面-横版.png'))
    ow, oh = 1080, 1920
    img = grad_bg(ow, oh, C_BG_TOP, C_BG_BOT, glow=(ow // 2, 640, 440, 115))
    img = draw_parts_size(img, 0.0, ow, oh)
    ic = load_icon(170)
    img.paste(ic, (ow // 2 - 85, 400), ic)
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    txt(d, (ow // 2, 630), '英语听说作业', 88, (255, 255, 255))
    txt(d, (ow // 2, 780), '从前 2 小时  →  现在 3 分钟', 48, C_YELLOW)
    over(img, ov)
    win, ww, wh = window_fit(900)
    cx0, cy0 = (ow - ww) // 2, 880
    img = soft_shadow(img, [cx0, cy0, cx0 + ww, cy0 + wh], 22, blur=30, alpha=120)
    img.paste(win, (cx0, cy0))
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    txt(d, (ow // 2, 1650), '语音自动合成 · 一键提交 · 成绩当场出来', 34, (206, 224, 255), bold=False)
    txt(d, (ow // 2, 1750), '优题助手 · ' + SLOGAN, 44, C_TEAL)
    txt(d, (ow // 2, 1830), '下载地址：github.com/cuiJY0111/youthelper', 30, (170, 196, 234), bold=False)
    over(img, ov).save(str(OUT / '优题助手-封面-竖版.png'))
    print('封面图已出')


def main():
    global W, H, VERT
    OUT.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1:]
    if '--vertical' in args:
        VERT = True
        W, H = 1080, 1920
    if '--cover' in args:
        make_cover()
        return
    if '--test' in args:
        tag = 'v' if VERT else 'h'
        for (name, t) in [('s1', 2.0), ('s2', 7.0), ('s3', 12.0), ('s4', 20.0),
                          ('s5', 27.0), ('s6', 32.0), ('s7', 37.0), ('s8', 43.0)]:
            blended(t).save(str(OUT / ('_t_%s_%s.png' % (tag, name))))
            print('已出 _t_%s_%s.png' % (tag, name))
        return
    wav = build_audio()
    wav = loudnorm(wav)
    if '--audio' in args:
        print('音轨：%s（%d 字节）' % (wav, wav.stat().st_size))
        return
    mp4 = OUT / ('优题助手-宣传片-竖屏.mp4' if VERT else '优题助手-宣传片.mp4')
    render_video(wav, mp4)
    print('成片：%s（%d 字节）' % (mp4, mp4.stat().st_size))


if __name__ == '__main__':
    main()