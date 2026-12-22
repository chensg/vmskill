"""回归：facts.py（逐句核对）、narr_build.py 的表头、el_tts.py 找旁白表、cover_long.py。

    python tests/test_facts.py

每条都验两头：好的不报，弄坏了必须报。不要 ffmpeg，几秒跑完。VMSKILL_SCRIPTS 可以指到故意改坏的副本。
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts")
sys.path[:0] = [SCRIPTS]
import facts as F  # noqa: E402
import narr_build as N  # noqa: E402
FAILS = []


def ok(c, what):
    print(("  ok   " if c else "  FAIL ") + what)
    if not c:
        FAILS.append(what)


def put(p, t):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(t)


def quiet(fn, *a):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        try:
            return fn(*a), b.getvalue()
        except SystemExit as e:
            return "EXIT", b.getvalue() + str(e.code)


MD = ("# 測\n\n| 镜 | 画面 | 旁白 | 查证 |\n|---|---|---|---|\n| 1 | 灯下 | 床底下有五到七箱書畫。 | F1 |\n"
      "| 2 | 夜 | 有一夜，被偷走五箱。 | F1 F2 |\n| 3 | 天亮 | 她留了下來。 | 感想 |\n\n| 字幕 | 要念 |\n|---|---|\n| 單于 | chán |\n")
REC = ("# 查证\n\n" + F.UNSIGNED + "\n\n| 编号 | 事实 | 原文 | 出处 | 可信度 |\n|---|---|---|---|---|\n"
       "| F1 | 五到七箱在床下 | 「惟有書畫硯墨可五七簏，更不忍置他所……常在臥榻下」 | 後序 | 硬 |\n"
       "| F2 | 被偷五箱 | 「忽一夕，穴壁負五簏去」 | 後序 | 硬 |\n")
SRC = "惟有书画砚墨可五七簏，更不忍置他所。{{專|常在卧}}榻下，手自开阖。在会稽，忽一夕，穴壁负{{YL|五簏}}去。"


def test_facts(tmp):
    print("facts.py")
    p = os.path.join(tmp, "片"); doc, rec = os.path.join(p, "讲述稿.md"), os.path.join(p, "查证记录.md")
    put(doc, MD); put(rec, REC); put(os.path.join(p, "一手源", "後序.txt"), SRC)
    r, o = quiet(F.build, p)
    ok(r != "EXIT" and r[0] == [] and r[3] == 3, "三句、编号都在：不报（读音表那张不算旁白）")
    ok(not [w for w in r[1] if "找不到" in w] or os.name != "nt", "引文是繁体、原文档是简体又夹着维基标记：对得上（%s）" % r[1])
    ok(any("鏡 3" in w for w in r[1]), "没标编号的那句点名")
    t = open(os.path.join(p, "核對表.md"), encoding="utf-8").read()
    ok("手自开阖" in t and "被偷走五箱" in t, "核對表里旁白和原文前后文都在")
    ok(F.state(p)[0] == "unsigned", "刚铺的：未签")
    put(rec, REC.replace("穴壁負五簏去", "穴壁負七簏去"))
    ok(any("F2" in w and "找不到" in w for w in quiet(F.build, p)[0][1]), "引文抄错一个字：点名 F2")
    en = lambda q: REC.replace("「忽一夕，穴壁負五簏去」", "「%s」" % q)
    put(os.path.join(p, "一手源", "diary.txt"), "Adm: “Going  back means surrender. I would rather die!” I said. I took off my life preserver and gave it to Yeung.")
    put(rec, en("Going back means surrender"))
    r, _ = quiet(F.build, p)
    ok(not [w for w in r[1] if "找不到" in w] and "life preserver" in open(os.path.join(p, "核對表.md"), encoding="utf-8").read(), "英文引文：对得上，核對表带出前后文")
    put(rec, en("Going home means surrender"))
    ok(any("F2" in w and "找不到" in w for w in quiet(F.build, p)[0][1]), "英文引文改了一个词：点名 F2（12-23 以前静悄悄放过）")
    put(rec, REC); put(doc, MD.replace("F1 F2", "F1 F9"))
    r, o = quiet(F.sign, p, "x")
    ok(r == "EXIT" and "F9" in o and F.state(p)[0] == "unsigned", "标了不存在的编号：不给签")
    put(doc, MD)
    quiet(F.sign, p, "核了三句，没改")
    ok(F.state(p)[0] == "ok" and "核了三句" in open(rec, encoding="utf-8").read(), "签字：写进查证记录")
    put(doc, MD.replace("灯下", "灯下，近景").replace("| 感想 |", "| 感想  |"))
    ok(F.state(p)[0] == "ok", "只改画面那一列：签字还算数")
    put(doc, MD.replace("被偷走五箱", "還剩五箱"))
    ok(F.state(p)[0] == "stale", "签完改了旁白：过期")
    put(doc, MD)
    cfg = os.path.join(p, "build", "segment_config.py")
    put(cfg, 'NARR = [{"vo": "VO_01", "shot": 1, "txt": "床底下有｜五到七箱書畫。"}, {"vo": "VO_02", "shot": 2, "txt": "有一夜，被偷走五箱。她留了下來。"}]\n')
    ok(F.state(p)[0] == "ok", "录音用的旁白只是断句不同：算数")
    put(cfg, 'NARR = [{"vo": "VO_01", "shot": 1, "txt": "床底下有六箱書畫。"}]\n')
    ok(F.state(p)[0] == "stale", "录音用的旁白和核对过的稿子不一样：过期")
    os.remove(cfg); put(rec, REC.replace(F.UNSIGNED + "\n", ""))
    ok(F.state(p)[0] == "absent", "老片子没有这一行：absent")
    quiet(F.sign, p, "补签")
    ok(F.state(p)[0] == "ok" and open(rec, encoding="utf-8").read().startswith("# 查证\n"), "老片子补签：插在标题下面")
    q = os.path.join(tmp, "長片")
    put(os.path.join(q, "讲述稿.md"), "# 長\n\n> 說明，不是旁白。〔F1〕\n\n## 冷開場\n\n**01** [生·影片] 夜。\n\n> 忽一夕，｜被偷走五箱。〔F2〕【觀點 1】\n\n## 來源\n\n> 也不是旁白\n")
    put(os.path.join(q, "查证记录.md"), REC.replace("| F2 | 被偷五箱 | 「忽一夕，穴壁負五簏去」 | 後序 | 硬 |\n", "") + "\n### F2 被偷五箱【通】\n「忽一夕，穴壁負五簏去」\n")
    ok(F.rows(F.read(os.path.join(q, "讲述稿.md"))) == [("01", "忽一夕，｜被偷走五箱。", "F2")], "长片格式：只收镜头下面的旁白，标记去掉")
    r, _ = quiet(F.build, q)
    ok(r[0] == [] and any("一手源" in w for w in r[1]), "标题式的查证条目认得；没有原文档就说出来")


def test_episode(tmp):
    print("episode.py 接上了")
    p = os.path.join(tmp, "接"); EP = os.path.join(SCRIPTS, "episode.py")
    run = lambda *a: (lambda r: r.stdout + r.stderr)(subprocess.run([sys.executable, EP] + list(a), capture_output=True, text=True, encoding="utf-8", errors="replace"))
    run("new", p, "--type", "short")
    ok(F.UNSIGNED in open(os.path.join(p, "查证记录.md"), encoding="utf-8").read() and "| 镜 | 画面 | 旁白 | 查证 |" in open(os.path.join(p, "讲述稿.md"), encoding="utf-8").read(),
       "new 铺的骨架：稿子有查证列，查证记录等着签")
    s = run("status", p)
    ok("只有骨架" in s and "逐句核对原文" in s.split("下一步")[-1], "status：骨架还算没写；先逐句核对，再交给用户读")


def test_tables(tmp):
    print("旁白表")
    ok([x["txt"] for x in N.parse("| 镜 | 画面 | 旁白 | 查证 |\n|---|---|---|---|\n| 1 | 夜景 | 第一句 | F1 |\n| 2 | 雪 | 第二句 | F2 |\n")] == ["第一句", "第二句"], "narr_build：旁白在第三列也读对")
    ok([x["txt"] for x in N.parse("| 句号 | 旁白 | 画面 |\n|---|---|---|\n| 1 | 甲 | x |\n| 2 | 乙 | y |\n")] == ["甲", "乙"], "narr_build：旧格式照旧")
    b = os.path.join(tmp, "tts", "build"); os.makedirs(b)
    shutil.copy(os.path.join(SCRIPTS, "el_tts.py"), b)
    code = "import sys;sys.path.insert(0,'.');import el_tts as e,json;print(json.dumps(e.lines('zh'),ensure_ascii=False))"
    go = lambda: subprocess.run([sys.executable, "-X", "utf8", "-c", code], cwd=b, capture_output=True, text=True, encoding="utf-8")
    ok("找不到旁白表" in go().stderr, "el_tts：一份旁白表都没有时说人话")
    put(os.path.join(b, "segment_config.py"), 'NARR = [{"vo": "VO_01", "shot": 1, "txt": "單于｜來了，‖下雪。"}]\n')
    ok(json.loads(go().stdout) == [["VO_01", "單于來了，下雪。"]], "el_tts：没有 narr.json 就读 NARR，去掉断句符号")
    put(os.path.join(tmp, "tts", "vo_lines.json"), json.dumps([dict(id="VO_01", shot="01", txt="單于來了，下雪。", say="蟬于來了，下雪。")]))
    ok(json.loads(go().stdout) == [["VO_01", "蟬于來了，下雪。"]], "el_tts：有 say 就拿真正送去念的字比")


def test_cover(tmp):
    print("cover_long.py")
    from PIL import Image
    b = os.path.join(tmp, "封", "build"); os.makedirs(b)
    shutil.copy(os.path.join(SCRIPTS, "longfilm", "cover_long.py"), b)
    Image.new("RGB", (1280, 704), (60, 50, 40)).save(os.path.join(tmp, "封", "暗.png")); Image.new("RGB", (1280, 704), (250, 250, 250)).save(os.path.join(tmp, "封", "亮.png"))
    def go(*covers):
        put(os.path.join(b, "film_config.py"), "COVERS = %r\n" % (list(covers),))
        r = subprocess.run([sys.executable, "cover_long.py"], cwd=b, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout + r.stderr
    good = dict(out="封面_中文.jpg", src="暗.png", lines=[("小字", 76, "warm"), ("大字", 190, "gold")])
    rc, o = go(good, dict(out="封面_en.jpg", src="暗.png"))
    ok(rc == 0 and Image.open(os.path.join(tmp, "封", "封面_中文.jpg")).size == (1920, 1080) and os.path.isfile(os.path.join(tmp, "封", "封面_en_320px.png")), "暗底大字：不报，出 1920×1080 和小图" + ("" if rc == 0 else o[-400:]))
    ok("太亮" in go(dict(good, src="亮.png", depth=0.2))[1], "字压在亮底上：报")
    ok("片长盖住" in go(dict(good, side="right", bottom=1050))[1] and "片长盖住" not in go(dict(good, side="right"))[1], "字压到右下角：报；放右边的缺省位置不报")
    ok("放不下" in go(dict(good, lines=[("這一行字實在是太長了放不下", 190, "gold")]))[1], "字太长：报")


def main():
    tmp = tempfile.mkdtemp(prefix="facts_")
    try:
        for t in (test_facts, test_episode, test_tables, test_cover):
            t(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print("全部通过" if not FAILS else "%d 条没过：\n  - %s" % (len(FAILS), "\n  - ".join(FAILS)))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
