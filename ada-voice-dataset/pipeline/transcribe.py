import json, os, sys, time, subprocess
import numpy as np
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
def load(path):
    raw = subprocess.run(['ffmpeg','-v','error','-i',path,'-f','f32le','-ac','1','-ar','16000','-'],capture_output=True,check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

model = WhisperModel("medium.en", device="cpu", compute_type="int8", cpu_threads=4)
res = json.load(open(out)) if os.path.exists(out) else {}
files = sorted(f for f in os.listdir(src) if f.lower().endswith((".ogg", ".wav", ".mp3")))
t0 = time.time()
for i, f in enumerate(files):
    if f in res: continue
    segs, info = model.transcribe(load(os.path.join(src, f)), language="en", beam_size=5, vad_filter=True, condition_on_previous_text=False)
    s = [{"start": round(x.start, 2), "end": round(x.end, 2), "text": x.text.strip()} for x in segs]
    res[f] = {"duration": round(info.duration, 2), "text": " ".join(x["text"] for x in s), "segments": s}
    json.dump(res, open(out, "w"), indent=1, ensure_ascii=False)
    print(f"{i+1}/{len(files)} {f} {time.time()-t0:.0f}s", flush=True)
print("DONE", flush=True)
