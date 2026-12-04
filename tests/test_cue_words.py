"""回归：CUE_WORDS（逐词时间换屏）和 SUB_PRIMARY / SUB_OUTLINE / SUB_SHADOW（烧录字幕 M 样式覆盖）。

    python tests/test_cue_words.py

2026-12-02 赵娥 Short（Zelva 式 2~3 词一跳黄字）加的。逐条验：
  - 不给 CUE_WORDS 时照旧按字数分屏（旧片不变）
  - 给了就按逐词起点换屏，第一屏从字幕窗起点开始，最后一屏到字幕窗终点
  - 屏数和起点个数对不上时退回按字数分（不静默错位）
  - SUB_PRIMARY 等不给时 M 样式和改动前逐字相同；给了只改那几格
VMSKILL_SCRIPTS 指到改坏的副本可以验这套测试会不会红。
"""
import contextlib, importlib.util, io, os, shutil, sys, tempfile
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts")
FAILS = []


def ok(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    argv, sys.argv = sys.argv, [path]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(m)
    finally:
        sys.argv = argv
    return m


tmp = tempfile.mkdtemp()
try:
    proj = os.path.join(tmp, "lib", "片"); build = os.path.join(proj, "build")
    os.makedirs(build); os.makedirs(os.path.join(proj, "素材"))
    for f in ("make_story_v.py", "story_core.py"):
        shutil.copy(os.path.join(SCRIPTS, f), os.path.join(build, f))
    os.chdir(build)
    M = load(os.path.join(build, "make_story_v.py"), "msv")
    txt = "She grabs‖his horse,‖and runs."

    # 1 不给 CUE_WORDS：按字数分，和改动前一样
    M.CUE_WORDS = {}
    a = M.cue_times(10.0, 13.0, txt)
    ok(len(a) == 3 and abs(a[0][0] - 10.0) < 1e-9 and abs(a[-1][1] - 13.0) < 1e-9, "没有 CUE_WORDS：三屏、首尾贴字幕窗")
    w = [len(c.replace(" ", "")) for c in ("She grabs", "his horse,", "and runs.")]
    ok(abs((a[0][1] - a[0][0]) - 3.0 * len("She grabs") / sum(len(c) for c in ("She grabs", "his horse,", "and runs."))) < 1e-6,
       "没有 CUE_WORDS：第一屏时长按字数比例")

    # 2 给 CUE_WORDS：按逐词起点（相对说话开始；字幕窗起点＝说话起点−0.10）
    M.CUE_WORDS = {txt: [0.0, 0.8, 1.9]}
    b = M.cue_times(10.0, 13.0, txt)
    ok([round(x[0], 3) for x in b] == [10.0, 10.9, 12.0], "CUE_WORDS：屏起点 = 说话起点 + 词起点 %s" % [round(x[0], 3) for x in b])
    ok(abs(b[-1][1] - 13.0) < 1e-9 and all(abs(b[k][1] - b[k + 1][0]) < 1e-9 for k in range(2)), "CUE_WORDS：屏屏相接、最后一屏到窗尾")
    c0 = M.cue_times(0.0, 3.0, txt)                       # 0 秒开口：字幕窗从 0 起，说话起点也是 0
    ok(round(c0[1][0], 3) == 0.8, "CUE_WORDS：0 秒开口那一句不多加 0.10（%s）" % round(c0[1][0], 3))

    # 3 屏数对不上：退回按字数
    M.CUE_WORDS = {txt: [0.0, 0.8]}
    d = M.cue_times(10.0, 13.0, txt)
    ok([round(x[0], 3) for x in d] == [round(x[0], 3) for x in a], "CUE_WORDS 屏数对不上：退回按字数分")

    # 4 M 样式
    M.SUB_PRIMARY = M.SUB_OUTLINE = M.SUB_SHADOW = None
    base = M._style("M", M.SUB_FS, M.POLARITY, 2)
    ok(M._sub_m_style() == base, "不给 SUB_PRIMARY 等：M 样式和原来逐字相同")
    M.SUB_PRIMARY, M.SUB_OUTLINE, M.SUB_SHADOW = "&H0028C8F5", 6, 2
    f, g = base.split(","), M._sub_m_style().split(",")
    ok(g[3] == g[4] == "&H0028C8F5" and g[16] == "6" and g[17] == "2", "SUB_PRIMARY/OUTLINE/SHADOW 落在字色、描边、阴影那几格")
    ok([x for i, x in enumerate(g) if i not in (3, 4, 16, 17)] == [x for i, x in enumerate(f) if i not in (3, 4, 16, 17)],
       "其余各格不动")
    ok("_sub_m_style()" in open(os.path.join(build, "story_core.py"), encoding="utf-8").read(), "styles_block 用的是 _sub_m_style()")
finally:
    os.chdir(ROOT)
    shutil.rmtree(tmp, ignore_errors=True)

# ---- cue_words.py（量逐词时间的工具）：纯函数部分，不跑 whisper ----
print("cue_words.py")
cw = load(os.path.join(SCRIPTS, "cue_words.py"), "cue_words_t")
s = cw.split_words("Whatever our souls are made of,", 3)
ok(s == [["Whatever", "our", "souls"], ["are", "made", "of,"]], "按 3 词一屏分（%s）" % s)
ok(cw.split_words("his and mine are the same.", 3) == [["his", "and", "mine"], ["are", "the", "same."]], "第二句也是两屏")
heard = [("his", 0.05, 0.2), ("and", 0.2, 0.4), ("mine", 0.4, 0.6), ("are", 0.62, 0.8), ("the", 0.8, 0.9), ("same.", 0.9, 1.2)]
o = cw.align([["his", "and", "mine"], ["are", "the", "same."]], heard)
ok(o == [0.0, 0.57] and all(type(x) is float for x in o), "每屏起点＝该屏第一个词相对首词的时间，打印成普通 float（%r）" % (o,))
src = open(os.path.join(SCRIPTS, "cue_words.py"), encoding="utf-8").read()
ok("PAD" in src and "np.concatenate" in src, "短句前后垫静音再转写")
sil = os.path.join(tempfile.mkdtemp(), "s.mp3")
import subprocess as _sp
_sp.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-t", "1.5", sil], check=True)
ok(cw.max_db(sil) < -60, "整条静音的旁白量得出来（12-04 切坏的 VO_02 就是 -91 dB）")

print("\n%s" % ("全过" if not FAILS else "失败 %d 条" % len(FAILS)))
sys.exit(1 if FAILS else 0)
