"""回归：title_page.py（片名印在画面里的纸上）。  python tests/test_title_page.py   约 5 秒

造一条影片：米色的纸，一块肤色的「手」从右扫到左再离开，另有一片只暗两成的影子。验四件事：
末帧有字；手盖住的地方没有字；影子里的字还在；圆点画得出来（楷体没有「・」）。
"""
import os, shutil, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = os.path.join(os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts"), "longfilm")
FAILS = []


def ok(c, what):
    print("  %s %s" % ("ok  " if c else "FAIL", what))
    if not c:
        FAILS.append(what)


def frame(path, i):
    b = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", "select=eq(n\\,%d)" % i, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(b, np.uint8).reshape(1080, 1920, 3).astype(float)


d = tempfile.mkdtemp(prefix="tp_")
try:
    src, dst = os.path.join(d, "a.mp4"), os.path.join(d, "b.mp4")
    q = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1920x1080", "-r", "24", "-i", "-", "-c:v", "libx264", "-crf", "10",
                          "-pix_fmt", "yuv420p", src], stdin=subprocess.PIPE)
    for i in range(30):
        im = Image.new("RGB", (1920, 1080), (226, 210, 184)); g = ImageDraw.Draw(im)
        if i < 20:
            g.rectangle([400, 380, 800, 760], fill=(181, 168, 147))                      # 影子：三个通道一起暗两成
            g.rectangle([1000, 380, 1400, 760], fill=(205, 142, 116))                    # 手
        q.stdin.write(im.tobytes())
    q.stdin.close(); q.wait()
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(S, "title_page.py"), "run", src, dst, "--text", "李清照・九日", "--quad", "420,420 1500,420 1500,640 420,640"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok(r.returncode == 0 and "TITLE_PAGE_DONE" in r.stdout, "跑得完 " + r.stderr[-200:])
    mid, end = frame(dst, 10), frame(dst, 29)
    dark = lambda f, x0, x1: (f[420:640, x0:x1].sum(-1) < 300).mean()
    ok(dark(end, 420, 1500) > 0.10, "末帧整行字都在（墨占 %.0f%%）" % (100 * dark(end, 420, 1500)))
    ok(dark(end, 1030, 1370) > 0.05 and dark(mid, 1030, 1370) == 0, "手盖住的地方没有字（同一块末帧墨占 %.0f%%）" % (100 * dark(end, 1030, 1370)))
    ok(dark(mid, 430, 790) > 0.8 * dark(end, 430, 790) > 0, "影子里的字还在")
    # 圆点在第 3.25 个字宽处：x≈1056，半径 15；格子里别的地方要干净（方框会有四条边）
    ok((end[522:538, 1048:1064].sum(-1) < 300).all() and dark(end, 1012, 1100) < 0.08, "圆点画出来了，不是方框")
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(S, "title_page.py"), "still", src, os.path.join(d, "x.jpg"), "--text", "字", "--quad", "1,1 2,2"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok(r.returncode != 0 and "四个角" in r.stdout + r.stderr, "角给少了：直接说")
finally:
    shutil.rmtree(d, ignore_errors=True)
print("全部通过" if not FAILS else "%d 条没过" % len(FAILS))
sys.exit(1 if FAILS else 0)
