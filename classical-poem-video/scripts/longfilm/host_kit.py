# -*- coding: utf-8 -*-
"""虚拟主持人的造型库：服装 × 演播室 × 机位（坐／站），开一支片时各挑一样。

    python -X utf8 host_kit.py list                       # 列出所有选项，哪几套底图已经齐了
    python -X utf8 host_kit.py options                    # 写「選項圖」任务书：每件衣服一张、每间演播室一张（空的），给用户挑
    python -X utf8 host_kit.py sheet                      # 收到的选项图拼成一张「造型選單.jpg」（A~F、1~6 标在图上）
    python -X utf8 host_kit.py brief E2 [坐中 站中 …]      # 挑好以后：这一套要用的机位底图任务书（不写机位＝六个全要）
    python -X utf8 host_kit.py check E2 [坐中 站中 …]      # 收图：在不在、是不是 16:9、够不够大

图都放在 HOST_LIB（缺省 D:/ani/虚拟主持人/造型）：选项/A.png、选项/1.png；一套一个目录 E2/坐中.png。
底图跟着**造型**走，不跟着片子走：同一套出过一次，以后哪支片都直接用。

film_config.py 里写三行，film.py / anyflow.py 自己去库里找底图、外貌那句和放大时对准哪里：

    HOST_KIT = "E2"                          # 服装字母＋演播室数字
    HOST_CAM = "坐中"                        # 没单独写的镜用哪个机位
    HOST_CAMS = {"04": "站全", "54": "站中"}   # 换机位的镜

单独写了 HOST_IMAGES / HOST_LOOKS / HOST_FOCI 的镜，以单独写的为准。
"""
import os
import sys

LIB = os.environ.get("HOST_LIB") or "D:/ani/虚拟主持人/造型"
FACE = "D:/ani/虚拟主持人/v4/原图_年轻不笑.png"          # 脸只认这一张（闭嘴、不笑）

# 代号: (名字, 适合什么题, 英文：全身穿什么, 英文：对口型提示词里的一小截)
OUTFITS = {
    "A": ("藏青旗袍", "書房講故事，現在用的這一身",
          "a plain long navy-blue jacquard qipao with a high mandarin collar, cloth knot buttons and long sleeves, hem at mid-calf, small pearl stud earrings", "in navy"),
    "B": ("墨綠立領外套", "家事、書信、溫情的題",
          "a tailored bottle-green wool jacket with a small stand collar and cloth knot buttons down the front, over a cream blouse, with a long black straight skirt, small pearl stud earrings", "in a dark green jacket"),
    "C": ("米白開衫", "親情、孩子、日常的題，最像鄰居",
          "a soft ivory knitted cardigan worn open over a cream stand-collar blouse buttoned to the neck, with a long camel wool skirt, small pearl stud earrings", "in an ivory cardigan"),
    "D": ("酒紅絲絨旗袍", "宮廷、年節、熱鬧的題",
          "a long wine-red velvet qipao with a high mandarin collar, long sleeves and thin matching piping, hem at mid-calf, small pearl stud earrings", "in wine-red velvet"),
    "E": ("炭灰西裝長裙", "查案、翻史料、破除傳說的題",
          "a well-cut charcoal-grey blazer, buttoned once, over an ivory silk blouse with a small stand collar, with a matching long charcoal wool skirt, softly A-line, falling to the ankles, small pearl stud earrings", "in a charcoal blazer"),
    "F": ("黛紫宋式褙子", "宋代的題；容易和故事裡的人混，少用",
          "a modern tailored take on a Song-dynasty beizi: a knee-length dusty-plum jacket with two narrow straight collar bands running down in parallel, never crossed, over an ivory top closed at the neck, with a long pleated grey skirt, small pearl stud earrings", "in a dusty-plum long jacket"),
}

# 代号: (名字, 适合什么题, 英文：房间, 英文：她坐在哪, 英文：她站在哪)
SETS = {
    "1": ("暖光書房", "現在用的這一間",
          "a warm quiet study: a tall lattice window with paper panes and soft daylight on the left, a dark rosewood bookcase with old thread-bound books and a celadon vase in the middle, a low tea table with a brown clay teapot and one cup at lower left, a glowing paper lantern lamp and a landscape scroll on the warm plaster wall at the right",
          "in the dark wooden armchair on the right", "on the open floor beside the rosewood bookcase, to the right of it"),
    "2": ("案卷室", "查案、審案、翻檔案",
          "an old archive room: a whole wall of dark wooden pigeonholes packed with rolled scrolls and cloth-tied document bundles with blank paper tags, a high window on the left throwing one broad beam of soft morning light, a long heavy wooden desk with a brass desk lamp, an inkstone, a neat pile of tied case files and a small rectangular block of dark wood",
          "in the dark wooden armchair behind the long desk, turned towards us", "in front of the wall of pigeonholes, just to the right of the long desk"),
    "3": ("臨窗茶室", "女性、書信、溫情的題，最亮",
          "a bright tea room: a large round moon window on the left opening onto a small classical Suzhou garden with bamboo, one tall pierced Taihu rock and a wet stone path, white plaster walls, pale wood floor, a low pale wooden tea table with a white porcelain tea set and one branch of plum blossom in a grey vase",
          "in a pale wooden armchair on the right", "beside the wooden frame of the round window, on the right side of the picture"),
    "4": ("現代演播室", "地圖、戰爭、連年份的題；背後大屏每支換一張圖",
          "a modern television studio for a history programme: a wide gently curved screen across the back wall showing one soft ink-wash landscape without any writing, warm vertical wooden slats at both sides, thin lines of amber light along the floor, a simple pale oak desk at lower left with one closed old book on it",
          "in a low pale leather armchair on the right", "on the open studio floor to the right of the oak desk, with the screen behind her"),
    "5": ("老戲台", "戲文和史實對照、民間故事",
          "an old small wooden opera theatre, empty: a carved wooden stage at the back with a plain deep-red curtain and two rows of lit red paper lanterns without writing, dark wooden pillars, rows of simple wooden benches in soft shadow at the left, warm light",
          "on a wooden chair in the front row at the right, turned towards us", "on the floor in front of the stage, at the right, with the lanterns behind her"),
    "6": ("夜色展廳", "出土文物、墓誌、博物館",
          "a quiet museum gallery at night: dark walls, a row of softly lit glass cases on the left holding a celadon bowl, a bronze mirror and a worn stone tablet whose carving cannot be read, polished dark stone floor with gentle reflections, plain walls",
          "in a plain dark wooden armchair standing on the floor at the right", "beside the nearest glass case, on the right side of the picture"),
}

# 代号: (什么时候用, 英文：镜头, 英文：姿势, 对口型时说她在哪、多近, 放大时对准哪里)
CAMS = {
    "坐中": ("坐著講，缺省機位", "Camera at eye level, a medium shot from the waist up. She is on the right third of the picture",
             "sitting", "hands resting in her lap",
             "sitting on the right of the frame,", (0.66, 0.42)),
    "坐側": ("坐著，說心裡話、冷幽默", "The camera has moved about 35 degrees to her right side and closer, a medium close-up from the chest up. She is a little right of centre, shoulders turned slightly away, face turned towards us",
             "sitting", "hands out of frame",
             "sitting, in a close view with her shoulders turned slightly away and her face towards us,", (0.58, 0.40)),
    "坐全": ("坐著，看得到整間屋子；開頭、結尾", "Camera further back, a medium wide shot that shows the room. The bottom edge of the picture cuts just below her knees, her feet are out of the picture, and her head is about a quarter of the picture height. She is a little right of centre",
             "sitting", "hands folded in her lap",
             "sitting a little right of centre in a wide view of the room,", (0.64, 0.36)),
    "站中": ("站著，打趣、換話題", "Camera at eye level, a medium shot. The bottom edge of the picture cuts at her hips, just below her hands, so her legs are out of the picture. She is on the right third of the picture",
             "standing upright and at ease", "hands loosely clasped in front of her waist",
             "standing on the right of the frame, at ease, hands loosely clasped,", (0.66, 0.38)),
    "站側": ("站著，靠在桌邊或架子旁，語氣近一點", "The camera has moved about 35 degrees to her right side and closer, a medium close-up from the chest up. She is a little right of centre, shoulders turned slightly away, face turned towards us",
             "standing", "one hand resting lightly on the furniture beside her, just at the edge of the frame",
             "standing, in a close view with her shoulders turned slightly away and her face towards us,", (0.58, 0.38)),
    "站全": ("站著，看得到整間屋子；開場、走進下一段", "Camera further back, a medium wide shot from the knees up that shows the room. She is a little right of centre",
             "standing upright and at ease", "one hand resting lightly on the furniture beside her, the other relaxed at her side",
             "standing a little right of centre in a wide view of the room, at ease on one spot,", (0.62, 0.32)),
}
MIN_W = 1280                      # 对口型出 1280×704，底图再小就要放大脸

LOOK = ("exactly the same face as in the attached portrait, same age (27), same small moles, same black hair in a low simple bun with a few loose strands")
CALM = "Mouth closed, lips relaxed, corners of the mouth level, not smiling; the whole mouth is clearly visible. Calm, attentive eyes looking straight into the lens."
END = ("Photorealistic frame from a Taiwanese television history programme, 35mm film look, natural skin texture, soft even light on her face. "
       "Landscape 16:9. No text, no writing, no logo, no watermark.")
END_ROOM = "Photorealistic frame from a Taiwanese television history programme, 35mm film look, soft natural light. Landscape 16:9. No text, no writing, no logo, no watermark."


def split(kit):
    """「E2」→ ("E", "2")；写错就停，告诉他有哪些。"""
    k = str(kit).strip().upper()
    if len(k) != 2 or k[0] not in OUTFITS or k[1] not in SETS:
        sys.exit("!!! 造型写成「服装字母＋演播室数字」，如 E2；现在是「%s」。服装 %s，演播室 %s（host_kit.py list 看名字）"
                 % (kit, "/".join(OUTFITS), "/".join(SETS)))
    return k[0], k[1]


def need_cam(cam):
    if cam not in CAMS:
        sys.exit("!!! 没有「%s」这个机位；有：%s" % (cam, "、".join(CAMS)))
    return cam


def picture(kit, cam, lib=None):
    o, s = split(kit)
    return os.path.join(lib or LIB, o + s, need_cam(cam) + ".png")


def spec(kit, cam, lib=None):
    """一个机位 → (底图, 对口型提示词里说她的那句, 放大时对准哪里)。film.py 用。"""
    o, _ = split(kit)
    c = CAMS[need_cam(cam)]
    return picture(kit, cam, lib), "The SAME Chinese presenter as in the first image, %s, %s" % (OUTFITS[o][3], c[4]), c[5]


def prompt(kit, cam):
    o, s = split(kit)
    c, room = CAMS[need_cam(cam)], SETS[s]
    place = room[3] if c[2] == "sitting" else room[4]
    face = ("Her face is large enough to read clearly, at least one sixth of the picture height. " if cam.endswith("全") else "")
    return ("The same woman as in the first attached picture, %s. She wears exactly the clothes of the second attached picture: %s. "
            "She is in exactly the room of the third attached picture, same furniture, same light: %s.\n"
            "She is %s %s, %s. %s. %sFull head in frame with space above it, the left part of the picture stays uncluttered. %s\n%s"
            % (LOOK, OUTFITS[o][2], room[2], c[2], place, c[3], c[1], face, CALM, END))


def option_prompts():
    out = []
    for k, (name, _, wear, _) in OUTFITS.items():
        out.append((k, name, [FACE], "The same woman as in the attached portrait, %s. She now wears %s. She stands upright and at ease, hands loosely clasped in front of her "
                    "waist, in front of a plain warm-grey plaster wall, facing us, in the centre of the picture, seen from just below the knees up. %s\n%s" % (LOOK, wear, CALM, END)))
    for k, (name, _, room, sit, stand) in SETS.items():
        out.append((k, name, [], "An empty room with nobody in it: %s. A chair for one presenter stands ready %s, and there is a clear open spot for a person to stand %s. "
                    "Camera at eye level, a medium wide view of the room, the right third of the picture kept free for the presenter.\n%s"
                    % (room, sit, stand, END_ROOM)))
    return out


def write(path, head, items):
    """items: [(编号, 标题, 参考图列表, 英文, 存到哪)]"""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    L = [head.rstrip(), ""]
    for n, title, refs, en, dst in items:
        L += ["### %s　%s" % (n, title), "", "存到：`%s`" % dst.replace("\\", "/"),
              "參考圖（照順序掛）：" + ("、".join("`%s`" % r.replace("\\", "/") for r in refs) if refs else "不用"), "", "```", en, "```", ""]
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(L))
    print("%d 张 → %s" % (len(items), path))


RULES = """
每張新開一次，貼整段英文，並照順序掛上寫著的參考圖。橫的 16:9，原生多大就給多大，不要放大，圖上不要加字。

收圖時看：臉和定稿照是同一個人；**嘴閉著、不笑**（底圖在笑，整條片子都會跟著假笑）；眼睛看鏡頭；沒有多出人來；沒有認得出的字。
"""


def cmd_options():
    p = os.path.join(LIB, "選項圖_出圖任務書.md")
    skip = {"A", "1"}                               # 现在用的那一身、那一间，定稿照里就有
    items = [(k, n, refs, en, os.path.join(LIB, "选项", k + ".png")) for k, n, refs, en in option_prompts() if k not in skip]
    head = ("# 主持人造型：選項圖任務書（ChatGPT 出，%d 張）\n\n服裝 %s 每件一張，演播室 %s 每間一張空的。A 藏青旗袍、1 暖光書房就是現在用的，不用出。\n\n"
            "給 ChatGPT 的一句話：\n\n```\n請讀 %s，照裡面每一段的英文提示詞和參考圖逐張生成，存到每一段寫的位置。不要改提示詞，不要放大，不要在圖上加字。\n```\n%s"
            % (len(items), "".join(k for k in OUTFITS if k not in skip), "".join(k for k in SETS if k not in skip), p.replace("\\", "/"), RULES))
    write(p, head, items)


def cmd_brief(kit, cams):
    o, s = split(kit)
    cams = [need_cam(c) for c in cams] or list(CAMS)
    wear, room = option_file(o), option_file(s)
    miss = [f for f in (wear, room) if not os.path.isfile(f)]
    if miss:
        print("!! 参考图还没收到（先出选项图）：" + "、".join(miss))
    p = os.path.join(LIB, o + s, "出圖任務書.md")
    first = picture(kit, cams[0])                    # 第一张定了以后，其余几张也挂它：同一条裙子、同一批家具才对得上
    same = "\nThe fourth attached picture already shows her in this room: keep the same clothes from head to toe, the same furniture and the same light; only her pose and the camera change."
    items = [(c, CAMS[c][0], [FACE, wear, room] + ([first] if i else []), prompt(kit, c) + (same if i else ""), picture(kit, c)) for i, c in enumerate(cams)]
    head = ("# 主持人底圖 %s：%s＋%s（%d 張）\n\n給 ChatGPT 的一句話：\n\n```\n請讀 %s，照裡面每一段的英文提示詞和參考圖逐張生成，存到每一段寫的位置。先出「%s」一張給我看，我說好再出其餘的。"
            "不要改提示詞，不要放大，不要在圖上加字。\n```\n%s\n這一套另外看：六張是同一間屋子、同一身衣服；全景裡臉不小於畫面高的六分之一。\n"
            % (o + s, OUTFITS[o][0], SETS[s][0], len(items), p.replace("\\", "/"), cams[0], RULES))
    write(p, head, items)


def option_file(k):
    """选项图；A 和 1 用定稿照顶（那张里就是这身衣服、这间书房）。"""
    f = os.path.join(LIB, "选项", k + ".png")
    return FACE if k in ("A", "1") and not os.path.isfile(f) else f


def problems(kit, cams=()):
    from PIL import Image
    out = []
    for c in cams or CAMS:
        f = picture(kit, c)
        if not os.path.isfile(f):
            out.append("%s 还没有：%s" % (c, f)); continue
        w, h = Image.open(f).size
        if abs(w / h - 16 / 9) > 0.03:
            out.append("%s 不是 16:9（%d×%d），对口型时会被裁掉边" % (c, w, h))
        if w < MIN_W:
            out.append("%s 只有 %d 像素宽，要 %d 以上" % (c, w, MIN_W))
    return out


def cmd_sheet():
    from PIL import Image, ImageDraw, ImageFont
    TW, TH, HD = 800, 450, 64
    font = ImageFont.truetype("C:/Windows/Fonts/msjhbd.ttc", 34)
    cells = [(k, v[0]) for k, v in OUTFITS.items()] + [(k, v[0]) for k, v in SETS.items()]
    im = Image.new("RGB", (TW * 3, (TH + HD) * 4), (24, 22, 20))
    d, got = ImageDraw.Draw(im), 0
    for i, (k, name) in enumerate(cells):
        x, y = i % 3 * TW, i // 3 * (TH + HD)
        d.text((x + 18, y + 10), "%s　%s" % (k, name), font=font, fill=(245, 225, 180))
        f = option_file(k)
        if os.path.isfile(f):
            a = Image.open(f).convert("RGB")
            s = max(TW / a.width, TH / a.height)
            a = a.resize((round(a.width * s), round(a.height * s)), Image.LANCZOS)
            im.paste(a.crop(((a.width - TW) // 2, (a.height - TH) // 2, (a.width + TW) // 2, (a.height + TH) // 2)), (x, y + HD)); got += 1
        else:
            d.text((x + 300, y + HD + 200), "還沒出圖", font=font, fill=(130, 120, 110))
    p = os.path.join(LIB, "造型選單.jpg")
    os.makedirs(LIB, exist_ok=True); im.save(p, quality=90)
    print("%d/%d 张 → %s" % (got, len(cells), p))


def cmd_list():
    print("服装"); [print("  %s %s：%s" % (k, v[0], v[1])) for k, v in OUTFITS.items()]
    print("演播室"); [print("  %s %s：%s" % (k, v[0], v[1])) for k, v in SETS.items()]
    print("机位"); [print("  %s：%s" % (k, v[0])) for k, v in CAMS.items()]
    done = {o + s: [c for c in CAMS if os.path.isfile(picture(o + s, c))] for o in OUTFITS for s in SETS}
    print("已经有底图的：" + ("；".join("%s（%s）" % (k, "、".join(v)) for k, v in done.items() if v) or "还没有"))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a[:1] == ["list"]:
        cmd_list()
    elif a[:1] == ["options"]:
        cmd_options()
    elif a[:1] == ["sheet"]:
        cmd_sheet()
    elif a[:1] == ["brief"] and len(a) > 1:
        cmd_brief(a[1], a[2:])
    elif a[:1] == ["check"] and len(a) > 1:
        bad = problems(a[1], [need_cam(c) for c in a[2:]])
        print("\n".join("!! " + b for b in bad) or "%s 齐了：尺寸都对。脸、嘴、眼神还得放大看" % a[1])
        sys.exit(1 if bad else 0)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
