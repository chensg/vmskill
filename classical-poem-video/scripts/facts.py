# -*- coding: utf-8 -*-
"""逐句核对：把讲述稿的每一句和它的出处原文摆在一起，**交给用户读稿（门禁一）之前**重读一遍。

    python facts.py <项目目录>                    出 核對表.md：每句旁白 + 查证记录那一条 + 原文前后文；并列出机器看得出的问题
    python facts.py <项目目录> sign "改了哪几处"   重读完签字，写进 查证记录.md 的「逐句核對」那一行

**为什么要有这一步**：《李清照》v1 把两批书箱的先后写反了，查证记录里有出处、引文也没错，
一路做到成片都没人发现，重读原文才看出来。机器比不出「先后写反」，所以它只负责把原文摆到眼前，
看先后、人物、数字、谁做的，是读的人的事。

机器查三样：旁白标的编号在查证记录里有没有；有没有哪句什么都没标；
查证记录里「」引的古文，在 一手源/（或 查证原文/）的原文档里找不找得到（异体字和标点不计）。

签字带着稿子的指纹。签完又改了旁白，`episode.py status / deliver` 会说「稿子改过，没重新核对」。
认两种稿子：表格有「旁白」和「查证」两列；或 **镜号** 下面 > 旁白〔F12〕。
"""
import ast
import datetime
import glob
import hashlib
import os
import re
import sys

ID = r"[A-Z]{1,2}\d+[a-z]?"
DEF = re.compile(r"^\s*(\|\s*|#{2,5}\s+|[-*]\s+)\**(%s)\**(?=[\s|：:．.、）)】*])(.*)$" % ID)
LINE = re.compile(r"(?m)^> 逐句核對：(.*)$")
UNSIGNED = "> 逐句核對：未簽（讀稿前跑 facts.py，對著 核對表.md 把每句和原文重讀一遍）"
VARIANT = str.maketrans("爲衆裏綫説敎吿卽旣淸内强峯羣啓眞鬭鬪靑温牀産", "為眾裡線說教告即既清內強峰群啟真鬥鬥青溫床產")
MARK = re.compile(r"〔[^〕]*〕|【[^】]*】|[（(](?:主持|[畫画]外)[^）)]*[）)]|\*\*|＋\[詩\]")


def read(p):
    with open(p, encoding="utf-8", errors="replace") as f:
        return f.read()


def simp(s):
    """繁→简，一字对一字（位置不变）。原文档常是简体网页，引文是繁体。用 Windows 自带的表；别的系统原样返回。"""
    if os.name != "nt" or not s:
        return s
    import ctypes
    buf = ctypes.create_unicode_buffer(len(s) + 1)
    n = ctypes.windll.kernel32.LCMapStringEx("zh-CN", 0x02000000, s, len(s), buf, len(s), None, None, 0)
    return buf[:n] if n == len(s) else s


def norm(s):
    return simp(re.sub(r"[^㐀-鿿A-Za-z0-9]", "", s).translate(VARIANT)).replace("於", "于").replace("後", "后").replace("嘉佑", "嘉祐").lower()


def digest(text):
    return hashlib.sha1(re.sub(r"[^㐀-鿿A-Za-z0-9]", "", text).encode("utf-8")).hexdigest()[:10]


def plain(t):
    """去掉网页标签和维基模板标记：{{專|柔福帝姬}} → 柔福帝姬；〈注〉和正文之间的标记不该把引文夹断。"""
    t = re.sub(r"<(?:script|style)\b.*?</(?:script|style)>", "", t, flags=re.S | re.I)
    t = re.sub(r"</?[A-Za-z][^>]*>", "", t)
    for _ in range(3):                                   # 模板会套模板
        t = re.sub(r"\{\{[^{}|]*\|([^{}]*)\}\}", lambda m: m.group(1).split("|")[0], t)
    t = re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]", r"\1", t)
    return re.sub(r"\{\{[^{}]*\}\}|-\{|\}-", "", t)


def script_path(proj):
    c = [p for p in glob.glob(os.path.join(proj, "讲述稿*.md")) if re.fullmatch(r"讲述稿(_v[\d.]+)?\.md", os.path.basename(p))]
    return max(c, key=os.path.getmtime) if c else None


def rows(md):
    """[(镜号, 旁白, 出处格原文)]。表格优先；没有就读「**镜号**」下面的 > 行。"""
    out, col = [], None
    for ln in md.splitlines():
        if not ln.startswith("|"):
            col = None
            continue
        c = [x.strip() for x in ln.strip().strip("|").split("|")]
        v = [i for i, x in enumerate(c) if "旁白" in x]
        q = [i for i, x in enumerate(c) if re.search("查[证證]", x)]
        if v and q:
            col = (v[0], q[0], len(c))
        elif col and len(c) >= col[2] and not set("".join(c)) <= set("-: "):
            out.append((c[0], MARK.sub("", c[col[0]]).strip(), c[col[1]]))
    if out:
        return out
    shot = None
    for ln in md.splitlines():
        m = re.match(r"\*\*(?:鏡|镜)?\s*(\d+[a-z]?)\*\*", ln)
        if m:
            shot = m.group(1)
        elif ln.startswith("#"):
            shot = None
        elif ln.startswith(">") and shot:
            out.append((shot, MARK.sub("", ln[1:]).strip(), " ".join(re.findall(r"〔([^〕]*)〕", ln))))
    return out


def records(*texts):
    """编号 → 查证记录那一条的全文。表格行就是那一行；标题式的（### F2 …）带上下面几行。"""
    rec = {}
    for t in texts:
        cur = None
        for ln in t.splitlines():
            m = DEF.match(ln)
            if m:
                cur = m.group(2) if m.group(1).strip() != "|" else None
                rec.setdefault(m.group(2), m.group(3).strip(" |"))
            elif ln.startswith("#"):
                cur = None
            elif cur:
                rec[cur] += "\n" + ln.strip()
    return rec


def sources(proj):
    """[(档名, 原文)]：目录名带「一手」或「原文」的那几个。"""
    out = []
    for d in sorted(os.listdir(proj)):
        if re.search("一手|原文", d) and os.path.isdir(os.path.join(proj, d)):
            for root, _, fs in os.walk(os.path.join(proj, d)):
                for f in sorted(fs):
                    if f.lower().endswith((".txt", ".md", ".html", ".htm", ".wiki", ".json")):
                        out.append((f, plain(read(os.path.join(root, f)))))
    return out


def quotes(text):
    """引号里的古文，按省略号切开。太短的（四个字以内）到处都有，不比。"""
    out = []
    for q in re.findall(r"「([^」]+)」", text) + re.findall(r"“([^”]+)”", text):
        out += [x for x in re.split(r"…+|\.{3,}|／|→|\n", q) if len(re.findall(r"[㐀-鿿]", x)) >= 5 or len(re.findall(r"[A-Za-z]{2,}", x)) >= 3]
    return out


class Corpus:
    def __init__(self, src):
        self.src = [(f, t, norm(t)) for f, t in src]

    def find(self, frag, around=70):
        if not re.search(r"[㐀-鿿]", frag):
            around = 260                        # 外文一个字母算一个字，70 只有十来个词，看不出前后
        """(档名, 前后文) 或 None。"""
        k = norm(frag)
        for f, t, n in self.src:
            i = n.find(k)
            if i < 0:
                continue
            pos = [m.start() for m in re.finditer(r"[㐀-鿿A-Za-z0-9]", t)]
            a, b = pos[i], pos[i + len(k) - 1] + 1
            s = lambda x: re.sub(r"\s+", " ", x)
            return f, "…%s**%s**%s…" % (s(t[max(0, a - around):a]), s(t[a:b]), s(t[b:b + around]))
        return None


def narr(proj):
    """segment_config.py 里真正拿去录音的旁白（字面量才读得到）；没有就 None。"""
    try:
        tree = ast.parse(read(os.path.join(proj, "build", "segment_config.py")))
        for n in tree.body:
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "NARR":
                return "".join(x["txt"] for x in ast.literal_eval(n.value)) or None
    except (OSError, SyntaxError, ValueError, KeyError, TypeError):
        pass
    return None


def state(proj):
    """(ok / unsigned / stale / absent, 说明)。absent＝老片子，没有这一行。"""
    rec, doc = os.path.join(proj, "查证记录.md"), script_path(proj)
    m = LINE.search(read(rec)) if os.path.isfile(rec) else None
    if not m:
        return "absent", "没有「逐句核對」这一行"
    s = re.match(r"(\d{4}-\d\d-\d\d)｜稿 ([0-9a-f]{10})｜", m.group(1).strip())
    if not s:
        return "unsigned", "还没逐句核对"
    if doc and digest("".join(t for _, t, _ in rows(read(doc)))) != s.group(2):
        return "stale", "%s 签过，之后讲述稿的旁白改过，没重新核对" % s.group(1)
    v = narr(proj)
    if v and digest(v) != s.group(2):
        return "stale", "%s 签过，但 segment_config.py 里拿去录音的旁白和核对过的讲述稿不一样" % s.group(1)
    return "ok", "%s 已核对" % s.group(1)


def build(proj):
    """写 核對表.md。返回 (问题清单, 提醒清单, 稿子指纹)。"""
    doc, rp = script_path(proj), os.path.join(proj, "查证记录.md")
    if not doc:
        sys.exit("!!! 没有 讲述稿.md")
    if not os.path.isfile(rp):
        sys.exit("!!! 没有 查证记录.md")
    md = read(doc)
    rs = rows(md)
    if not rs:
        sys.exit("!!! 稿子里读不到旁白：要么表格有「旁白」「查证」两列，要么「**镜号**」下面 > 旁白〔F1〕")
    rec, corp = records(read(rp), md), Corpus(sources(proj))
    bad, warn, seen = [], [], {}
    fp = digest("".join(t for _, t, _ in rs))
    out = ["# %s：逐句核對表" % os.path.basename(os.path.abspath(proj)), "",
           "> facts.py 生成，別手改；稿 %s，%d 句。每句對著原文看四樣：**先後、人物、數字、誰做的**。" % (fp, len(rs)), ""]
    for shot, txt, cell in rs:
        ids = list(dict.fromkeys(re.findall(ID, cell)))
        out += ["## 鏡 %s" % shot, "", txt, ""]
        if not ids:
            out += ["- ⚠ 沒標編號" + ("（寫的是：%s）" % cell if cell else ""), ""]
            warn.append("鏡 %s 沒標編號：%s" % (shot, txt[:24]))
        for i in ids:
            if i not in rec:
                bad.append("鏡 %s 標了 %s，查证记录里沒有這一條" % (shot, i))
                out += ["- ⚠ %s：查证记录裡沒有" % i]
                continue
            out += ["- **%s** %s" % (i, re.sub(r"\s*\n\s*", " ", rec[i])[:400])]
            if i not in seen:
                seen[i] = [(q, corp.find(q)) for q in quotes(rec[i])] if corp.src else []
                for q, hit in seen[i]:
                    if not hit:
                        warn.append("%s「%s」在原文檔裡找不到：引文就去對原文，自己的話不用管" % (i, q[:30]))
            for q, hit in seen[i]:
                out += ["  - 原文（%s）：%s" % hit if hit else "  - ⚠ 原文檔裡找不到「%s」" % q]
        out += [""]
    with open(os.path.join(proj, "核對表.md"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))
    if not corp.src:
        warn.append("沒有 一手源/ 或 查证原文/：引文沒法自動比，核對表裡也擺不出原文，要自己打開出處看")
    return bad, warn, fp, len(rs)


def sign(proj, note):
    bad, _, fp, n = build(proj)
    if bad:
        sys.exit("!!! 先補齊這幾處再簽：\n  " + "\n  ".join(bad))
    p = os.path.join(proj, "查证记录.md")
    with open(p, encoding="utf-8", newline="") as f:
        t = f.read()
    line = "> 逐句核對：%s｜稿 %s｜%d 句；%s" % (datetime.date.today().isoformat(), fp, n, note)
    nl = "\r\n" if "\r\n" in t else "\n"
    if LINE.search(t):
        t = re.sub(r"(?m)^> 逐句核對：[^\r\n]*", lambda m: line, t, count=1)
    else:
        head, _, rest = t.partition(nl)
        t = head + nl + nl + line + nl + rest
    with open(p, "w", encoding="utf-8", newline="") as f:
        f.write(t)
    print("已簽：" + line[2:])


def main(argv):
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    if not argv or argv[0].startswith("-"):
        sys.exit(__doc__)
    proj = os.path.abspath(argv[0])
    if len(argv) > 1:
        if argv[1] != "sign" or len(argv) < 3 or not argv[2].strip():
            sys.exit('签字要写一句核对了什么、改了哪几处：python facts.py <项目目录> sign "…"')
        return sign(proj, argv[2].strip().replace("\n", " "))
    bad, warn, fp, n = build(proj)
    for x in bad:
        print("!! " + x)
    for x in warn:
        print("提醒 " + x)
    print("核對表.md：%d 句，缺編號定義 %d 處，提醒 %d 條；%s。重讀完：python facts.py <项目目录> sign \"改了哪几处\"" % (n, len(bad), len(warn), state(proj)[1]))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main(sys.argv[1:])
