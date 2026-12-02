import json, sys, os, time, requests
files = json.load(open(sys.argv[1])); outdir = sys.argv[2]
S = requests.Session(); S.headers["User-Agent"] = "Mozilla/5.0 (research; personal dataset)"
bad = []
for x in files:
    path = os.path.join(outdir, os.path.basename(x["name"]))
    if os.path.exists(path) and os.path.getsize(path) == x["size"]: continue
    for i in range(5):
        r = S.get(x["url"], timeout=90)
        if r.status_code == 200 and len(r.content) == x["size"]:
            open(path, "wb").write(r.content); break
        time.sleep(2 * (i + 1))
    else:
        bad.append((x["name"], r.status_code))
    time.sleep(0.4)
print("still bad:", bad)
