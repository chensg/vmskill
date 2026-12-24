# -*- coding: utf-8 -*-
"""__TITLE__ —— 横版长片的 film.py 配置。由 `episode.py new --type long` 生成，放在 <项目>/build/film_config.py。

这个文件是普通的 Python：可以用 os 和 PROJ（项目目录），可以自己定义小函数拼路径。
带「填」的要改；其余是两支长片（《剩人》《拙政園的山茶》）用下来的值。写法和每种镜的例子见 references/long-film.md。
"""
NAME = "__TITLE___正式版"                    # 交付物主干：成片/<NAME>.mp4、.srt、_音轨_eng.m4a
GATE_SCRIPT_OK = ""                          # 门禁一：用户读过讲述稿再填，写人话：谁看的、改了哪几处。空着 episode.py deliver 不放行
GATE_PREVIEW_OK = ""                         # 门禁二：用户看过门禁二那版再填；用户说跳过就写「豁免：为什么」
TITLE_BIG = "__TITLE__\\N{\\fs44}填：副题"   # 片名卡正中大字（\\N 换行，{\\fs44} 换字号）
SCRIPT = None                                # 填：讲述稿文件名；None = 取最新的 讲述稿_v*.md
# BODY = ("## 冷開場", "## 片名候選")         # 讲述稿正文的起止标记，不一样才写（「## 開場」也认）
SAY_SUBS = []                                # 念的文本换同音字，字幕不动：[("綦崇禮", "奇崇禮"), ("駔儈", "臧快")]

GAP, CARD, ENDHOLD = 0.7, 3.0, 5.0           # 镜间、无旁白的卡停几秒、全片末镜停几秒
HOLD = {}                                    # 要紧的短句说完多停几秒：{"102": 2.5}；旁白录完看 _shots.tsv，不到 2 秒的都想一下
TAIL = 0.0                                   # 末镜之后再留白几秒
END_POEM = None                              # 末镜上竖排的一句，如 ["秖待水流石出"]

# ---- 画面 ----
VID_DIR, VID_PREFIX = "素材/影片", "G"       # [生…] 镜：素材/影片/G<镜号>.mp4
STILL_PAT = "素材/生成/S{n}.png"             # [推] 镜：静帧慢推
CLIPS = {}                                   # 一镜多条影片：{"21": ["G21a", "G21b"]}
DIM_CARD = 0.36                              # 卡的底图压到多暗
MUTE_EXT = False                             # True = 外部影片不带原声（新闻素材带解说、配乐时用）

EXT = os.path.join(PROJ, "素材", "外部")
CM = lambda n: os.path.join(EXT, "commons", n)
DA = lambda n: os.path.join(EXT, "档案", n)

# 外部素材镜。坐标都是原图的比例；kb 框＝(中心x, 中心y, 宽)，高按 16:9 自动算。
SPEC = {
    # "05": ("kb", CM("05_城門.jpg"), (0.50, 0.30, 0.78), (0.50, 0.28, 0.66)),                    # 照片慢推：起框 → 止框
    # "10": ("page", DA("10_實錄_p41.jpg"), (0.08, 0.06, 0.92, 0.40),                             # 档案页：取哪一块
    #        [(0.574, 0.115, 0.600, 0.160, 0.05), (0.500, 0.122, 0.536, 0.345, 0.30)]),           #   依次点亮的字行 (x0,y0,x1,y1, 几成进度时亮)
    # "16": ("route", CM("地圖.jpg"), (0.50, 0.53, 0.98), (0.50, 0.53, 0.94),                     # 地图画路线
    #        [(0.62, 0.76), (0.64, 0.60), (0.69, 0.29)], {0: "博羅", 2: "北京"}, False),          #   点、{点序号: 地名}、要不要画回程
    # "116": ("labels", CM("城圖.jpg"), (0.50, 0.47, 0.52), (0.50, 0.47, 0.46),                   # 地图上依次亮地名
    #         [((0.41, 0.49), "普濟"), ((0.55, 0.35), "廣慈")]),
    # "135": ("clips", [os.path.join(EXT, "youtube", "clips", "流冰_A.mp4")]),                    # 外部影片
    # "105": ("clips", [(os.path.join(EXT, "youtube", "整支.mp4"), 45.5, 11.5)]),                 # 整支影片只取一段：(路径, 起点秒, 取几秒)
    # "102": ("seq", [("kb", CM("x.jpg"), (0.6, 0.4, 0.7), (0.6, 0.4, 0.6)), ("clips", [...])]),  # 先图后影片
}
LABEL_NOTE = {}                              # labels 镜右下角的出处角注 {"116": "某某〈某圖〉1882　位置示意"}
CARD_BG = {
    # "06": ("kb", os.path.join(PROJ, "素材", "生成", "G139.png"), (0.55, 0.40, 0.90), (0.55, 0.40, 0.84)),   # 片名卡 / 章节卡的底图
}

OPEN_VIDEO = 30.0                            # 开头 30 秒每一镜都要是会动的影片（用户 2026-12-18），check 会点名；0 = 不查

# ---- 虚拟主持人（没有就不用管；references/virtual-host.md）----
# HOST_KIT = "E2"                            # 造型库：服装字母＋演播室数字（python host_kit.py list 看选项）
# HOST_CAM, HOST_CAMS = "坐中", {"04": "站全", "54": "站中"}   # 缺省机位；换机位的镜（坐中/坐側/坐全/站中/站側/站全）
# HOST_IMAGE = r"D:\ani\虚拟主持人\v4\原图_年轻不笑.png"    # 不走造型库才写：一张底图
# HOST_ACT = {"01": "An affectionate, playful question. Her eyebrows lift a little, she waits a beat."}   # 每句单独写表情（英文）
# HOST_ZOOM = {"09": 1.10, "24": 1.12}       # 每次出镜裁得略不同
# HOST_IMAGES = {"04": "素材/生成/H_全.png"}  # 不走造型库时换机位：这几镜用另一张底图
# HOST_LOOKS = {"04": "The SAME Chinese presenter as in the first image, seated a little right of centre in a wide view of her study,"}

# ---- 包装 ----
BURN_SUBS = False                            # True = 烧录字幕（主持人版用；SUB_MAX 配 17）
TAGS = {}                                    # 左上角两行小标签 {"02": "蘇芸｜虛擬主持", "07": "《貴耳集》｜張端義的筆記"}

# ---- 声音 ----
MUS_DIR, MUS_PREFIX, SKIP = "素材/配乐", "MM", 2.0   # 素材/配乐/MM_段N_k.mp3；每条开头略过 SKIP 秒
NO_MUSIC = False   # True：不配乐（门禁二「配乐先不用」），只混旁白
VO_LUFS, MUS_DB, AMB_DB = -16, -24, -32
FINAL_LUFS = -15.0                           # 混完整片归一到这个数

# ---- 英文轨 ----
SCRIPT_EN = "讲述稿_en.md"                   # `---` 之后每行 `001. English sentence.`，对应 VO_001
CARD_EN = {}                                 # 无旁白的卡上的大字 → 英文字幕 {"06": "TITLE\nSubtitle"}
CHAPTER_EN = {}                              # 章节时间码的英文名 {"第一章　尚書公子": "Chapter One: The Minister's Son"}
                                             # 冷開場也要给：{"冷開場": "A Night at Sandy Ridge"}，不写 Cold Open
OPEN_NAME = None                             # 冷開場在简介章节里的中文名，取它讲的那件事，如 "沙嶺的一夜"。
                                             # 「冷開場」是内部叫法，不能出去；不写 srt / gate2 / final 会拦
