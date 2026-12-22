# -*- coding: utf-8 -*-
"""__TITLE__ 影片镜的动作提示词（本机 Pika H3 8 步 HD → SeedVR2）。由 `episode.py new --type long` 生成，放在 build/。

帧数 = 旁白秒数 + 0.5 秒、24fps，取 17k+5，124~362。秒数读 build/_shots.tsv（`python film.py tsv` 出）。
旁白超过 15 秒的镜拆两条：第二条从第一条成片的尾帧接着拍（first="@<第一条的 id>"），再在 film_config.py 的
CLIPS 里写 {"14": ["G14a", "G14b"]}。

    python -X utf8 vid_prompts.py     # 列清单 + 估时
    python -X utf8 run_pika.py [id…]  # 逐条跑，已有成品就跳过（长任务用 runlog.py 起）
"""
import io, json, math, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
SHORT = os.path.isfile(os.path.join(HERE, "segment_config.py")) and not os.path.isfile(os.path.join(HERE, "film_config.py"))
# Short（竖版）：id＝镜号 01、02…，首帧 素材/生成/01.png，用 anyflow.py clips 出；秒数每次向讲述引擎现要，别手抄 sync 的数字
PREFIX = "" if SHORT else "G"          # 影片和首帧图的档名前缀：素材/影片/G<镜号>.mp4；和 film_config.py 的 VID_PREFIX 一致

# **只写要什么，不写「不要什么」**：写「no new people」「nobody walks in」，模型只认得名词，反而把人招来（12-17 靖康帝姬 10 镜乱入）。
# 出坏了换种子重跑，别往提示词里加禁令。没有人的镜用 EMPTY：结尾会换成不提人的那一句。
# 真有人在走的镜，提示词后面加 + WALK（免得倒着走）。别放回 END：站着不动的人会因为这句走出去
# （2026-12-23 平安夜小屋镜 09，两个种子各出有／没有这句：有的两条都走出门，没有的两条都站住）。
END = (" Natural, small, restrained, realistic human motion; each person keeps the same face, clothes and age. "
       "One single continuous shot, the framing stays the same.")
WALK = " They walk forward in the direction they are facing."
END_EMPTY = " One single continuous shot, the framing stays the same."

# 卡通片（references/cartoon.md）：CARTOON = True，PREFIX 改 "S"（首帧直接用 素材/生成/S<n>.png，film_config 的 VID_PREFIX 也改 "S"）。
# 画风句放在最前面，「realistic」那句换掉——11-22 四镜实测这样粗线和平涂守得住。
CARTOON = False
CARTOON_HEAD = ("2D flat cartoon animation in exactly the same style as the first frame: thick uniform black outlines stay crisp "
                "and the same width, flat solid colors with no gradients, no 3D, no realistic shading, no lighting change. "
                "The drawing style never changes. One single continuous shot with no cut. ")
if CARTOON:
    END = (" Small, clear cartoon acting; every character stays the same character.")
CAM = " The camera is almost still, a very slow gentle push in."
STILL = " The camera stays almost still."
EMPTY = " A quiet, empty place where only the light, the wind and the weather move."

V = {}  # id → (镜号, 首帧, 尾帧 or None, 提示词, 秒数覆盖 or None)


def add(shot, prompt, cam=CAM, id=None, first=None, secs=None, last=None):
    id = id or PREFIX + shot
    head = "Use <Picture 1> as the first frame and <Picture 2> as the last frame. " if last else "Use <Picture 1> as the first frame. "
    V[id] = (shot, first or PREFIX + shot, last, (CARTOON_HEAD if CARTOON else "") + head + prompt + cam
             + (END_EMPTY if EMPTY in prompt and not CARTOON else END), secs)


# ---- 填：一镜一条。只写「动什么」，画面里有什么首帧图已经定了；声音写在 Audio: 后面 ----
# add("01", "The people kneeling along the road stay kneeling and still; their breath mists in the cold air. Audio: wind, distant hooves.")
# add("03", "The two men walk away along the road, seen from behind." + WALK)
# add("05", "Snow falls slowly over the empty courtyard." + EMPTY, cam=STILL)
# add("14", "…first half…", id="G14a")
# add("14", "…second half…", id="G14b", first="@G14a")


_DURS = {}


def short_secs(shot):
    if not _DURS:
        r = subprocess.run([sys.executable, "make_story_v.py", "durs"], cwd=HERE, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        if r.returncode:
            raise SystemExit("取不到每镜秒数（make_story_v.py durs）：" + (r.stdout + r.stderr).strip()[-300:])
        _DURS.update(json.load(open(os.path.join(HERE, "shot_durs.json"), encoding="utf-8")))
    if str(int(shot)) not in _DURS:
        raise SystemExit("!!! 旁白表里没有镜 %s" % shot)
    return _DURS[str(int(shot))]


def frames(id):
    shot, _, _, _, secs = V[id]
    if SHORT:
        n = math.ceil(((short_secs(shot) if secs is None else secs) + 0.6) * 24)
        if n > 362:
            raise SystemExit("!!! 镜 %s 要 %.1f 秒，一条影片最长 15 秒：把旁白拆到两镜" % (shot, n / 24))
        return 17 * max(6, math.ceil((n - 5) / 17)) + 5
    if secs is None:
        for ln in io.open(os.path.join(HERE, "_shots.tsv"), encoding="utf-8"):
            p = ln.split("\t")
            if p[0] == shot:
                secs = float(p[2])
    if secs is None:
        raise SystemExit("!!! _shots.tsv 里没有镜 %s —— 先跑 python film.py tsv" % shot)
    n = math.ceil((secs + 0.5) * 24)
    k = max(7, math.ceil((n - 5) / 17))
    return min(362, 17 * k + 5)


if __name__ == "__main__":
    import sys; sys.stdout.reconfigure(encoding="utf-8")
    tot = 0
    for i in V:
        f = frames(i); tot += f
        print(i, V[i][0], V[i][1], f, "首尾" if V[i][2] else "")
    # 估时：Pika 8HD 约 3.3 秒/帧 + SeedVR2 约 3 秒/帧（《剩人》实测 124 帧 ≈ 13 分钟）
    print("%d 条，%d 帧，AnyFlow 估 %.0f 分钟（约 1.4 秒一帧，另加载入 4 分钟）" % (len(V), tot, tot * 1.4 / 60 + 4))
