"""Parse the Satisfactory wiki 'Story' page into message records.

Each record = one in-game transmission (an inner wikitable), with speaker lines,
section context, and the audio file name if the wiki has one.
"""
import json, re, sys

KNOWN_TAGS = r"(?:br|ref|span|small|sup|sub|nowiki|div|center|big|b|i|u|s|p|code|poem)"


def clean(t: str) -> str:
    t = re.sub(r"<ref[^>]*?/>", "", t)
    t = re.sub(r"<ref[^>]*>.*?</ref>", "", t, flags=re.S)
    t = re.sub(r"<!--.*?-->", "", t, flags=re.S)
    t = re.sub(r"<br\s*/?>", " ", t, flags=re.I)
    t = re.sub(r"</?%s(?:\s[^>]*)?/?>" % KNOWN_TAGS, "", t, flags=re.I)
    t = re.sub(r"\[\[(?:File|Image):[^\]]*\]\]", "", t, flags=re.I)
    t = re.sub(r"\[\[[^\]|]*\|([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[\[([^\]]*)\]\]", r"\1", t)
    t = re.sub(r"\[https?://\S+ ([^\]]*)\]", r"\1", t)
    t = re.sub(r"\{\{[^{}]*\}\}", "", t)
    t = t.replace("&nbsp;", " ").replace("&amp;", "&").replace("&quot;", '"').replace("&#39;", "'")
    t = re.sub(r"'{2,}", "", t)
    t = t.translate({0x422: "T", 0x2018: "'", 0x2019: "'", 0x201C: '"', 0x201D: '"', 0xA0: " ", 0x200B: None})
    t = re.sub(r"\s+", " ", t).strip()
    return t


def cell_text(line: str) -> str:
    """strip leading '|' and any attribute prefix like rowspan="3" style=... |"""
    s = line[1:].strip()
    m = re.match(r'^((?:rowspan|colspan|style|class|width|align|valign)\s*=\s*("[^"]*"|\S+)\s*)+\|(?!\|)', s)
    if m:
        s = s[m.end():].strip()
    return s


SPEAKER = re.compile(r"'''\s*([^'|]+?)\s*:\s*'''")


def parse(path):
    lines = open(path, encoding="utf-8").read().split("\n")
    out = []
    section, subsection = "", ""
    depth = 0
    ncols = 4
    ctx = []  # context columns
    row_cells = []  # non-empty ctx cells seen in the current row (before msg cell)
    note = ""
    cur = None  # current inner table record
    cur_speaker = None
    awaiting_audio = None
    for raw in lines:
        line = raw.rstrip()
        m = re.match(r"^(=+)\s*(.*?)\s*\1\s*$", line)
        if m and depth == 0:
            lvl = len(m.group(1))
            if lvl == 2:
                section, subsection = clean(m.group(2)), ""
            elif lvl == 3:
                subsection = clean(m.group(2))
            ctx, row_cells, note = [], [], ""
            continue
        if line.startswith("{|"):
            depth += 1
            if depth == 2:
                cur = {"section": section, "subsection": subsection,
                       "context": [c for c in ctx if c], "note": note,
                       "lines": [], "audio": None}
                note = ""
                cur_speaker = None
            continue
        if line.startswith("|}"):
            if depth == 2 and cur is not None:
                if cur["lines"]:
                    out.append(cur)
                    awaiting_audio = cur
                cur = None
            elif depth == 1:
                awaiting_audio = None
            depth = max(0, depth - 1)
            continue
        if depth == 1:
            if line.startswith("!"):
                hdr = [h for h in re.split(r"!!|\n", line.lstrip("!")) if h.strip()]
                ncols = max(len(hdr), 2)
                ctx, row_cells = [""] * (ncols - 2), []
                continue
            if line.startswith("|-"):
                row_cells = []
                continue
            if line.startswith("|"):
                txt = cell_text(line)
                fm = re.search(r"\[\[File:([^\]|]+\.(?:ogg|wav|mp3))", txt, flags=re.I)
                if fm and awaiting_audio is not None:
                    awaiting_audio["audio"] = fm.group(1).strip().replace(" ", "_")
                    awaiting_audio = None
                    continue
                if txt and not fm:
                    c = clean(txt)
                    if c:
                        row_cells.append(c)
                        k = len(row_cells)
                        n = len(ctx)
                        if n:
                            # right-align the cells seen in this row to the context columns
                            for i, cc in enumerate(row_cells):
                                idx = n - k + i
                                if 0 <= idx < n:
                                    ctx[idx] = cc
                continue
            if line.strip().startswith(":"):
                note = clean(line.strip().lstrip(":"))
                continue
        elif depth >= 2 and cur is not None:
            if line.startswith("|-") or not line.strip():
                continue
            if line.startswith("|"):
                s = cell_text(line)
                sm = SPEAKER.search(line)
                if sm:
                    cur_speaker = clean(sm.group(1))
                    continue
                c = clean(s)
                if c and cur_speaker:
                    cur["lines"].append({"speaker": cur_speaker, "text": c})
                continue
    return out


if __name__ == "__main__":
    recs = parse(sys.argv[1])
    json.dump(recs, open(sys.argv[2], "w"), indent=1, ensure_ascii=False)
    from collections import Counter
    c = Counter(l["speaker"] for r in recs for l in r["lines"])
    print("records", len(recs), "speakers", dict(c))
    print("with audio", sum(1 for r in recs if r["audio"]))
