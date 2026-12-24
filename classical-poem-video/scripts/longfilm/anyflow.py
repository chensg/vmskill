# -*- coding: utf-8 -*-
"""本机 AnyFlow（MiniMax H3 ＋ AnyFlow2 四步 LoRA）：长片和 Short 的影片镜，和虚拟主持人的对口型镜。

    python -X utf8 anyflow.py clips [id…]          # vid_prompts.V 逐条图生影片 → 素材/影片_720/<id>.mp4
    python -X utf8 anyflow.py host  [镜号…]        # [主持] 镜：定稿图＋这一镜的旁白 → 素材/影片_720/H<镜号>.mp4
        --seed N      种子（缺省 42）；已有的跳过，指定 --redo 才重出（旧的留成 _v1、_v2）
        --plan        不起服务、不碰显卡：只列每条的帧数，把工作流写进 build/_anyflow_plan.json
        --proj 目录   不在 build/ 里跑时指定项目
    然后 python -X utf8 fvsr_batch.py              # FlashVSR+ 放大 → 素材/影片/（竖版 素材/影片_1080/），合成从那里取

**横竖版自己认**：build/ 里有 film_config.py ＝长片，1280×704；只有 segment_config.py ＝Short，704×1280，
帧数由 vid_prompts.py 向讲述引擎现要每镜秒数（不手抄）。Short 只有 clips，没有 host。

长任务用 runlog.py 起。要停：在 build/ 下建一个 STOP_ANYFLOW 文件，跑完手上这条就停（runlog 里后面的步骤也不跑）。
有没出的：退出码 1（在 runlog 里：后面照跑，末行点名）。

- 约 1.4 秒一帧（141 帧 196 秒，12-22 实测），第一条另加约 4 分钟载入模型；1280×704、24 帧、帧数 17k+5、最长 362 帧＝15.08 秒。
- 起的是独立的测试版 ComfyUI（端口 8197），生产版（8188）在跑就等它，再让它放掉显存。
- 显卡红线、排队、日志都用 comfy_gen.py 那一套：功耗 >345W 或显存频率 >9150MHz 立刻中断（原来各项目自己抄的是 360W、连续 30 秒才停）。
- **每条都记进 素材/生成/comfy_log.jsonl（model＝MiniMax H3）**：publish.py check 靠它提醒署名。以前不记，
  五支片子的说明里只写了「AnyFlow」，授权要求的「MiniMax H3」全漏了（12-22 查出）。
- 对口型：旁白前面垫 8 帧静音（嘴先闭着、吸口气再开口），出来以后把这 8 帧裁掉，成品第 0 帧＝旁白第 0 秒。
  每一句要在 film_config.py 的 HOST_ACT 里写表情，没写不跑：不写，出来就是一张没有表情的脸（references/virtual-host.md）。
"""
import argparse, importlib, json, math, os, shutil, subprocess, sys, time

sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
for d in (os.path.expanduser("~/.claude/skills/classical-poem-video/scripts"), os.path.dirname(HERE), HERE):
    if os.path.isfile(os.path.join(d, "comfy_gen.py")):
        sys.path.insert(0, d)
import comfy_gen as cg  # noqa: E402
import film as F  # noqa: E402

ROOT = cg.COMFY_ROOT
EVAL = os.path.join(ROOT, "ComfyUI_anyflow_test", "_eval")
OUT, INPUT = os.path.join(EVAL, "out"), os.path.join(EVAL, "input")
PORT = 8197
WF = "video_pika_h3_i2v_8step_hd.json"            # 借它的模型、编码、解码节点，采样换成 AnyFlow 四步
W, H, FPS, MAXF = 1280, 704, 24, 362
LEAD = 8                                          # 对口型前面垫几帧静音
LOOK = "The SAME Chinese presenter as in the first image, in navy on the right of the frame,"
HOST_PROMPT = (
    "Natural candid live action Chinese documentary. {look} talks directly to one friend just behind the camera in conversational "
    "Mandarin. {act} Understated expressive natural delivery with a relaxed jaw, realistic gentle lip closures on the consonants, "
    "precise small mouth shapes in time with each syllable. Unforced breathing, blinks and small changes of gaze, lips relax in "
    "pauses. No forced smile, no exaggerated mouth, no posing. No gesture. Her hair, clothes and appearance are unchanged, the room "
    "is still, nobody else appears. Stationary camera, one continuous take, no text. Audio: A warm female voice saying in Mandarin 「{line}」.")


def grid(n):
    """≥n 的最小 17k+5。"""
    return 17 * max(0, math.ceil((n - 5) / 17)) + 5


def base_wf():
    for d in cg.WF_DIRS:
        p = os.path.join(d, WF)
        if os.path.isfile(p):
            src = json.load(open(p, encoding="utf-8"))
            break
    else:
        sys.exit("!!! 找不到 comfy/%s" % WF)
    w = {k: src[k] for k in ("1", "2", "3", "4", "7", "8", "9", "11", "12", "13", "14", "15", "16", "17")}
    w["5"] = {"class_type": "AnyFlow2LoraLoader", "inputs": {"model": ["1", 0], "lora_name": "AnyFlow2-H3-T2VA-33B-4step.pt", "strength": 1.0}}
    w["6"] = {"class_type": "MiniMaxH3SigmaShift", "inputs": {"model": ["5", 0], "shift_video": 12.0, "shift_audio": 3.0}}
    w["10"] = {"class_type": "AnyFlow2Sigmas", "inputs": {"steps": 4, "mode": "t2va"}}
    w["11"]["inputs"]["model"] = ["6", 0]
    return w


def workflow(name, prompt, n, seed, image, audio=None):
    w = base_wf()
    w["7"]["inputs"].update(prompt=prompt, width=W, height=H, length=n)
    w["8"]["inputs"]["noise_seed"] = seed
    w["16"]["inputs"]["filename_prefix"] = "vmskill/" + name
    w["17"]["inputs"]["image"] = image
    if audio:                     # 音频锚在第 0 帧：声音就是这条旁白，嘴跟着它走
        w["30"] = {"class_type": "LoadAudio", "inputs": {"audio": audio}}
        w["31"] = {"class_type": "MiniMaxH3AddGuide", "inputs": {"positive": ["7", 0], "latent": ["7", 1], "audio_vae": ["4", 0],
                                                               "audio": ["30", 0], "frame_idx": 0}}
        w["11"]["inputs"]["conditioning"] = ["31", 0]
    return w


# ---------------------------------------------------------------- 两种活
def clip_jobs(ids):
    vp = importlib.import_module("vid_prompts")
    bad = [i for i in ids if i not in vp.V]
    if bad:
        sys.exit("!!! vid_prompts.py 里没有：%s" % "、".join(bad))
    jobs = []
    for i in ids or list(vp.V):
        shot, first, last, prompt, _ = vp.V[i]
        if last:
            sys.exit("!!! %s 写了尾帧，AnyFlow 这条路只吃首帧；用 run_pika.py，或拆成两条" % i)
        jobs.append(dict(name=i, shot=shot, first=first, prompt=prompt, frames=vp.frames(i), audio=None))
    return jobs


def host_jobs(shots):
    rows = [s for s in F.read_shots() if s["tag"].startswith("主持")]
    known = {s["n"] for s in rows}
    bad = [n for n in shots if n not in known]
    if bad:
        sys.exit("!!! 稿子里这些不是 [主持] 镜：%s（有：%s）" % ("、".join(bad), "、".join(sorted(known)) or "一个都没有"))
    rows = [s for s in rows if not shots or s["n"] in shots]
    pic = lambda n: (lambda x: x and F.P(x))(F.C.HOST_IMAGES.get(n) or F.C.HOST_IMAGE)      # 换了机位的镜用自己那张
    for s in rows:
        if not pic(s["n"]) or not os.path.isfile(pic(s["n"])):
            sys.exit("!!! 镜 %s 的主持人底图没写或不在（film_config.py 的 HOST_IMAGES / HOST_IMAGE，闭着嘴的那张）：%s" % (s["n"], pic(s["n"])))
    mute = [s["n"] for s in rows if not str(F.C.HOST_ACT.get(s["n"], "")).strip()]
    if mute:
        sys.exit("!!! 这些主持镜在 HOST_ACT 里没写表情：%s —— 一句一条英文，写这句话她心里怎么想、眼神和头怎么动" % "、".join(mute))
    jobs = []
    for s in rows:
        if not s["vo"]:
            sys.exit("!!! 镜 %s 是 [主持] 却没有旁白" % s["n"])
        vo = os.path.join(F.P(F.C.VO_DIR), s["vo"]["id"] + ".mp3")
        if not os.path.isfile(vo):
            sys.exit("!!! 缺旁白 %s：先录旁白，嘴型是跟着它走的" % vo)
        L = F.dur(vo)
        if L > F.HOST_MAX:
            sys.exit("!!! 镜 %s 的旁白 %.1f 秒，一段对口型最多 %.1f 秒：在稿子里拆成 %sa / %sb" % (s["n"], L, F.HOST_MAX, s["n"], s["n"]))
        n = min(MAXF, grid(math.ceil((LEAD / FPS + L + F.after(s) + 0.05) * FPS)))
        jobs.append(dict(name=F.C.HOST_PREFIX + s["n"], shot=s["n"], first=pic(s["n"]), frames=n, audio=vo,
                         prompt=HOST_PROMPT.format(look=F.C.HOST_LOOKS.get(s["n"]) or F.C.HOST_LOOK or LOOK, act=F.C.HOST_ACT[s["n"]].strip(), line=s["vo"]["txt"])))
    return jobs


def find_still(job, dest):
    f = job["first"]
    if os.path.isabs(f):
        return f
    if f.startswith("@"):                          # 接着上一条拍：取它的最后一帧
        for d in (dest, F.P(F.C.VID_DIR)):
            p = os.path.join(d, f[1:] + ".mp4")
            if os.path.isfile(p):
                return p
        return None
    gen = os.path.join(F.C.PROJ, "素材", "生成")
    for p in (os.path.join(gen, "1080", f + ".png"), os.path.join(gen, f + ".png"), os.path.join(gen, f + ("_1080x1920.png" if H > W else "_1920x1080.png")),
              os.path.join(F.C.PROJ, "素材", "首帧", f + ".png"), F.P(F.C.STILL_PAT.format(n=job["shot"]))):
        if os.path.isfile(p):
            return p
    return None


def prepare(job, dest):
    """首帧和音频放进 ComfyUI 的 input/。返回 (图名, 音频名)。"""
    src = find_still(job, dest)
    if not src:
        raise RuntimeError("找不到首帧 %s" % job["first"])
    tag = "vm_%s_%d" % (job["name"], os.getpid())
    img = os.path.join(INPUT, tag + ".png")
    cut = ["-sseof", "-0.1"] if src.lower().endswith(".mp4") else []
    subprocess.run(["ffmpeg", "-v", "error", "-y"] + cut + ["-i", src, "-frames:v", "1", "-update", "1", "-vf",
                    "scale=%d:%d:force_original_aspect_ratio=increase:flags=lanczos,crop=%d:%d" % (W, H, W, H), img], check=True)
    if not job["audio"]:
        return tag + ".png", None
    lead_audio(job, os.path.join(INPUT, tag + ".wav"))
    return tag + ".png", tag + ".wav"


def lead_audio(job, dst):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", job["audio"], "-af",
                    "adelay=%.3f:all=1,apad,atrim=duration=%.4f" % (LEAD * 1000 / FPS, job["frames"] / FPS), "-ar", "48000", dst], check=True)


def trim_lead(raw, dst):
    """裁掉前面垫的那几帧，画面和声音一起裁：成品第 0 帧＝旁白第 0 秒。"""
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-vf", "trim=start_frame=%d,setpts=PTS-STARTPTS" % LEAD,
                    "-af", "atrim=start=%.5f,asetpts=PTS-STARTPTS" % (LEAD / FPS), "-c:v", "libx264", "-crf", "10", "-preset", "slow",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", dst], check=True)


# ---------------------------------------------------------------- 服务
def start_server():
    env = dict(os.environ, HF_HOME=os.path.join(ROOT, "cache", "huggingface"), TORCH_HOME=os.path.join(ROOT, "cache", "torch"),
               HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", PYTHONDONTWRITEBYTECODE="1")
    for d in (OUT, INPUT, os.path.join(EVAL, "tmp"), os.path.join(EVAL, "user_anyflow")):
        os.makedirs(d, exist_ok=True)
    if cg.alive():                                  # 生产版开着：等它跑完手上的，再让它放掉显存
        cg.wait_idle()
        cg._req("/free", {"unload_models": True, "free_memory": True}); time.sleep(10)
    cg.URL = "http://127.0.0.1:%d" % PORT
    if cg.alive():
        sys.exit("!!! 端口 %d 上已经有一个 ComfyUI（上一次没关，或别的会话在跑）。等它完，或关掉再来" % PORT)
    log = open(os.path.join(EVAL, "server_anyflow.log"), "wb")
    p = subprocess.Popen([os.path.join(ROOT, "python_anyflow_test", "python.exe"), "-u", "-s",
                          os.path.join(ROOT, "ComfyUI_anyflow_test", "main.py"), "--windows-standalone-build", "--disable-auto-launch",
                          "--offline", "--listen", "127.0.0.1", "--port", str(PORT), "--reserve-vram", "1.5", "--output-directory", OUT,
                          "--temp-directory", os.path.join(EVAL, "tmp"), "--user-directory", os.path.join(EVAL, "user_anyflow"),
                          "--input-directory", INPUT, "--database-url", "sqlite:///:memory:", "--extra-model-paths-config",
                          os.path.join(ROOT, "ComfyUI_piH3_test", "_eval", "paths.yaml")],
                         stdout=log, stderr=subprocess.STDOUT, env=env, cwd=os.path.join(ROOT, "ComfyUI_anyflow_test"))
    for _ in range(300):
        if p.poll() is not None:
            sys.exit("!!! 测试版 ComfyUI 起不来，看 %s" % log.name)
        if cg.alive():
            return p
        time.sleep(2)
    p.kill()
    sys.exit("!!! 测试版 ComfyUI 十分钟没起来，看 %s" % log.name)


def load_proj(build, proj, what):
    """长片读 film_config.py；Short 没有它，只有 segment_config.py：竖版，成品取 影片_1080/。"""
    global W, H
    if os.path.isfile(os.path.join(build, "film_config.py")) or not os.path.isfile(os.path.join(build, "segment_config.py")):
        F.load_config(os.path.join(build, "film_config.py"), proj)
        return
    if what == "host":
        sys.exit("!!! Short 没有 [主持] 镜，这里只能用 clips")
    W, H = H, W
    F.C.PROJ, F.C.VID_DIR, F.C.STILL_PAT = proj, "素材/影片_1080", "素材/生成/{n}.png"


def lacking(names):
    """有没出的，不许算完成。在 runlog.py 里跑：记进它给的文件，后面的步骤照跑，日志末行点名；单独跑：退出码 1。"""
    p = os.environ.get("RUNLOG_MISSING")
    if not p:
        sys.exit(1)
    with open(p, "a", encoding="utf-8") as f:
        f.write("%s：%s\n" % (os.path.basename(__file__), " ".join(names)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=["clips", "host"]); ap.add_argument("ids", nargs="*")
    ap.add_argument("--seed", type=int, default=42); ap.add_argument("--redo", action="store_true")
    ap.add_argument("--plan", action="store_true"); ap.add_argument("--proj"); ap.add_argument("--dest")
    a = ap.parse_args()
    proj = os.path.abspath(a.proj or (os.path.dirname(HERE) if os.path.basename(HERE) == "build" else os.getcwd()))
    build = os.path.join(proj, "build")
    sys.path.insert(0, build)
    load_proj(build, proj, a.what)
    cg.set_proj(proj)
    cg.NODES["anyflow"], cg.FAMILY["anyflow"] = {"save": ("16", "SaveVideo")}, "video_anyflow"
    dest = os.path.abspath(a.dest or os.path.join(proj, "素材", "影片_720"))
    jobs = clip_jobs(a.ids) if a.what == "clips" else host_jobs(a.ids)
    final = F.P(F.C.VID_DIR)
    have = lambda j: any(os.path.isfile(os.path.join(d, j["name"] + ".mp4")) for d in ((dest,) if a.dest else (dest, final)))
    todo = [j for j in jobs if a.redo or not have(j)]
    print("%dx%d  %d 条，已有跳过 %d，要跑 %d 条、%d 帧，估 %.0f 分钟" % (W, H, len(jobs), len(jobs) - len(todo), len(todo), sum(j["frames"] for j in todo),
                                                       sum(j["frames"] for j in todo) * 1.4 / 60 + (4 if todo else 0)))
    for j in todo:
        print("  %-6s 鏡%-4s %3d 帧 %5.2f 秒%s" % (j["name"], j["shot"], j["frames"], j["frames"] / FPS, "  对口型  底图 " + os.path.basename(j["first"]) if j["audio"] else ""))
    if a.plan:
        with open(os.path.join(build, "_anyflow_plan.json"), "w", encoding="utf-8", newline="\n") as f:
            json.dump({j["name"]: workflow(j["name"], j["prompt"], j["frames"], a.seed, j["name"] + ".png", j["audio"] and j["name"] + ".wav")
                       for j in todo}, f, ensure_ascii=False, indent=1)
        return
    if not todo:
        return
    lost = [j["name"] for j in todo if not str(j["first"]).startswith("@") and not find_still(j, dest)]
    if lost:
        print("!! 这几条找不到首帧图，会跳过：%s（放进 素材/生成/，文件名＝vid_prompts 里的首帧名）" % "、".join(lost))
    cg.guard_gpu()
    os.makedirs(dest, exist_ok=True)
    stop, bad, halted = os.path.join(build, "STOP_ANYFLOW"), [], False
    p = start_server()
    try:
        for k, j in enumerate(todo, 1):
            if os.path.exists(stop):
                print("看到 STOP_ANYFLOW，停（下次跑之前先删掉这个文件）"); bad += [x["name"] for x in todo[k - 1:]]; halted = True; break
            out = os.path.join(dest, j["name"] + ".mp4")
            try:
                img, au = prepare(j, dest)
            except Exception as e:
                print("!! %s 准备不了：%s，跳过" % (j["name"], e)); bad.append(j["name"]); continue
            raw = os.path.join(dest, "_raw_%s.mp4" % j["name"]) if au else out
            sec, peak = cg.run("anyflow", workflow(j["name"], j["prompt"], j["frames"], a.seed, img, au), raw, j["name"])
            if au:
                cg._keep_old(out); trim_lead(raw, out); os.remove(raw)
            vw, vh, vd = cg.probe(out)
            cs = cg.cuts(out)
            cg.log(dict(kind="video", name=j["name"], model="MiniMax H3", via="AnyFlow2 4 步", license="MiniMax H3 community（署名＋AI 披露）",
                        mode="lipsync" if au else "i2v", steps=4, size=[vw, vh], dur=round(vd, 2), seed=a.seed, prompt=j["prompt"],
                        out=os.path.relpath(out, proj), sec=round(sec), peak=peak, cuts=cs))
            print("[%d/%d] %s ok %.0f 秒，%s  %s" % (k, len(todo), j["name"], sec, cg._peak_txt(peak), time.strftime("%H:%M")))
            if cs:
                print("   !! 第 %s 秒有硬切，换种子重出：--redo --seed 7" % "、".join("%g" % t for t in cs))
    finally:
        try:
            cg._req("/free", {"unload_models": True, "free_memory": True})
        except Exception:
            pass
        p.terminate(); p.wait(60)
    print("ANYFLOW_DONE", "没出的：" + " ".join(bad) if bad else "全部出完")
    if halted or (bad and len(bad) == len(jobs)):
        sys.exit(1)                                 # 叫停的、一条都没出的：后面的步骤不该接着跑
    if bad:
        lacking(bad)


if __name__ == "__main__":
    main()
