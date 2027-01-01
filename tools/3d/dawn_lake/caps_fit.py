"""旁白重錄後重對字幕時間：讀 sched.json（每句開始）、caps.json（字幕分段，文字不變）和旁白 wav。
逐字聽打（whisper.cpp）找每段第一個字，再貼齊最近的停頓結束點，改寫 caps.json。先跑 sched.py。
只看停頓會切錯（One. 後面停得比 Materials. 久），所以一定要聽打。"""
import json, os, re, subprocess, tempfile
M = os.path.expanduser("~/ai-studio/models-ears/ggml-large-v3-turbo-q8_0.bin")
V = (os.environ.get("AI_OUTPUT") or os.path.expanduser("~/Desktop/AI素材")) + "/voice/dawn-lake/"; S = json.load(open("sched.json")); C = json.load(open("caps.json")); J = json.load(open("vox.json"))["jobs"]
NUM = dict(zip("123456789", "one two three four five six seven eight nine".split())); norm = lambda s: re.sub(r"[^a-z]", "", re.sub(r"\d", lambda m: NUM.get(m[0], ""), s.lower())); out = []; i = 0
def words(p):
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ar", "16000", "-ac", "1", d + "/a.wav"], check=True)
        subprocess.run(["whisper-cli", "-m", M, "-l", "en", "-ml", "1", "-sow", "-oj", "-of", d + "/a", "-np", d + "/a.wav"], check=True, capture_output=True)
        return [(q["offsets"]["from"] / 1000, norm(q["text"])) for q in json.load(open(d + "/a.json"))["transcription"] if norm(q["text"])]
for job, t0, dur in zip(J, S["vo"], S["dur"]):
    full = norm(job["text"]); g = []; got = ""
    while i < len(C) and len(got) < len(full): g.append(C[i][2]); got += norm(C[i][2]); i += 1
    assert got == full, "字幕和旁白文字不同：%s／%s" % (got, full)
    p = V + job["name"] + ".wav"; e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", p, "-af", "silencedetect=n=-38dB:d=0.09", "-f", "null", "-"], capture_output=True, text=True).stderr
    a = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", e)]; b = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", e)]
    beg = b[0] if a and a[0] < .05 else 0.; end = a[-1] if a and (len(b) < len(a) or b[-1] > dur - .05) else dur
    w = words(p); h = "".join(x for _, x in w)
    if h != full: print("注意：%s 聽打是「%s」，照字數比例對" % (job["name"], h))
    cut = []; n = 0
    for s in g[:-1]:
        n += len(norm(s)); acc = 0; r = n * len(h) / len(full); t = end
        for tw, x in w:
            if acc >= r - .5: t = tw; break
            acc += len(x)
        if s[-1] in ".,?!":                                                               # 標點後：附近最長的停頓，從停頓結束開始；沒標點就用聽打時間
            sc = [((y - x) - .5 * max(x - t, t - y, 0), y) for x, y in zip(a, b) if x > beg + .1 and y < end and max(x - t, t - y, 0) < .9]
            if sc and max(sc)[0] > .05: t = max(sc)[1]
        cut.append(t)
    q = [beg] + cut + [end + .25]; out += [[round(t0 + x, 3), round(t0 + y, 3), s] for x, y, s in zip(q, q[1:], g)]
assert i == len(C); json.dump(out, open("caps.json", "w"), ensure_ascii=False, indent=1); [print("%6.2f %6.2f %s" % tuple(x)) for x in out]
