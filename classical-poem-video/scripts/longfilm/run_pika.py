# -*- coding: utf-8 -*-
"""按 vid_prompts.V 逐条跑 Pika 8 步 HD → SeedVR2 1080p，已有成品就跳过。
python -X utf8 run_pika.py G01 G03 ...   （不给就全跑；长任务用 runlog.py 起）
python -X utf8 run_pika.py --up none [id…]   只出 1280x704 原片 → 素材/影片_720/<id>.mp4，再交给 fvsr_batch.py 放大
                                         （FlashVSR+ Base tc2 是视频放大的默认，11-19 用户定）
提示词和帧数来自同目录的 vid_prompts.py（每支片自己的，模板在 presets/vid_prompts.py）。
成品：素材/影片/<id>.mp4（1920×1080，带 H3 的环境声）；中间档在 素材/影片/_work/。
first="@L14b" ＝ 取那条成品的最后一帧当首帧（拆两条的长镜）。
有没出的：退出码 1（在 runlog 里：后面照跑，末行点名）。
"""
import os, shutil, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from vid_prompts import V, frames
IMG = os.path.join(PROJ, "素材", "生成", "1080")          # 首帧图：有 1080/ 用它，没有就用 素材/生成/
if not os.path.isdir(IMG):
    IMG = os.path.join(PROJ, "素材", "生成")
OUT = os.path.join(PROJ, "素材", "影片")
WORK = os.path.join(OUT, "_work")
PIKA = os.path.join(HERE, "pika_seedvr2.py")
os.makedirs(WORK, exist_ok=True)
args = sys.argv[1:]
UP = "seedvr2"
if "--up" in args:
    i = args.index("--up"); UP = args[i + 1]; del args[i:i + 2]
OUT720 = os.path.join(PROJ, "素材", "影片_720")
ids = args or list(V)
t00, bad = time.time(), []


def lacking(names):
    """有没出的，不许算完成。在 runlog.py 里跑：记进它给的文件，后面的步骤照跑，日志末行点名；单独跑：退出码 1。"""
    p = os.environ.get("RUNLOG_MISSING")
    if not p:
        sys.exit(1)
    with open(p, "a", encoding="utf-8") as f:
        f.write("%s：%s\n" % (os.path.basename(__file__), " ".join(names)))


for n, id in enumerate(ids, 1):
    shot, first, last, prompt, _ = V[id]
    dst = os.path.join(OUT, id + ".mp4") if UP != "none" else os.path.join(OUT720, id + ".mp4")
    have = [p for p in (dst, os.path.join(OUT, id + ".mp4")) if os.path.exists(p)]
    if have:
        print("跳过 %s（已有 %s；要重出先把它挪走）" % (id, os.path.relpath(have[0], PROJ))); continue
    if first.startswith("@"):
        src = os.path.join(OUT, first[1:] + ".mp4")
        if not os.path.exists(src):
            print("!! %s 要接 %s 的尾帧，但它还没出，跳过" % (id, first[1:])); bad.append(id); continue
        img = os.path.join(WORK, id + "_首帧.png")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.1", "-i", src, "-frames:v", "1", "-update", "1", img], check=True)
    else:
        img = os.path.join(IMG, first + ".png")
    pf = os.path.join(WORK, id + "_prompt.txt")
    open(pf, "w", encoding="utf-8").write(prompt)
    cmd = [sys.executable, "-X", "utf8", PIKA, img, pf, WORK, "--wf", "8hd", "--frames", str(frames(id)), "--seed", "42", "--name", id, "--up", UP]
    if last:
        cmd += ["--last", os.path.join(IMG, last + ".png")]
    t0 = time.time()
    print("== [%d/%d] %s 鏡%s %d 幀%s" % (n, len(ids), id, shot, frames(id), "（首尾幀）" if last else ""))
    r = subprocess.run(cmd)
    if r.returncode:
        print("!! %s 失败（退出码 %d），跳到下一条" % (id, r.returncode)); bad.append(id); continue
    if UP == "none":
        os.makedirs(OUT720, exist_ok=True)
        shutil.copy2(os.path.join(WORK, id + "_pika8hd_704.mp4"), dst)
    else:
        shutil.copy2(os.path.join(WORK, id + "_pika8hd_1080.mp4"), dst)
    print("   %s 完成 %.0f 分钟（累计 %.0f 分钟）" % (id, (time.time() - t0) / 60, (time.time() - t00) / 60))
print("PIKA_BATCH_DONE", "没出的：" + " ".join(bad) if bad else "全部出完")
if bad and len(bad) == len(ids):
    sys.exit(1)
if bad:
    lacking(bad)
