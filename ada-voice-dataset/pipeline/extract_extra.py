"""Extract ADA lines that live outside the Story page's tables."""
import json, re, sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from parse_story import clean

pages = json.load(open("all_pages.json"))
SKIP = re.compile(r"/(zh|ko|es|it|ru|de|fr|pt|pl|ja|zh-tw|pt-br|tr|cs|nl|sv|uk)$")
recs = []


def add(source, kind, text, **kw):
    text = clean(text).strip().strip('"').strip()
    if len(text) > 2:
        recs.append(dict(source=source, kind=kind, text=text, **kw))


for title, w in sorted(pages.items()):
    if SKIP.search(title) or title == "Story" or title.startswith("Patch"):
        continue
    # {{Quote|text|[[ADA]]}}
    for m in re.finditer(r"\{\{Quote\|(.+?)\|\s*(?:\[\[)?ADA(?:\]\])?\s*\}\}", w):
        add(title, "quote", m.group(1))
    # * ADA: ''text''
    for m in re.finditer(r"^\s*\*+\s*ADA:\s*(.+)$", w, flags=re.M):
        add(title, "bullet", m.group(1))
    # {{Game Message| ADA: text}}  (legacy pre-1.0 pickup text)
    for m in re.finditer(r"\{\{Game Message\|\s*ADA:\s*(.+?)\}\}", w):
        add(title, "legacy_pickup", m.group(1))
    # alpha test dialog
    for m in re.finditer(r"dialog from ADA would appear:.*?\{\{Game Message\|(.+?)\}\}", w, flags=re.S):
        add(title, "legacy_pickup", m.group(1))

# easter egg page: MAM overload + emote lines
w = pages["Easter eggs"]
sec = w[w.find("===MAM research==="): w.find("==[[Photo Mode]]==")]
for l in sec.split("\n"):
    m = re.match(r"^\*\s+(?!\*)(.+)$", l)
    if m and not l.startswith("**"):
        t = m.group(1)
        em = re.match(r"^(Twirl):\s*\"?(.+?)\"?\s*(?:<ref.*)?$", t)
        if em:
            add("Easter eggs", "emote", em.group(2), context=["Emote: " + em.group(1)])
        else:
            t = re.sub(r"<br\s*/?>\s*''\(extremely sped up unintelligible speech\)''\s*<br\s*/?>", " ", t)
            add("Easter eggs", "mam_overload", t)

# trivia / note lines where ADA's words appear in quotes
for m in re.finditer(r"ADA will comment ''\"(.+?)\"''", pages["FICSMAS"]):
    add("FICSMAS", "trivia", m.group(1))
m = re.search(r'ADA\]\] has a chance to say "(.+?)"', pages["Easter eggs"])
if m: add("Easter eggs", "trivia", m.group(1))
m = re.search(r'ADA will say "(.+?)"', pages["Factory Cart"])
if m: add("Factory Cart", "trivia", m.group(1))
m = re.search(r'If two or more lines are cued up ADA will instead say "(.+?)"', pages["MAM"])
if m: add("MAM", "trivia", m.group(1))
m = re.search(r'According to ADA: "(Fun fact:.+?)"\s*(?:\n|\}\})', pages["World"], flags=re.S)
if m: add("World", "trivia", m.group(1))
m = re.search(r'named "(after \[\[FICSIT.+?Caterina Parks\]\]\.)"', pages["Caterium Ore"])
if m: add("Caterium Ore", "trivia", m.group(1))

# chat table on ADA page (text chat replies, not voiced)
w = pages["ADA"]
tbl = w[w.find('{| class="wikitable sortable mw-collapsible mw-collapsed"\n|+Chats'):]
tbl = tbl[: tbl.find("\n|}")]
rows = re.split(r"\n\|-\n", tbl)[1:]
chat = []
for r in rows:
    cells, cur = [], None
    for line in r.split("\n"):
        if line.startswith("|"):
            cur = line[1:].strip()
            cells.append(cur)
        elif cells:
            cells[-1] += " " + line.strip()
    cells = [clean(c) for c in cells]
    if not cells or not cells[0]:
        continue
    inp = re.sub(r"^[*]+\s*", "", cells[0]).strip()
    inputs = [x.strip() for x in inp.split(" / ") if x.strip()]
    for resp in cells[1:]:
        if resp:
            chat.append({"inputs": inputs, "response": resp})
json.dump(recs, open("extra_records.json", "w"), indent=1, ensure_ascii=False)
json.dump(chat, open("chat_records.json", "w"), indent=1, ensure_ascii=False)
from collections import Counter
print("extra", len(recs), dict(Counter(r["kind"] for r in recs)))
print("chat pairs", len(chat), "inputs", len({tuple(c["inputs"]) for c in chat}))
for r in recs[:50]:
    print(r["source"], r["kind"], "|", r["text"][:90])
