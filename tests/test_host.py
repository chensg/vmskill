"""回归：虚拟主持人（film.py 的 [主持] 镜、vo_table.py、anyflow.py --plan、publish.py 的 H3 署名）。

    python tests/test_host.py            # 约一分钟，不碰显卡

2026-12-22 拿《孝莊》的稿子试跑，查出四处不报错的事故，这里每一处都造一遍：
  1. 【觀點 N】、（主持畫外…）会被念出来、上字幕
  2. 同一镜两行旁白，只剩最后一行（镜 23 的故事整段消失）
  3. 「開場（對外名：天壇）」原样进了简介的章节时间码
  4. 主持镜超过一段对口型的长度，没人拦
另外：旁白重录 / 剪短过，主持片没重出 → 嘴型错位要报；主持镜不许放慢、不许把原声混进去；
AnyFlow 出的片子要能让 publish.py 想起署名 MiniMax H3。
先验「好的过」，再逐条弄坏验「坏的报」。VMSKILL_SCRIPTS 指到改坏的副本可以验这套测试会不会红。
"""
import contextlib, importlib.util, io, json, os, re, shutil, subprocess, sys, tempfile, wave

import numpy as np

sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts")
FAILS = []
SR = 48000

SCRIPT = """# 測試：主持人

> 正文從「## 開場」到「## 片名候選」，稿頭裡引用這幾個字不能被當成正文。

## 開場（對外名：天壇）

**01** [主持] 書房。

> 我是蘇芸。｜咱們先聽一段舊事。〔C1〕

**02** [生·影片] 老妃子跪著。

> 布爾尼反了，大軍要往北打。｜宮裡有一位老妃子。〔G8〕
> 【觀點 1】（主持畫外，或切 [主持] 近景）打仗的時候，誰會記得她？｜她記得。

（這一行是給剪輯看的，不念。）

## 第一章　兩次

**03** [主持] 書房，近景。

> 【觀點 2】在我看來，這就夠了。

## 片名候選（不寫進稿）

> 這一行也不念。
"""
CONFIG = '''NAME = "主持人测试"
NO_MUSIC = True
SAY_SUBS = [("蘇芸", "蘇云")]
HOST_IMAGE = os.path.join(PROJ, "素材", "host.png")
HOST_ACT = {"01": "A tiny greeting nod, she breathes in, then leans closer.", "03": "Quiet, her eyes soften, no smile."}
HOST_ZOOM = {"03": 1.12}
TAGS = {"01": "蘇芸｜虛擬主持"}
CHAPTER_EN = {"開場（對外名：天壇）": "The Altar of Heaven", "第一章　兩次": "Chapter One"}
'''


def ok(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def ff(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + list(a), check=True)


def run(script, p, *a):
    r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, script)] + list(a) + ["--proj", p], capture_output=True,
                       text=True, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def speech(secs, seed):
    """像说话的声音：一串长短不一的音节，中间有停顿。正弦波没有起伏，量不出对没对上。"""
    rng, out = np.random.RandomState(seed), []
    while sum(map(len, out)) < secs * SR:
        n = int(SR * rng.uniform(0.09, 0.26))
        t = np.arange(n) / SR
        out.append(rng.uniform(0.25, 1.0) * np.sin(2 * np.pi * rng.uniform(150, 320) * t) * np.sin(np.pi * np.arange(n) / n))
        out.append(np.zeros(int(SR * (rng.uniform(0.25, 0.5) if rng.rand() < 0.2 else rng.uniform(0.01, 0.07)))))
    return np.concatenate(out)[:int(secs * SR)] * 0.5


def save(path, x):
    """内容是 WAV，文件名按约定叫 .mp3；ffmpeg 按内容认格式。"""
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def host_clip(p, n, x, extra=0.1):
    """一条假的主持片：画面带走动的时间码，声音就是这一镜的旁白。"""
    wav = os.path.join(p, "_h.wav"); save(wav, x)
    ff("-f", "lavfi", "-i", "testsrc=s=1280x704:r=24:d=%.3f" % (len(x) / SR + extra), "-i", wav, "-c:v", "libx264", "-pix_fmt", "yuv420p",
       "-c:a", "aac", "-b:a", "192k", os.path.join(p, "素材", "影片", "H%s.mp4" % n))


def frame(path, t):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "%.3f" % t, "-i", path, "-frames:v", "1", "-vf",
                          "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,scale=480:270", "-f", "rawvideo",
                          "-pix_fmt", "gray", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).astype(float)


def main():
    tmp = tempfile.mkdtemp(prefix="host_")
    try:
        p = os.path.join(tmp, "片子")
        for d in ("build/vo", "素材/影片", "素材/生成"):
            os.makedirs(os.path.join(p, d))
        put = lambda rel, t: open(os.path.join(p, rel), "w", encoding="utf-8", newline="\n").write(t)
        put("讲述稿.md", SCRIPT); put("build/film_config.py", CONFIG)
        ff("-f", "lavfi", "-i", "testsrc2=s=1672x941", "-frames:v", "1", os.path.join(p, "素材/host.png"))

        print("vo_table：讲述稿 → 旁白表")
        rc, o = run("longfilm/vo_table.py", p)
        v = {x["shot"]: x for x in json.load(open(os.path.join(p, "vo_lines.json"), encoding="utf-8"))} if rc == 0 else {}
        ok(rc == 0 and sorted(v) == ["01", "02", "03"] and v["01"]["id"] == "VO_01", "三镜三条，编号跟着镜号")
        t2 = v.get("02", {}).get("txt", "")
        ok(t2.startswith("布爾尼反了") and t2.endswith("她記得。"), "镜 02 两行接成一条，故事那一段还在")
        ok(not re.search(r"觀點|主持|〔|C1|G8", "".join(x["txt"] + x["say"] for x in v.values())), "【觀點】（主持畫外）〔出处〕都不念、不上字幕")
        ok("不念" not in "".join(x["txt"] for x in v.values()), "给剪辑看的括号行、片名候選里的行不算旁白")
        ok("苏云" in v["01"]["say"] or "蘇云" in v["01"]["say"], "同音字只换念的文本")
        ok("蘇芸" in v["01"]["txt"], "字幕还是原字")
        ok("看法 2 处" in o and "鏡 02" in o and "鏡 03" in o, "把看法句列出来，好和稿头的总表对")

        print("film.py：主持镜")
        A = {n: speech(s, k) for n, s, k in (("01", 4.0, 1), ("02", 5.0, 2), ("03", 3.2, 3))}
        vo = lambda n: os.path.join(p, "build", "vo", "VO_%s.mp3" % n)
        for n, x in A.items():
            save(vo(n), x)
        host_clip(p, "01", A["01"]); host_clip(p, "03", A["03"])
        ff("-f", "lavfi", "-i", "testsrc=s=1280x704:r=24:d=6", "-pix_fmt", "yuv420p", os.path.join(p, "素材/影片/G02.mp4"))
        rc, o = run("film.py", p, "check")
        ok(rc == 0 and "没有缺的" in o, "齐全的片子：check 通过，不误报" + ("" if rc == 0 else "\n" + o))
        ok("主持 H01.mp4" in o and "主持人出镜 2 次" in o, "[主持] 镜自己去找 H<镜号>.mp4，报出镜几次几秒")
        ok("0:00 天壇" in o, "章节名用括号里的對外名")
        rc, o = run("film.py", p, "srt")
        ch = open(os.path.join(p, "成片", "主持人测试_章节时间码.txt"), encoding="utf-8").read()
        ok(rc == 0 and ch.startswith("0:00 天壇\n") and "對外名" not in ch and "開場" not in ch, "章节时间码文件：没有「開場（對外名…）」")

        rc, o = run("film.py", p, "shots", "01", "03")
        c1 = os.path.join(p, "成片", "_tmp_final", "_check_01.mp4")
        got = frame(c1, 3.5)
        near = min((2.75, 3.0, 3.25, 3.5, 3.75), key=lambda t: np.abs(frame(os.path.join(p, "素材/影片/H01.mp4"), t) - got).mean())
        ok(rc == 0 and "放慢" not in o and near == 3.5, "主持片比镜长短 0.6 秒：不放慢，成片第 3.5 秒最像原片第 %.2f 秒" % near)
        vol = subprocess.run(["ffmpeg", "-v", "info", "-i", c1[:-4] + ".wav", "-af", "volumedetect", "-f", "null", "-"], capture_output=True,
                             text=True, encoding="utf-8", errors="replace").stderr
        ok(re.search(r"max_volume: -(9\d|inf)", vol) is not None, "主持片的原声不进成片（不然旁白重一遍）")

        def broken(what, want, *cmd):
            rc, o = run("film.py", p, *(cmd or ("check",)))
            good_ = rc != 0 and "Traceback" not in o and all(w in o for w in want)      # 崩了不算拦住
            ok(good_, what + ("" if good_ else "\n" + o[-600:]))

        print("逐条弄坏")
        save(vo("01"), speech(4.0, 9))
        broken("旁白重录过、主持片没重出：check 报", ["鏡 01", "对不上"])
        broken("　　同上：final 拒绝", ["鏡 01", "对不上"], "final")
        cut = np.concatenate([A["01"][:int(1.6 * SR)], A["01"][int(1.85 * SR):]])
        save(vo("01"), cut)
        broken("旁白中间剪掉 0.25 秒，后半段错位：check 报", ["鏡 01"])
        save(vo("01"), np.concatenate([np.zeros(int(0.15 * SR)), A["01"]])[:len(A["01"])])
        broken("旁白整条晚了 0.15 秒：check 报错开多少", ["鏡 01", "毫秒"])
        save(vo("01"), A["01"])
        tail = speech(11.0, 6); host_clip(p, "03", tail)
        save(vo("03"), np.concatenate([tail[:int(9.0 * SR)], tail[int(9.12 * SR):]]))
        broken("11 秒的旁白只在第 9 秒剪掉 0.12 秒，整段还很像、结尾错位：check 报", ["鏡 03", "错开"])
        long_ = speech(16.0, 5); save(vo("03"), long_); host_clip(p, "03", long_)
        broken("主持人一口气讲 16 秒：check 叫拆两镜", ["鏡 03", "16.0 秒", "03a"])
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        ok(rc != 0 and "拆成" in o, "　　同上：anyflow.py 也不肯跑")
        save(vo("03"), A["03"]); host_clip(p, "03", A["03"][:int(2.4 * SR)], extra=0)
        broken("主持片比旁白短：check 报", ["鏡 03", "话没说完"])
        host_clip(p, "03", A["03"])
        os.rename(os.path.join(p, "素材/影片/H03.mp4"), os.path.join(p, "h03"))
        broken("缺主持片：check 点名文件和命令", ["H03.mp4", "anyflow.py host 03"])
        os.rename(os.path.join(p, "h03"), os.path.join(p, "素材/影片/H03.mp4"))

        good = open(os.path.join(p, "vo_lines.json"), encoding="utf-8").read()
        rows = json.loads(good)
        put("vo_lines.json", json.dumps(rows + [dict(rows[1], id="VO_02b")], ensure_ascii=False))
        broken("旁白表里同一镜两条：拒绝，不再悄悄丢一条", ["02", "两条以上"])
        put("vo_lines.json", json.dumps([dict(r, subs=["【觀點 1】" + r["subs"][0]]) if r["shot"] == "02" else r for r in rows], ensure_ascii=False))
        broken("手写的旁白表里留着【觀點】：拒绝", ["VO_02", "标记"])
        put("vo_lines.json", good)
        put("讲述稿.md", SCRIPT.replace("（對外名：天壇）", ""))
        broken("「開場」没起对外名：check 报", ["OPEN_NAME"])
        put("讲述稿.md", SCRIPT)

        print("烧录字幕和小标签")
        rc, o = run("film.py", p, "final")
        f0 = os.path.join(p, "成片", "主持人测试.mp4")
        a = frame(f0, 1.0) if rc == 0 else np.zeros(1)
        put("build/film_config.py", CONFIG.replace("TAGS = {", "BURN_SUBS, SUB_MAX = True, 17\nTAGS_OFF = {"))
        rc2, o2 = run("film.py", p, "final")
        b = frame(f0, 1.0) if rc2 == 0 else np.zeros(1)
        ok(rc == 0 and rc2 == 0 and a.size == b.size == 480 * 270, "两种包装都出得了片" + ("" if rc == rc2 == 0 else "\n" + (o + o2)[-500:]))
        if a.size == b.size == 480 * 270:
            d = np.abs(a - b).reshape(270, 480)
            ok(d[230:252, 120:360].mean() > 4, "BURN_SUBS：字幕烧在 y≈965")
            ok(d[18:46, 20:120].mean() > 4, "TAGS：左上角有小标签（%.1f）" % d[18:46, 20:120].mean())
            ok(d[80:200, 150:330].mean() < 1.5, "　　画面中间没动")
        put("build/film_config.py", CONFIG)

        print("anyflow.py --plan")
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        plan = json.load(open(os.path.join(p, "build", "_anyflow_plan.json"), encoding="utf-8")) if rc == 0 else {}
        g = plan.get("H01", {})
        n = g.get("7", {}).get("inputs", {}).get("length", 0)
        ok(rc == 0 and sorted(plan) == ["H01", "H03"], "两条主持镜都排进来" + ("" if rc == 0 else "\n" + o[-600:]))
        ok(n % 17 == 5 and n / 24 >= 8 / 24 + 4.0 + 0.7, "帧数 %d＝17k+5，盖得住垫的 8 帧、旁白和镜间停顿" % n)
        pr = g.get("7", {}).get("inputs", {}).get("prompt", "")
        ok("tiny greeting nod" in pr and "咱們先聽一段舊事" in pr and "觀點" not in json.dumps(plan, ensure_ascii=False), "提示词里有这一句的表情和台词，没有稿子标记")
        ok(g.get("11", {}).get("inputs", {}).get("conditioning") == ["31", 0] and g.get("31", {}).get("inputs", {}).get("frame_idx") == 0
           and g.get("11", {}).get("inputs", {}).get("model") == ["6", 0], "音频锚在第 0 帧，采样走 AnyFlow 四步")
        alt = CONFIG + 'HOST_IMAGES = {"03": "素材/生成/側.png"}\nHOST_LOOKS = {"03": "The SAME presenter, close, turned three quarters,"}\n'
        put("build/film_config.py", alt)
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        ok(rc != 0 and "Traceback" not in o and "03" in o and "側.png" in o, "换机位的底图不在：不肯跑，点名镜 03 和文件")
        shutil.copy(os.path.join(p, "素材/host.png"), os.path.join(p, "素材/生成/側.png"))
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        plan2 = json.load(open(os.path.join(p, "build", "_anyflow_plan.json"), encoding="utf-8")) if rc == 0 else {}
        say = lambda k: plan2.get(k, {}).get("7", {}).get("inputs", {}).get("prompt", "")
        ln = {x.split()[0]: x for x in o.splitlines() if x.strip().startswith("H0")}
        ok(rc == 0 and "側.png" in ln.get("H03", "") and "host.png" in ln.get("H01", ""), "HOST_IMAGES：只有镜 03 换底图，镜 01 照旧")
        ok("three quarters" in say("H03") and "three quarters" not in say("H01") and "on the right of the frame" in say("H01"), "HOST_LOOKS：也只改镜 03")
        put("build/film_config.py", alt.replace('HOST_IMAGES = {"03"', 'HOST_IMAGES = {"3"'))
        rc, o = run("film.py", p, "check")
        ok("HOST_IMAGES" in o and "稿子里没有" in o, "HOST_IMAGES 镜号写错：check 点名")
        print("造型库 HOST_KIT（host_kit.py）")
        lib = os.path.join(tmp, "造型"); os.makedirs(os.path.join(lib, "E2"))
        os.environ["HOST_LIB"] = lib
        kit = CONFIG.replace("HOST_IMAGE = os.path.join(PROJ, \"素材\", \"host.png\")", 'HOST_KIT = "e2"\nHOST_CAMS = {"03": "站中"}')
        ok("HOST_KIT" in kit and "HOST_IMAGE" not in kit, "（测试配置换成了造型库）")
        put("build/film_config.py", kit)
        shutil.copy(os.path.join(p, "素材/host.png"), os.path.join(lib, "E2", "坐中.png"))
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        ok(rc != 0 and "Traceback" not in o and "03" in o and "站中.png" in o, "站着那张底图还没有：不肯跑，点名镜 03 和文件" + ("" if rc else "\n" + o[-400:]))
        shutil.copy(os.path.join(p, "素材/host.png"), os.path.join(lib, "E2", "站中.png"))
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        plan3 = json.load(open(os.path.join(p, "build", "_anyflow_plan.json"), encoding="utf-8")) if rc == 0 else {}
        s1, s3 = (plan3.get(k, {}).get("7", {}).get("inputs", {}).get("prompt", "") for k in ("H01", "H03"))
        ln = {x.split()[0]: x for x in o.splitlines() if x.strip().startswith("H0")}
        ok(rc == 0 and "坐中.png" in ln.get("H01", "") and "站中.png" in ln.get("H03", ""), "坐、站各用各的底图")
        ok("sitting on the right" in s1 and "standing on the right" in s3 and "charcoal" in s1 and "navy" not in s1 + s3, "提示词跟着换：坐／站、衣服颜色")
        put("build/film_config.py", kit + 'HOST_LOOKS = {"03": "My own words,"}\n')
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        plan4 = json.load(open(os.path.join(p, "build", "_anyflow_plan.json"), encoding="utf-8")) if rc == 0 else {}
        ok("My own words" in plan4.get("H03", {}).get("7", {}).get("inputs", {}).get("prompt", ""), "单独写的 HOST_LOOKS 压过造型库")
        for bad, want, what in (('"e2"', '"Z9"', "造型代号写错"), ('"站中"', '"躺中"', "机位写错")):
            put("build/film_config.py", kit.replace(bad, want))
            rc, o = run("film.py", p, "check")
            ok(rc != 0 and "Traceback" not in o and want.strip('"') in o, what + "：停下来，说有哪些可选")
        put("build/film_config.py", kit.replace('{"03": "站中"}', '{"3": "站中"}'))
        rc, o = run("film.py", p, "check")
        ok("HOST_CAMS" in o and "稿子里没有" in o, "HOST_CAMS 镜号写错：check 点名")
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "longfilm", "host_kit.py"), "options"], capture_output=True, text=True, encoding="utf-8")
        t = open(os.path.join(lib, "選項圖_出圖任務書.md"), encoding="utf-8").read() if r.returncode == 0 else ""
        ok(t.count("### ") == 10 and "### A" not in t and "### 1" not in t, "选项图任务书：10 张，现用的那套不重出")
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "longfilm", "host_kit.py"), "check", "E2", "坐中", "坐側"], capture_output=True, text=True, encoding="utf-8")
        ok(r.returncode == 1 and "坐側 还没有" in r.stdout and "坐中" not in r.stdout.replace("坐側", ""), "check：缺哪张说哪张")
        r = subprocess.run([sys.executable, "-X", "utf8", os.path.join(SCRIPTS, "longfilm", "host_kit.py"), "brief", "E2", "站全", "坐中"], capture_output=True, text=True, encoding="utf-8")
        t = open(os.path.join(lib, "E2", "出圖任務書.md"), encoding="utf-8").read().split("### ") if r.returncode == 0 else ["", "", ""]
        ok("E2/站全.png" in t[2].split("參考圖")[1] and "fourth attached" in t[2] and "fourth attached" not in t[1], "底图任务书：第二张起挂上先定好的那张")
        os.environ.pop("HOST_LIB")
        put("build/film_config.py", CONFIG.replace(', "03": "Quiet, her eyes soften, no smile."', ""))
        rc, o = run("longfilm/anyflow.py", p, "host", "--plan", "--redo")
        ok(rc != 0 and "Traceback" not in o and "HOST_ACT" in o and "03" in o, "有一句没写表情：不肯跑，点名镜 03")
        put("build/film_config.py", CONFIG)
        sys.path[:0] = [os.path.join(SCRIPTS, "longfilm"), SCRIPTS]
        import anyflow as AF
        AF.F.C.W = 1920
        job = dict(audio=vo("01"), frames=n)
        raw_a, raw_v, cutp = os.path.join(tmp, "l.wav"), os.path.join(tmp, "raw.mp4"), os.path.join(tmp, "cut.mp4")
        AF.lead_audio(job, raw_a)
        ff("-f", "lavfi", "-i", "testsrc=s=640x352:r=24:d=%.4f" % (n / 24), "-i", raw_a, "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", raw_v)
        AF.trim_lead(raw_v, cutp)
        AF.F.C.SR = SR
        m = AF.F.lip_match([cutp], vo("01"))
        ok(m and m[0] > 0.97 and m[1] <= 0.03, "垫的 8 帧裁掉以后，声音和旁白对齐（相似度 %.3f，最多差 %.0f 毫秒）" % (m[0], m[1] * 1000))
        ok(np.abs(frame(cutp, 1.0) - frame(raw_v, 1.0 + 8 / 24)).mean() < 3, "　　画面也跟着裁了同样多")

        print("publish.py：H3 署名")
        sp = importlib.util.spec_from_file_location("publish", os.path.join(SCRIPTS, "publish.py"))
        pub = importlib.util.module_from_spec(sp); sp.loader.exec_module(pub)

        def pcheck(ai):
            q = os.path.join(tmp, "发布文案.md")
            with open(q, "w", encoding="utf-8") as f:
                f.write("# t\n\n## TikTok\n- 标题：Hello there\n- 话题：#a #b\n\nx\n\n## Instagram\n- 标题：Hello there\n- 话题：#a #b\n\nx\n\n" + ai)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                r = pub.check(q, reel=True)
            return r, buf.getvalue()
        r, o = pcheck("Visuals are AI-generated (motion: AnyFlow, run locally).\n")
        ok(not r and "MiniMax H3" in o, "说明只写了 AnyFlow：不过，说要署名 MiniMax H3")
        r, o = pcheck("Visuals are AI-generated (motion: MiniMax H3 with AnyFlow, run locally).\n")
        ok(r, "写了 MiniMax H3：过")
        r, o = pcheck("Visuals are AI-generated.\n")
        ok(r, "没用 AnyFlow 的片子：不受影响")
        ok(pub.INTERNAL.search("0:00 開場（對外名：天壇）") is not None, "发布文案里的「對外名」也算内部叫法")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("")
    print("全部通过" if not FAILS else "%d 条没过：\n  - %s" % (len(FAILS), "\n  - ".join(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
