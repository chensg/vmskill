# -*- coding: utf-8 -*-
"""把 素材/影片_720/*.mp4 逐条用 FlashVSR+ Base tc2 放大到 1080p，带原片环境声。横竖版看每条影片自己的尺寸。
**已有的跳过，但原片换过就重放大**：输出目录里的 _放大自.json 记着每条是从哪条原片放大来的（比内容，换回旧版也认得出）；
没记过的比修改时间。换下来的旧成品留在输出目录的 _旧/ 里。
同名的成品不是本脚本压的（Muse 等直接放进来的片子）、又没记过账：原片再新也不动它，末尾点名，要换加 --redo。
    python -X utf8 fvsr_batch.py [id…]                 横版 → 素材/影片/（1920×1080）；竖版 → 素材/影片_1080/（1080×1920）
    python -X utf8 fvsr_batch.py --in 影片 [id…]       从 素材/影片/ 取（Short 里用户用 Muse 出的原片放在那儿）
    python -X utf8 fvsr_batch.py --out 目录名          换输出目录（素材/ 下）
    python -X utf8 fvsr_batch.py --redo id…            点名的不管有没有都重放大
    python -X utf8 fvsr_batch.py --plan                只列每条怎么裁、放到哪、哪几条要重放大，不碰显卡
长任务用 runlog.py 起。有没放成的：退出码 1（在 runlog 里：后面照跑，末行点名）。
FlashVSR+ 宽高要 128 的倍数：先出 2048×1152（竖版 1152×2048），再 lanczos 缩到成片尺寸（同比例，不拉伸）。
源片不是正 16:9 / 9:16 的（AnyFlow 出 1280×704 / 704×1280）先居中裁一点边再进模型。
竖版不写进 素材/影片/：那里放的是用户的 Muse 原片，同名会盖掉（12 月 Short 踩过）。
"""
import argparse, hashlib, json, os, subprocess, sys, time
sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
PROJ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FV = r"D:\AI\FlashVSR_Plus"
PY = os.path.join(FV, ".venv", "Scripts", "python.exe")
BOOK = "_放大自.json"      # 输出目录里：{id: [原片（相对 素材/）, 原片的 sha1]}
CRF = "14"                 # 成品的压缩参数；ours() 靠它认自己的成品


def plan(w, h):
    """源片尺寸 → (裁成的宽高, 模型输出宽高, 成片宽高, 缺省输出目录)。"""
    rw, rh = (16, 9) if w >= h else (9, 16)
    cw, ch = 2 * round(min(w, h * rw / rh) / 2), 2 * round(min(h, w * rh / rw) / 2)
    return (cw, ch), (rw * 128, rh * 128), (rw * 120, rh * 120), "影片" if w >= h else "影片_1080"


def size(p):
    s = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", p],
                       capture_output=True, text=True).stdout.strip().split(",")
    return int(s[0]), int(s[1])


def sha1(p):
    h = hashlib.sha1()
    with open(p, "rb") as f:
        for blk in iter(lambda: f.read(1 << 20), b""):
            h.update(blk)
    return h.hexdigest()


def save(p, book):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        json.dump(book, f, ensure_ascii=False, indent=0, sort_keys=True)


def ours(p):
    """这条成品是不是本脚本压的（x264 把参数写在第一帧里）。12-25 拿 20 个项目六百多条核过：放大的都是 14，直接放进来的都不是。"""
    with open(p, "rb") as f:
        return ("crf=%s.0 " % CRF).encode() in f.read(65536)


def why_skip(src, name, dst, rec):
    """成品还对得上这条原片就返回跳过的理由，要放大返回 None。
    2026-12-24 之前只看成品在不在：重出过的影片进不了成片，也不说（《李白》有两条放大版是旧的）。"""
    if not os.path.exists(dst):
        return None
    if rec and rec[0] == name:
        return "已有" if rec[1] == sha1(src) else None
    newer = os.path.getmtime(src) > os.path.getmtime(dst)
    if rec or ours(dst):
        if newer:
            return None
        if rec:
            return "已有，是从 素材/%s 放大来的；要换成这条加 --redo" % rec[0]
        return "已有" if name.startswith("影片_720/") else "已有，没记过是从哪条放大来的；要换成这条加 --redo"
    return "已有，不是本脚本放大的，可原片比它新；要换成这条加 --redo" if newer else "已有"


def put(tmp, dst):
    """新成品就位。旧成品挪进 _旧/：同一个位置上可能是用户自己放的片子，不能盖没了。"""
    if os.path.exists(dst):
        d, id = os.path.join(os.path.dirname(dst), "_旧"), os.path.basename(dst)[:-4]
        os.makedirs(d, exist_ok=True)
        k = 1
        while os.path.exists(os.path.join(d, "%s_v%d.mp4" % (id, k))):
            k += 1
        os.replace(dst, os.path.join(d, "%s_v%d.mp4" % (id, k)))
    os.replace(tmp, dst)


def lacking(names):
    """有没出的，不许算完成。在 runlog.py 里跑：记进它给的文件，后面的步骤照跑，日志末行点名；单独跑：退出码 1。"""
    p = os.environ.get("RUNLOG_MISSING")
    if not p:
        sys.exit(1)
    with open(p, "a", encoding="utf-8") as f:
        f.write("%s：%s\n" % (os.path.basename(__file__), " ".join(names)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ids", nargs="*"); ap.add_argument("--in", dest="src", default="影片_720"); ap.add_argument("--out")
    ap.add_argument("--plan", action="store_true"); ap.add_argument("--proj", default=PROJ)
    ap.add_argument("--redo", action="store_true")
    a = ap.parse_args()
    if a.redo and not a.ids:
        sys.exit("!!! --redo 要点名重放大哪几条")
    IN = os.path.join(a.proj, "素材", a.src)
    if not os.path.isdir(IN):
        sys.exit("!!! 没有 %s" % IN)
    ids = a.ids or sorted(f[:-4] for f in os.listdir(IN) if f.endswith(".mp4") and not f.startswith("_") and not re_old(f))
    t00, bad, books, todo, unsure = time.time(), [], {}, 0, []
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
        bp, name = os.path.join(OUT, BOOK), "%s/%s.mp4" % (a.src, id)
        if bp not in books:
            books[bp] = json.load(open(bp, encoding="utf-8")) if os.path.isfile(bp) else {}
        book = books[bp]
        why = None if a.redo else why_skip(src, name, dst, book.get(id))
        if why:
            print("跳过 %s（%s）" % (id, why))
            if "--redo" in why:
                unsure.append(id)
            elif not a.plan and id not in book and a.src == "影片_720" and ours(dst):   # 记账之前放大的：当作就是这条原片来的，以后换回旧版才认得出
                book[id] = [name, sha1(src)]; save(bp, book)
            continue
        todo += 1
        print("== [%d/%d] %s  %dx%d 裁 %dx%d → %dx%d → 素材/%s%s" % (n, len(ids), id, w, h, cw, ch, ow, oh, a.out or sub,
              "（原片换过，重新放大）" if os.path.exists(dst) else ""))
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
                            "-c:v", "libx264", "-crf", CRF, "-preset", "slow", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                            tmp], check=True)
            put(tmp, dst)
            book[id] = [name, sha1(src)]; save(bp, book)
            for f in (inp, raw):
                os.remove(f)
        except Exception as e:
            print("!! %s 失败：%s，跳到下一条" % (id, str(e)[:300])); bad.append(id); continue
        print("   %s 完成 %.1f 分钟（累计 %.0f 分钟）" % (id, (time.time() - t0) / 60, (time.time() - t00) / 60))
    if unsure:
        print("同名成品另有来历、没动的 %d 条：%s（理由见上面；要换成 素材/%s 里的，加 --redo 点名重跑）" % (len(unsure), " ".join(unsure), a.src))
    if a.plan:
        print("要放大 %d 条，跳过 %d 条%s" % (todo, len(ids) - todo - len(bad), "，读不了 %d 条" % len(bad) if bad else ""))
        return
    print("FVSR_BATCH_DONE", "没出的：" + " ".join(bad) if bad else "全部出完")
    if bad and len(bad) == len(ids):
        sys.exit("!!! 一条都没放成，后面的不用跑了")
    if bad:
        lacking(bad)


def re_old(f):
    """anyflow.py 重出时把旧的留成 <id>_v1.mp4、_v2.mp4：那些不放大。"""
    s = f[:-4].rsplit("_v", 1)
    return len(s) == 2 and s[1].isdigit()


if __name__ == "__main__":
    main()
