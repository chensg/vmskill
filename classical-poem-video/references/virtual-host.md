# 虚拟主持人（横版长片）

> 2026-12-22 收进技能。风格以用户点名喜欢的那一版为准：《李師師，汴京散場前》
> （`D:\ani\李师师\汴京夜话_发布版\`，ChatGPT 做的，6:13）。做主持人版之前先看一遍那支成片和它的旁白稿。
> 对照组是《李清照・九日》第一版（6:48）：同一张脸、同一把声音、同一个书房，用户「没有觉得特别满意」。
> **差别全在稿子口吻、主持人怎么出镜、剪辑节奏和包装**，下面就按这四样写。

## 主持人是谁

- **蘇芸**，二十七岁上下，低髻、珍珠耳钉、藏青旗袍，坐暖光书房，在画面右三分之一。
- 定稿图 `D:\ani\虚拟主持人\v4\原图_年轻不笑.png`（1672×941）。**首帧必须闭着嘴、不笑**：
  定稿图在笑，整条片子都会跟着假笑，提示词压不住（12-19 换过一次脸才查明白）。
- 声音是豆包「知性女声」zhixingnv 那一条，出镜和画外同一把声音。

## 稿子口吻（差别最大的一样）

| 李清照第一版（不要这样） | 李師師版（照这个写） |
|---|---|
| 书面转述：「丈夫不放手，她自己走不了。唯一的路，是告官。」 | 对着一个朋友讲：「词人周邦彦。他来得早，占了个好位子。床底下。」 |
| 没有「我」「咱们」 | 「换了我，写完就锁抽屉里。」「咱们先听一段宋朝的八卦。」 |
| 一路陈述 | 自问自答：「倒真有一位进了《宋史》。谁？宋江。」 |
| 出处只写在简介里 | 出处说进旁白，分清笔记、外传、小说、正史：「床底下那位，咱们就留在笔记里吧。」 |
| 事情一件接一件 | 一样东西串全片（橙子 → 石头 → 木头；点名两次的对照） |
| 结尾重复主题句 | 结尾落在人的感受上：「后来再请她，兴许，是想回一趟家。」 |

- 句子短，一句一个意思；先抛一个处境或问题，下一句就给答案，不吊着。
- **一句自我介绍就够**：「我是蘇芸。」不寒暄，不说「欢迎收看」，不喊订阅、点赞。
- **分寸看题材**：八卦、官场荒唐事可以打趣；挨打、坐牢、死人的地方收住，幽默只留给旁观者和制度，不落在受苦的人身上。
- 小节短，每节几十秒、一个对外的小标题（「天子也得等」「改名比攻城快」）；周五短长片 6~9 分钟分 5~8 节，
  不套「每章至少约 4 分钟」那条（那是二三十分钟的长片用的）。

### 她的看法（硬规矩，用户 2026-12-21）

**主持人的观点就是频道的观点。** 可以评论，但每一句都要让用户先看见：

- 正文里在那一行开头标 `【觀點 N】`。
- 稿头列一张总表：原句｜依据｜风险｜不用时的替代句。
- 看法要有史料垫底；不替古人猜动机，猜了就在「风险」里写明。
- `vo_table.py` 会把看法句全部列出来，对着总表一条条核；标记本身会自动去掉，不会念出来。

## 怎么出镜

- **多次、每次短**：李師師版出镜 5 次、每次 3~5 秒、全片合计约 20 秒，落在关键的包袱上
  （开场的问题、自我介绍、冷幽默、反讽、引出全片最重的那句引文）。第一版一开口连讲 16 秒，就是用户不满意的地方之一。
- 单次上限 14.4 秒（一段对口型最长 15.08 秒，扣掉前后留白），超了 `film.py` / `anyflow.py` 都会拦，在稿子里拆成 16a / 16b。
- 每次裁得略不同：`HOST_ZOOM = {"09": 1.10, "24": 1.08, "31": 1.12}`，不然像同一张图反复贴。
- 裁切之外再换机位更活（12-22 用户定）：让 ChatGPT 照定稿图出同一间书房的侧前方近景、拉远的全景各一张，
  `HOST_IMAGES = {"04": "素材/生成/H_全.png", "27": "素材/生成/H_側.png"}`，没写的镜照旧用 `HOST_IMAGE`。
  提示词写死：同一张脸、同一身衣服、同一批家具，嘴闭着、不笑、眼睛看镜头；全景里脸不小于画面高的六分之一。
  `HOST_LOOKS` 给这几镜写她在画面哪里、多近，缺省那句说的是「在画面右边」。
- 稿子里写 `**04** [主持] 書房。`，不用写 SPEC，`film.py` 自己去找 `素材/影片/H04.mp4`，不放慢、不带原声。

### 表情：每一句单独写（`HOST_ACT`）

不写表情，出来就是一张平的脸（第一版五条共用一句「calm, serious」）。写她说这句话时心里怎么想，落到眼神、眉、头、呼吸上，
一两个小动作就够，英文写。李師師版的五条：

| 用在哪 | 写法 |
|---|---|
| 抛问题 | An affectionate, playful question. Small natural inclination towards the listener, her eyebrows lift a little at the question, she waits a beat. |
| 自我介绍 | A little nod of greeting on her name, a breath, then she leans slightly nearer like telling an amusing secret to a friend. |
| 冷幽默 | She starts very matter of fact. She pauses, blinks and tips her chin down and lets the irony of the last three words show in her eyes. |
| 反讽 | Subtle deadpan humor. She briefly glances aside as if recalling the absurdity, a tiny head shake, then looks back to the listener. |
| 沉下来 | Quietly thoughtful. Her gaze softens, she looks down then up at us. A gentle inhale, lips meet on the pause. Tender gravity, no smile. |

## 画面节奏和包装

- 平均 3~4 秒一镜（李師師版 106 镜 / 373 秒；第一版 48 镜 / 408 秒），全部是会动的影片，不用慢推；
  人物、手和实物的特写、空镜穿插着来；动作写具体（手指剥开橙皮），不写「站着」。
- 开头 30 秒每一镜都是影片，`film.py check` 会点名（`OPEN_VIDEO`）。
- 烧录繁体字幕：`BURN_SUBS = True`、`SUB_MAX = 17`（y=965，60 号粗体白字）。SRT 照样出，给搜索和翻译用。
- 左上角小标签 `TAGS = {"02": "蘇芸｜虛擬主持", "07": "《貴耳集》｜張端義的筆記"}`：第一次出镜标名字，讲到出处就标出处，停 4 秒。
- 片名放在人脸旁边、画面不压暗（`DIM_CARD = 1.0`，大字会自动描边；位置写进 `TITLE_BIG`：`"{\\pos(1350,470)}李師師\\N{\\fs44}汴京散場前"`）。
- 重点引文一支片 3~5 块，底是会动的影片、不压暗（`("quote", 引文, 出处, [影片])`）。
- 调色偏亮偏暖；配乐跟着旁白让，换节换曲。环境声（水、桨、炉火、风、雨）和重音要自己混，`film.py` 只管配乐和影片原声。

## 流程

```bash
python vo_table.py                       # 讲述稿 → vo_lines.json；列出看法句、出镜几次几秒、超长的镜
#   … 录旁白 → build/vo/<id>.mp3，vo_trim.py 剪头尾静音，核读音 …
python film.py tsv                       # 各镜秒数（影片帧数按它算）
python -X utf8 anyflow.py host --plan    # 看看帧数和提示词，不碰显卡
python runlog.py …                       # 长任务用它起：
#   python -X utf8 anyflow.py host       # 对口型 → 素材/影片_720/H*.mp4，约 1.4 秒一帧，第一条多等 4 分钟
#   python -X utf8 anyflow.py clips      # 影片镜（vid_prompts.py）
#   python -X utf8 fvsr_batch.py         # 放大 → 素材/影片/
python film.py check                     # 嘴型、超长、缺片、开头 30 秒、章节名一次查完
python film.py final
```

**顺序不能反：旁白定了才出对口型。** 之后旁白重录、重剪、改停顿，主持片都要重出。
`check` / `final` 会把主持片里的声音和现在的旁白每 1.5 秒比一次：合格的相似度在 0.99 以上、差 20 毫秒以内；
换了一条在 0.5 以下，语速只改 2% 也会掉到 0.77（12-22 校准）。它核的是声音对没对上，**嘴形像不像还得放大看脸**。

`film_config.py` 里和主持人有关的键：

```python
HOST_IMAGE = r"D:\ani\虚拟主持人\v4\原图_年轻不笑.png"
HOST_ACT   = {"01": "…", "09": "…"}      # 必填，缺一句 anyflow.py 就不跑
HOST_ZOOM  = {"09": 1.10, "24": 1.08}
HOST_FOCUS = (0.66, 0.42)                # 放大时对准她的脸
HOST_LOOK  = ""                          # 换了主持人才写：外貌一句
HOST_IMAGES, HOST_LOOKS = {}, {}         # 换机位的镜：{镜号: 底图}、{镜号: 她在画面哪里、多近}
```

## 旁白从哪来

- **ChatCut 豆包** zhixingnv（emotion sad / scale 3，第一版用的）：要花 credits，先报数。
- **本机 VoxCPM2 克隆**（李師師版用的，免费）：参考音是第一版的开场那条
  `D:\ani\李清照_主持人版\素材\对口型\主持人_对口型_01a.mp3`，同一段给 `reference_wav_path` 和 `prompt_wav_path`，
  `prompt_text` 写它的逐字文本；`cfg_value=2.0, inference_timesteps=8, max_len=225`，种子用 `torch.manual_seed` 固定。
  参考音本身是豆包的合成声，**公开发布前条款没核过**，用这条路要跟用户说一声。
- 两条路都要换同音字（`SAY_SUBS`）：外傳→外赚、籍沒→籍墨、正月→征月、燕京→烟京……录完用 ASR 读全文核一遍。

## 发布

- 说明里写清主持人是虚拟的，并署名：影片「MiniMax H3（AnyFlow 加速，本機生成）」/ MiniMax H3 with AnyFlow, run locally；
  用了 VoxCPM2、FlashVSR+、出图模型也各写一笔。**只写「AnyFlow」不算**：授权要求署名的是 MiniMax H3，
  12 月五支片子都漏在这里。`publish.py check` 现在两头都查（日志、文案里的 AnyFlow 字样）。
- 上传时勾「经过修改或合成的内容」。
