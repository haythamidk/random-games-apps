import requests, json, sys
S = requests.Session()
API = "https://satisfactory.wiki.gg/api.php"
out, cont = [], {}
while True:
    p = dict(action="query", list="allimages", ailimit="500", format="json", aiprop="url|mime|size", **cont)
    d = S.get(API, params=p, timeout=60).json()
    out += d["query"]["allimages"]
    if "continue" not in d: break
    cont = d["continue"]
print("total files", len(out), file=sys.stderr)
aud = [x for x in out if x["name"].lower().endswith((".ogg",".wav",".mp3",".flac",".oga"))]
print("audio files", len(aud), file=sys.stderr)
json.dump(aud, open(sys.argv[1], "w"))
