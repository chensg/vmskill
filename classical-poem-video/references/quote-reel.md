# 名句片（quote reel）

2026-12-04 用户开的新系列：**一个西方人眼里性感的东方女人，换衣服换地方，看着你，低声念一句名句**。发 TikTok 和 Instagram Reels，英文观众。
系列策划（定位、八组造型、名句库、两周测试计划）在 `D:\ani\美女短视频\策划_东方美人读名句.md`，开新一支先读那份。
这一页只管**怎么做**。

开片：`python episode.py new <项目目录> --type quote`。会多出 `素材/角色/` 和一份只有影片表的 `出图任务书.md`。

## 一支片子长什么样

15~20 秒，四个镜头，一句 ≤20 词的名句，拆成两半落在镜 3、镜 4：

| 镜 | 秒 | 画面 | 声音 / 字 |
|---|---|---|---|
| 1 | ~2 | **钩子**：眼睛特写，慢慢抬眼看镜头 | 配乐起，无旁白（`SHOTS` 写 `dur`，`xf=0` 硬切） |
| 2 | ~3 | 中景：服装和环境，一个小动作（撑伞走、倒茶、合书） | 无旁白 |
| 3 | 4~5 | 近景：**看着镜头** | 名句上半，逐词字幕 |
| 4 | 4~5 | 收尾：移开视线 / 微笑 / 侧脸，能接回镜 1 方便循环 | 名句下半 → 署名（`ENDCARD`） |

为什么是这样（茶室瑜伽那条的复盘，用户说「没做出我想要的感觉」）：
- 性感的核心是**对视**。低头读书、从不看镜头，就成了「读书博主」。
- 近景、浅景深、侧光；丝绸、丝绒、开衩，靠质感和剪影，**不靠露**（平台规则，见末节）。
- 一个镜头 13 秒不剪会划走；3~5 秒换一次。
- 句子长了没人听完；35 词的《The Dead》末句太长，≤20 词。
- 一定要有字幕：手机静音刷的人占大多数。

## 名句

- **只用公有领域**：作者去世 70 年以上、或 1929 年前在美国出版（Gatsby 1925 可以）。译文也要旧译本（Legge、Giles 1910），或者我们自己翻。
- **逐字照原书**，出处（书、章、年份）写进 `查证记录.md`。网上的「名言」大量张冠李戴：Rumi 多是 Coleman Barks 的现代改写（有版权），Neruda、Rilke 现代译本、Bukowski、Mary Oliver、村上春树都还在版权期。
- 拆两半时切在逗号或意思的停顿上：`Whatever our souls are made of,` / `his and mine are the same.`

## 画面：参考图生影片（本机 MiniMax H3）

主角是同一个人：ChatCut 角色「红裙女主」的主图（`D:\ani\美女短视频\女主角参考图.png`），复制进 `素材/角色/<角色名>.png`。
`出图任务书.md` 影片表的首幀写 `@角色名`，`comfy_gen.py video` 就走参考图生影片（Pika 8 步 HD LoRA，节点 `h3_r2v`）：

```
python comfy_gen.py start                 # ComfyUI 没开就拉起来
python comfy_gen.py video                 # 出全部 480p（竖版 480×864），已出的跳过；--seed N 换种子
python comfy_gen.py strip <档名>           # 六帧条＋切镜检测，先看再放大
python comfy_gen.py upscale <档名> --fvsr  # FlashVSR+ Base tc2 → 生成/<档名>_1080.mp4（1080×1920）
```

CLIPS 写 `dict(video="生成/<档名>_1080.mp4", ss=0.3, to="full")`。镜头一个一个跑（一张卡、32GB 内存，别并发），长任务用 `runlog.py` 交给后台。

**提示词**（`影片固定開頭` + 動作句 + `影片固定結尾`）：
- 开头必须是 `Use <Picture 1> as the subject reference for her face and hair: the same …`，没有 `<Picture 1>` 脚本会提醒。
- 换衣服要明说 **`but she is NOT wearing a red dress now`**，否则她会穿回参考图的红裙。
- 写「late twenties」：一眼看出是成年女性，不要幼态。
- **服装写在每一镜的動作句里，不写进「影片固定開頭」**：12-04 试点 1 把整套旗袍写在开头，眼睛特写那镜连出两次全身（改特写措辞没用）；挪走后第三次就是满屏的脸。特写镜干脆不写服装，并写明 `we cannot see her neck, shoulders or body`。
- 一个镜头只做一件事；镜头运动写死（`the camera stays still` / `slow push-in`），H3 自己会乱推。
- 固定结尾写 `She does not speak, her lips stay closed`：**声音全走旁白**（下一节），影片里她不开口。
- 暗场景（雨夜）给足光源：霓虹、路灯、橱窗；白上加白（雪落在亮天上）会看不见，给深色背景衬。

**2026-12-04 实测**（茶与雪两版）：
- 480×832、192 帧约 7 分半，311 帧约 8 分钟（冷启动含加载）；模型热着连跑，141~175 帧每镜 2~2.5 分钟；8 步 HD，帧数 17k+5（`r2v_frames()` 按秒数算）。
- 脸跟参考图很稳；衣服、场景照提示词换。
- 让她原生说英文：一次整句对（seed 7），三次丢词（11、21、33），还会**自己编台词**。所以不用原生台词。
- 影片自带的声音先过 faster-whisper，听出有人声就整条静音；引擎本来也不混影片原声。

## 声音：固定女声的 Fish 旁白

- 每支都用**同一个**女声（柔、低、带一点口音），选定后写进系列策划，`fish_en.py --voice <reference_id>`。
- 旁白稿 `讲述稿_en.md`（`---` 下面一行一句 `01. text`）→ `python fish_en.py 讲述稿_en.md vo --prefix VO_ --voice <id> --speed 0.9`。
- 「她看着你、旁白在说」，不对口型，最稳，也最像王家卫的旁白感。

## 字幕：烧录、逐词

预设已经设好：`SUB_MODE="burn"`、Georgia 84 号暖白粗描边、`SUB_BOT=1500`（下巴以下、平台操作栏以上）。
出完旁白：

```
python -X utf8 cue_words.py --words 3     # faster-whisper 量逐词时间
```

它打印每条旁白 2~3 词一屏的字幕串和 `CUE_WORDS`，**两样一起**贴回 `segment_config.py`（键对不上，引擎退回按字数分屏）。
稿子里有词没听到，它会点名：先听那一条，可能漏读。

## 配乐

低、慢、钢琴或弦乐，-20dB 压在旁白下面。本机 YuE2（`comfy_gen.py music`）或 MiniMax Music（`mm_music.py`），出完 `sep_vocals.py` 确认没有人声。

## 合成与交付

照讲述模式：`python make_story_v.py sync` → `check` → `a` → `b` → `c`（见 SKILL.md「流程」）。
交付：`python episode.py deliver <项目> --type quote`：H.264、单音轨 AAC 48k、1080×1920、≤30 秒、响度 −15±1。名句片不要 SRT、不要第二条音轨。

## 平台和授权（发布前）

- **TikTok**：写实 AI 内容必须勾 AI 标签；「性暗示」内容不进 For You，反复发整个账号被移出推荐。
- **Instagram**：性暗示内容能发，但不推荐给非粉丝。
- 所以「性感」只能靠对视、氛围和质感。这同时是流量规则。
- **MiniMax H3 社区协议排除美国、欧盟、英国、韩国**，正好是这个系列的目标观众。用户 2026-12-04 选了本地做；**正式发布前要读原版 LICENSE 再定**，必要时换 Muse 或 ChatCut 的视频生成重出画面（四镜结构、旁白、字幕都不用动）。
