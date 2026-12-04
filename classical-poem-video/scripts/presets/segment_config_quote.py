# -*- coding: utf-8 -*-
"""__TITLE__ —— 名句片（quote reel）：TikTok / Instagram Reels，竖版 1080x1920、英文单语、烧录逐词字幕。

由 `episode.py new --type quote` 生成，放在 <项目>/build/segment_config.py，模板 make_story_v.py 不用改。
带「填」的都要改。做法见 references/quote-reel.md（2026-12-04 用户定的新系列：东方美人看着你念一句名句）。
镜头是本机 MiniMax H3 参考图生影片（出图任务书.md 的影片表首幀写 @角色名），放大走 FlashVSR+；
声音是固定女声的 Fish 旁白，影片自带的声音只当环境声。
"""
import os

TITLE, SUBTITLE = "__TITLE__", ""           # 填：片名（内部用）/ 一行副题
SEG_NAME = "成片_竖版"
COVER_NAME = "封面_竖版.png"
COVER_FROM = 3                               # 封面用第几镜：她看着镜头的那一镜
CLAIMS = []                                  # 名句出处写在 ../查证记录.md：书名、年份、原文页，公有领域

# ---- 语言：只出英文，英文旁白是主轨，字幕烧进画面 ----
LANGS = ["en"]
DEFAULT_LANG = "en"
VO_DIR = "vo"
VO_DIR_OF = {"en": "vo"}
SUB_MODE = "burn"

# ---- 旁白：名句拆两条，分别落在「看着你」那一镜和收尾镜，中间一刀切在逗号上 ----
# 一屏 2~3 个词，用 ‖ 分屏；配音出来后跑 `python -X utf8 cue_words.py` 量逐词时间，把它打印的 txt 和 CUE_WORDS 贴回来
NARR = [
    # {"vo": "VO_01", "shot": 3, "txt": "Whatever‖our souls‖are made of,"},
    # {"vo": "VO_02", "shot": 4, "txt": "his and mine‖are the same.", "post": 1.2},
]
CUE_WORDS = {}
HARD_LIMIT = 60                              # 名句片 15~20 秒；超过 30 秒就是句子选长了
PRE_DEF, POST_DEF = 0.05, 0.15
GAP_PRE, GAP_POST = 0.10, 0.25
TIGHT_PACING = True
EN_RATE = None                               # 出完配音由 sync 实测，不估

# ---- 逐词字幕：大字、暖白、粗描边，放在下巴以下的安全区 ----
SUB_FONT = "Georgia"                         # 衬线体，文学感；系统自带（Windows）
SUB_FS = 84
SUB_BOT = 1500
SUB_PRIMARY = "&H00E6F2FA"                   # 暖白（ASS &H00BBGGRR）
SUB_OUTLINE = 5
SUB_SHADOW = 2
CUE_MIN = 0.25
SCRIM_ALPHA = 0.0

TOP_BAR = None                               # 名句片不要标题条：脸和字就是全部
TITLE_CARD = None
# 片尾署名：落在最后一镜，t0/t1 是相对最后一镜开始的秒数
ENDCARD = dict(head="— 填：作者", sub="填：书名, 年份", y=1720, t0=0.8, t1=99.0)
SHOT_LABELS = {}                             # AI 标签在平台上勾（TikTok 写实 AI 内容必须标），不打角标

# ---- 配乐：低、慢、钢琴或弦乐，压在旁白下面 ----
MUSIC_MODE = "generated"                     # 填：library / generated / none
MUSIC_FROM_LIBRARY = ""
MUSIC = ""                                   # 填：配乐完整路径（本机 YuE2 / MiniMax Music，先过 sep_vocals 确认没人声）
MUSIC_GAIN = -20.0
MUSIC_HP = 120
MUSIC_IN = 0.0
MUSIC_CREDIT = {}
SFX = []                                     # 引擎不混影片原声（H3 会编台词）；要雨声风声就从影片里抽一段干净的当 SFX

# ---- 画面：四镜，每镜 3~5 秒。① 眼睛抬眼（钩子） ② 中景小动作 ③ 近景看着你（名句上半） ④ 收尾（名句下半＋署名）----
PREP = (2160, 3840)
XFADE = 0.35
TAIL = 1.2
FADE_IN, FADE_OUT = 0.1, 1.0                 # 引擎要求第一段有淡入；0.1 秒看不出黑场
VIGNETTE = "vignette=PI/5"
GRADE = ""
MOTION = "kenburns"
PLATE_COLOR = "black"
VIDEO_FIT = "crop"
SRC_NATIVE = (1080, 1920)
IMG_SOURCE = "generated"
CREDITS = {}
CLIPS = [
    # {"video": "生成/01_抬眼_1080.mp4", "ss": 0.3, "to": 2.3},
    # {"video": "生成/02_走过_1080.mp4", "ss": 0.5, "to": 3.5},
    # {"video": "生成/03_看你_1080.mp4", "ss": 0.5, "to": "full"},
    # {"video": "生成/04_侧脸_1080.mp4", "ss": 0.3, "to": "full"},
]
for c in CLIPS:
    c.setdefault("zoom", 1.00); c.setdefault("cx", 0.50); c.setdefault("cy", 0.50); c.setdefault("tweak", "")
# 没有旁白的镜要写 dur（秒）；xf 是这一镜转到下一镜的溶解，钩子后 0.12 近乎硬切（引擎不收 0）
SHOTS = [
    # dict(dur=2.0, xf=0.12),    # 钩子后近乎硬切（xf 必须 > 0）
    # dict(dur=3.0),
    # dict(),
    # dict(),
]
STATIC_SHOTS = set()

# ---- 封面：平台自己截帧，封面只做一张备用 ----
# 不写 COVER_TEXT，引擎会把占位的「English Title / Second Line」烧上去（试点 1 就这样出过一张）。
# 名句上半句压在衣服上（暗、干净），脸留空；cover 跑完会量对比度
COVER_TEXT = {"en": dict(lines=[("填：名句上半句", 84, 1200), ("填：接着半句…", 84, 1310)],
                         sub=("— 填：作者", 48, 1430))}
COVER_POLARITY = None
COVER_HEAVY = True

# ---- 门禁：写人话，不写 True ----
GATE_SCRIPT_OK = ""      # 填：日期＋用户认可名句和四镜之后的原话
GATE_PREVIEW_OK = ""     # 填：用户看过成片的结论
