# -*- coding: utf-8 -*-
"""逐词字幕的时间：本机 faster-whisper 量旁白，打印 NARR 的分屏字幕和 CUE_WORDS，贴回 segment_config.py。

    python -X utf8 cue_words.py [--words 3] [--lang en] [--model large-v3-turbo]

读 build/segment_config.py 里的 NARR（ast，不执行）和 vo/<vo>.mp3。
每条旁白：已经写了 ‖ 分屏的，按它量每屏起点；没写的，按 --words 个词一屏（遇到逗号句号提前断）给出分屏。
打印的 txt 和 CUE_WORDS 的键是同一个串 —— 一起贴回去，键对不上引擎就退回按字数分屏。
faster-whisper 只能 CPU int8（缺 cublas64_12.dll）；PyAV 版本不配，先用 ffmpeg 解成 16k f32le（记忆 local-faster-whisper）。
"""
import argparse
import ast
import os
import re
import subprocess
import sys

for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8")
CUE = "‖"
PAD = 1                     # 秒


def literal(path, name):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    return None


def norm(w):
    return re.sub(r"[^a-z0-9']", "", w.lower().replace("’", "'"))


def split_words(txt, n):
    """按 n 个词一屏，逗号/句号/分号后提前断。返回每屏的词表。"""
    words, screens, cur = txt.replace(CUE, " ").split(), [], []
    for w in words:
        cur.append(w)
        if len(cur) >= n or (re.search(r"[,.;:!?—]$", w) and len(cur) >= 2):
            screens.append(cur); cur = []
    if cur:
        if screens and len(cur) == 1:
            screens[-1] += cur
        else:
            screens.append(cur)
    return screens


def max_db(path):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", path, "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    m = re.search(r"max_volume: (-?[\d.]+) dB", out)
    return float(m.group(1)) if m else 0.0


def asr_words(model, path):
    import numpy as np
    pcm = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"],
                         capture_output=True, check=True).stdout
    pad = np.zeros(PAD * 16000, dtype=np.float32)
    # 短句前后垫一秒静音再量（保险）。12-04 试点 1 那条一个词都没出，真因是切坏了、整条静音 —— 见 main() 里的静音检查
    audio = np.concatenate([pad, np.frombuffer(pcm, dtype=np.float32), pad])
    segs, _ = model.transcribe(audio, language="en", word_timestamps=True, beam_size=5, vad_filter=False)
    return [(w.word.strip(), max(0.0, float(w.start) - PAD), float(w.end) - PAD) for s in segs for w in (s.words or [])]


def align(screens, heard):
    """每屏第一个词在 heard 里的起点。按顺序贪心匹配，对不上就沿用估算（按词序比例）。"""
    offs, j = [], 0
    hn = [norm(w) for w, _, _ in heard]
    total = sum(len(s) for s in screens)
    t0 = heard[0][1] if heard else 0.0
    t_end = heard[-1][2] if heard else 0.0
    k = 0
    for s in screens:
        target, hit = norm(s[0]), None
        for jj in range(j, min(len(hn), j + 6)):
            if hn[jj] == target or (target and hn[jj].startswith(target[:4])):
                hit = jj; break
        if hit is not None:
            offs.append(round(float(heard[hit][1] - t0), 2)); j = hit + 1
        else:
            offs.append(round(float((t_end - t0) * k / max(1, total)), 2))
        k += len(s)
    offs[0] = 0.0
    return offs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", type=int, default=3)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--model", default="large-v3-turbo")
    ap.add_argument("--config", default="segment_config.py")
    a = ap.parse_args()
    narr = literal(a.config, "NARR") or []
    vo_dir = literal(a.config, "VO_DIR") or "vo"
    dirs = literal(a.config, "VO_DIR_OF") or {}
    vo_dir = dirs.get(a.lang, vo_dir)
    from faster_whisper import WhisperModel
    model = WhisperModel(a.model, device="cpu", compute_type="int8")
    out_txt, cues = [], {}
    for n in narr:
        f = n["vo"] if n["vo"].lower().endswith((".mp3", ".wav", ".m4a")) else n["vo"] + ".mp3"
        path = os.path.join(vo_dir, f)
        txt = n["txt"]
        screens = [c.split() for c in txt.split(CUE) if c.strip()] if CUE in txt else split_words(txt, a.words)
        if not os.path.exists(path):
            print("!! 没有 %s，跳过" % path); continue
        peak = max_db(path)
        if peak < -60:
            print("!! %s 是静音（峰值 %.0f dB）：切旁白时滤镜时间没对上？（ffmpeg 把 -ss 放在 -i 后面，afade 的 st 按原片时间算）"
                  % (n["vo"], peak)); continue
        heard = asr_words(model, path)
        said = " ".join(w for w, _, _ in heard)
        miss = [w for w in (norm(x) for x in txt.replace(CUE, " ").split()) if w and w not in {norm(h) for h, _, _ in heard}]
        print("%s  听到：%s" % (n["vo"], said))
        if miss:
            print("   !! 稿子里这些词没听到：%s —— 先听这一条，可能漏读" % " ".join(miss))
        new_txt = CUE.join(" ".join(s) for s in screens)
        out_txt.append((n["vo"], new_txt))
        if len(screens) > 1:
            cues[new_txt] = align(screens, heard)
    print("\n# ---- 贴回 segment_config.py：NARR 里各条的 txt ----")
    for vo, t in out_txt:
        print("#   %s: %r" % (vo, t))
    print("CUE_WORDS = {")
    for k, v in cues.items():
        print("    %r: %r," % (k, v))
    print("}")


if __name__ == "__main__":
    main()
