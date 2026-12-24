# -*- coding: utf-8 -*-
"""把片名印在画面里的纸上：字躺在纸面上，手和衣袖从字上面经过时挡得住它。

    python title_page.py still G02t.mp4 试.jpg  --text 李清照・九日 --quad "826,556 1562,660 1452,808 664,680"
    python title_page.py run   G02t.mp4 G02p.mp4 --text 李清照・九日 --quad "…" [--show 0.8,1.15]

用在主持人版的开头：片名不单独停三秒，印在一个本来就要放的镜头里（2026-12-24《李清照》：她翻开旧书，手抚过书页再抽走）。
要求：镜头固定；影片末尾几帧手已经离开，露出整张纸 —— 那几帧就是干净底图。出影片时提示词写「手抽走，纸留空白」。

做法：逐帧和底图比颜色。变红（手）或暗得多（袖子）的地方不画字；只暗一点的（手的影子）照画，字跟着一起变暗。
quad 是字框四角在 1920×1080 里的位置：左上、右上、右下、左下。照纸面真实的透视摆，字会斜得认不出，取纸面和正对之间的折中，
先用 still 试两三次。--show 是字开始露出来到全露的秒数（书页翻起来的那一下）。
"""
import argparse, os, subprocess, sys
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.stdout.reconfigure(encoding="utf-8")
W, H = 1920, 1080
INK, ALPHA = np.array([0.17, 0.14, 0.12]), 0.90
DOT = 0.5               # 圆点占几个字宽
FONT = "C:/Windows/Fonts/simkai.ttf"


def layer(text, quad, font=FONT):
    f = ImageFont.truetype(font, 400)
    dots = "・·•"
    _, t, _, b = f.getbbox("".join(c for c in text if c not in dots))
    im = Image.new("L", (int(sum(DOT if c in dots else 1 for c in text) * 400) + 40, b - t + 40), 0)
    d, x = ImageDraw.Draw(im), 20
    for c in text:                       # 一个字一个字放：楷体没有「・」这个字形（会变方框），圆点自己画
        if c in dots:
            cx, cy = x + DOT * 200, im.height / 2
            d.ellipse([cx - 32, cy - 32, cx + 32, cy + 32], fill=255); x += DOT * 400
        else:
            d.text((x, 20 - t), c, font=f, fill=255, stroke_width=5, stroke_fill=255); x += 400
    w, h = im.size
    M = cv2.getPerspectiveTransform(np.float32([(0, 0), (w, 0), (w, h), (0, h)]), np.float32(quad) * 2)
    big = cv2.warpPerspective(np.asarray(im), M, (W * 2, H * 2), flags=cv2.INTER_CUBIC)
    return cv2.GaussianBlur(cv2.resize(big, (W, H), interpolation=cv2.INTER_AREA), (0, 0), 0.7).astype(np.float32) / 255


def frames(src):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-i", src, "-vf", "scale=%d:%d" % (W, H), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    out = []
    while True:
        b = p.stdout.read(W * H * 3)
        if len(b) < W * H * 3:
            return out
        out.append(np.frombuffer(b, np.uint8).reshape(H, W, 3))


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def box(a):
    ys, xs = np.where(a > 0.004)
    return slice(max(ys.min() - 30, 0), ys.max() + 30), slice(max(xs.min() - 30, 0), xs.max() + 30)


def paint(fr, plate, a, k=1.0):
    """fr、plate、a 都是裁好的一块；返回画了字的这一块。"""
    f, p = fr.astype(np.float32), plate
    sf, sp = f.sum(-1) + 1, p.sum(-1) + 1
    red = (f[..., 0] - f[..., 2]) / sf - (p[..., 0] - p[..., 2]) / sp + 1.5 * (p[..., 1] / sp - f[..., 1] / sf)
    hand = np.maximum(smooth(red, 0.035, 0.075), 1 - smooth(sf / sp, 0.34, 0.50)).astype(np.float32)
    # 指甲反光、指缝和纸一个颜色，会漏出墨点：先涨后缩把手里面的洞补上（多涨 4 像素，边上不露）
    el = lambda n: cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))
    hand = cv2.GaussianBlur(cv2.erode(cv2.dilate(hand, el(41)), el(33)), (0, 0), 2.0)
    m = (a * ALPHA * k * (1 - hand))[..., None]
    return np.clip(f * (1 - m) + f * INK * m, 0, 255).astype(np.uint8)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["still", "run"]); ap.add_argument("src"); ap.add_argument("dst")
    ap.add_argument("--text", required=True); ap.add_argument("--quad", required=True); ap.add_argument("--font", default=FONT)
    ap.add_argument("--show", default="0,0"); ap.add_argument("--plate", type=int, default=6, help="末尾几帧当底图")
    o = ap.parse_args()
    quad = [tuple(float(v) for v in x.split(",")) for x in o.quad.split()]
    if len(quad) != 4:
        sys.exit("!! --quad 要四个角：左上 右上 右下 左下")
    fs = frames(o.src)
    if len(fs) < o.plate * 2:
        sys.exit("!! %s 只有 %d 帧" % (o.src, len(fs)))
    plate = np.mean([x.astype(np.float32) for x in fs[-o.plate:]], 0)
    a = layer(o.text, quad, o.font); bx = box(a)
    drift = float(np.mean([np.abs(x[bx].astype(np.float32) - plate[bx]).mean() for x in fs[-o.plate:]]))
    if drift > 6:
        print("!! 末尾 %d 帧还在动（平均差 %.1f）：手没抽干净或镜头在移，字会跟不上" % (o.plate, drift))
    if o.cmd == "still":
        im = fs[-1].copy(); im[bx] = paint(im[bx], plate[bx], a[bx]); Image.fromarray(im).save(o.dst, quality=93)
        return print("STILL_DONE", o.dst)
    fps = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", o.src],
                         capture_output=True, text=True).stdout.strip().strip(",")
    n, d = (fps.split("/") + ["1"])[:2]; rate = float(n) / float(d)
    s0, s1 = (float(v) for v in o.show.split(","))
    q = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H), "-r", fps, "-i", "-", "-i", o.src,
                          "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-crf", "12", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "copy", o.dst], stdin=subprocess.PIPE)
    for i, fr in enumerate(fs):
        k = 1.0 if s1 <= 0 else float(smooth(i / rate, s0, s1))
        if k > 0:
            fr = fr.copy(); fr[bx] = paint(fr[bx], plate[bx], a[bx], k)
        q.stdin.write(fr.tobytes())
    q.stdin.close()
    if q.wait():
        sys.exit("!! ffmpeg 没写成")
    print("TITLE_PAGE_DONE", o.dst, len(fs), "帧")


if __name__ == "__main__":
    main()
