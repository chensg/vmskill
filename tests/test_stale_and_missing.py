"""回归：换过的要重做，缺了的要说出来（2026-12-24 查出的五条漏报）。

    python tests/test_stale_and_missing.py            # 六组同时跑，约一分钟；不碰显卡、不连外网
    python tests/test_stale_and_missing.py fvsr       # 单跑一组

  1. 重出过的影片，放大脚本看到旧的放大版就跳过，成片用的还是旧片            → fvsr
  2. 改了稿没重录，只提醒一次；film.py check 不查，成片是新字幕配旧声音       → voice、fish
  3. 一批缺了几条、甚至一条都没成，日志末行照样写 RUNLOG DONE                 → runlog、fvsr、gen、fish
  4. 长片交付检查不查门禁，也不查素材来源表                                   → deliver
  5. 30 秒以后缺影片的 [生] 镜悄悄改成静图慢推（或只剩大字的深底）            → voice、deliver

每一条都先验「好的不报」，再弄坏验「坏的报」。假的 FlashVSR+、ComfyUI、Fish 都在临时目录和本机端口上。
VMSKILL_SCRIPTS 指到改坏的副本可以验这套测试会不会红。要 ffmpeg / ffprobe、numpy、Pillow、Git Bash。
"""
import contextlib, hashlib, http.server, io, json, os, re, shutil, subprocess, sys, tempfile, threading, time

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts")
LONG = os.path.join(SCRIPTS, "longfilm")
FAILS = []


def ok(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + list(a), check=True)


def write(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with io.open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def read(p):
    return io.open(p, encoding="utf-8").read() if os.path.isfile(p) else ""


def sha1(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()


def py(args, cwd=None, runlog=None, env=None):
    """跑一个脚本。runlog＝给它一个 RUNLOG_MISSING 文件（像在 runlog.py 里跑），返回 (退出码, 输出, 那个文件的内容)。"""
    e = {k: v for k, v in (env or os.environ).items() if k != "RUNLOG_MISSING"}
    if runlog:
        e["RUNLOG_MISSING"] = runlog
        if os.path.exists(runlog):
            os.remove(runlog)
    r = subprocess.run([sys.executable, "-X", "utf8"] + list(args), cwd=cwd, env=e, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr, read(runlog) if runlog else ""


def clip(p, color, size="1280x704", secs=0.4):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    ff("-f", "lavfi", "-i", "color=c=%s:s=%s:r=10:d=%.2f" % (color, size, secs), "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", p)


def hue(p):
    """这条影片是红、绿还是蓝。"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-frames:v", "1", "-vf", "scale=8:8", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True).stdout
    s = [sum(raw[k::3]) for k in range(3)] if raw else [0, 0, 0]
    return ("red", "green", "blue")[s.index(max(s))] if max(s) else "没有"


# ---------------------------------------------------------------- runlog：没出齐不算完成，也不停整夜
def runlog(tmp):
    rl = os.path.join(SCRIPTS, "runlog.py")
    gap = "python -c \"import os; open(os.environ['RUNLOG_MISSING'],'a',encoding='utf-8').write('anyflow.py：G05 G07\\\\n')\"\n"

    def go(name, text):
        p = os.path.join(tmp, name + ".txt"); write(p, text)
        rc, o, _ = py([rl, "run", p])
        return rc, read(p + ".log").strip().splitlines()
    rc, log = go("a", "== 影片\n%s== 放大\necho 放大完\necho x > up.txt\n" % gap)
    ok(rc == 1 and log[-1].startswith("RUNLOG FAILED") and "没出齐" in log[-1] and "影片（anyflow.py：G05 G07）" in log[-1],
       "影片缺两条：末行不是 DONE，点名哪一步缺哪几条，退出码 1")
    ok(os.path.exists(os.path.join(tmp, "up.txt")), "　　后面的步骤照跑，不白等一夜")
    rc, log = go("b", "== 影片\necho 都齐\n== 放大\necho 放大完\n")
    ok(rc == 0 and log[-1].startswith("RUNLOG DONE") and "没出齐" not in "".join(log), "都齐：DONE、退出码 0，不误报")
    rc, log = go("c", "== ? 配乐第二轮\n%s== 放大\necho 放大完\n" % gap)
    ok(rc == 0 and "容忍的失败：配乐第二轮（没出齐：" in log[-1], "带 ? 的步骤缺了：记进容忍的失败，不算没过")
    rc, log = go("d", "== 影片\n%s== 放大\nexit 1\n== 合成\necho x > never.txt\n" % gap)
    ok(rc == 1 and "放大" in log[-1] and "前面没出齐：影片" in log[-1] and not os.path.exists(os.path.join(tmp, "never.txt")),
       "后一步真失败：停下，末行两件事都说")


# ---------------------------------------------------------------- fvsr_batch：原片换过就重放大
FAKE_FVSR = '''import argparse, os, subprocess, sys
ap = argparse.ArgumentParser()
for k in ("--input", "--output", "--mode", "--height", "--width", "--attn-kernel", "--temporal-compression"):
    ap.add_argument(k)
a = ap.parse_args()
if os.path.basename(a.input).startswith("G03"):
    sys.exit("CUDA out of memory")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", a.input, "-vf", "scale=%s:%s" % (a.width, a.height), "-c:v", "libx264", "-preset",
                "ultrafast", "-pix_fmt", "yuv420p", a.output], check=True)
'''


def fvsr(tmp):
    p, fv = os.path.join(tmp, "片"), os.path.join(tmp, "FV")
    write(os.path.join(fv, "inference", "__init__.py"), ""); write(os.path.join(fv, "inference", "run_stream.py"), FAKE_FVSR)
    w = os.path.join(tmp, "w.py")
    write(w, "import sys\nsys.path.insert(0, %r)\nimport fvsr_batch as B\nB.FV, B.PY = %r, sys.executable\n"
             "sys.argv = ['fvsr_batch.py'] + sys.argv[1:]\nB.main()\n" % (LONG, fv))
    up = lambda *a, **k: py([w] + list(a) + ["--proj", p], **k)
    src = lambda n, d="影片_720": os.path.join(p, "素材", d, n + ".mp4")
    dst, book, miss = lambda n: src(n, "影片"), os.path.join(p, "素材", "影片", "_放大自.json"), os.path.join(tmp, "m.txt")
    past = time.time() - 9000
    for n in ("G01", "G02", "G03"):
        clip(src(n), "red")

    rc, o, _ = up()
    ok(rc == 1 and "没出的：G03" in o and hue(dst("G01")) == hue(dst("G02")) == "red", "三条里一条放不成：退出码 1，点名 G03，另两条出来了" + ("" if rc == 1 else o[-400:]))
    rc, o, m = up(runlog=miss)
    ok(rc == 0 and m == "fvsr_batch.py：G03\n", "　　在 runlog 里跑：退出 0 让后面接着跑，没出的写进它给的文件（%r）" % m)
    ok("跳过 G01（已有）" in o and "跳过 G02（已有）" in o, "　　原片没换的照旧跳过")
    rc, o, m = up("G03", runlog=miss)
    ok(rc == 1 and not m, "点名的一条都没放成：在 runlog 里也退出 1，后面不用跑了")

    clip(src("G01"), "blue")
    rc, o, _ = up("--plan")
    ok(rc == 0 and re.search(r"== .*G01 .*原片换过", o) and "跳过 G02" in o and "要放大 2 条，跳过 1 条" in o and hue(dst("G01")) == "red",
       "重出了 G01：--plan 说要重新放大，不动文件" + ("" if "原片换过" in o else o[-400:]))
    rc, o, _ = up("G01", "G02")
    ok(rc == 0 and hue(dst("G01")) == "blue", "　　真跑：成品换成新片（现在是 %s）" % hue(dst("G01")))
    ok(hue(os.path.join(p, "素材", "影片", "_旧", "G01_v1.mp4")) == "red", "　　换下来的旧成品留在 _旧/")
    clip(src("G01"), "red"); os.utime(src("G01"), (past, past))
    rc, o, _ = up("G01")
    ok(hue(dst("G01")) == "red", "换回旧版（原片时间比成品还早）：照样认得出、重放大")

    os.remove(book)
    rc, o, _ = up("G01", "--plan")
    ok("跳过 G01（已有）" in o and not os.path.exists(book), "记账之前放大的老成品：--plan 只看，不写账")
    rc, o, _ = up("G01")
    ok("跳过 G01（已有）" in o and "G01" in read(book), "　　真跑：不重做，补记一笔")
    os.remove(book); clip(src("G01"), "green")
    rc, o, _ = up("G01", "--plan")
    ok("原片换过" in o, "　　老成品比原片旧：要重放大")

    clip(src("G02", "Muse"), "green"); os.utime(src("G02", "Muse"), (past, past))
    rc, o, _ = up("--in", "Muse", "G02")
    ok("没记过是从哪条" in o and "--redo" in o and "G02" not in read(book), "没记过账、又换了来源目录：不动、不乱记，说要换加 --redo")
    up("G02")
    rc, o, _ = up("--in", "Muse", "G02")
    ok("素材/影片_720/G02.mp4 放大来的" in o and "--redo" in o and hue(dst("G02")) == "red", "换一个来源目录、时间又早：不动，但说清现在这条是从哪来的")
    rc, o, _ = up("--in", "Muse", "--redo", "G02")
    ok(hue(dst("G02")) == "green", "　　--redo：换过来")
    rc, o, _ = up("G02")
    ok(hue(dst("G02")) == "green" and "素材/Muse/G02.mp4" in o, "　　之后平常跑一遍：不会被 影片_720/ 里的旧片换回去")
    rc, o, _ = up("--redo")
    ok(rc != 0 and "点名" in o, "--redo 不点名：不肯跑（不然整批重来）")
    clip(dst("G04"), "green", "1920x1080"); os.utime(dst("G04"), (past, past)); clip(src("G04"), "red")
    for _ in range(2):
        rc, o, _x = up("G04")
    ok(rc == 0 and hue(dst("G04")) == "green" and "没动的 1 条：G04" in o and "--redo" in o, "用户自己放进来的片子（不是本脚本压的），原片再新也不换，每次都点名")
    rc, o, _ = up("--redo", "G04")
    ok(hue(dst("G04")) == "red" and hue(os.path.join(p, "素材", "影片", "_旧", "G04_v1.mp4")) == "green", "　　--redo：换，用户那条留在 _旧/")


# ---------------------------------------------------------------- anyflow / run_pika：没出的要说
def gen(tmp):
    p, miss = os.path.join(tmp, "片"), os.path.join(tmp, "m.txt")
    b = os.path.join(p, "build")
    write(os.path.join(p, "讲述稿.md"), "# x\n"); write(os.path.join(b, "film_config.py"), 'NAME = "x"\n')
    write(os.path.join(b, "vid_prompts.py"), 'V = {k: (k[1:], k, None, "He stands still.", None) for k in ("G01", "G02", "G03")}\nframes = lambda i: 22\n')
    still = lambda n: os.path.join(p, "素材", "生成", n + ".png")
    def paint(*ns):
        for n in ns:
            os.makedirs(os.path.dirname(still(n)), exist_ok=True); ff("-f", "lavfi", "-i", "color=c=gray:s=1280x704", "-frames:v", "1", still(n))
    os.makedirs(os.path.join(tmp, "in"))
    w = os.path.join(tmp, "w.py")
    write(w, """import subprocess, sys
sys.path[:0] = [%r, %r]
import anyflow as A
class P:
    def terminate(s): pass
    def wait(s, t): pass
def run(kind, wf, raw, label):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=320x176:r=24:d=0.3", "-pix_fmt", "yuv420p", raw], check=True)
    return 1.0, None
A.start_server, A.INPUT, A.cg.guard_gpu, A.cg._req, A.cg.run = (lambda: P()), %r, (lambda: None), (lambda *a, **k: None), run
sys.argv = ["anyflow.py"] + sys.argv[1:]
A.main()
""" % (LONG, SCRIPTS, os.path.join(tmp, "in")))
    af = lambda *a, **k: py([w, "clips"] + list(a) + ["--proj", p], **k)
    vid = lambda n: os.path.join(p, "素材", "影片_720", n + ".mp4")
    paint("G01", "G03")
    print("anyflow.py")
    rc, o, _ = af()
    ok(rc == 1 and "没出的：G02" in o and os.path.isfile(vid("G01")) and os.path.isfile(vid("G03")), "一条没有首帧图：退出码 1，点名 G02，另两条出来了" + ("" if rc == 1 else o[-500:]))
    rc, o, m = af(runlog=miss)
    ok(rc == 0 and m == "anyflow.py：G02\n", "　　在 runlog 里：退出 0、写进它给的文件（%r）" % m)
    paint("G02")
    rc, o, m = af(runlog=miss)
    ok(rc == 0 and not m and "全部出完" in o, "补上首帧图再跑：全部出完，不报")
    for n in ("G01", "G02", "G03"):
        os.remove(vid(n))
    write(os.path.join(b, "STOP_ANYFLOW"), "")
    rc, o, m = af(runlog=miss)
    ok(rc == 1 and "没出的：G01 G02 G03" in o, "用 STOP_ANYFLOW 叫停：退出码 1，runlog 里后面的放大也不跑（显卡是要让出来的）")
    os.remove(os.path.join(b, "STOP_ANYFLOW"))
    for n in ("G01", "G02", "G03"):
        os.remove(still(n))
    rc, o, m = af(runlog=miss)
    ok(rc == 1, "一条都没出成：在 runlog 里也退出 1")

    print("run_pika.py")
    shutil.copyfile(os.path.join(LONG, "run_pika.py"), os.path.join(b, "run_pika.py"))
    write(os.path.join(b, "pika_seedvr2.py"), "import os, sys\nn = sys.argv[sys.argv.index('--name') + 1]\nif n == 'G02':\n    sys.exit(3)\n"
                                              "for t in ('704', '1080'):\n    open(os.path.join(sys.argv[3], n + '_pika8hd_%s.mp4' % t), 'wb').write(b'x')\n")
    pk = lambda *a, **k: py([os.path.join(b, "run_pika.py"), "--up", "none"] + list(a), **k)
    rc, o, _ = pk()
    ok(rc == 1 and "没出的：G02" in o and os.path.isfile(vid("G01")), "一条失败：退出码 1，点名 G02")
    rc, o, m = pk(runlog=miss)
    ok(rc == 0 and m == "run_pika.py：G02\n", "　　在 runlog 里：退出 0、写进它给的文件（%r）" % m)
    ok("跳过 G01（已有" in o and "影片_720" in o, "　　跳过时说清是哪个文件挡着，要重出知道挪哪个")


# ---------------------------------------------------------------- fish_en：改过稿的那几条要重录
def fish(tmp):
    hits = []

    class H(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            text = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["text"]
            hits.append(text)
            if "BROKEN" in text:
                self.send_response(500); self.end_headers(); return
            a = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=%d:duration=0.5" % (300 + 37 * len(hits)), "-f", "mp3", "-"],
                               capture_output=True).stdout
            self.send_response(200); self.send_header("Content-Length", str(len(a))); self.end_headers(); self.wfile.write(a)

        def log_message(self, *a):
            pass
    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    w, md, out, miss = (os.path.join(tmp, x) for x in ("w.py", "稿_en.md", "vo_en", "m.txt"))
    write(w, "import sys, urllib.request\nurllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))\n"
             "sys.path.insert(0, %r)\nimport fish_en as F\nF.API = 'http://127.0.0.1:%d/'\nF.time.sleep = lambda s: None\nF.main()\n" % (LONG, srv.server_port))
    env = {k: v for k, v in os.environ.items() if not k.casefold().startswith("fish")}
    env.update(FIshTTSKey="test", FishTTSVoiceIdEn="test")
    T = {"001": "He never came back.", "002": "BROKEN line.", "003": "The gate is still there."}

    def go(*a, **k):
        write(md, "# en\n---\n" + "".join("%s. %s\n" % x for x in sorted(T.items())))
        n = len(hits)
        rc, o, m = py([w, md, out, "--prefix", "VO_"] + list(a), env=env, **k)
        return rc, o, m, hits[n:]
    mp3 = lambda n: os.path.join(out, "VO_%s.mp3" % n)

    rc, o, m, h = go()
    ok(rc == 1 and "没出的：VO_002" in o and "2/3" in o and os.path.isfile(mp3("003")), "三条里一条录不成：退出码 1，点名 VO_002" + ("" if rc == 1 else o[-500:]))
    rc, o, m, h = go(runlog=miss)
    ok(rc == 0 and m == "fish_en.py：VO_002\n" and set(h) == {"BROKEN line."}, "　　在 runlog 里：退出 0、写进它给的文件；录好的不重录（%r）" % m)
    T["002"] = "Nobody asked him why."
    rc, o, m, h = go()
    ok(rc == 0 and h == ["Nobody asked him why."], "补上那条：只录它一条")
    rc, o, m, h = go()
    ok(rc == 0 and not h, "没改稿再跑：一条都不重录")
    was = sha1(mp3("003")); T["003"] = "The gate was torn down in 1953."
    rc, o, m, h = go()
    ok(h == [T["003"]] and sha1(mp3("003")) != was, "改了 003：只重录它，过了 EQ 的成品也换掉")
    T["003"] = "The gate was torn down, in 1953 —"
    rc, o, m, h = go()
    ok(rc == 0 and not h, "只改标点：不重录")
    was = sha1(mp3("001")); T["001"] = "BROKEN again."
    rc, o, m, h = go()
    ok(rc == 1 and "VO_001" in o and sha1(mp3("001")) == was, "改了稿、重录又失败：算没出，旧录音不丢")
    rc, o, m, h = go()
    ok(rc == 1 and h, "　　再跑还会再试，不会当成已有跳过")
    T["001"] = "He never came back."
    os.remove(os.path.join(out, "_recorded.json"))
    rc, o, m, h = go()
    ok(rc == 0 and not h and "没记过账" in o and "VO_003" in o, "记账之前录的：不重录，但说清认不出改没改")
    rc, o, m, h = go("--redo", "003")
    ok(rc == 0 and h == [T["003"]], "--redo 003：只重录它")
    rc, o, m, h = go("--redo", "099")
    ok(rc != 0 and not h and "VO_099" in o, "--redo 稿子里没有的编号：不肯跑")
    srv.shutdown()


# ---------------------------------------------------------------- 长片：录音对稿、缺影片顶替
SCRIPT = """# 測試

## 冷開場

**01** [推] 城門。

> 第一句，城門還在。

**02** [生·影片] 有人走過。

> 第二句，他沒有回頭。

## 第一章　照片

**03** [實] 照片。

> 第三句，照片是後來拍的。

## 第二章　信

**04** [推] 一封信。

> 第四句，信寄到了。

## 片名候選（不寫進稿）
"""
CONFIG = '''NAME = "测试片"
GATE_SCRIPT_OK = "2026-12-25 用户：过"
GATE_PREVIEW_OK = "2026-12-25 用户：过"
NO_MUSIC, OPEN_VIDEO, GAP = True, 0, 0.3
OPEN_NAME = "城門那一夜"
CHAPTER_EN = {"冷開場": "At the Gate", "第一章　照片": "The Photo", "第二章　信": "The Letter"}
SPEC = {"03": ("kb", os.path.join(PROJ, "素材", "生成", "S01.png"), (0.5, 0.5, 0.9), (0.5, 0.5, 0.8))}
'''


def voice_file(p, hz):
    """一条像样的录音：前后各 0.4 秒静音，好让 vo_trim 有东西可剪。"""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    ff("-f", "lavfi", "-i", "sine=frequency=%d:sample_rate=44100:duration=1" % hz, "-af", "volume=6dB,adelay=400:all=1,apad=pad_dur=0.4", "-b:a", "128k", p)


def small_film(p):
    write(os.path.join(p, "讲述稿.md"), SCRIPT); write(os.path.join(p, "build", "film_config.py"), CONFIG)
    for n in ("S01", "S02", "S04"):
        os.makedirs(os.path.join(p, "素材", "生成"), exist_ok=True)
        ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080", "-frames:v", "1", os.path.join(p, "素材", "生成", n + ".png"))
    clip(os.path.join(p, "素材", "影片", "G02.mp4"), "red", "640x360", 2.5)
    rc, o, _ = py([os.path.join(LONG, "vo_table.py"), "--proj", p])
    for k, n in enumerate(("01", "02", "03", "04")):
        voice_file(os.path.join(p, "build", "vo", "VO_%s.mp3" % n), 200 + 60 * k)
    return rc, o


def voice(tmp):
    p = os.path.join(tmp, "片")
    vo = lambda n: os.path.join(p, "build", "vo", "VO_%s.mp3" % n)
    table = lambda *a: py([os.path.join(LONG, "vo_table.py"), "--proj", p] + list(a))
    film = lambda *a: py([os.path.join(SCRIPTS, "film.py")] + list(a) + ["--proj", p])
    def edit(a, b):
        t = read(os.path.join(p, "讲述稿.md")); assert t.count(a) == 1, a
        write(os.path.join(p, "讲述稿.md"), t.replace(a, b))
    small_film(p)

    print("录音对稿")
    rc, o, _ = film("check")
    ok(rc == 0 and "录音对稿：都对得上" in o and "缺影片顶替：没有" in o and "外部素材：没有" in o, "齐全的片子：三行都说没有，check 通过" + ("" if rc == 0 else o[-600:]))
    ok("第一次记" in o and "第一次记" not in film("check")[1], "第一次记账说一声，以后不再说")
    edit("他沒有回頭", "他停了一下")
    rc, o, _ = table()
    ok("要重录" in o and "VO_02" in o and "VO_01" not in o.split("要重录")[1], "改了镜 02 没重录：vo_table 点名 VO_02，只点它")
    rc, o, _ = table()
    ok("要重录" in o and "VO_02" in o, "　　再跑一遍还报（原来第二遍就不提了）")
    rc, o, _ = film("check")
    ok(rc == 1 and "录音还是旧稿 1 条：VO_02" in o and "没有回头" in o and "停了一下" in o, "　　film.py check 也报，把两句不一样的地方抄出来" + ("" if rc else o[-500:]))
    was = sha1(vo("02"))
    py([os.path.join(SCRIPTS, "vo_trim.py"), "apply", os.path.join(p, "build", "vo")])
    rc, o, _ = film("check")
    ok(sha1(vo("02")) != was and rc == 1 and "录音还是旧稿 1 条：VO_02" in o, "　　vo_trim 原地剪过静音：不当成重录，照报 VO_02、别的不报")
    os.remove(os.path.join(p, "素材", "影片", "G02.mp4"))
    rc, o, _ = film("final")
    end = "\n".join(o.strip().splitlines()[-4:])
    ok(rc == 0 and "录音还是旧稿 1 条" in end and "缺影片顶替 1 镜：慢推 02" in end, "　　final 照渲，末尾几行说清录音和慢推两件事" + ("" if rc == 0 else o[-600:]))
    voice_file(vo("02"), 777)
    ok("要重录" not in table()[1] and film("check")[0] == 0, "重录了：不再报")
    ok("要重录" not in table()[1], "　　再跑一遍也不报")

    edit("照片是後來拍的。", "照片，是後來拍的……")
    o = table()[1]
    ok("要重录" not in o and "只改了标点" in o and "VO_03" in o and film("check")[0] == 0, "只改标点：说一声，不算要重录")
    edit("信寄到了", "信寄道了")
    ok("VO_04" in table()[1] and film("check")[0] == 1, "改了一个同音字：先报")
    ok(film("check", "--ok", "VO_04")[0] == 0 and film("check")[0] == 0 and "要重录" not in table()[1], "　　check --ok VO_04：听过不用重录，销账")
    rc, o, _ = film("check", "--ok", "VO_99")
    ok(rc != 0 and "VO_99" in o, "　　--ok 写错编号：不肯")
    a, b = open(vo("01"), "rb").read(), open(vo("04"), "rb").read()
    open(vo("01"), "wb").write(b); open(vo("04"), "wb").write(a)
    rc, o, _ = film("check")
    ok(rc == 1 and "录音还是旧稿 2 条：VO_01、VO_04" in o, "两条录音放反了：认得出录的不是这一句")
    open(vo("01"), "wb").write(a); open(vo("04"), "wb").write(b)
    ok(film("check")[0] == 0, "　　放回去就不报")

    rows = [{k: v for k, v in r.items() if k != "say"} for r in json.load(open(os.path.join(p, "vo_lines.json"), encoding="utf-8"))]
    json.dump(rows, open(os.path.join(p, "vo_lines.json"), "w", encoding="utf-8"), ensure_ascii=False)
    os.remove(os.path.join(p, "build", "vo", "_recorded.json"))
    film("check")
    ok("要重录" not in table()[1] and film("check")[0] == 0, "手写的繁体旁白表改用 vo_table.py 出（念的文本变简体）：不会整片误报")
    os.remove(os.path.join(p, "build", "vo", "_recorded.json"))
    edit("城門還在", "城門塌了")
    o = table()[1]
    ok("要重录" in o and "VO_01" in o and film("check")[0] == 1, "从没记过账、改了稿才出表：旧表里那句就是录音录的，照样报 VO_01")
    edit("城門塌了", "城門還在")
    ok("要重录" not in table()[1] and film("check")[0] == 0, "　　把稿子改回去：不再报")

    print("缺影片顶替")
    rc, o, _ = film("check")
    ok(rc == 0 and "缺影片顶替 1 镜：慢推 02" in o and "补 G02" in o, "[生] 镜 02 没影片、用首帧图顶着：末尾点名，说补哪条；[推] 镜不算")
    still = os.path.join(p, "素材", "生成", "S02.png")
    os.rename(still, still + ".bak"); edit("**02** [生·影片] 有人走過。", "**02** [生·影片] 片名卡，底下有人走過。")
    write(os.path.join(p, "build", "film_config.py"), CONFIG + 'TITLE_BIG = "測試"\n')
    rc, o, _ = film("check")
    ok(rc == 0 and "缺影片顶替 1 镜：深底 02" in o, "　　片名卡叠在影片上、影片和首帧图都没有、只剩大字的深底：一样点名" + ("" if "深底" in o else o[-500:]))
    os.rename(still + ".bak", still); edit("**02** [生·影片] 片名卡，底下有人走過。", "**02** [生·影片] 有人走過。")
    write(os.path.join(p, "build", "film_config.py"), CONFIG.replace("SPEC = {", 'SPEC = {"02": ("kb", os.path.join(PROJ, "素材", "生成", "S02.png"), (0.5, 0.5, 0.9), (0.5, 0.5, 0.8)), '))
    ok("缺影片顶替：没有" in film("check")[1], "　　写进 SPEC＝明说不要影片：不再点名")
    write(os.path.join(p, "build", "film_config.py"), CONFIG.replace('"生成", "S01.png"', '"外部", "commons", "門.png"'))
    os.makedirs(os.path.join(p, "素材", "外部", "commons")); shutil.copyfile(os.path.join(p, "素材", "生成", "S01.png"), os.path.join(p, "素材", "外部", "commons", "門.png"))
    ok("外部素材 1 个：外部/commons/門.png" in film("check")[1], "用了找来的图：列出来")

    print("英文轨")
    en = os.path.join(p, "讲述稿_en.md")
    write(en, "# en\n---\n01. The gate.\n02. He paused.\n03. A photo.\n04. The letter.\n")
    for n in ("01", "02", "03", "04"):
        voice_file(os.path.join(p, "build", "vo_en", "VO_%s.mp3" % n), 500 + int(n))
    rc, o, _ = film("en", "check")
    ok(rc == 0, "英文齐全：en check 通过" + ("" if rc == 0 else o[-400:]))
    write(en, read(en).replace("He paused.", "He stopped."))
    for _ in range(2):
        rc, o, _x = film("en", "check")
    ok(rc == 1 and "VO_02 改了稿没重录" in o and "VO_03 改" not in o, "英文改了 02 没重录：en check 每次都报")
    ok(film("en", "check", "--ok", "VO_02")[0] == 0 and film("en", "check")[0] == 0, "　　en check --ok VO_02：销账")


# ---------------------------------------------------------------- 长片交付：门禁、来源表、慢推、录音
def deliver(tmp):
    sys.path.insert(0, HERE)
    import test_episode as E
    p, stem = E.project(tmp, "长片", "long", 200)
    os.remove(os.path.join(p, "build", "segment_config.py"))
    small_film(p)
    cfg = os.path.join(p, "build", "film_config.py")

    def go(text=None):
        if text is not None:
            write(cfg, text)
        f, rc, o = E.deliver(p)
        return f & {"门禁", "素材来源", "画面和旁白"}, o
    f, o = go()
    ok(not f and "顶替" not in o and "没法验" not in o, "签了字、画面齐的长片：门禁、来源表、画面都不报（报了 %s）" % (sorted(f) or "无") + ("" if not f else o[-600:]))
    ok(go(CONFIG.replace('GATE_SCRIPT_OK = "2026-12-25 用户：过"', 'GATE_SCRIPT_OK = ""'))[0] == {"门禁"}, "门禁一没签：不放行")
    ok(go(CONFIG.replace('GATE_PREVIEW_OK = "2026-12-25 用户：过"', 'GATE_PREVIEW_OK = " "'))[0] == {"门禁"}, "门禁二没签：不放行")
    f, o = go(re.sub(r"(?m)^GATE_.*\n", "", CONFIG))
    ok(not f and o.count("没法验") == 2, "以前铺的长片没有这两项：提醒两条，不拦")
    ext = CONFIG.replace('"生成", "S01.png"', '"外部", "門.png"')
    os.makedirs(os.path.join(p, "素材", "外部")); shutil.copyfile(os.path.join(p, "素材", "生成", "S01.png"), os.path.join(p, "素材", "外部", "門.png"))
    f, o = go(ext)
    ok(f == {"素材来源"} and "門.png" in o, "用了找来的图、没有素材来源.md：不放行，点名哪张")
    write(os.path.join(p, "素材来源.md"), "門.png｜作者｜CC BY\n")
    ok(not go(ext)[0], "　　补上来源表：过")
    vid = os.path.join(p, "素材", "影片", "G02.mp4")
    os.rename(vid, vid + ".bak")
    f, o = go(CONFIG)
    ok(not f and re.search(r"提醒\s+\[缺影片\] .*1 镜：慢推 02", o) is not None, "[生] 镜用慢推顶着：放行，但每次都点名镜 02")
    os.rename(vid + ".bak", vid)
    write(os.path.join(p, "讲述稿.md"), SCRIPT.replace("他沒有回頭", "他停了一下"))
    py([os.path.join(LONG, "vo_table.py"), "--proj", p])
    f, o = go()
    ok(f == {"画面和旁白"} and "VO_02" in o, "改了稿没重录：不放行，点名 VO_02")
    st = subprocess.run([sys.executable, E.EP, "status", p], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    ok("录音还是旧稿 1 条：VO_02" in st and "重录改过稿的旁白" in st and "门禁一 已签" in st, "status：长片也报门禁和旧稿录音")
    write(os.path.join(p, "build", "film.py"), "import sys\nsys.stdout.reconfigure(encoding='utf-8')\nprint('全片 0.10 分钟（6.00s），4 镜')\nprint('没有缺的。')\n")
    f, o = go()
    ok(not f and "build/film.py 是旧版" in o, "项目里的 film.py 是旧版、不会报这几样：提醒换新，不装作查过了")

    q = os.path.join(tmp, "新长片")
    subprocess.run([sys.executable, E.EP, "new", q, "--type", "long"], capture_output=True)
    t = read(os.path.join(q, "build", "film_config.py"))
    ok(re.search(r'(?m)^GATE_SCRIPT_OK = ""', t) and re.search(r'(?m)^GATE_PREVIEW_OK = ""', t) and "GATE_SCRIPT_OK" in read(os.path.join(q, "讲述稿.md")),
       "episode.py new 铺的长片：配置里有两道门禁（空着），稿头说签在哪")
    st = subprocess.run([sys.executable, E.EP, "status", q], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
    ok("门禁一 未签；门禁二 未签" in st and "门禁一（build/film_config.py）" in st, "　　status：未签，下一步是门禁一")
    FAILS.extend(E.FAILS)


GROUPS = {"runlog": runlog, "fvsr": fvsr, "gen": gen, "fish": fish, "voice": voice, "deliver": deliver}


def main():
    if len(sys.argv) > 1:
        tmp = tempfile.mkdtemp(prefix="stale_%s_" % sys.argv[1])
        try:
            GROUPS[sys.argv[1]](tmp)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        sys.exit(1 if FAILS else 0)
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(len(GROUPS)) as ex:
        for name, (rc, o, _) in zip(GROUPS, ex.map(lambda n: py([os.path.abspath(__file__), n]), GROUPS)):
            print("==== %s\n%s" % (name, o))
            bad = re.findall(r"(?m)^\s*FAIL (.+)$", o)
            FAILS.extend(bad or (["%s 这一组中途断了" % name] if rc else []))
    print("全部通过" if not FAILS else "%d 条没过：\n  - %s" % (len(FAILS), "\n  - ".join(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
