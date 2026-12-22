# -*- coding: utf-8 -*-
"""把 素材/影片_720/*.mp4 逐条用 FlashVSR+ Base tc2 放大到 1080p，带原片环境声；已有的跳过。横竖版看每条影片自己的尺寸。
    python -X utf8 fvsr_batch.py [id…]                 横版 → 素材/影片/（1920×1080）；竖版 → 素材/影片_1080/（1080×1920）
    python -X utf8 fvsr_batch.py --in 影片 [id…]       从 素材/影片/ 取（Short 里用户用 Muse 出的原片放在那儿）
    python -X utf8 fvsr_batch.py --out 目录名          换输出目录（素材/ 下）
    python -X utf8 fvsr_batch.py --plan                只列每条怎么裁、放到哪，不碰显卡
长任务用 runlog.py 起。
FlashVSR+ 宽高要 128 的倍数：先出 2048×1152（竖版 1152×2048），再 lanczos 缩到成片尺寸（同比例，不拉伸）。
源片不是正 16:9 / 9:16 的（AnyFlow 出 1280×704 / 704×1280）先居中裁一点边再进模型。
竖版不写进 素材/影片/：那里放的是用户的 Muse 原片，同名会盖掉（12 月 Short 踩过）。
"""
import argparse, os, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FV = r"D:\AI\FlashVSR_Plus"
PY = os.path.join(FV, ".venv", "Scripts", "python.exe")


def plan(w, h):
    """源片尺寸 → (裁成的宽高, 模型输出宽高, 成片宽高, 缺省输出目录)。"""
    rw, rh = (16, 9) if w >= h else (9, 16)
    cw, ch = 2 * round(min(w, h * rw / rh) / 2), 2 * round(min(h, w * rh / rw) / 2)
    return (cw, ch), (rw * 128, rh * 128), (rw * 120, rh * 120), "影片" if w >= h else "影片_1080"


def size(p):
    s = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", p],
                       capture_output=True, text=True).stdout.strip().split(",")
    return int(s[0]), int(s[1])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*"); ap.add_argument("--in", dest="src", default="影片_720"); ap.add_argument("--out")
    ap.add_argument("--plan", action="store_true"); ap.add_argument("--proj", default=PROJ)
    a = ap.parse_args()
    IN = os.path.join(a.proj, "素材", a.src)
    if not os.path.isdir(IN):
        sys.exit("!!! 没有 %s" % IN)
    ids = a.ids or sorted(f[:-4] for f in os.listdir(IN) if f.endswith(".mp4") and not f.startswith("_") and not re_old(f))
    t00, bad = time.time(), []
    for n, id in enumerate(ids, 1):
        src = os.path.join(IN, id + ".mp4")
        try:
            w, h = size(src)
        except (ValueError, IndexError):
            print("!! 读不了 %s，跳到下一条" % src); bad.append(id); continue
        (cw, ch), (mw, mh), (ow, oh), sub = plan(w, h)
        OUT = os.path.join(a.proj, "素材", a.out or sub)
        dst, WORK = os.path.join(OUT, id + ".mp4"), os.path.join(OUT, "_work")
        if os.path.abspath(OUT) == os.path.abspath(IN):
            sys.exit("!!! 输出目录和输入是同一个（素材/%s），会盖掉原片：用 --out 换一个" % a.src)
        if os.path.exists(dst):
            print("跳过 %s（已有）" % id); continue
        print("== [%d/%d] %s  %dx%d 裁 %dx%d → %dx%d → 素材/%s" % (n, len(ids), id, w, h, cw, ch, ow, oh, a.out or sub))
        if a.plan:
            continue
        os.makedirs(WORK, exist_ok=True)
        t0 = time.time()
        try:
            inp, raw, tmp = (os.path.join(WORK, id + x) for x in ("_169.mp4", "_fv.mp4", "_1080.mp4"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-an", "-vf", "crop=%d:%d,setsar=1" % (cw, ch),
                            "-c:v", "libx264", "-crf", "10", "-preset", "fast", "-pix_fmt", "yuv420p", inp], check=True)
            subprocess.run([PY, "-m", "inference.run_stream", "--input", inp, "--mode", "base", "--output", raw,
                            "--height", str(mh), "--width", str(mw), "--attn-kernel", "triton_block_sparse",
                            "--temporal-compression", "2"], cwd=FV, check=True,
                           env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-i", src, "-map", "0:v", "-map", "1:a?",
                            "-vf", "scale=%d:%d:flags=lanczos,setsar=1" % (ow, oh), "-shortest",
                            "-c:v", "libx264", "-crf", "14", "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            tmp], check=True)
            os.replace(tmp, dst)
            for f in (inp, raw):
                os.remove(f)
        except Exception as e:
            print("!! %s 失败：%s，跳到下一条" % (id, str(e)[:300])); bad.append(id); continue
        print("   %s 完成 %.1f 分钟（累计 %.0f 分钟）" % (id, (time.time() - t0) / 60, (time.time() - t00) / 60))
    print("FVSR_BATCH_DONE", "没出的：" + " ".join(bad) if bad else "")


def re_old(f):
    """anyflow.py 重出时把旧的留成 <id>_v1.mp4、_v2.mp4：那些不放大。"""
    s = f[:-4].rsplit("_v", 1)
    return len(s) == 2 and s[1].isdigit()


if __name__ == "__main__":
    main()
