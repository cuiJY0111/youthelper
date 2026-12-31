# -*- coding: utf-8 -*-
'''优题助手宣传片：一帧一帧排版渲染 -> ffmpeg 合成。

不走生图模型（中文必翻车），像做后期一样精确控制：
  * 真实界面截图放进窗口框（先给姓名/作业号打码）
  * 文字用微软雅黑精确排版；进度条、分数、粒子都是程序动画
  * 逐帧直接管道喂给 ffmpeg，不落一堆 PNG
  * 配音用系统中文语音（微软慧慧）+ 英文（Zira）；背景音乐 numpy 合成

文案走「痛点对比 + 短句 + 口号」的路子（对标 E 听说那类宣传片）：
  从前 2 小时 -> 现在 3 分钟；语音自动合成、一键提交、成绩当场出来；
  结尾落在「用优题 · 考优劣」这个口号上。

用法：
  python scripts/make_promo.py                # 横版出片 1920x1080
  python scripts/make_promo.py --test         # 只出 3 张关键帧，用来看排版
  python scripts/make_promo.py --vertical     # 竖版出片 1080x1920（抖音/视频号）
  python scripts/make_promo.py --cover        # 出封面图（横版 + 竖版 PNG）
'''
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

W, H, FPS, DUR = 1920, 1080, 30, 15.0
NFRAMES = int(FPS * DUR)
VERT = False
FONT_B = 'C:/Windows/Fonts/msyhbd.ttc'
FONT_R = 'C:/Windows/Fonts/msyh.ttc'

C_BG_TOP = (26, 21, 62)
C_BG_BOT = (9, 33, 74)
C_TEAL = (22, 193, 200)
C_CYAN = (96, 205, 250)
C_WHITE = (255, 255, 255)
C_YELLOW = (255, 206, 84)
C_GREEN = (34, 197, 94)
C_DIM = (176, 196, 232)

SLOGAN = '用优题 · 考优劣'
SC2, SC3, SC4 = 4.2, 9.4, 13.6


def ffmpeg_bin():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return 'ffmpeg'


def F(path, size):
    return ImageFont.truetype(path, size)


def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out(t):
    t = clamp01(t)
    return 1.0 - pow(1.0 - t, 3)


def ease_io(t):
    t = clamp01(t)
    return 3 * t * t - 2 * t * t * t


def lerp(a, b, k):
    return a + (b - a) * k


def grad_bg(w, h, top, bot, glow=None):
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
    return img


def alpha_layer(size):
    return Image.new('RGBA', size, (0, 0, 0, 0))


def over(base, layer):
    return Image.alpha_composite(base.convert('RGBA'), layer).convert('RGB')


def particles(seed, n=46):
    rng = np.random.default_rng(seed)
    return [(float(rng.uniform(0, W)), float(rng.uniform(0, H)), float(rng.uniform(2, 6)),
             float(rng.uniform(8, 34)), int(rng.uniform(40, 150))) for _ in range(n)]


_PARTS = {}


def get_parts():
    key = (W, H)
    if key not in _PARTS:
        _PARTS[key] = particles(7)
    return _PARTS[key]


def draw_parts(img, t):
    ov = alpha_layer(img.size)
    d = ImageDraw.Draw(ov)
    for (x, y, r, sp, a) in get_parts():
        yy = (y - t * sp) % (H + 120) - 60
        d.ellipse([x - r, yy - r, x + r, yy + r], fill=(170, 225, 255, a))
    return over(img, ov)


def draw_parts_size(img, t, w, h):
    # 封面图用：尺寸不跟全局走，自己撒粒子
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


_UI_BASE = None
_UI_SIZED = {}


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
    _UI_BASE = im
    return im


def ui_scaled(uw):
    # 同一张界面截图反复缩放会拖慢渲染，缓存起来
    if uw not in _UI_SIZED:
        ui = load_ui()
        uh = max(1, int(ui.height * uw / ui.width))
        _UI_SIZED[uw] = (ui.resize((uw, uh), Image.LANCZOS), uw, uh)
    return _UI_SIZED[uw]


def ui_fit_width(max_w, max_h):
    ui = load_ui()
    uw = min(max_w, int(max_h * ui.width / ui.height))
    return ui_scaled(uw)


def load_icon(px):
    return Image.open(ICON).convert('RGBA').resize((max(8, px), max(8, px)), Image.LANCZOS)


def soft_shadow(img, box, radius, blur=26, alpha=110, off=(0, 14)):
    m = Image.new('L', img.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([box[0] + off[0], box[1] + off[1], box[2] + off[0], box[3] + off[1]], radius=radius, fill=alpha)
    m = m.filter(ImageFilter.GaussianBlur(blur))
    img.paste(Image.new('RGB', img.size, (0, 0, 0)), (0, 0), m)
    return img


def scene1(t):
    # 痛点开场：英语听说作业，从前两小时，到三分钟
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 330, 430, 115))
    img = draw_parts(img, t)
    k = ease_out(t / 0.75)
    size = int(220 * (0.80 + 0.20 * k))
    ic = load_icon(size)
    cy = 300 - (1 - k) * 40 + math.sin(t * 1.5) * 6
    img.paste(ic, (W // 2 - size // 2, int(cy - size // 2)), ic)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = clamp01((t - 0.3) / 0.5)
    d.text((W // 2, 470 + (1 - ease_out(a)) * 22), '英语听说作业', font=F(FONT_B, 86), fill=(255, 255, 255, int(255 * a)), anchor='mm')
    # 对比：从前 2 小时 -> 现在 3 分钟（两句同时在场，靠颜色分主次）
    f2 = F(FONT_B, 54)
    a2 = int(255 * clamp01((t - 0.85) / 0.5))
    if a2 > 0:
        d.text((W // 2 - 238, 596), '从前 2 小时', font=f2, fill=(146, 164, 202, a2), anchor='mm')
        d.text((W // 2, 596), '→', font=f2, fill=C_TEAL + (a2,), anchor='mm')
    new_a = int(255 * clamp01((t - 1.5) / 0.5))
    if new_a > 0:
        pop = 1.0 + 0.14 * (1 - ease_out(new_a / 255.0))
        d.text((W // 2 + 238, 596), '现在 3 分钟', font=F(FONT_B, int(54 * pop)), fill=C_YELLOW + (new_a,), anchor='mm')
    s_a = int(230 * clamp01((t - 2.6) / 0.6))
    d.text((W // 2, 720), '优题助手 · ' + SLOGAN, font=F(FONT_R, 34), fill=(180, 202, 238, s_a), anchor='mm')
    return over(img, ov)


def scene2(t):
    # 桌面端真实界面 + 自动作答进度 + 口语成绩
    k = ease_out((t - SC2) / 0.6)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(300, 940, 460, 90))
    img = draw_parts(img, t + 40)
    fw, fh = 1080, 760
    fx = int(lerp(-40, 90, k))
    fy = int(lerp(H - fh - 40, 150, k))
    box = [fx, fy, fx + fw, fy + fh]
    img = soft_shadow(img, box, 26, blur=34, alpha=120)
    chrome = Image.new('RGB', (fw, fh), (238, 243, 248))
    cd = ImageDraw.Draw(chrome)
    cd.rounded_rectangle([0, 0, fw - 1, fh - 1], radius=24, outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        cd.ellipse([26 + i * 30, 26, 46 + i * 30, 46], fill=c)
    ui_img, uw, uh = ui_scaled(fw - 56)
    chrome.paste(ui_img, (28, 70))
    img.paste(chrome, (fx, fy))
    pb = ease_io(clamp01((t - (SC2 + 0.9)) / 3.4))
    bx, by, bw = fx + 90, fy + fh + 56, 560
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    d.text((bx, by - 36), '正在自动作答 %d%%' % int(pb * 100), font=F(FONT_R, 30), fill=(228, 240, 255, 235), anchor='lm')
    d.rounded_rectangle([bx, by, bx + bw, by + 14], radius=7, fill=(255, 255, 255, 55))
    d.rounded_rectangle([bx, by, bx + int(bw * pb), by + 14], radius=7, fill=C_TEAL + (235,))
    if t > SC2 + 3.0:
        bk = ease_out((t - (SC2 + 3.0)) / 0.45)
        fb2 = F(FONT_B, 36)
        tw = d.textlength('口语 28/30', font=fb2)
        bw2 = int(tw + 76)
        bx2, by2 = fx + fw - 40 - bw2, fy + fh - 132
        d.rounded_rectangle([bx2, by2, bx2 + bw2, by2 + 84], radius=42, fill=C_GREEN + (int(238 * bk),))
        d.text((bx2 + bw2 // 2, by2 + 42), '口语 28/30', font=fb2, fill=(255, 255, 255, int(255 * bk)), anchor='mm')
    img = over(img, ov)
    tx = 1240
    ov2 = alpha_layer((W, H))
    d2 = ImageDraw.Draw(ov2)
    a = clamp01((t - (SC2 + 0.45)) / 0.55)
    d2.text((tx, 320), '语音自动合成', font=F(FONT_B, 74), fill=(255, 255, 255, int(255 * a)), anchor='lm')
    d2.text((tx, 420), '一键提交作答', font=F(FONT_B, 74), fill=C_YELLOW + (int(255 * a),), anchor='lm')
    items = ['不用反复录音', '不用手动提交', '成绩当场出来']
    for i, it in enumerate(items):
        ia = clamp01((t - (SC2 + 1.0 + i * 0.42)) / 0.4)
        y = 545 + i * 74
        d2.ellipse([tx, y - 15, tx + 30, y + 15], fill=C_TEAL + (int(235 * ia),))
        d2.text((tx + 52, y), it, font=F(FONT_R, 38), fill=(226, 238, 255, int(240 * ia)), anchor='lm')
        d2.line([tx + 6, y, tx + 14, y + 9], fill=(255, 255, 255, int(240 * ia)), width=4)
        d2.line([tx + 14, y + 9, tx + 25, y - 8], fill=(255, 255, 255, int(240 * ia)), width=4)
    return over(img, ov2)


def scene3(t):
    # 成绩出来 + 电脑手机都能用
    k = ease_out((t - SC3) / 0.5)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(1500, 520, 470, 105))
    img = draw_parts(img, t + 90)
    fw, fh = 900, 620
    fx = int(lerp(120, 60, k))
    fy = int(lerp(H - fh - 60, 210, k))
    box = [fx, fy, fx + fw, fy + fh]
    img = soft_shadow(img, box, 24, blur=32, alpha=115)
    chrome = Image.new('RGB', (fw, fh), (238, 243, 248))
    cd = ImageDraw.Draw(chrome)
    cd.rounded_rectangle([0, 0, fw - 1, fh - 1], radius=22, outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        cd.ellipse([24 + i * 28, 24, 42 + i * 28, 42], fill=c)
    ui_img, uw, uh = ui_fit_width(fw - 48, fh - 100)
    chrome.paste(ui_img, ((fw - uw) // 2, 64))
    img.paste(chrome, (fx, fy))
    # 彩纸先单独铺一层，别压住后面的字
    ovc = alpha_layer((W, H))
    dc = ImageDraw.Draw(ovc)
    rng = np.random.default_rng(11)
    for _ in range(46):
        x = float(rng.uniform(900, 1780))
        y = (float(rng.uniform(0, H)) - (t - SC3) * float(rng.uniform(120, 330))) % (H + 120) - 60
        w = float(rng.uniform(6, 13))
        h = float(rng.uniform(12, 26))
        c = tuple(int(v) for v in rng.choice([[255, 99, 110], [255, 196, 64], [60, 205, 180], [120, 160, 255], [255, 255, 255]], 1)[0])
        dc.rectangle([x, y, x + w, y + h], fill=c + (int(rng.uniform(160, 235)),))
    img = over(img, ovc)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    num = int(96 * ease_io(clamp01((t - (SC3 + 0.35)) / 1.5)))
    cx, cy = 1280, 430
    fnum = F(FONT_B, 168)
    d.text((cx, cy - 100), '本次得分', font=F(FONT_R, 40), fill=(198, 218, 250, 240), anchor='mm')
    d.text((cx, cy), str(num), font=fnum, fill=C_TEAL + (255,), anchor='mm')
    nw = d.textlength(str(num), font=fnum)
    d.text((cx + nw / 2 + 34, cy + 26), '/ 100', font=F(FONT_R, 44), fill=(186, 206, 240, 230), anchor='lm')
    ph = max(1, int(200 * ease_out((t - (SC3 + 1.0)) / 0.5)))
    pw = max(1, int(ph * 0.52))
    px, py = 1090, 810
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=int(pw * 0.14), fill=(28, 34, 58, 255), outline=(90, 120, 180, 255), width=3)
    d.text((px + pw // 2, py + int(ph * 0.80)), '安卓', font=F(FONT_R, 26), fill=(206, 224, 255, 240), anchor='mm')
    d.text((1010, 690), '电脑 · 手机 都能用', font=F(FONT_B, 56), fill=(255, 255, 255, 245), anchor='lm')
    d.text((1010, 762), SLOGAN, font=F(FONT_B, 40), fill=C_YELLOW + (245,), anchor='lm')
    img = over(img, ov)
    ic = load_icon(int(pw * 0.5))
    img.paste(ic, (px + (pw - ic.width) // 2, py + int(ph * 0.16)), ic)
    return img


def scene4(t):
    k = ease_out((t - SC4) / 0.5)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 470, 430, 110))
    img = draw_parts(img, t + 150)
    size = int(190 * (0.85 + 0.15 * k))
    ic = load_icon(size)
    img.paste(ic, (W // 2 - size // 2, 340), ic)
    a = clamp01((t - (SC4 + 0.15)) / 0.45)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    d.text((W // 2, 590), '优题助手', font=F(FONT_B, 92), fill=(255, 255, 255, int(255 * a)), anchor='mm')
    d.text((W // 2, 686), SLOGAN, font=F(FONT_B, 44), fill=C_YELLOW + (int(255 * a),), anchor='mm')
    return over(img, ov)


def v_scene1(t):
    # 竖屏开场：同样的对比，竖着排
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 620, 430, 120))
    img = draw_parts(img, t)
    k = ease_out(t / 0.75)
    size = int(200 * (0.80 + 0.20 * k))
    ic = load_icon(size)
    cy = 640 - (1 - k) * 40 + math.sin(t * 1.5) * 6
    img.paste(ic, (W // 2 - size // 2, int(cy - size // 2)), ic)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    a = clamp01((t - 0.3) / 0.5)
    d.text((W // 2, 840), '英语听说作业', font=F(FONT_B, 92), fill=(255, 255, 255, int(255 * a)), anchor='mm')
    a2 = int(255 * clamp01((t - 0.85) / 0.5))
    if a2 > 0:
        d.text((W // 2, 1000), '从前 2 小时', font=F(FONT_B, 58), fill=(146, 164, 202, a2), anchor='mm')
        d.text((W // 2, 1092), '↓', font=F(FONT_B, 58), fill=C_TEAL + (a2,), anchor='mm')
    new_a = int(255 * clamp01((t - 1.5) / 0.5))
    if new_a > 0:
        pop = 1.0 + 0.14 * (1 - ease_out(new_a / 255.0))
        d.text((W // 2, 1200), '现在 3 分钟', font=F(FONT_B, int(84 * pop)), fill=C_YELLOW + (new_a,), anchor='mm')
    s_a = int(230 * clamp01((t - 2.6) / 0.6))
    d.text((W // 2, 1390), '优题助手 · ' + SLOGAN, font=F(FONT_R, 36), fill=(180, 202, 238, s_a), anchor='mm')
    return over(img, ov)


def v_scene2(t):
    # 竖屏：标题在上，界面在中，功能条在下
    k = ease_out((t - SC2) / 0.6)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 980, 470, 95))
    img = draw_parts(img, t + 40)
    fw = 1000
    fx = (W - fw) // 2
    ui_img, uw, uh = ui_scaled(fw - 56)
    fh = 70 + uh + 28
    fy = int(lerp(H - fh - 40, 400, k))
    box = [fx, fy, fx + fw, fy + fh]
    img = soft_shadow(img, box, 26, blur=34, alpha=120)
    chrome = Image.new('RGB', (fw, fh), (238, 243, 248))
    cd = ImageDraw.Draw(chrome)
    cd.rounded_rectangle([0, 0, fw - 1, fh - 1], radius=24, outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        cd.ellipse([26 + i * 30, 26, 46 + i * 30, 46], fill=c)
    chrome.paste(ui_img, (28, 70))
    img.paste(chrome, (fx, fy))
    pb = ease_io(clamp01((t - (SC2 + 0.9)) / 3.4))
    bx, by, bw = 70, fy + fh + 130, W - 140
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    d.text((bx, by - 40), '正在自动作答 %d%%' % int(pb * 100), font=F(FONT_R, 32), fill=(228, 240, 255, 235), anchor='lm')
    d.rounded_rectangle([bx, by, bx + bw, by + 14], radius=7, fill=(255, 255, 255, 55))
    d.rounded_rectangle([bx, by, bx + int(bw * pb), by + 14], radius=7, fill=C_TEAL + (235,))
    if t > SC2 + 3.0:
        bk = ease_out((t - (SC2 + 3.0)) / 0.45)
        fb2 = F(FONT_B, 36)
        tw = d.textlength('口语 28/30', font=fb2)
        bw2 = int(tw + 76)
        bx2, by2 = fx + fw - 40 - bw2, fy + fh - 132
        d.rounded_rectangle([bx2, by2, bx2 + bw2, by2 + 84], radius=42, fill=C_GREEN + (int(238 * bk),))
        d.text((bx2 + bw2 // 2, by2 + 42), '口语 28/30', font=fb2, fill=(255, 255, 255, int(255 * bk)), anchor='mm')
    img = over(img, ov)
    ov2 = alpha_layer((W, H))
    d2 = ImageDraw.Draw(ov2)
    a = clamp01((t - (SC2 + 0.45)) / 0.55)
    d2.text((W // 2, 190), '语音自动合成', font=F(FONT_B, 76), fill=(255, 255, 255, int(255 * a)), anchor='mm')
    d2.text((W // 2, 300), '一键提交作答', font=F(FONT_B, 76), fill=C_YELLOW + (int(255 * a),), anchor='mm')
    items = ['不用反复录音', '不用手动提交', '成绩当场出来']
    fi = F(FONT_R, 44)
    for i, it in enumerate(items):
        ia = clamp01((t - (SC2 + 1.0 + i * 0.42)) / 0.4)
        y = 1380 + i * 92
        tw = d2.textlength(it, font=fi)
        gx = (W - (34 + 14 + tw)) / 2
        d2.ellipse([gx, y - 17, gx + 34, y + 17], fill=C_TEAL + (int(235 * ia),))
        d2.text((gx + 48, y), it, font=fi, fill=(226, 238, 255, int(240 * ia)), anchor='lm')
        d2.line([gx + 7, y, gx + 15, y + 10], fill=(255, 255, 255, int(240 * ia)), width=4)
        d2.line([gx + 15, y + 10, gx + 27, y - 9], fill=(255, 255, 255, int(240 * ia)), width=4)
    return over(img, ov2)


def v_scene3(t):
    # 竖屏：分数在上，手机在下
    k = ease_out((t - SC3) / 0.5)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 700, 470, 110))
    img = draw_parts(img, t + 90)
    # 彩纸先单独铺一层，别压住后面的字
    ovc = alpha_layer((W, H))
    dc = ImageDraw.Draw(ovc)
    rng = np.random.default_rng(11)
    for _ in range(60):
        x = float(rng.uniform(20, W - 20))
        y = (float(rng.uniform(0, H)) - (t - SC3) * float(rng.uniform(120, 330))) % (H + 120) - 60
        w = float(rng.uniform(6, 13))
        h = float(rng.uniform(12, 26))
        c = tuple(int(v) for v in rng.choice([[255, 99, 110], [255, 196, 64], [60, 205, 180], [120, 160, 255], [255, 255, 255]], 1)[0])
        dc.rectangle([x, y, x + w, y + h], fill=c + (int(rng.uniform(160, 235)),))
    img = over(img, ovc)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    num = int(96 * ease_io(clamp01((t - (SC3 + 0.35)) / 1.5)))
    fnum = F(FONT_B, 190)
    d.text((W // 2, 250), '本次得分', font=F(FONT_R, 46), fill=(198, 218, 250, 240), anchor='mm')
    d.text((W // 2 - 70, 410), str(num), font=fnum, fill=C_TEAL + (255,), anchor='mm')
    d.text((W // 2 + 140, 440), '/ 100', font=F(FONT_R, 50), fill=(186, 206, 240, 230), anchor='lm')
    pw, ph = 260, 460
    px, py = (W - pw) // 2, 560
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=36, fill=(28, 34, 58, 255), outline=(90, 120, 180, 255), width=3)
    d.text((px + pw // 2, py + int(ph * 0.80)), '安卓', font=F(FONT_R, 30), fill=(206, 224, 255, 240), anchor='mm')
    d.text((W // 2, 1160), '电脑 · 手机 都能用', font=F(FONT_B, 58), fill=(255, 255, 255, 245), anchor='mm')
    d.text((W // 2, 1262), SLOGAN, font=F(FONT_B, 46), fill=C_YELLOW + (245,), anchor='mm')
    img = over(img, ov)
    ic = load_icon(int(pw * 0.5))
    img.paste(ic, (px + (pw - ic.width) // 2, py + int(ph * 0.16)), ic)
    return img


def v_scene4(t):
    k = ease_out((t - SC4) / 0.5)
    img = grad_bg(W, H, C_BG_TOP, C_BG_BOT, glow=(W // 2, 820, 430, 115))
    img = draw_parts(img, t + 150)
    size = int(200 * (0.85 + 0.15 * k))
    ic = load_icon(size)
    img.paste(ic, (W // 2 - size // 2, 760), ic)
    a = clamp01((t - (SC4 + 0.15)) / 0.45)
    ov = alpha_layer((W, H))
    d = ImageDraw.Draw(ov)
    d.text((W // 2, 1050), '优题助手', font=F(FONT_B, 100), fill=(255, 255, 255, int(255 * a)), anchor='mm')
    d.text((W // 2, 1170), SLOGAN, font=F(FONT_B, 50), fill=C_YELLOW + (int(255 * a),), anchor='mm')
    return over(img, ov)


def frame_at(t):
    if VERT:
        if t < SC2:
            return v_scene1(t)
        if t < SC3:
            return v_scene2(t)
        if t < SC4:
            return v_scene3(t)
        return v_scene4(t)
    if t < SC2:
        return scene1(t)
    if t < SC3:
        return scene2(t)
    if t < SC4:
        return scene3(t)
    return scene4(t)


def blended(t):
    for c in [SC2, SC3, SC4]:
        if c <= t < c + 0.45:
            k = ease_io((t - c) / 0.45)
            a = frame_at(t - 0.001)
            b = frame_at(c + 0.001 if t < c else t)
            return Image.blend(a, b, k)
    return frame_at(t)


def synth_voice(text, wav_path, voice=None, rate=1):
    cmd = ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command',
           "$ErrorActionPreference='Stop'; Add-Type -AssemblyName System.Speech; "
           "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
           + ("$s.SelectVoice('%s'); " % voice if voice else '')
           + "$s.Rate = %d; $s.SetOutputToWaveFile('%s'); $s.Speak('%s'); $s.SetOutputToNull(); $s.Dispose();"
           % (rate, str(wav_path).replace('\\', '/'), text.replace("'", "''"))]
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


def synth_music(dur, sr=44100):
    n = int(dur * sr)
    t = np.arange(n) / sr
    bpm = 116.0
    beat = 60.0 / bpm
    seg = beat * 4
    chords = [(261.63, 329.63, 392.00), (220.00, 261.63, 329.63),
              (174.61, 220.00, 261.63), (196.00, 246.94, 293.66)]
    out = np.zeros(n)
    for b in range(int(math.ceil(dur / seg))):
        ch = chords[b % len(chords)]
        s0 = int(b * seg * sr)
        s1 = min(n, int((b + 1) * seg * sr))
        if s1 <= s0:
            continue
        tt = t[s0:s1] - t[s0]
        env = np.clip(np.minimum(tt / 0.35, 1.0) * np.minimum((seg - tt) / 0.6, 1.0), 0, 1)
        pad = np.zeros_like(tt)
        for f in ch:
            pad += np.sin(2 * np.pi * f * tt) * 0.34 + np.sin(2 * np.pi * f * 2 * tt) * 0.07
        out[s0:s1] += pad * env * 0.15
        for k in range(8):
            idx = int(k * beat * 0.5 * sr)
            if s0 + idx >= s1:
                continue
            f = ch[k % 3] * (2 if k % 4 == 3 else 1)
            ln = int(0.3 * sr)
            lt = np.arange(ln) / sr
            s = (np.sin(2 * np.pi * f * lt) + 0.3 * np.sin(2 * np.pi * f * 2 * lt)) * np.exp(-lt * 9.5) * 0.15
            e = min(s1 - (s0 + idx), ln)
            out[s0 + idx:s0 + idx + e] += s[:e]
    out = np.convolve(out, np.ones(180) / 180.0, mode='same')
    fi = int(0.4 * sr)
    fo = int(1.3 * sr)
    out[:fi] *= np.linspace(0, 1, fi)
    out[-fo:] *= np.linspace(1, 0, fo)
    return out * 0.95


def sfx_ding(sr=44100, dur=0.6):
    n = int(dur * sr)
    t = np.arange(n) / sr
    env = np.exp(-t * 6.0)
    return (np.sin(2 * np.pi * 1318.5 * t) * 0.6 + np.sin(2 * np.pi * 1976.0 * t) * 0.4) * env * 0.42


def sfx_whoosh(sr=44100, dur=0.32):
    n = int(dur * sr)
    rng = np.random.default_rng(5)
    noise = np.diff(rng.normal(0, 1, n), prepend=0)
    env = np.sin(np.pi * np.linspace(0, 1, n)) ** 2
    return noise * env * 0.10


def sfx_click(sr=44100, dur=0.05):
    n = int(dur * sr)
    t = np.arange(n) / sr
    return np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 95) * 0.16


def build_audio():
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = OUT / '_vo'
    tmp.mkdir(exist_ok=True)
    lines = [('英语听说作业，从前两小时，到三分钟。', 'zh1.wav', 'Microsoft Huihui Desktop', 0.6, 1.0),
              ('语音自动合成，作答一键提交，成绩立刻出来。', 'zh2.wav', 'Microsoft Huihui Desktop', 4.6, 1.0),
              ('Wow! Ninety-six!', 'en1.wav', 'Microsoft Zira Desktop', 10.0, 0.95),
              ('电脑手机都能用。用优题，考优劣。', 'zh3.wav', 'Microsoft Huihui Desktop', 11.9, 1.0)]
    for (txt, name, voice, start, vol) in lines:
        p = tmp / name
        if not p.exists():
            synth_voice(txt, p, voice, 1)
    sr = 44100
    total = int(DUR * sr)
    track = synth_music(DUR, sr) * 0.32
    for (txt, name, voice, start, vol) in lines:
        a, asr = read_wav(tmp / name)
        if asr != sr:
            idx = np.linspace(0, len(a) - 1, int(len(a) * sr / asr)).astype(int)
            a = a[idx]
        i = int(start * sr)
        e = min(len(a), total - i)
        if e > 0:
            track[i:i + e] += a[:e] * vol
    # 音效：转场风声、出分叮声、进度条滴答
    for (at, snd) in [(SC2, sfx_whoosh(sr)), (SC3, sfx_whoosh(sr)), (SC4, sfx_whoosh(sr)),
                      (10.35, sfx_ding(sr))]:
        i = int(at * sr)
        e = min(len(snd), total - i)
        if e > 0:
            track[i:i + e] += snd[:e]
    for k in range(9):
        i = int((5.0 + k * 0.33) * sr)
        e = min(int(0.05 * sr), total - i)
        if e > 0:
            track[i:i + e] += sfx_click(sr)[:e]
    peak = float(np.max(np.abs(track))) or 1.0
    if peak > 0.96:
        track = track * (0.96 / peak)
    st = np.stack([track, track], axis=1)
    wav = OUT / '_mix.wav'
    with wave.open(str(wav), 'wb') as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(st, -1, 1) * 32767).astype(np.int16).tobytes())
    return wav


def render_video(audio_wav, mp4_path):
    ff = ffmpeg_bin()
    vf = 'fade=t=in:st=0:d=0.7,fade=t=out:st=%.2f:d=0.9' % (DUR - 0.9)
    cmd = [ff, '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (W, H),
           '-r', str(FPS), '-i', 'pipe:0', '-i', str(audio_wav),
           '-vf', vf, '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
           '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-shortest', str(mp4_path)]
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
    # 封面图：发朋友圈/视频号时当封面用，右边直接摆真实界面
    ow, oh = 1280, 720
    img = grad_bg(ow, oh, C_BG_TOP, C_BG_BOT, glow=(ow // 2, oh // 2, 400, 105))
    img = draw_parts_size(img, 0.0, ow, oh)
    ui_img, uw, uh = ui_fit_width(470, 430)
    cw, ch = uw + 48, uh + 78
    cx0, cy0 = 745, (oh - ch) // 2
    img = soft_shadow(img, [cx0, cy0, cx0 + cw, cy0 + ch], 20, blur=28, alpha=120)
    card = Image.new('RGB', (cw, ch), (238, 243, 248))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=20, outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        cd.ellipse([20 + i * 26, 20, 38 + i * 26, 38], fill=c)
    card.paste(ui_img, (24, 56))
    img.paste(card, (cx0, cy0))
    ic = load_icon(130)
    img.paste(ic, (92, 150), ic)
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    d.text((250, 190), '英语听说作业', font=F(FONT_B, 72), fill=(255, 255, 255, 255), anchor='lm')
    d.text((250, 296), '从前 2 小时  →  现在 3 分钟', font=F(FONT_B, 42), fill=C_YELLOW + (255,), anchor='lm')
    d.text((250, 392), '语音自动合成 · 一键提交 · 成绩当场出来', font=F(FONT_R, 26), fill=(206, 224, 255, 240), anchor='lm')
    d.text((250, 486), '优题助手 · ' + SLOGAN, font=F(FONT_B, 38), fill=C_TEAL + (245,), anchor='lm')
    over(img, ov).save(str(OUT / '优题助手-封面-横版.png'))
    ow, oh = 1080, 1920
    img = grad_bg(ow, oh, C_BG_TOP, C_BG_BOT, glow=(ow // 2, 640, 440, 115))
    img = draw_parts_size(img, 0.0, ow, oh)
    ic = load_icon(170)
    img.paste(ic, (ow // 2 - 85, 400), ic)
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    d.text((ow // 2, 630), '英语听说作业', font=F(FONT_B, 88), fill=(255, 255, 255, 255), anchor='mm')
    d.text((ow // 2, 780), '从前 2 小时  →  现在 3 分钟', font=F(FONT_B, 48), fill=C_YELLOW + (255,), anchor='mm')
    over(img, ov)
    ui_img, uw, uh = ui_fit_width(880, 640)
    cw, ch = uw + 48, uh + 78
    cx0, cy0 = (ow - cw) // 2, 880
    img = soft_shadow(img, [cx0, cy0, cx0 + cw, cy0 + ch], 22, blur=30, alpha=120)
    card = Image.new('RGB', (cw, ch), (238, 243, 248))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle([0, 0, cw - 1, ch - 1], radius=22, outline=(206, 216, 228), width=3)
    for i, c in enumerate([(240, 106, 106), (245, 191, 79), (98, 204, 118)]):
        cd.ellipse([22 + i * 28, 22, 42 + i * 28, 42], fill=c)
    card.paste(ui_img, (24, 56))
    img.paste(card, (cx0, cy0))
    ov = alpha_layer((ow, oh))
    d = ImageDraw.Draw(ov)
    d.text((ow // 2, 1650), '语音自动合成 · 一键提交 · 成绩当场出来', font=F(FONT_R, 34), fill=(206, 224, 255, 240), anchor='mm')
    d.text((ow // 2, 1750), '优题助手 · ' + SLOGAN, font=F(FONT_B, 44), fill=C_TEAL + (245,), anchor='mm')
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
        for (name, t) in [('s1', 2.6), ('s2', 8.4), ('s3', 12.6), ('s4', 14.6)]:
            tag = 'v' if VERT else ''
            blended(t).save(str(OUT / ('_test_%s%s.png' % (tag, name))))
            print('已出 _test_%s%s.png' % (tag, name))
        return
    wav = build_audio()
    mp4 = OUT / ('优题助手-宣传片-竖屏.mp4' if VERT else '优题助手-宣传片.mp4')
    render_video(wav, mp4)
    print('成片：%s（%d 字节）' % (mp4, mp4.stat().st_size))


if __name__ == '__main__':
    main()