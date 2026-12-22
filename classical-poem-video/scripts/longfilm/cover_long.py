# -*- coding: utf-8 -*-
"""长片封面（1920×1080）：底图压暗一角 + 大字，中英文各一张；量字底亮度、字有没有压到右下角，另存 320px 小图。

    python cover_long.py            # 读 build/film_config.py 的 COVERS，逐张出
    python cover_long.py 封面_en    # 只出文件名里带这几个字的

film_config.py 里写（九支长片各抄过一份 封面.py，差别就这几项）：
    COVERS = [
        dict(out="封面_中文.jpg", src="素材/生成/首帧_03.png", lines=[("小字一行", 76, "warm"), ("大字", 190, "gold"), ("大字", 190, "gold")]),
        dict(out="封面_en.jpg", src="素材/生成/首帧_03.png", lang="en", side="right", lines=[("She Would", 130, "gold"), ("Not Lie", 130, "gold")]),
        dict(out="封面_中文_B.jpg", src="素材/封面/B.png"),          # 图里已经有字：只缩放、压到 2MB 以内
    ]
可选：side＝left / right（缺省 left）、bottom＝最后一行字底的 y（缺省 1000；放右边时缺省 900，躲开右下角的时长）、depth＝压暗多少（0.55）。
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1920, 1080
FONT = {"zh": "C:/Windows/Fonts/msjhbd.ttc", "en": "C:/Windows/Fonts/georgiab.ttf"}
COLOR = {"warm": (255, 244, 220), "gold": (255, 214, 140), "white": (255, 255, 255)}
BADGE = (W - 330, H - 130)          # 右下角：YouTube 把片长压在这儿
P99_MAX = 130                       # 字底最亮的地方超过它，浅色字就不清楚
MAX_BYTES = 2 * 1024 * 1024


def fill(path):
    im = Image.open(path).convert("RGB")
    k = max(W / im.width, H / im.height)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def darken(im, box, depth, feather=180.0):
    a = np.asarray(im).astype(np.float32)
    y, x = np.arange(H, dtype=np.float32), np.arange(W, dtype=np.float32)
    ky = np.clip(np.minimum(y - box[1] + feather, box[3] + feather - y) / feather, 0, 1)
    kx = np.clip(np.minimum(x - box[0] + feather, box[2] + feather - x) / feather, 0, 1)
    return Image.fromarray(np.clip(a * (1 - (ky[:, None] * kx[None, :] * depth)[:, :, None]), 0, 255).astype(np.uint8))


def make(proj, c):
    """出一张，返回提醒清单。"""
    warn, im = [], fill(os.path.join(proj, c["src"]))
    right = c.get("side", "left") == "right"
    y1, d, place = c.get("bottom", 900 if right else 1000), ImageDraw.Draw(im), []
    for text, size, col in reversed(c.get("lines", [])):
        fm = ImageFont.truetype(FONT[c.get("lang", "zh")], size)
        l, t, r, b = d.textbbox((0, 0), text, font=fm)
        x0 = (W - 70 - (r - l) if right else 70) - l
        place.append((text, size, col, fm, x0, y1 - b, (x0 + l, y1 - b + t, x0 + r, y1)))
        y1 = y1 - b + t - 18
    if place:
        bx = [p[6] for p in place]
        im = darken(im, (min(b[0] for b in bx), min(b[1] for b in bx), max(b[2] for b in bx), max(b[3] for b in bx)), c.get("depth", 0.55))
        g, d = np.asarray(im.convert("L")).astype(np.float32), ImageDraw.Draw(im)
        for text, size, col, fm, x, y, (a, t, r, b) in place:
            if a < 0 or t < 0 or r > W:
                warn.append("「%s」%dpx 放不下（x %d~%d，y %d 起）：字号改小或拆两行" % (text, size, a, r, t))
            if r > BADGE[0] and b > BADGE[1]:
                warn.append("「%s」压到右下角，会被 YouTube 的片长盖住：bottom 调小" % text)
            p = np.percentile(g[max(t, 0):b, max(a, 0):min(r, W)], 99) if b > max(t, 0) else 0
            if p > P99_MAX:
                warn.append("「%s」底下太亮（p99=%.0f，要 ≤%d）：depth 调大，或换一边" % (text, p, P99_MAX))
            d.text((x, y), text, font=fm, fill=COLOR.get(col, col), stroke_width=max(6, size // 14), stroke_fill=(0, 0, 0))
    out = os.path.join(proj, c["out"])
    for q in range(94, 40, -6):
        im.save(out, quality=q)
        if os.path.getsize(out) <= MAX_BYTES:
            break
    im.resize((320, 180), Image.LANCZOS).save(os.path.splitext(out)[0] + "_320px.png")
    return warn


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    build = os.path.dirname(os.path.abspath(__file__)) if os.path.isfile(os.path.join(os.path.dirname(os.path.abspath(__file__)), "film_config.py")) else os.getcwd()
    proj, path = os.path.dirname(build), os.path.join(build, "film_config.py")
    if not os.path.isfile(path):
        sys.exit("!!! 在 build/ 里跑：找不到 film_config.py")
    ns = {"os": os, "PROJ": proj, "HERE": build, "__file__": path}
    exec(compile(open(path, encoding="utf-8").read(), path, "exec"), ns)
    todo = [c for c in ns.get("COVERS", []) if len(sys.argv) < 2 or sys.argv[1] in c["out"]]
    if not todo:
        sys.exit("!!! film_config.py 里没有 COVERS（写法见本文件开头），或没有匹配的")
    bad = 0
    for c in todo:
        w = make(proj, c)
        bad += len(w)
        print("%s  %.2fMB%s" % (c["out"], os.path.getsize(os.path.join(proj, c["out"])) / 1e6, "" if w else "  字清楚，没压到片长"))
        for x in w:
            print("  !! " + x)
    print("打开 *_320px.png 看一眼：手机上就这么大，看不看得出人的处境")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
