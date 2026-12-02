"""Merge story + extra + whisper into the final ADA dataset."""
import json, re, os, sys, csv, random, difflib, hashlib
from collections import Counter, defaultdict

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
ADA_SPEAKERS = {"ADA", "elevADA"}

story = json.load(open("story_records.json"))
extra = json.load(open("extra_records.json"))
chat = json.load(open("chat_records.json"))
whisper = json.load(open("whisper_out.json")) if os.path.exists("whisper_out.json") else {}


def norm(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def join_lines(lines):
    return " ".join(l["text"] for l in lines).strip()


# ---------------------------------------------------------------- story records
records, others = [], []
for i, r in enumerate(story):
    ada = [l for l in r["lines"] if l["speaker"] in ADA_SPEAKERS]
    oth = [l for l in r["lines"] if l["speaker"] not in ADA_SPEAKERS]
    base = dict(section=r["section"], subsection=r["subsection"], context=r["context"],
                note=r["note"], audio=r["audio"])
    if ada:
        speakers = sorted({l["speaker"] for l in ada})
        records.append(dict(id=f"story-{i:04d}", source="Story", kind="story",
                            speaker="elevADA" if speakers == ["elevADA"] else "ADA",
                            text=join_lines(ada), lines=[l["text"] for l in ada],
                            full_transcript=[f'{l["speaker"]}: {l["text"]}' for l in r["lines"]],
                            **base))
    if oth:
        others.append(dict(id=f"story-{i:04d}-other", source="Story", kind="story", speaker="???",
                           text=join_lines(oth), lines=[l["text"] for l in oth], **base))

# ---------------------------------------------------------------- extras (dedupe vs story)
def is_dup(text, pool):
    n = norm(text)
    for p in pool:
        if n == p or (len(n) > 25 and difflib.SequenceMatcher(None, n, p).ratio() > 0.93):
            return True
    return False


pool = {norm(r["text"]) for r in records}
for r in records:
    pool.update(norm(x) for x in r["lines"])
pool = list(pool)
dropped_dups = 0
for j, e in enumerate(extra):
    if is_dup(e["text"], pool):
        dropped_dups += 1
        continue
    pool.append(norm(e["text"]))
    records.append(dict(id=f"extra-{j:03d}", source=e["source"], kind=e["kind"], speaker="ADA",
                        section=e["source"], subsection=e["kind"], context=e.get("context", []),
                        note="", audio=None, text=e["text"], lines=[e["text"]]))

# ---------------------------------------------------------------- whisper reconciliation
# whisper hears BOTH voices (ADA + ???), so compare against the full multi-speaker transcript.
FIX = [(r"\bsummer sloops?\b", "somersloop"), (r"\bsomersloops?\b", "somersloop"), (r"\bfix ?it\b", "ficsit"),
       (r"\bmassage 2 a b b\b", "massage 2 ab b"), (r"\bsam\b", "sam"), (r"\b(\d),(\d{3})\b", r"\1\2"),
       (r"\bnumber\b", "")]


def wnorm(t):
    t = norm(t)
    for pat, rep in FIX:
        t = re.sub(pat, rep, t)
    return re.sub(r"\s+", " ", t).strip()


story_full = {}  # story idx -> (ada_id, other_id, full text)
for i, r in enumerate(story):
    story_full[i] = (f"story-{i:04d}", f"story-{i:04d}-other", " ".join(l["text"] for l in r["lines"]))
by_id = {r["id"]: r for r in records + others}
SFX = re.compile(r"^SAM_Whispers_Stage1_\d+_v11_\(SFX\)\.wav$")
rows, sfx_added = [], 0
word_pool = [(i, wnorm(t).split()) for i, (_, _, t) in story_full.items()]
for f, w in sorted(whisper.items()):
    wt = w["text"].strip()
    if not wt:
        rows.append(dict(file=f, duration=w["duration"], matched="", how="no-speech", speaker="-",
                         similarity="", whisper="", wiki=""))
        continue
    if SFX.match(f):
        others.append(dict(id=f"sfx-{f.split('_')[3]}", source="whisper-only (SFX wav)", kind="sfx_whisper",
                           speaker="???", section="SAM whispers", subsection="Stage 1", context=[], note="",
                           audio=f, text=wt, lines=[wt]))
        rows.append(dict(file=f, duration=w["duration"], matched="", how="sfx-whisper-only", speaker="???",
                         similarity="", whisper=wt, wiki=""))
        sfx_added += 1
        continue
    idx = next((i for i, r in enumerate(story) if r["audio"] == f), None)
    how = "wiki-link"
    if idx is None:
        ww = wnorm(wt).split()
        best, bi = 0, None
        for i, words in word_pool:
            sc = difflib.SequenceMatcher(None, ww, words, autojunk=False).ratio()
            if sc > best:
                best, bi = sc, i
        if best >= 0.55:
            idx, how = bi, f"word-match({best:.2f})"
    if idx is None:
        if f == "BlueSlug.ogg":  # real ADA line the wiki has no transcript for; whisper text, hand-fixed brand name
            txt = re.sub(r"\bfix-?it\b", "FICSIT", wt, flags=re.I)
            records.append(dict(id="whisper-blueslug", source="whisper (BlueSlug.ogg)", kind="whisper_only",
                                speaker="ADA", section="Power Slugs", subsection="Blue slug (unlisted clip)",
                                context=["MAM - Blue Power Slugs"], note="", audio=f, text=txt, lines=[txt],
                                needs_review=True))
            by_id["whisper-blueslug"] = records[-1]
            rows.append(dict(file=f, duration=w["duration"], matched="whisper-blueslug", how="whisper-only", speaker="ADA",
                             similarity="", whisper=wt, wiki=""))
        else:
            rows.append(dict(file=f, duration=w["duration"], matched="", how="none", speaker="?",
                             similarity=0, whisper=wt, wiki=""))
        continue
    ada_id, oth_id, full = story_full[idx]
    sim = difflib.SequenceMatcher(None, wnorm(wt).split(), wnorm(full).split(), autojunk=False).ratio()
    for rid in (ada_id, oth_id):
        if rid in by_id:
            by_id[rid]["audio"] = by_id[rid].get("audio") or f
            by_id[rid]["whisper_full_audio"] = wt
    rows.append(dict(file=f, duration=w["duration"], matched=ada_id if ada_id in by_id else oth_id, how=how,
                     speaker="ADA+???" if oth_id in by_id and ada_id in by_id else ("ADA" if ada_id in by_id else "???"),
                     similarity=round(sim, 3), whisper=wt, wiki=full))
unmapped = [x["file"] for x in rows if x["how"] == "none"]
print("whisper-only ADA lines added:", [r["id"] for r in records if r["kind"] == "whisper_only"])

# ---------------------------------------------------------------- write master files
dedup_seen, final = set(), []
for r in records:
    final.append(r)
with open(f"{OUT}/ada_lines.jsonl", "w") as fh:
    for r in final:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(f"{OUT}/other_speakers.jsonl", "w") as fh:
    for r in others:
        fh.write(json.dumps(r, ensure_ascii=False) + "\n")
with open(f"{OUT}/whisper_transcripts.json", "w") as fh:
    json.dump(whisper, fh, indent=1, ensure_ascii=False)
if rows:
    with open(f"{OUT}/audio_verification.csv", "w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        wr.writeheader()
        wr.writerows(rows)

# plain text: one transmission per line, de-duplicated
seen, txt = set(), []
for r in final:
    n = norm(r["text"])
    if n in seen:
        continue
    seen.add(n)
    txt.append(r["text"])
open(f"{OUT}/ada_all_lines.txt", "w").write("\n".join(txt) + "\n")

# every individual spoken line (wiki row), de-duplicated
seen, single = set(), []
for r in final:
    for l in r["lines"]:
        n = norm(l)
        if n and n not in seen:
            seen.add(n)
            single.append(l)
open(f"{OUT}/ada_every_row.txt", "w").write("\n".join(single) + "\n")

# ---------------------------------------------------------------- SFT chat data
SYSTEM = ("You are ADA, the Artificial Directory and Assistant from FICSIT Incorporated, the AI that guides "
          "pioneers in Satisfactory. You speak in a calm, dry, corporate tone with subtle sarcasm, praise "
          "FICSIT, and never admit FICSIT is at fault.")


def prompt_for(r):
    if r["kind"] == "story":
        bits = [r["subsection"]] + [c for c in r["context"] if c]
        s = "Game event: " + " - ".join(dict.fromkeys(b for b in bits if b))
        if r.get("note"):
            s += f" ({r['note'].rstrip('.')})"
        return s
    if r["kind"] == "emote":
        return "Game event: Pioneer does the twirl emote"
    if r["kind"] == "mam_overload":
        return "Game event: Pioneer starts new MAM research before the previous message finished"
    if r["kind"] == "legacy_pickup":
        return f"Game event: Pioneer scans an alien artifact ({r['source']}, pre-1.0 dialogue)"
    return f"Game event: {r['source']}"


sft = []
for r in final:
    if r["speaker"] == "ADA" or r["speaker"] == "elevADA":
        sft.append(dict(id=r["id"], group=norm(r["text"]), messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": prompt_for(r)},
            {"role": "assistant", "content": r["text"]}]))
chat_n = 0
for c in chat:
    for inp in c["inputs"]:
        sft.append(dict(id=f"chat-{chat_n:03d}", group=norm(c["response"]), messages=[
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": inp},
            {"role": "assistant", "content": c["response"]}]))
        chat_n += 1

# split by group (no identical assistant text across train/val), 95/5
random.seed(7)
groups = sorted({s["group"] for s in sft})
random.shuffle(groups)
val_groups = set(groups[: max(1, int(len(groups) * 0.05))])
train = [s for s in sft if s["group"] not in val_groups]
val = [s for s in sft if s["group"] in val_groups]
for name, data in (("train", train), ("val", val)):
    with open(f"{OUT}/sft_{name}.jsonl", "w") as fh:
        for s in data:
            fh.write(json.dumps({"id": s["id"], "messages": s["messages"]}, ensure_ascii=False) + "\n")

print("ada transmissions", len(final), "| unique text", len(txt), "| unique rows", len(single))
print("by kind", dict(Counter(r["kind"] for r in final)))
print("other speakers", len(others), "| extras dropped as dup", dropped_dups)
print("sft train", len(train), "val", len(val), "chat pairs", chat_n)
sims = [float(x["similarity"]) for x in rows if x["matched"] and x["similarity"] != ""]
import statistics
print("audio files", len(rows), "| matched to wiki text", len(sims), "| median word-sim", round(statistics.median(sims), 3), "| min", min(sims), "| <0.8:", [x["file"] for x in rows if x["similarity"] != "" and x["matched"] and float(x["similarity"]) < 0.8])
print("sfx whisper-only added", sfx_added, "| no match:", unmapped, "| no speech:", [x["file"] for x in rows if x["how"] == "no-speech"])
