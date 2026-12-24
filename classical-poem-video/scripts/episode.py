# -*- coding: utf-8 -*-
"""一支片子的三件杂事。都**只看文件**，不 import、不 exec 引擎和配置，所以不走引擎的片子也能用。

    python episode.py new <项目目录> --type short|long|quote [--title 片名]
    python episode.py status <项目目录>
    python episode.py deliver <项目目录> [--video 成片.mp4] [--type short|long|quote] [--mono | --en-only] [-v]
        --en-only：只出英文、英文旁白当主轨的片子（第二频道）：同名 .srt 就是英文字幕，不要独立英文轨和第二张封面

new      建 <项目>/build/ 和 素材/，从本脚本所在的 scripts/ 复制常用工具和预设（presets/）：
         Short＝讲述模板 + 引擎 + segment_config.py；长片＝film.py + 生成工具 + film_config.py / vid_prompts.py /
         music_prompts.py。再生成讲述稿 / 查证记录 / 素材处理说明的骨架；
         记下引擎的提交号。**已有的文件一个都不覆盖。**
status   二十行左右：稿子、门禁、旁白、素材、中间件、交付物各到哪一步了。接手一支片先跑它。
deliver  交付前能用机器验的那些：封装、响度、片长、字幕、英文轨、封面、发布文案、章节时间码、门禁、素材来源表。
         长片再问一遍 film.py check：缺画面、录音还是旧稿的不放行；[生] 镜缺影片、拿别的顶着的点名提醒。
         **只打印没过的**，`-v` 连通过的一起打印；全过退出码 0。
         人才判得了的（好不好听、画面对不对）还在 references/checklist.md。

status / deliver 量时长和响度要 ffmpeg、ffprobe 在 PATH 上。
"""
import ast
import datetime
import glob
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facts  # noqa: E402  逐句核对的签字

for _s in (sys.stdout, sys.stderr):        # stderr 也转：sys.exit("中文") 走它
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")
HERE = os.path.dirname(os.path.abspath(__file__))
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
AUD_EXT = (".mp3", ".wav", ".m4a")
MEDIA_EXT = IMG_EXT + AUD_EXT + (".mp4", ".mov", ".webm", ".mkv", ".gif", ".tif", ".tiff", ".flac", ".ogg")
# 这些名字的 mp4 不是上传件：留档件、检查片、段用文件、草稿
SKIP_VIDEO = re.compile(r"多音轨|预览|預覽|检查|檢查|草稿|分部|段用|480p|_tmp|check", re.I)
COMMON = ["vo_trim.py", "publish.py", "runlog.py", "chatcut_dl.py", "narr_build.py", "el_tts.py", "vox_tts.py",
          "comfy_gen.py", "el_web_image.py", "el_web_image.js", "upscale.py"]
# Short 走讲述引擎（模板 + story_core）；长片走 film.py（整片合成）+ longfilm/ 里的生成工具
BY_TYPE = {"short": ["story_core.py", "make_story_v.py", "film.py", "longfilm/anyflow.py", "longfilm/fvsr_batch.py"],
           "long": ["film.py"] + ["longfilm/" + f for f in ("pika_seedvr2.py", "run_pika.py", "mm_music.py", "sep_vocals.py",
                                                           "frame_strips.py", "fish_en.py", "anyflow.py", "fvsr_batch.py", "vo_table.py", "cover_long.py", "host_kit.py")],
           # 名句片：讲述引擎 + 参考图生影片（comfy_gen video 首幀写 @角色）+ Fish 女声 + 逐词字幕
           "quote": ["story_core.py", "make_story_v.py", "cue_words.py"]
                    + ["longfilm/" + f for f in ("fish_en.py", "mm_music.py", "sep_vocals.py")]}
# 预设：(presets/ 里的文件, 落到 build/ 里叫什么)
PRESETS = {"short": [("segment_config_short_v2.py", "segment_config.py"), ("vid_prompts.py", "vid_prompts.py")],
           "long": [("film_config_long.py", "film_config.py"), ("vid_prompts.py", "vid_prompts.py"),
                    ("music_prompts.py", "music_prompts.py")],
           "quote": [("segment_config_quote.py", "segment_config.py")]}
SIZE = {"short": (1080, 1920), "long": (1920, 1080), "quote": (1080, 1920)}
COVER_MAX = 2 * 1024 * 1024          # YouTube 缩略图上限 2MB
LUFS_TARGET, LUFS_TOL = -15.0, 1.0   # 平台标准 −14~−16


# ---------------- 读文件的小工具 ----------------
def load_config(path):
    """从 segment_config.py 里捞**字面量**赋值（ast，不执行）。算出来的值（循环里拼的 SHOTS 之类）拿不到，也不需要。"""
    out = {}
    try:
        tree = ast.parse(open(path, encoding="utf-8").read())
    except (OSError, SyntaxError):
        return out
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        tgt = node.targets[0]
        try:
            val = ast.literal_eval(node.value)
        except Exception:
            if isinstance(tgt, ast.Name):
                out.setdefault("__computed__", set()).add(tgt.id)
            continue
        if isinstance(tgt, ast.Name):
            out[tgt.id] = val
        elif isinstance(tgt, ast.Tuple) and isinstance(val, tuple) and len(tgt.elts) == len(val):
            for e, v in zip(tgt.elts, val):
                if isinstance(e, ast.Name):
                    out[e.id] = v
    return out


def find_configs(proj):
    """项目里的 segment_config.py：不分段的在 build/，分段的一段一个目录。"""
    hits = sorted(set(glob.glob(os.path.join(proj, "*", "segment_config.py"))))
    return [(os.path.dirname(p), load_config(p)) for p in hits]


def media(path):
    """(时长, streams)；读不了返回 (None, [])。"""
    try:
        p = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        j = json.loads(p.stdout or "{}")
        return float(j["format"]["duration"]), j.get("streams", [])
    except (OSError, ValueError, KeyError):
        return None, []


def lufs(path):
    """整体响度，和引擎的 integrated_lufs 同一种量法。"""
    try:
        p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-map", "0:a:0", "-af",
                            "loudnorm=print_format=json", "-f", "null", "-"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        return float(json.loads(p.stderr[p.stderr.rfind("{"):p.stderr.rfind("}") + 1])["input_i"])
    except (OSError, ValueError, KeyError):
        return None


def find_videos(proj):
    """候选上传件：项目根和 成片/ 里的 mp4，去掉留档件、检查片、草稿。新的在前。"""
    c = []
    for d in (proj, os.path.join(proj, "成片")):
        for p in glob.glob(os.path.join(d, "*.mp4")):
            n = os.path.basename(p)
            if not n.startswith("_") and not SKIP_VIDEO.search(n):
                c.append(p)
    return sorted(c, key=os.path.getmtime, reverse=True)


def sidecars(video):
    """成片旁边的中文字幕、英文字幕、英文音轨。找不到的是 None。"""
    stem, d = os.path.splitext(video)[0], os.path.dirname(video)
    def first(cands):
        return next((p for p in cands if os.path.isfile(p)), None)
    zh = first([stem + ".srt", stem + ".zh.srt"])
    en = first([stem + ".en.srt", stem + "_en.srt", stem + ".eng.srt"]
               + [p for p in glob.glob(os.path.join(d, "*.srt")) if re.search(r"(?i)[._](en|eng)\.srt$", p)])
    au = first([stem + "_音轨_eng.m4a"]
               + [p for p in glob.glob(os.path.join(d, "*.m4a")) if re.search(r"(?i)eng|英文|[._]en[._]", os.path.basename(p))])
    return zh, en, au


TS = re.compile(r"(\d+):(\d\d):(\d\d)[,.](\d{3})\s*-->\s*(\d+):(\d\d):(\d\d)[,.](\d{3})")


def srt_info(path):
    """(条数, 最后一条的结束秒)。"""
    try:
        t = open(path, encoding="utf-8-sig", errors="replace").read()
    except OSError:
        return 0, 0.0
    m = TS.findall(t)
    if not m:
        return 0, 0.0
    h, mi, s, ms = (int(x) for x in m[-1][4:])
    return len(m), h * 3600 + mi * 60 + s + ms / 1000.0


NOT_COVER = re.compile(r"候选|候選|备选|備選|草稿|旧|舊|备份|備份|candidate|draft|old|backup|bak|_\d+px", re.I)


def covers(proj):
    """交付用的封面。文件名带「封面」、但**候选 / 备份 / 下划线开头**的不算 ——
    2026-11-13 塔妮娅 Short 项目根里的 `封面候选_A.png` 被当成第三张封面数了进去。"""
    out = []
    for d in (proj, os.path.join(proj, "成片"), os.path.join(proj, "封面")):
        for p in glob.glob(os.path.join(d, "*")):
            b = os.path.basename(p)
            if "封面" in b and p.lower().endswith(IMG_EXT) and not b.startswith("_") and not NOT_COVER.search(b):
                out.append(p)
    return sorted(set(out))


def is_skeleton(path):
    """查证记录只剩 new 铺的骨架（标题、引用说明、空行）—— 算「没写」。"""
    try:
        text = open(path, encoding="utf-8").read()
    except OSError:
        return True
    return not [l for l in text.splitlines() if l.strip() and not l.lstrip().startswith(("#", ">")) and not re.match(r"\|\s*(编号|-)", l)]


def project_title(proj, cfgs):
    """片名：segment_config 的 TITLE → film_config 的 TITLE_BIG 第一行 → 最新讲述稿的「# 」标题 → 目录名。
    长片没有 segment_config，原来直接落到目录名（徐燦显示《徐燦》而不是《拙政園的山茶》）。"""
    t = next((c.get("TITLE") for _, c in cfgs if c.get("TITLE")), None)
    if t:
        return t
    fc = load_config(os.path.join(proj, "build", "film_config.py"))
    big = re.sub(r"\{[^}]*\}", "", str(fc.get("TITLE_BIG", "")).split("\\N")[0]).strip()
    if big and "__TITLE__" not in big:
        return big
    docs = sorted(glob.glob(os.path.join(proj, "讲述稿*.md")), key=os.path.getmtime, reverse=True)
    for p in [d for d in docs if not re.search(r"(?i)_en\.md$", d)]:
        m = re.search(r"(?m)^#\s+(.+?)\s*$", open(p, encoding="utf-8").read())
        if m and m.group(1).strip() != os.path.basename(proj):
            return m.group(1).strip()
    return os.path.basename(proj)


def chapter_runs(text):
    """简介里的章节时间码，按「时间又从头开始」切成几组（中文简介一组、英文简介一组）。"""
    runs, cur = [], []
    for m in re.finditer(r"(?m)^\s*[-*]?\s*(\d{1,2}):(\d{2})(?::(\d{2}))?\s+\S", text):
        a, b, c = m.group(1), m.group(2), m.group(3)
        t = int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
        if cur and t <= cur[-1]:
            runs.append(cur); cur = []
        cur.append(t)
    if cur:
        runs.append(cur)
    return runs


def is_library_root(d):
    """底下有两个以上带 素材/ 或 build/ 的子目录 —— 这是片库根，不是一支片子。"""
    n = 0
    for s in os.listdir(d) if os.path.isdir(d) else []:
        p = os.path.join(d, s)
        if os.path.isdir(os.path.join(p, "素材")) or os.path.isdir(os.path.join(p, "build")):
            n += 1
    return n >= 2


def vo_have(cfgdir, cfg, sub):
    """NARR 里点到的旁白，在 <cfgdir>/<sub>/ 里到了几条。返回 (到了, 总数, 缺的)。"""
    want = [n["vo"] for n in cfg.get("NARR", []) if isinstance(n, dict) and "vo" in n]
    miss = []
    for v in want:
        base = os.path.splitext(v)[0] if v.lower().endswith(AUD_EXT) else v
        if not any(os.path.isfile(os.path.join(cfgdir, sub, base + e)) for e in AUD_EXT):
            miss.append(base)
    return len(want) - len(miss), len(want), miss


def clips_have(proj, cfg):
    want = []
    for c in cfg.get("CLIPS", []):
        if isinstance(c, dict):
            want += [c[k] for k in ("src", "video") if isinstance(c.get(k), str)]
    want = sorted(set(want))
    miss = [w for w in want if not os.path.isfile(os.path.join(proj, "素材", w))]
    return len(want) - len(miss), len(want), miss


def short_list(xs, n=4):
    return "、".join(xs[:n]) + ("…等 %d 个" % len(xs) if len(xs) > n else "")


# ---------------- new ----------------
DOCS = {
    "讲述稿.md": "# {title}\n\n> 片型：{kind}。写完交给用户读一遍（门禁一），签字写进 build/segment_config.py 的 GATE_SCRIPT_OK。\n"
                 "> 做法见 references/{fmt}。\n> 「查证」那一格写 查证记录.md 里的编号（F1 F2）；没有事实的句子写「感想」。\n\n"
                 "| 镜 | 画面 | 旁白 | 查证 |\n|---|---|---|---|\n\n## 来源与待核\n",
    "查证记录.md": "# {title}：查证记录\n\n> 越具体越要查。只认论文、专著、机构页、原始文献；查不到的写进「存疑」，不进稿子。\n"
                   "> 原文下载成文本放 一手源/，引文写在「」里，facts.py 会逐条去比。\n" + facts.UNSIGNED + "\n\n"
                   "## 来源\n\n## 事实\n\n| 编号 | 事实 | 原文 | 出处 | 可信度 |\n|---|---|---|---|---|\n\n## 存疑 / 没查到\n\n## 不能说的\n",
    "素材处理说明.md": "# {title}：素材处理说明\n\n> 手写。`素材来源.md` 由 `credits` 自动生成、会被重写，处理过程写在这里。\n\n"
                       "## 这一支的三条轴\n\n- 运镜：\n- 配乐：\n- 图从哪儿来：\n\n## 逐镜处理\n\n## 妥协与留的口子\n",
}


LONG_DOCS = {
    "讲述稿.md": "# {title}\n\n> 片型：横版长片。写完交给用户读一遍（门禁一），签字写进 build/film_config.py 的 GATE_SCRIPT_OK。做法见 references/long-film.md。\n"
                 "> 镜头行写成 `**镜号** [标签] 画面说明`，旁白另起一行，用 > 开头，｜ 分字幕句；引诗的镜在行尾加 ＋[詩]。\n"
                 "> 写完跑 python vo_table.py 出旁白表。有主持人的片子先读 references/virtual-host.md。\n"
                 "> 标签：[主持] 虚拟主持人出镜｜[生·影片] 生成短片｜[推] 静帧慢推｜[實] 实拍或照片｜[檔＋動畫] 档案页｜[動畫] 地图路线｜[卡] 片名卡、章節卡、字卡。\n"
                 "> 正文从「## 冷開場」到「## 片名候選」，film.py 只读这一段。\n\n"
                 "## 冷開場\n\n**01** [生·影片] 画面说明。\n\n> 旁白。\n\n## 第一章　章名\n\n"
                 "## 片名候選（不寫進稿）\n\n## 來源與待核\n",
}


QUOTE_DOCS = {
    "讲述稿.md": "# {title}\n\n> 片型：{kind}。一句名句、四个镜头、15~20 秒。做法见 references/{fmt}。\n"
                 "> 写完交给用户看（门禁一）：名句原文、出处、造型、四镜。\n\n"
                 "## 名句\n\n> 原文（逐字照原书）\n\n— 作者，《书名》，年份（公有领域依据：）\n\n"
                 "## 造型\n\n- 服装：\n- 场景：\n- 调色：\n\n"
                 "## 四镜\n\n| 镜 | 秒 | 画面 | 旁白 |\n|---|---|---|---|\n"
                 "| 1 | 2 | 钩子：眼睛特写，慢慢抬眼看镜头 | — |\n| 2 | 3 | 中景：服装和环境，一个小动作 | — |\n"
                 "| 3 | 5 | 近景：看着镜头 | 名句上半 |\n| 4 | 4 | 收尾：移开视线／微笑，能接回开头 | 名句下半＋署名 |\n",
    "出图任务书.md": "# {title}：影片任务书（竖版 9:16）\n\n"
                     "> 本机 MiniMax H3 参考图生影片：首幀写 @角色名，读 素材/角色/<角色名>.png。\n"
                     "> `python comfy_gen.py video` 出 480p → `strip <档名>` 看帧条 → `upscale <档名> --fvsr` 到 1080×1920。\n\n"
                     "## 影片固定開頭\n\n> Use <Picture 1> as the subject reference for her face and hair: the same beautiful East Asian "
                     "woman in her late twenties, same face, red lips, gold hoop earrings, but she is NOT wearing a red dress now. "
                     "填：场景与光（服装别写在这里，写进每一镜：写在开头会逼 H3 出全身）. Vertical cinematic shot, shallow depth of field, film grain.\n\n"
                     "## 影片固定結尾\n\n> One single continuous shot with no cut. Slow, small, continuous movements. "
                     "She does not speak, her lips stay closed. No text, no subtitles, no logo. Only soft ambience, no music.\n\n"
                     "| 影片 | 首幀 | 秒 | 動作句 |\n|---|---|---|---|\n"
                     "| ▶01_填 | @填角色名 | 8 | 填：景别＋服装（特写镜不写服装）＋一个动作 |\n",
}


def cmd_new(proj, kind, title):
    proj = os.path.abspath(proj)
    if is_library_root(proj):
        sys.exit("!!! %s 看起来是片库根（底下有两个以上带 素材/ 或 build/ 的子目录）。给一个新的子目录。" % proj)
    title = title or os.path.basename(proj)
    build = os.path.join(proj, "build")
    for d in (build, os.path.join(proj, "素材", "生成"), os.path.join(proj, "素材", "实物")) + \
            ((os.path.join(proj, "素材", "角色"),) if kind == "quote" else ()):
        os.makedirs(d, exist_ok=True)
    made, kept = [], []

    def put(dst, write):
        if os.path.exists(dst):
            kept.append(os.path.relpath(dst, proj)); return
        write(dst); made.append(os.path.relpath(dst, proj))

    for f in COMMON + BY_TYPE[kind]:
        src = os.path.join(HERE, f)
        if os.path.isfile(src):
            put(os.path.join(build, os.path.basename(f)), lambda d, s=src: shutil.copyfile(s, d))
    if os.path.isdir(os.path.join(HERE, "comfy")):
        put(os.path.join(build, "comfy"), lambda d: shutil.copytree(os.path.join(HERE, "comfy"), d))
    for src, dst in PRESETS[kind]:
        preset = os.path.join(HERE, "presets", src)
        if os.path.isfile(preset):
            text = open(preset, encoding="utf-8").read().replace("__TITLE__", title)
            put(os.path.join(build, dst), lambda d, t=text: open(d, "w", encoding="utf-8", newline="\n").write(t))
    fmt = {"short": "format-short-v2.md", "long": "long-film.md", "quote": "quote-reel.md"}[kind]
    extra = {"long": LONG_DOCS, "quote": QUOTE_DOCS}.get(kind, {})
    for name, body in dict(DOCS, **extra).items():
        text = body.format(title=title, fmt=fmt,
                           kind={"short": "Short（竖版）", "long": "横版长片", "quote": "名句片（竖版）"}[kind])
        put(os.path.join(proj, name), lambda d, t=text: open(d, "w", encoding="utf-8", newline="\n").write(t))
    try:
        rev = subprocess.run(["git", "-C", HERE, "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True).stdout.strip() or "unknown"
    except OSError:
        rev = "unknown"
    put(os.path.join(build, "ENGINE_COMMIT.txt"),
        lambda d: open(d, "w", encoding="utf-8", newline="\n").write(
            "%s  %s  type=%s\n" % (rev, datetime.date.today().isoformat(), kind)))
    print("新建 %d 个：%s" % (len(made), short_list(made, 30)))
    if kept:
        print("已存在、没动 %d 个：%s" % (len(kept), short_list(kept, 8)))
    if kind == "long":
        print("长片走 film.py：填 build/film_config.py，然后 python film.py check。流程见 references/long-film.md")
    if kind == "quote":
        print("名句片：角色主图放进 素材/角色/，填 出图任务书.md 的影片表（首幀写 @角色名），"
              "然后 python comfy_gen.py video。流程见 references/quote-reel.md")
    print("下一步：写 查证记录.md → 讲述稿.md → 门禁一。做法见 references/%s" % fmt)


# ---------------- 长片（film.py）----------------
GATES = (("GATE_SCRIPT_OK", "门禁一"), ("GATE_PREVIEW_OK", "门禁二"))


def gate_text(c):
    """「门禁一 已签：…；门禁二 未签」。长片配置里可能连字段都没有（2026-12-25 之前铺的），那不叫未签。"""
    say = lambda k: "已签：" + str(c[k]).strip()[:36] if str(c.get(k, "")).strip() else "未签" if k in c else "配置里没有这一项"
    return "；".join("%s %s" % (name, say(k)) for k, name in GATES)


def film_check(proj):
    """film.py check 的输出。用项目自己那份：片子就是它渲的；项目里没有才用技能里这份。"""
    film = next(f for f in (os.path.join(proj, "build", "film.py"), os.path.join(HERE, "film.py")) if os.path.isfile(f))
    return subprocess.run([sys.executable, film, "check", "--proj", proj], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def film_line(out, head):
    """check 末尾那几行里的一行（「缺影片顶替…」「录音…」「外部素材…」）；没有返回 None＝项目里的 film.py 是旧版。"""
    m = re.search(r"(?m)^(?:!! )?(%s.*)$" % head, out)
    return m.group(1) if m else None


# ---------------- status ----------------
def cmd_status(proj):
    proj = os.path.abspath(proj)
    if not os.path.isdir(proj):
        sys.exit("!!! 没有这个目录：%s" % proj)
    cfgs = find_configs(proj)
    nxt = []
    title = project_title(proj, cfgs)
    rev = os.path.join(proj, "build", "ENGINE_COMMIT.txt")
    print("《%s》  %s%s" % (title, proj, "  引擎 " + open(rev, encoding="utf-8").read().split()[0]
                           if os.path.isfile(rev) else ""))

    docs = sorted(glob.glob(os.path.join(proj, "讲述稿*.md")), key=os.path.getmtime, reverse=True)
    docs = [p for p in docs if not re.search(r"(?i)_en\.md$", p)] or docs      # 英文稿不算「最新的稿子」
    def stamp(p):
        return datetime.datetime.fromtimestamp(os.path.getmtime(p)).strftime("%m-%d %H:%M")
    fst, fmsg = facts.state(proj)
    print("稿子    %s；查证记录 %s；逐句核对：%s" % (
        ("%s（%s，共 %d 份）" % (os.path.basename(docs[0]), stamp(docs[0]), len(docs))) if docs else "没有讲述稿",
        "没有" if not os.path.isfile(os.path.join(proj, "查证记录.md"))
        else "只有骨架（还没写）" if is_skeleton(os.path.join(proj, "查证记录.md")) else "有",
        fmsg))
    if not docs:
        nxt.append("写讲述稿")
    elif fst != "ok" and not find_videos(proj):
        nxt.append("逐句核对原文（facts.py），再交给用户读稿")

    if os.path.isfile(os.path.join(proj, "build", "film_config.py")):
        print("配置    build/film_config.py（长片，走 film.py）：逐镜缺什么跑 `python film.py check --proj <项目目录>`")
        fc = load_config(os.path.join(proj, "build", "film_config.py"))
        print("        " + gate_text(fc))
        if "GATE_SCRIPT_OK" in fc and not str(fc["GATE_SCRIPT_OK"]).strip():
            nxt.append("门禁一（build/film_config.py）")
        # 长片的进度就是「几镜有画面」：直接问 film.py check，不自己再猜一遍
        r = film_check(proj)
        rows = re.findall(r"(?m)^\s*鏡\s*(\S+) .*$", r.stdout)
        bad = re.findall(r"(?m)^\s*鏡\s*(\S+) .*!!.*$", r.stdout)
        head = re.search(r"全片 [\d.]+ 分钟", r.stdout)
        if rows:
            print("        %s，%d 镜，缺画面 %d 镜%s" % (head.group(0) if head else "", len(rows), len(bad),
                                                     ("（%s）" % short_list(bad, 6)) if bad else ""))
            if bad:
                nxt.append("补画面 %d 镜（film.py check）" % len(bad))
            if re.search(r"配乐 段\d+：.*!!", r.stdout):
                print("        配乐有缺的段"); nxt.append("补配乐")
            for head_ in ("录音还是旧稿 ", "缺影片顶替 "):
                line = film_line(r.stdout, head_)
                if line:
                    print("        " + line.split("（")[0])
                    if head_.startswith("录音"):
                        nxt.append("重录改过稿的旁白")
        else:
            print("        film.py check 还跑不通（稿子 / 旁白表 / 配置没齐）：%s" % "".join((r.stdout + r.stderr).strip().splitlines()[-1:])[:120])
        pv = glob.glob(os.path.join(proj, "成片", "*预览*.mp4")) + glob.glob(os.path.join(proj, "门禁二", "*.mp4"))
        if pv:
            print("        预览 / 门禁二片 %d 个：%s" % (len(pv), short_list(sorted(os.path.basename(x) for x in pv), 3)))
    elif not cfgs:
        print("配置    没有 segment_config.py / film_config.py（这一支用自己的脚本，或还没开工）")
        if docs and not find_videos(proj):
            nxt.append("讲述稿交给用户读（门禁一），签了再 episode.py new 铺 build/")
    for d, c in cfgs:
        tag = os.path.relpath(d, proj)
        print("[%s] %s" % (tag, gate_text(dict({k: "" for k, _ in GATES}, **c))))
        if not str(c.get("GATE_SCRIPT_OK", "")).strip():
            nxt.append("门禁一（%s）" % tag)
        langs = c.get("LANGS") or ["zh"]
        parts = []
        for lg in langs:
            sub = c.get("VO_DIR", "vo") if lg == langs[0] else "%s_%s" % (c.get("VO_DIR", "vo"), lg)
            have, tot, miss = vo_have(d, c, sub)
            parts.append("%s %d/%d%s" % (lg, have, tot, ("（缺 %s）" % short_list(miss)) if miss else ""))
            if tot and miss:
                nxt.append("补旁白 %s（%s）" % (lg, tag))
        print("        旁白 %s" % "，".join(parts))
        have, tot, miss = clips_have(proj, c)
        auto = tot == 0 and "CLIPS" in c.get("__computed__", ())
        if auto and 'video="影片_1080/%02d.mp4"' in open(os.path.join(d, "segment_config.py"), encoding="utf-8").read():
            want = ["影片_1080/%02d.mp4" % n for n in sorted({x["shot"] for x in c.get("NARR", [])})]      # 预设的缺省：一镜一条影片
            miss = [w for w in want if not os.path.isfile(os.path.join(proj, "素材", w))]
            tot, have, auto = len(want), len(want) - len(miss), False
        print("        素材 %s" % ("CLIPS 是算出来的，没数" if auto else "%d/%d%s" % (have, tot, ("（缺 %s）" % short_list(miss, 3)) if miss else "")))
        if auto:
            pass
        elif tot == 0:
            nxt.append("填 NARR / CLIPS（%s）" % tag)
        elif miss:
            nxt.append("补素材（%s）" % tag)
        imgs = len([p for p in os.listdir(d) if re.match(r"img\d+\.(png|jpg)$", p)])
        shots = len(glob.glob(os.path.join(d, "shots", "shot*.mp4")))
        print("        中间件 img %d，shots %d，master %s" % (
            imgs, shots, "有" if os.path.isfile(os.path.join(d, "master.mp4")) else "没有"))

    gen = os.path.join(proj, "素材")
    if os.path.isdir(gen):
        subs = []
        for s in sorted(os.listdir(gen)):
            p = os.path.join(gen, s)
            if os.path.isdir(p) and not s.startswith("_"):
                n = 0
                for root, dirs, fs in os.walk(p):
                    dirs[:] = [x for x in dirs if not x.startswith("_")]     # _work、_旧 之类的中间目录不算
                    n += sum(1 for f in fs if not f.startswith("_") and f.lower().endswith(MEDIA_EXT))
                subs.append("%s %d" % (s, n))
        print("素材/   %s" % ("，".join(subs) if subs else "空"))

    vids = find_videos(proj)
    if not vids:
        print("成片    没有")
        if not nxt:                 # 稿子没签、旁白或素材没齐时别说「出片」
            nxt.append("出片")
    for v in vids[:3]:
        dur, st = media(v)
        zh, en, au = sidecars(v)
        vs = next((s for s in st if s.get("codec_type") == "video"), {})
        print("成片    %s  %s  %sx%s  %s  字幕 %s%s  英文轨 %s" % (
            os.path.relpath(v, proj), ("%.1fs" % dur) if dur else "读不了", vs.get("width", "?"),
            vs.get("height", "?"), stamp(v), "中" if zh else "无", "英" if en else "", "有" if au else "无"))
    if len(vids) > 3:
        print("        …另有 %d 个 mp4 候选" % (len(vids) - 3))
    cv = covers(proj)
    pub = os.path.isfile(os.path.join(proj, "发布文案.md"))
    print("交付    封面 %d 张；发布文案 %s；素材来源 %s" % (
        len(cv), "有" if pub else "没有", "有" if os.path.isfile(os.path.join(proj, "素材来源.md")) else "没有"))
    if vids and not cv:
        nxt.append("出封面")
    if vids and not pub:
        nxt.append("写发布文案")
    if vids and cv and pub and not nxt:
        nxt.append("跑 episode.py deliver，过了交给用户看片 / 上传")
    print("下一步（按缺什么推的，不是结论）：%s" % ("；".join(nxt[:4]) if nxt else "看不出来"))


# ---------------- deliver ----------------
def cmd_deliver(proj, video, kind, mono, verbose, en_only=False):
    mono = mono or en_only                      # 只出英文＝单语：主轨就是英文，不另挂英文轨
    proj = os.path.abspath(proj)
    res = []                                    # (级别, 项, 说明)；级别：ok / FAIL / 提醒

    def add(ok, key, good, bad):
        res.append(("ok" if ok else "FAIL", key, good if ok else bad))

    cfgs = find_configs(proj)
    burn = bool(cfgs) and all(c.get("SUB_MODE") == "burn" for _, c in cfgs)
    if cfgs and all(isinstance(c.get("LANGS"), list) and len(c["LANGS"]) == 1 for _, c in cfgs):
        mono = True                             # 配置里只有一种语言：不用再加 --mono
        en_only = en_only or all(c["LANGS"] == ["en"] for _, c in cfgs)
    vids = [os.path.abspath(video)] if video else find_videos(proj)
    if not vids or not os.path.isfile(vids[0]):
        print("FAIL [成片] 找不到上传件（项目根或 成片/ 里的 mp4；留档件、检查片不算）。用 --video 指定。")
        sys.exit(1)
    v = vids[0]
    if len(vids) > 1:
        res.append(("提醒", "成片", "有 %d 个候选，验的是最新的 %s；不对就用 --video 指定" % (len(vids), os.path.basename(v))))
    dur, st = media(v)
    vs = [s for s in st if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1]
    au = [s for s in st if s.get("codec_type") == "audio"]
    w, h = (vs[0].get("width"), vs[0].get("height")) if vs else (None, None)
    if not kind and w and h:
        kind = "short" if h > w else "long"

    add(bool(vs) and vs[0].get("codec_name") == "h264", "封装", "视频 H.264",
        "视频不是 H.264（%s）" % (vs[0].get("codec_name") if vs else "没有视频流"))
    add(len(au) == 1, "封装", "上传件单音轨",
        "上传件有 %d 条音轨 —— 多音轨文件直接传，附加语言会被静默丢掉；上传件只留中文一条" % len(au))
    if au:
        a = au[0]
        good = a.get("codec_name") == "aac" and str(a.get("sample_rate")) == "48000" and a.get("channels") == 2
        add(good, "封装", "音频 AAC 48k 立体声",
            "音频是 %s / %s Hz / %s 声道，要 AAC / 48000 / 2" % (a.get("codec_name"), a.get("sample_rate"), a.get("channels")))
    if kind in SIZE:
        add((w, h) == SIZE[kind], "封装", "画面 %dx%d" % SIZE[kind], "画面 %sx%s，%s 要 %dx%d" % ((w, h, kind) + SIZE[kind]))
    if kind == "short":
        add(dur is not None and dur <= 180.0, "片长", "%.1fs ≤ 180s" % (dur or 0),
            "%.1fs，超过 Shorts 的 180s 硬线" % (dur or 0))
    if kind == "quote":                  # 名句片 15~20 秒；字幕烧在画面里，没有 SRT、没有第二条音轨
        add(dur is not None and dur <= 30.0, "片长", "%.1fs ≤ 30s" % (dur or 0),
            "%.1fs —— 名句片超过 30 秒就是句子选长了（references/quote-reel.md）" % (dur or 0))
        en_only = mono = True
    i = lufs(v)
    add(i is not None and abs(i - LUFS_TARGET) <= LUFS_TOL, "响度", "%.1f LUFS" % (i or 0),
        ("%.1f LUFS，要 %.0f±%.0f" % (i, LUFS_TARGET, LUFS_TOL)) if i is not None else "量不出响度")

    zh, en, eng = sidecars(v)
    for key, p, need in (("字幕en" if en_only else "字幕zh", (zh or en) if en_only else zh, True), ("字幕en", en, not mono)):   # 只出英文：同名 .srt（长片）或 .en.srt（Short）都算
        if not need or kind == "quote" or burn:
            continue
        if not p:
            add(False, key, "", "成片旁边没有这份 SRT"); continue
        n, end = srt_info(p)
        add(n > 0 and dur is not None and end <= dur + 0.5, key, "%d 条，收在 %.1fs" % (n, end),
            "%s：%d 条，最后一条收在 %.1fs，片长 %.1fs" % (os.path.basename(p), n, end, dur or 0))
    if burn and kind != "quote":                # 字幕烧在画面里，没有 SRT：改看渲染时用的 sub.ass
        for d, _ in cfgs:
            ass = os.path.join(d, "sub.ass")
            n = len(re.findall(r"(?m)^Dialogue:", open(ass, encoding="utf-8-sig", errors="replace").read())) if os.path.isfile(ass) else 0
            add(n > 0, "字幕烧录", "%d 条" % n, "SUB_MODE 是 burn，但 %s 没有或是空的 —— 成片里可能没有字幕，重跑 c" % os.path.relpath(ass, proj))
    if not mono:
        if not eng:
            add(False, "英文轨", "", "成片旁边没有独立的英文音频（*_音轨_eng.m4a）；只做中文就加 --mono")
        else:
            d2, _ = media(eng)
            add(d2 is not None and dur is not None and abs(d2 - dur) <= 1.0, "英文轨", "%.1fs，和画面等长" % (d2 or 0),
                "%s 长 %.1fs，画面 %.1fs，差了 %.1fs" % (os.path.basename(eng), d2 or 0, dur or 0, abs((d2 or 0) - (dur or 0))))

    cv = covers(proj)
    small = [p for p in cv if os.path.getsize(p) <= COVER_MAX]
    add(bool(small), "封面", "%d 张，%d 张在 2MB 以内" % (len(cv), len(small)),
        "没有封面" if not cv else "封面都超过 2MB（YouTube 上限），另存一张 jpg")
    if kind == "long" and not mono and cv:
        add(any(re.search(r"(?i)en|英", os.path.splitext(os.path.basename(p))[0].replace("封面", "")) for p in cv),
            "封面", "有英文封面", "长片每种语言各一张封面，没找到英文那张（文件名带 en）")

    pub = os.path.join(proj, "发布文案.md")
    if not os.path.isfile(pub):
        add(False, "发布文案", "", "没有 发布文案.md —— 它是交付物")
    else:
        text = open(pub, encoding="utf-8", errors="replace").read()
        found = any(c.get("CREDITS") for _, c in cfgs)
        chk = os.path.join(HERE, "publish.py")
        if os.path.isfile(chk):
            r = subprocess.run([sys.executable, chk, "check", pub]
                               + (["--reel"] if kind == "quote" else ["--en-only"] if en_only else ["--mono"] if mono else [])
                               + (["--found"] if found else []),
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
            tail = " / ".join(l.strip() for l in (r.stdout + r.stderr).splitlines() if l.strip())[-300:]
            add(r.returncode == 0, "发布文案", "publish.py check 通过", "publish.py check 没过：…%s" % tail)
        if kind == "long":
            runs = chapter_runs(text)
            good = bool(runs) and all(
                len(r) >= 3 and r[0] == 0 and all(b - a >= 10 for a, b in zip(r, r[1:]))
                and (dur is None or r[-1] < dur) for r in runs)
            add(good, "章节", "章节时间码 %s 组，各 %s 条" % (len(runs), "/".join(str(len(r)) for r in runs)),
                "简介里的章节时间码不合规：要从 0:00 起、至少 3 条、每段 ≥10 秒、不超过片长（现在 %s）"
                % (["%d 条，起于 %ds" % (len(r), r[0]) for r in runs] or "一条都没有"))
    # 「冷開場」是内部叫法，字幕和章节时间码文件都是要贴出去的（用户 2026-11-18）。发布文案由 publish.py check 管。
    leak = []
    for d in (proj, os.path.join(proj, "成片")):
        for f in sorted(glob.glob(os.path.join(d, "*.srt")) + glob.glob(os.path.join(d, "*章节时间码*.txt"))):
            if re.search(r"冷[開开][場场]|cold[\s_-]*open|對外名|对外名", open(f, encoding="utf-8", errors="replace").read(), re.I):
                leak.append(os.path.basename(f))
    add(not leak, "内部叫法", "字幕和章节时间码里没有「冷開場 / Cold Open」",
        "这些要贴出去的文件里有内部叫法「冷開場 / Cold Open」：%s —— 章节名写这一段讲的那件事"
        "（film.py 用 OPEN_NAME / CHAPTER_EN）" % "、".join(leak))
    need = [(d, c) for d, c in cfgs
            if c.get("CREDITS") or c.get("COVER_CREDITS") or c.get("MUSIC_MODE") == "public_domain"
            or c.get("IMG_SOURCE") == "found"
            or {"CREDITS", "COVER_CREDITS"} & c.get("__computed__", set())]
    if need:
        d = need[0][0]
        tpl = next((f for f in ("make_story_v.py", "make_story_h.py") if os.path.isfile(os.path.join(d, f))),
                   "make_story_v.py")
        add(os.path.isfile(os.path.join(proj, "素材来源.md")), "素材来源", "有 素材来源.md",
            "用了找来的素材，却没有 素材来源.md —— 在 %s 里跑 `python %s credits` 导出，署名要跟着片子走"
            % (os.path.relpath(d, proj), tpl))
    if kind != "quote":
        fst, fmsg = facts.state(proj)
        if fst == "absent":                     # 12-23 之前的片子没有这一步，只提醒
            res.append(("提醒", "逐句核对", fmsg + "：facts.py 会把每句旁白和原文摆在一起，发之前值得过一遍"))
        else:
            add(fst == "ok", "逐句核对", fmsg, fmsg + " —— 跑 facts.py，对着 核對表.md 重读一遍再 sign")
    fcp = os.path.join(proj, "build", "film_config.py")
    fc = load_config(fcp) if os.path.isfile(fcp) else None
    for f, c in [(os.path.join(os.path.relpath(d, proj), "segment_config.py"), c) for d, c in cfgs] + ([(os.path.relpath(fcp, proj), fc)] if fc is not None else []):
        for k, name in GATES:
            if kind == "short" and name == "门禁二":
                continue                        # Short 免门禁二（用户 2026-12-08）
            if fc is c and k not in c:          # 2026-12-25 之前铺的长片，配置里没有这两项
                res.append(("提醒", "门禁", "%s 没法验：%s 里没有 %s，用户点过头就补上这一行" % (name, f, k)))
                continue
            add(bool(str(c.get(k, "")).strip()), "门禁", "%s 已签（%s）" % (name, f), "%s 没签字（%s 的 %s 是空的）" % (name, f, k))
    if fc is not None:                          # 长片：画面、录音、找来的素材都问 film.py check。2026-12-25 之前这一段整个没有
        r = film_check(proj)
        out = r.stdout + r.stderr
        si, ff = film_line(out, "缺影片顶替"), film_line(out, "外部素材 ")
        why = [l.strip() for l in out.splitlines() if "!!" in l and not re.match(r"!! (?:缺影片顶替|录音还是旧稿|有 \d+ 处|这 \d+ 个)", l)]
        add(r.returncode == 0, "画面和旁白", "film.py check 通过", "film.py check 没过：%s" % ("；".join(why[:5]) or out.strip()[-200:]))
        if si and not si.startswith("缺影片顶替：没有"):
            res.append(("提醒", "缺影片", si))
        if si is None and "全片" in out:
            res.append(("提醒", "画面和旁白", "build/film.py 是旧版，不报「改稿没重录」「[生] 镜缺影片在顶替」「找来的素材」：把技能里的 film.py 拷过去再验一遍"))
        if ff:
            add(os.path.isfile(os.path.join(proj, "素材来源.md")), "素材来源", "有 素材来源.md",
                "用了找来的素材，却没有 素材来源.md（%s）—— 长片没有 credits 命令，手写：文件、作者、授权、出处，署名跟着片子走" % ff[:160])

    fails = [r for r in res if r[0] == "FAIL"]
    for lv, key, msg in res:
        if lv != "ok" or verbose:
            print("%-4s [%s] %s" % (lv, key, msg))
    print("%s：%s，%d 项里 %d 项没过。人判的那些看 references/checklist.md。" % (
        "没过" if fails else "机器能验的都过了", os.path.relpath(v, proj), len([r for r in res if r[0] != "提醒"]), len(fails)))
    sys.exit(1 if fails else 0)


def main(argv):
    if len(argv) < 2 or argv[0] not in ("new", "status", "deliver"):
        sys.exit(__doc__)
    what, proj, rest = argv[0], argv[1], argv[2:]

    def opt(name):
        return rest[rest.index(name) + 1] if name in rest and rest.index(name) + 1 < len(rest) else None
    kind = opt("--type")
    if kind and kind not in SIZE:
        sys.exit("--type 只有 short / long / quote")
    if what == "new":
        if not kind:
            sys.exit("new 要写明 --type short / long / quote")
        cmd_new(proj, kind, opt("--title"))
    elif what == "status":
        cmd_status(proj)
    else:
        cmd_deliver(proj, opt("--video"), kind, "--mono" in rest, "-v" in rest, "--en-only" in rest)


if __name__ == "__main__":
    main(sys.argv[1:])
