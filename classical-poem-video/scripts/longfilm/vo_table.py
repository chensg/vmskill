# -*- coding: utf-8 -*-
"""长片的旁白表：讲述稿.md → vo_lines.json（film.py 和配音都读它）。

    python vo_table.py [--proj 项目目录]        # 在 build/ 里跑不用带参数；改稿后重跑

- 旁白只认镜头行下面以 "> " 开头的行，｜ 分字幕句。**一镜一条**：同一镜写了几行就接成一条
  （孝莊镜 23 是「故事」「看法」两行，照旧脚本一行一条，film.py 只留最后一行，故事整段消失）。
- 稿子里给人看的标记全部去掉：【觀點 N】、（主持畫外…）、〔出处〕、⚠、**、＋[詩]。去不干净就停，不写文件。
- txt / subs 是字幕用的原字；say 是送去配音的文本：去引号书名号、换同音字（film_config.py 的 SAY_SUBS）、转简体（装了 opencc 才转）。
- 编号跟着镜号走（VO_16a），插一镜不会让后面的录音全部对错行；已有的表里这一镜叫什么就还叫什么。
- 顺带报三件事：主持人的看法句（对稿头的总表）、[主持] 镜哪几条估计会超过一段对口型的上限、哪几条改了字要重录。
  要重录的记在 build/vo/_recorded.json，**换了新录音才会消**：重跑几遍都照报，film.py check 和 episode.py deliver 也报。
  听过觉得不用重录的：python film.py check --ok VO_12 VO_30。
"""
import argparse, io, json, os, re, sys

sys.stdout.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
for d in (HERE, os.path.dirname(HERE), os.path.expanduser("~/.claude/skills/classical-poem-video/scripts")):
    if os.path.isfile(os.path.join(d, "film.py")):
        sys.path.insert(0, d); break
import film as F  # noqa: E402

STRIP = [(r"【[^】]*】", ""), (r"〔[^〕]*〕", ""), (r"[（(](?:主持|[畫画]外)[^）)]*[）)]", ""), (r"⚠\s*", ""), (r"\*\*", ""),
         (r"＋\[[^\]]*\]", "")]
QUOTES = r"[「」『』〈〉《》“”]"
SEC_PER_CHAR = 0.25          # 主持人那条声音实测 0.24~0.29 秒/字（含停顿）


def strip(t):
    for a, b in STRIP:
        t = re.sub(a, b, t)
    return t.strip()


def to_simplified():
    try:
        import opencc
    except ImportError:
        print("!! 没装 opencc，say 保持繁体（豆包、VoxCPM2 送简体更稳：pip install opencc）")
        return lambda s: s
    cc = opencc.OpenCC("t2s")
    return lambda s: cc.convert(s).replace("著", "着")


def parse(body):
    """[(镜号, 标签, 旁白原文)]，同镜几行用 ｜ 接起来；没有旁白的镜不在里面。"""
    out, cur = [], None
    for ln in body.splitlines():
        m = re.match(F.C.SHOT_RE, ln)
        if m:
            cur = [m.group(1), m.group(2), []]; out.append(cur); continue
        if ln.startswith("## "):
            cur = None
        elif ln.startswith(">") and cur is not None and ln[1:].strip():
            cur[2].append(ln[1:].strip())
    return [(n, tag, "｜".join(x.strip("｜") for x in ls)) for n, tag, ls in out if ls]


def to_say(t, simp):
    """送去配音的文本：去引号书名号、换同音字、转简体。"""
    t = re.sub(QUOTES, "", t)
    for a, b in F.C.SAY_SUBS:
        t = t.replace(a, b)
    return simp(t)


def build(body, old, simp):
    ids = {v["shot"]: v["id"] for v in old}
    rows = []
    for n, tag, raw in parse(body):
        txt = strip(raw)
        subs = [x.strip() for x in txt.split("｜") if x.strip()]
        rows.append({"id": ids.get(n, "VO_" + n), "shot": n, "txt": "".join(subs), "subs": subs, "say": to_say("".join(subs), simp),
                     "chars": len(F.CJK.findall(txt)), "host": tag.startswith("主持")})
    left = [r["shot"] for r in rows if F.MARKS.search(r["txt"] + r["say"])]
    if left:
        F.die("镜 %s 的旁白里还有去不掉的标记，会被念出来 —— 看看稿子那几行的括号是不是写岔了" % "、".join(left))
    empty = [r["shot"] for r in rows if not r["txt"]]
    if empty:
        F.die("镜 %s 去掉标记以后没有字了" % "、".join(empty))
    seen = [r["id"] for r in rows]
    twice = sorted({i for i in seen if seen.count(i) > 1})
    if twice:
        F.die("旁白编号撞了：%s（旧表的编号和新镜号重名；把旧 vo_lines.json 挪走再跑）" % "、".join(twice))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--proj"); ap.add_argument("--config")
    a = ap.parse_args()
    proj = os.path.abspath(a.proj or (os.path.dirname(HERE) if os.path.basename(HERE) == "build" else os.getcwd()))
    F.load_config(os.path.abspath(a.config or os.path.join(proj, "build", "film_config.py")), proj)
    body = F.body_text(io.open(F.P(F.C.SCRIPT), encoding="utf-8").read())
    dst = F.P(F.C.VO_LINES)
    old = json.load(io.open(dst, encoding="utf-8")) if os.path.isfile(dst) else []
    simp = to_simplified()
    rows = build(body, old, simp)
    if not rows:
        F.die("正文里一条旁白都没读到（旁白要写成镜头行下面的 > 开头的行）")
    # 先对账再覆盖旧表：第一次记账时，旧表里那句就是录音录的那句，覆盖了就没处找
    redo, dots, _ = F.recorded(F.P(F.C.VO_DIR), {r["id"]: r["say"] for r in rows},
                               {v["id"]: v.get("say") or to_say(v.get("txt", ""), simp) for v in old}, simp)
    with io.open(dst, "w", encoding="utf-8", newline="\n") as f:
        json.dump(rows, f, ensure_ascii=False, indent=1)
    tot = sum(r["chars"] for r in rows)
    print("旁白 %d 条、%d 字，估 %.1f 分钟 → %s" % (len(rows), tot, tot * SEC_PER_CHAR / 60 + len(rows) * F.C.GAP / 60, dst))
    views = [(n, re.sub(r"^.*?】", "", x)) for n, _, raw in parse(body) for x in re.findall(r"【(?:觀點|观点)[^】]*】[^〔【]*", raw)]
    if views:
        print("主持人的看法 %d 处（要和稿头的总表一条条对上，用户重点看这些）：" % len(views))
        for n, x in views:
            print("  鏡 %s  %s" % (n, strip(x).replace("｜", "")))
    hosts = [r for r in rows if r["host"]]
    if hosts:
        print("主持人出镜 %d 次、估 %.0f 秒：%s" % (len(hosts), sum(r["chars"] for r in hosts) * SEC_PER_CHAR,
                                            "、".join("%s（%.0f 秒）" % (r["shot"], r["chars"] * SEC_PER_CHAR) for r in hosts)))
    for r in hosts:
        if r["chars"] * SEC_PER_CHAR > F.HOST_MAX:
            print("!! 鏡 %s 估 %.0f 秒，一段对口型最多 %.1f 秒：在稿子里拆成 %sa / %sb" % (r["shot"], r["chars"] * SEC_PER_CHAR, F.HOST_MAX, r["shot"], r["shot"]))
    if dots:
        print("只改了标点、录音没换（停顿可能不一样，不算缺）：" + "、".join(dots))
    for i, x, y in redo:
        print("   %s %s" % (i, F.differ(x, y)))
    if redo:
        print("!! 改了字、录音还是旧的，要重录（主持镜还要重出对口型）：%s。听过觉得不用重录：python film.py check --ok <编号…>"
              % "、".join(i for i, _, _ in redo))


if __name__ == "__main__":
    main()
