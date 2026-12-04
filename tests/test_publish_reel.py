"""回归：publish.py check --reel（名句片发 TikTok / Instagram）。

    python tests/test_publish_reel.py

2026-12-04 名句片试点 1 加的：原来的 check 只认 YouTube 和国内平台，名句片怎么写都过不了。逐条验：
  - 有 ## TikTok 和 ## Instagram、各一条标题、英文 AI 声明 → 通过；不要 YouTube 关键词、不要中文 AI 声明
  - 少一块 → 不过
  - Instagram 话题超过 5 个 → 不过
  - 没有英文 AI 声明 → 不过
  - 不加 --reel 时，TikTok / Instagram 块不影响老片子的量法
VMSKILL_SCRIPTS 指到改坏的副本可以验这套测试会不会红。
"""
import contextlib, importlib.util, io, os, sys, tempfile
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.environ.get("VMSKILL_SCRIPTS") or os.path.join(ROOT, "classical-poem-video", "scripts")
FAILS = []


def ok(cond, what):
    print(("  ok   " if cond else "  FAIL ") + what)
    if not cond:
        FAILS.append(what)


spec = importlib.util.spec_from_file_location("publish", os.path.join(SCRIPTS, "publish.py"))
pub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pub)

TT = "## TikTok\n- 标题：Whatever our souls are made of…\n- 话题：#a #b\n\nA caption line.\n\n"
IG = "## Instagram\n- 标题：Whatever our souls are made of…\n- 话题：#a #b #c\n\nA caption line.\n\n"
AI = "Visuals are AI-generated.\n"


def run(text, **kw):
    d = tempfile.mkdtemp()
    p = os.path.join(d, "发布文案.md")
    with open(p, "w", encoding="utf-8") as f:
        f.write("# t\n\n" + text)
    with contextlib.redirect_stdout(io.StringIO()):
        return pub.check(p, **kw)


ok(run(TT + IG + AI, reel=True), "两块齐、英文 AI 声明 → 通过（不要 YouTube 关键词、不要中文声明）")
ok(not run(TT + AI, reel=True), "少了 Instagram 块 → 不过")
ok(not run(TT + IG.replace("#a #b #c", "#a #b #c #d #e #f") + AI, reel=True), "Instagram 话题 6 个 → 不过")
ok(not run(TT + IG, reel=True), "没有英文 AI 声明 → 不过")
ok(not run(TT + IG.replace("Whatever our souls", "不管灵魂") + AI, reel=True), "标题里有中文 → 不过")
ok(not run(TT + IG + AI), "不加 --reel：只有 TikTok/Instagram 块的文案按老规矩不过（没有 YouTube 那几块）")

print("\n%s" % ("全部通过" if not FAILS else "失败 %d 条" % len(FAILS)))
sys.exit(1 if FAILS else 0)
