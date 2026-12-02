import requests, json, re
API = "https://satisfactory.wiki.gg/api.php"
S = requests.Session()
titles, cont = [], {}
while True:
    d = S.get(API, params=dict(action="query", list="allpages", aplimit="500", apnamespace="0", format="json", **cont), timeout=60).json()
    titles += [x["title"] for x in d["query"]["allpages"]]
    if "continue" not in d: break
    cont = d["continue"]
print("pages", len(titles))
json.dump(titles, open("all_titles.json", "w"))
