# -*- coding: utf-8 -*-
"""本机 VoxCPM2 出中文旁白（Apache-2.0，不花额度）：每条出几个种子 → 本机 Whisper 挑读得对的 → vo/。

    D:/AI/VoxCPM2/.venv/Scripts/python -X utf8 vox_tts.py design "(一位四十多岁的男声，…)" "一句话"   # 设计一个音色 → vox_ref.wav/.txt
    D:/AI/VoxCPM2/.venv/Scripts/python -X utf8 vox_tts.py gen [VO_01 …] [--takes 3] [--set A]      # → vox_takes/<组>/<VO>_<种子>.wav
    python vox_tts.py pick [VO_01 …] [--set A]      # Whisper 核读音＋语速，挑一条 → vo/<VO>.mp3；全不对的列出来
    python vox_tts.py use VO_01 <种子> [--set A]    # 听过以后手动换一条

参考音放 build/vox_ref.wav，逐字稿放 build/vox_ref.txt（简体，和录音一字不差）；--set B 读 vox_ref_B.wav/.txt。
念的字和 el_tts.py 同一套：NARR 的 say 或 txt、tts_fix.json 的 zh.fix；这里再转成简体（繁体人名会读错）。
之后照旧：vo_trim.py apply → make_story_v.py sync。

坑（记忆 local-voxcpm2）：风格指示只能写在**半角**括号里，全角会被念出来；风格指示不能和逐字稿一起用；
2.0.3 没有 seed 参数，用 torch.manual_seed；显存约 6 GB，别和出图、出片同时跑（开录前自己等）。
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

try:
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
except Exception:
    pass
HERE = os.path.dirname(os.path.abspath(__file__))
WEIGHTS = "D:/AI/VoxCPM2/weights"
SEEDS = [42, 143, 244, 345, 446, 547]


def ref(s):
    b = os.path.join(HERE, "vox_ref" + ("" if s == "A" else "_" + s))
    return b + ".wav", b + ".txt"


def takes_dir(s):
    return os.path.join(HERE, "vox_takes", s)


def say_table():
    """gen 在 VoxCPM 的 venv 里跑，那里没有 opencc：念稿由系统 python 先算好。"""
    import shutil                                       # 只写 "python" 会先找到自己（venv 那个），要按 PATH 找系统的
    r = subprocess.run([shutil.which("python") or "python", "-X", "utf8", os.path.abspath(__file__), "_say"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode:
        sys.exit("!!! 取不到念稿：" + (r.stdout + r.stderr).strip()[-300:])
    return json.loads(r.stdout)


def cmd_say():
    import opencc
    import el_tts
    cc = opencc.OpenCC("t2s")
    print(json.dumps([(v, cc.convert(t.replace("著", "着"))) for v, t in el_tts.lines("zh")], ensure_ascii=False))


BATCH = r"anyflow|fvsr|inference\.run_stream|run_pika|mm_music|seedvr|ti\.py|blender|gen_ming"


def gpu_busy(need=9000):
    """别人在用就说谁在用，没人用返回空。只看显存会抢：放大只占 7GB，显存还剩 13GB，显卡却是满的；
    别人的批量活两条之间显存也会空一下，所以还要看批量脚本在不在（12-23 包拯）。只看，不碰别人的程序。"""
    free, util = (int(x) for x in subprocess.run(["nvidia-smi", "--query-gpu=memory.free,utilization.gpu", "--format=csv,noheader,nounits"],
                                                 capture_output=True, text=True).stdout.split("\n")[0].split(","))
    if free < need:
        return "显存只剩 %d MB" % free
    if util > 40:
        return "显卡占用 %d%%" % util
    ps = ("Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'python|blender' -and $_.ProcessId -ne %d -and $_.CommandLine -match '%s' } "
          "| ForEach-Object { $_.ProcessId }" % (os.getpid(), BATCH))
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.split()
    if r:
        return "别的批量任务还在（PID %s）" % " ".join(r[:4])
    import urllib.request
    for port in (8188, 8197):
        try:
            q = json.loads(urllib.request.urlopen("http://127.0.0.1:%d/queue" % port, timeout=3).read())
            if q.get("queue_running") or q.get("queue_pending"):
                return "ComfyUI %d 还有活" % port
        except (OSError, ValueError):
            pass
    return ""


def wait_gpu(need=9000, hours=10, calm=3, step=20):
    """连续 calm 次都没人用才动手。"""
    t0, ok, said = time.time(), 0, ""
    while ok < calm:
        why = gpu_busy(need)
        ok = 0 if why else ok + 1
        if why and why.split("（")[0][:4] != said:
            said = why.split("（")[0][:4]
            print(time.strftime("%H:%M"), "等显卡：" + why)
        if time.time() - t0 > hours * 3600:
            sys.exit("!!! 等了 %d 小时显卡还没空：%s" % (hours, why))
        if ok < calm:
            time.sleep(step)
    print(time.strftime("%H:%M"), "显卡空了，等了 %.0f 分钟" % ((time.time() - t0) / 60))


def replay_static(call):
    """CUDAGraph 重放：每条从 20 多秒降到约 2 秒（2026-12-22《曹操》第三版）。"""
    import torch
    st = dict(graph=None, n=0, a=[], k={}, out=None)
    keep = lambda v: v.clone() if torch.is_tensor(v) else v
    shape = lambda a, k: [tuple(v.shape) if torch.is_tensor(v) else None for v in list(a) + [k[x] for x in sorted(k)]]

    def run(*args, **kw):
        st["n"] += 1
        if st["n"] < 4:
            return call(*args, **kw)
        if st["graph"] is not None and shape(args, kw) != shape(st["a"], st["k"]):
            return call(*args, **kw)                     # 每条开头那一次是整段参考音，长度不同，照常算
        if st["graph"] is None:
            st["a"], st["k"] = [keep(v) for v in args], {k: keep(v) for k, v in kw.items()}
            st["graph"] = torch.cuda.CUDAGraph()
            with torch.cuda.graph(st["graph"]):
                st["out"] = call(*st["a"], **st["k"])
        for t, v in zip(st["a"], args):
            if torch.is_tensor(t):
                t.copy_(v)
        for k, v in kw.items():
            if torch.is_tensor(v):
                st["k"][k].copy_(v)
        st["graph"].replay()
        return st["out"].clone()
    return run


def load():
    wait_gpu()
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    import librosa
    import numpy as np
    import torch
    from voxcpm import VoxCPM

    def read_audio(p, sr=None, mono=True, **_):          # librosa 自己解码在这台机器上会卡，走 ffmpeg
        raw = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-i", str(p), "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"])
        return np.frombuffer(raw, np.float32).copy(), sr
    librosa.load = read_audio
    torch.set_num_threads(4)
    m = VoxCPM.from_pretrained(WEIGHTS, load_denoiser=False, optimize=False)
    t = m.tts_model
    t.feat_decoder.forward = replay_static(t.feat_decoder.forward)
    t.base_lm.forward_step = replay_static(t.base_lm.forward_step)
    t.residual_lm.forward_step = replay_static(t.residual_lm.forward_step)
    t._feat_encoder_raw = t.feat_encoder.forward         # 开头整段参考音走原版的
    t.feat_encoder.forward = replay_static(t.feat_encoder.forward)
    return m, torch


def cmd_design(style, text, s, seeds):
    import soundfile as sf
    if not re.match(r"^\(.+\)$", style):
        sys.exit("!!! 音色描述要整段放在半角括号里")
    m, torch = load()
    d = takes_dir("design_" + s)
    os.makedirs(d, exist_ok=True)
    for sd in seeds:
        torch.manual_seed(sd)
        a = m.generate(text=style + text, cfg_value=2.0, inference_timesteps=10, max_len=400)
        sr = m.tts_model.sample_rate
        sf.write(os.path.join(d, "%d.wav" % sd), a, sr)
        print("design", sd, "%.1fs" % (len(a) / sr))
    w, t = ref(s)
    if not os.path.exists(w):
        import shutil
        shutil.copyfile(os.path.join(d, "%d.wav" % seeds[0]), w)
        open(t, "w", encoding="utf-8").write(text)
        print("先用种子 %d 当参考音：%s" % (seeds[0], w))


def cmd_gen(names, s, seeds):
    w, t = ref(s)
    if not (os.path.exists(w) and os.path.exists(t)):
        sys.exit("!!! 缺参考音 %s 和逐字稿 %s" % (os.path.basename(w), os.path.basename(t)))
    rows, txt = say_table(), open(t, encoding="utf-8").read().strip()
    d = takes_dir(s)
    os.makedirs(d, exist_ok=True)
    todo = [(v, x, sd) for v, x in rows for sd in seeds
            if (not names or v in names) and (names or not os.path.exists(os.path.join(d, "%s_%d.wav" % (v, sd))))]
    if not todo:
        print("都录过了")
        return
    import soundfile as sf
    m, torch = load()
    sr, t0 = m.tts_model.sample_rate, time.time()
    for i, (v, x, sd) in enumerate(todo, 1):
        torch.manual_seed(sd)
        a = m.generate(text=x, reference_wav_path=w, prompt_wav_path=w, prompt_text=txt, cfg_value=2.0, inference_timesteps=10, max_len=400)
        sf.write(os.path.join(d, "%s_%d.wav" % (v, sd)), a, sr)
        print("%d/%d %s_%d %.1fs [%ds] %s" % (i, len(todo), v, sd, len(a) / sr, time.time() - t0, x))
    print("GEN_DONE")


def to_mp3(src, vo):
    out = os.path.join(HERE, "vo", vo + ".mp3")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    for d in ("vo_orig", "vo_raw"):                      # 旧备份留着，vo_trim 会把旧录音写回来
        p = os.path.join(HERE, d, vo + ".mp3")
        if os.path.exists(p):
            os.remove(p)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ar", "48000", "-ac", "1", "-b:a", "192k", out], check=True)


def speech_secs(p):
    """说话的净长：去掉头尾静音（VoxCPM 尾巴长短不一，拿文件长度算语速会偏）。"""
    import numpy as np
    a = np.frombuffer(subprocess.check_output(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]), np.float32)
    n = 800
    r = np.sqrt((a[:len(a) // n * n].reshape(-1, n) ** 2).mean(1) + 1e-12)
    on = np.where(20 * np.log10(r) > -42)[0]
    return (on[-1] - on[0] + 1) * n / 16000 if len(on) else 0.0


RANK = ["same", "homophone", "sandhi", "number", "year", "tone", "suspect", "garbled"]


def choose(cands):
    """[(种子, 类别, 字/秒)] → 种子。先看读音，再看语速：离这一批的中位数最近的（太快太慢都不自然）。"""
    ok = [c for c in cands if RANK.index(c[1]) <= RANK.index("number")] or \
         [c for c in cands if c[1] == min((x[1] for x in cands), key=RANK.index)]
    med = sorted(c[2] for c in cands)[len(cands) // 2]
    return min(ok, key=lambda c: abs(c[2] - med))[0]


def cmd_pick(names, s):
    import el_tts
    d, rep, bad = takes_dir(s), {}, []
    rows = dict(say_table())
    for v, x in rows.items():
        if names and v not in names:
            continue
        fs = sorted(f for f in os.listdir(d) if re.fullmatch(re.escape(v) + r"_\d+\.wav", f))
        if not fs:
            sys.exit("!!! %s 一条都没录" % v)
        n, c = len(re.findall(r"[一-鿿]", x)), []
        for f in fs:
            p = os.path.join(d, f)
            asr = el_tts.whisper(p, "zh")
            cat, why = el_tts.classify_zh(x, asr)
            c.append((int(f[len(v) + 1:-4]), cat, n / max(0.1, speech_secs(p)), why, asr))
        sd = choose([k[:3] for k in c])
        got = next(k for k in c if k[0] == sd)
        to_mp3(os.path.join(d, "%s_%d.wav" % (v, sd)), v)
        rep[v] = dict(seed=sd, cat=got[1], cps=round(got[2], 2), say=x, takes=[dict(seed=k[0], cat=k[1], cps=round(k[2], 2), why=k[3], asr=k[4]) for k in c])
        flag = RANK.index(got[1]) > RANK.index("number")
        bad += [v] if flag else []
        print("%s 种子 %d  %.1f 字/秒  %s%s" % (v, sd, got[2], got[1], "  ← 要听：%s ｜ASR: %s" % (got[3], got[4]) if flag else ""))
    json.dump(rep, open(os.path.join(HERE, "vox_pick_%s.json" % s), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("挑好 %d 条；要人听的 %d 条：%s" % (len(rep), len(bad), " ".join(bad)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=("design", "gen", "pick", "use", "_say"))
    ap.add_argument("names", nargs="*")
    ap.add_argument("--set", default="A", dest="s")
    ap.add_argument("--takes", type=int, default=3)
    a = ap.parse_args()
    seeds = SEEDS[:max(1, min(a.takes, len(SEEDS)))]
    if a.cmd == "_say":
        cmd_say()
    elif a.cmd == "design":
        if len(a.names) != 2:
            ap.error("design 要两个参数：\"(音色描述)\" \"念的一句话\"")
        cmd_design(a.names[0], a.names[1], a.s, seeds)
    elif a.cmd == "gen":
        cmd_gen(a.names, a.s, seeds)
    elif a.cmd == "pick":
        cmd_pick(a.names, a.s)
    else:
        to_mp3(os.path.join(takes_dir(a.s), "%s_%d.wav" % (a.names[0], int(a.names[1]))), a.names[0])
        print("换好 %s ← 种子 %s" % tuple(a.names[:2]))


if __name__ == "__main__":
    main()
