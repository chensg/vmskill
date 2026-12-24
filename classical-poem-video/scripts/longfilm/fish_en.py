# -*- coding: utf-8 -*-
"""英文旁白：讲述稿_en.md（`ID. text` 一行一句）→ Fish s2-pro → 原件 <out>/raw/，提亮 EQ 后 <out>/<ID>.mp3。
参数照《寒席》但 speed 0.95（0.80 塞不进中文槽，11-02 实测 2.35 词/秒）（s2-pro / temp 0.65 / top_p 0.7 / rep 1.2）；音色 FishTTSVoiceIdEn，缺了回退 FishTTSVoiceId。
EQ 照记忆 fish-english-voice-needs-clarity-eq。
**已有的跳过，但改过稿的那几条会重录**：<out>/_recorded.json 记着每条录的是哪句话（film.py en check 也看它）。只改标点不算。
没记过账的旧录音没法比，会点名；改过的用 --redo 012,015 重录。有没录成的：退出码 1（在 runlog 里：后面照跑，末行点名）。
python fish_en.py <讲述稿_en.md> <输出目录> [--prefix VO_] [--voice <reference_id>] [--speed 0.95] [--redo 012,015]"""
import hashlib, io, json, os, re, subprocess, sys, time, urllib.error, urllib.request
sys.stdout.reconfigure(encoding="utf-8")
API = "https://api.fish.audio/v1/tts"
EQ = "highpass=f=90,equalizer=f=220:t=q:w=1:g=-2,equalizer=f=1100:t=q:w=0.9:g=3.5,equalizer=f=3000:t=q:w=1.2:g=3.5"
TTS_FIX = [("Hanke", "Hahn-kuh"), ("Han Rizuan", "Hahn Rr-dzwahn"), ("Han Zonglai", "Hahn Zong-lie"), ("Han ", "Hahn "), ("Han,", "Hahn,"),
           ("Luyong", "Loo-yong"), ("Daoguang", "Dow-gwahng"), ("Boluo", "Bwo-lwo"), ("Guangdong", "Gwahng-dong"),
           ("Shengjing", "Shung-jing"), ("Shenyang", "Shun-yahng"), ("Shengren", "Shung-ren"),
           ("Hong Chengchou", "Hong Chung-joe"), ("Daodu", "Dow-doo"), ("Zhaozhou", "Jao-joe"), ("Zhencheng", "Jen-chung"),
           ("Chen Zhilin", "Chun Jir-lin"), ("Wu Zhaoqian", "Woo Jao-chyen"), ("Ningguta", "Ning-goo-tah"),
           ("Qianshan", "Chyen-shahn"), ("Guzhu", "Goo-joo"), ("Shouyang", "Show-yahng"), ("Bo Yi", "Bwo Yee"), ("Shu Qi", "Shoo Chee"),
           ("Yongping", "Yong-ping"), ("Liaodong", "Lyao-dong"), ("Luofu", "Lwo-foo"), ("Puji", "Poo-jee"), ("Caodong", "Tsao-dong"),
           ("Axiang", "Ah-shyahng"), ("Bashan", "Bah-shahn"), ("Zhang Dayou", "Jahng Dah-yo"), ("Dongguan", "Dong-gwahn"),
           ("Shanhai", "Shahn-hy"), ("Mount Lu,", "Mount Loo,"), ("Mount Lu.", "Mount Loo."), ("Suzhou", "Soo-joe"),
           ("Qing", "Ching")]


def env_ci(name):
    for k, v in os.environ.items():
        if k.casefold() == name.casefold() and v.strip():
            return v.strip()
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        i = 0
        while True:
            try:
                n, v, _ = winreg.EnumValue(key, i)
            except OSError:
                return ""
            if n.casefold() == name.casefold() and str(v).strip():
                return str(v).strip()
            i += 1


def tts_text(s):
    for a, b in TTS_FIX:
        s = s.replace(a, b)
    return s


def words(t):
    """只留念得出来的字：标点、空格、大小写不算改稿。和 film.py 的同一条规则。"""
    return "".join(c for c in t.casefold() if c.isalnum())


def lacking(names):
    """有没出的，不许算完成。在 runlog.py 里跑：记进它给的文件，后面的步骤照跑，日志末行点名；单独跑：退出码 1。"""
    p = os.environ.get("RUNLOG_MISSING")
    if not p:
        sys.exit(1)
    with open(p, "a", encoding="utf-8") as f:
        f.write("%s：%s\n" % (os.path.basename(__file__), " ".join(names)))


def main():
    script, out = sys.argv[1], sys.argv[2]
    opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
    prefix = opt("--prefix", "")
    speed = float(opt("--speed", 0.95))
    # --voice <reference_id>：这一支/这个系列固定的音色（名句片的女声），不给就用环境变量的频道旁白
    key = env_ci("FIshTTSKey"); voice = opt("--voice", "") or env_ci("FishTTSVoiceIdEn") or env_ci("FishTTSVoiceId")
    assert key and voice, "缺 FIshTTSKey / FishTTSVoiceId"
    body = io.open(script, encoding="utf-8").read().split("---", 1)[1]
    lines = re.findall(r"^(\w+)\.\s+(.+\S)\s*$", body, re.M)
    raw = os.path.join(out, "raw"); os.makedirs(raw, exist_ok=True)
    bp = os.path.join(out, "_recorded.json")
    book = json.load(io.open(bp, encoding="utf-8")) if os.path.isfile(bp) else {}
    redo = {x if x.startswith(prefix) else prefix + x for x in opt("--redo", "").split(",") if x}
    lost = sorted(redo - {prefix + sid for sid, _ in lines})
    if lost:
        sys.exit("!!! --redo 里这几条稿子里没有：%s" % "、".join(lost))
    bad, first = [], []
    for sid, text in lines:
        name = prefix + sid
        rp, fp = os.path.join(raw, name + ".mp3"), os.path.join(out, name + ".mp3")
        was = book.get(name, {}).get("say")
        if os.path.exists(rp) and was is None and name not in redo:
            first.append(name)
        again = name in redo or (was is not None and words(was) != words(text))
        if again or not os.path.exists(rp):
            payload = {"text": tts_text(text), "format": "mp3", "mp3_bitrate": 128, "normalize": True, "latency": "normal",
                       "reference_id": voice, "sample_rate": 44100, "temperature": 0.65, "top_p": 0.7,
                       "repetition_penalty": 1.2, "prosody": {"speed": speed, "volume": 0, "normalize_loudness": True}}
            req = urllib.request.Request(API, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
                                         headers={"Authorization": "Bearer " + key, "Content-Type": "application/json", "model": "s2-pro"})
            for k in range(3):
                try:
                    a = urllib.request.urlopen(req, timeout=180).read()
                    assert len(a) > 512
                    open(rp, "wb").write(a); break
                except Exception as e:
                    print("  重试", name, e); time.sleep(3 * (k + 1))
            else:
                print("!! 失败", name, "（旧录音还是改稿前那句）" if again and os.path.exists(rp) else ""); bad.append(name); continue
            was = None                              # 换了新录音：成品要跟着重做，账按现在这句记
            if os.path.exists(fp):
                os.remove(fp)
        made = not os.path.exists(fp)
        if made:
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", rp, "-af", EQ, "-b:a", "192k", fp], check=True)
        if made or was is None:
            book[name] = {"say": text if was is None else was, "audio": hashlib.sha1(open(fp, "rb").read()).hexdigest()}
            with io.open(bp, "w", encoding="utf-8", newline="\n") as f:
                json.dump(book, f, ensure_ascii=False, indent=1, sort_keys=True)
        print("ok", name, "（改过稿，重录了）" if again else "", flush=True)
    if first:
        print("这 %d 条是以前录的、没记过账，当作和现在的稿子一致：%s" % (len(first), " ".join(first)))
        print("   其中改过稿没重录的认不出来，要重录加 --redo <编号,编号>")
    print("FISHDONE %d/%d" % (len(lines) - len(bad), len(lines)), "没出的：" + " ".join(bad) if bad else "")
    if bad and len(bad) == len(lines):
        sys.exit(1)
    if bad:
        lacking(bad)


if __name__ == "__main__":
    main()
