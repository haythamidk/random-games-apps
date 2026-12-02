import requests, json, concurrent.futures as cf, time
API = "https://satisfactory.wiki.gg/api.php"
titles = json.load(open("all_titles.json"))
batches = [titles[i:i+50] for i in range(0, len(titles), 50)]
def fetch(b):
    for i in range(5):
        try:
            r = requests.get(API, params=dict(action="query", prop="revisions", rvprop="content", rvslots="main", titles="|".join(b), format="json", formatversion="2"), timeout=90)
            if r.status_code == 200:
                return {p["title"]: p["revisions"][0]["slots"]["main"]["content"] for p in r.json()["query"]["pages"] if "revisions" in p}
        except Exception as e:
            pass
        time.sleep(2*(i+1))
    return {}
out = {}
with cf.ThreadPoolExecutor(4) as ex:
    for d in ex.map(fetch, batches): out.update(d)
print("fetched", len(out), "of", len(titles))
json.dump(out, open("all_pages.json", "w"))
