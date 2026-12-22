# -*- coding: utf-8 -*-
"""vox_tts.py：挑哪一遍、念稿怎么来。不碰显卡。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass
S = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "classical-poem-video", "scripts")
sys.path.insert(0, S)
import vox_tts as X  # noqa: E402

fails = 0


def ok(c, name, info=""):
    global fails
    fails += 0 if c else 1
    print(("  ok  " if c else "  FAIL ") + name + ("" if c else "  " + str(info)))


ok(X.choose([(1, "suspect", 4.5), (2, "same", 5.9), (3, "suspect", 4.4)]) == 2, "读对的优先，哪怕语速偏")
ok(X.choose([(1, "same", 3.0), (2, "homophone", 4.4), (3, "same", 4.6)]) == 2, "都读对时挑语速居中的，同音写法不算错")
ok(X.choose([(1, "garbled", 4.4), (2, "tone", 5.0), (3, "suspect", 4.5)]) == 2, "全都有问题时挑毛病最轻的")

d = tempfile.mkdtemp()
try:
    for f in ("vox_tts.py", "el_tts.py"):
        shutil.copyfile(os.path.join(S, f), os.path.join(d, f))
    open(os.path.join(d, "segment_config.py"), "w", encoding="utf-8").write(
        'NARR = [{"vo": "VO_01", "shot": 1, "txt": "鄧麗君｜游著水‖走了"}, {"vo": "VO_02", "shot": 2, "txt": "單于", "say": "蟬于"}]\n')
    r = subprocess.run([sys.executable, "-X", "utf8", "vox_tts.py", "_say"], cwd=d, capture_output=True, text=True, encoding="utf-8")
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]
    ok(got == [["VO_01", "邓丽君游着水走了"], ["VO_02", "蝉于"]], "念稿：去掉换行记号、转简体、say 优先", got)
    r = subprocess.run([sys.executable, "-X", "utf8", "vox_tts.py", "gen"], cwd=d, capture_output=True, text=True, encoding="utf-8")
    ok(r.returncode != 0 and "vox_ref" in r.stdout + r.stderr, "没有参考音就说缺哪个档", r.stdout + r.stderr[-200:])
finally:
    shutil.rmtree(d, ignore_errors=True)
print("全部通过" if not fails else "%d 条没过" % fails)
sys.exit(1 if fails else 0)
