"""Parse Yahoo Player List 'Week N (proj)' PDF exports -> player list JSON
(the payload YahooWeeklyPdfAdapter reads). Week-agnostic; first used for Week 6.

usage: python3 -I scripts/parse_yahoo_weekly_playerlist.py INPUT_DIR OUT_JSON
  INPUT_DIR holds the Yahoo Player List PDFs (converted with `pdftotext -layout`
  into a temp dir, needs poppler) or already-converted .txt dumps.
  Prints diagnostics: glitched rows, dropped rows, whole-number renderings, stripped tags.
Mirrors the Week 3-5 parser behaviour: dashes -> None, status tags stripped from
names, malformed (page-break glitched) rows detected structurally and replaced by
the clean duplicate Yahoo re-prints after the form feed. Nothing is guessed.
"""
import glob
import json
import os
import re
import sys

import subprocess
import tempfile

IN_DIR, OUT = sys.argv[1], sys.argv[2]
TXT_DIR = IN_DIR
if glob.glob(os.path.join(IN_DIR, "*.pdf")):
    TXT_DIR = tempfile.mkdtemp(prefix="yahoo_txt_")
    for pdf in sorted(glob.glob(os.path.join(IN_DIR, "*.pdf"))):
        base = os.path.splitext(os.path.basename(pdf))[0]
        subprocess.run(["pdftotext", "-layout", pdf, os.path.join(TXT_DIR, base + ".txt")], check=True)

HDR = re.compile(r"^[\s\ue000-\uf8ff]*([A-Za-z]{2,3}) - ((?:QB|RB|WR|TE)(?:,(?:QB|RB|WR|TE))*)\s+(.*\S)\s*$")
# Yahoo lists a few players with two positions ("Sea - WR,RB"). Before 2026-11-12 the
# header regex did not match those rows and they were skipped without any diagnostic.
# A dual-position row is now only emitted when its position is chosen explicitly here
# (clean name -> one of the positions Yahoo lists); otherwise it is HELD and reported.
# Never auto-picked. Entries below approved by Justin 2026-11-12 (both stored as RB in players).
DUAL_POSITION_CHOICES = {
    "Velus Jones Jr.": "RB",
    "Riley Nowakowski": "RB",
    "Max Hurleman": "WR",      # 2026-11-25: matches existing WR record (id 689); approved by Justin
    "Brady Russell": "RB",     # approved by Justin 2026-11-25 (Yahoo RB,TE; fullback)
    "Jackson Meeks": "TE",     # approved by Justin 2026-11-25 (Yahoo WR,TE; converted to TE)
    "Jack Westover": "RB",     # approved by Justin 2026-12-31 (Yahoo RB,TE; Patriots list him as FB)
}
DUAL_HELD = []
LAYOUTS_SEEN = {}


class _Hdr:
    """Header match with the position resolved to a single value."""
    def __init__(self, m, pos):
        self._g = {1: m.group(1), 2: pos, 3: m.group(3)}

    def group(self, i):
        return self._g[i]
NUM = re.compile(r"^-?\d{1,3}(,\d{3})*(\.\d+)?$|^-?\d+(\.\d+)?$")
STATUS_TAGS = {"Q", "O", "D", "IR", "IR-R", "NA", "PUP", "SUSP", "COV", "IR-NR", "PUP-R", "PUP-P", "DNR"}
# last 20 tokens: GP Bye FanPts Pre Act %Ros | PassYds PassTD Int | RushAtt RushYds RushTD |
#                 Tgt Rec RecYds RecTD | RetYds RetTD | 2PT FumLost
FIELDS_V1 = ["gp", "bye", "fan", "pre", "act", "ros", "pass_yards", "pass_tds", "interceptions",
             "rush_attempts", "rush_yards", "rush_tds", "tgt", "receptions", "receiving_yards",
             "receiving_tds", "ret_yds", "ret_td", "two_pt", "fumbles_lost"]
# Week 15 (2026-12-17): Yahoo dropped the return-yards column and added pass completions
# ("Comp") ahead of passing yards. Token count stays 20, so the V1 map still validated but
# shifted every stat by one slot. The layout is now detected from each file's header line.
# Completions are not stored (Yahoo never supplied them before; no change to what we import).
FIELDS_V2 = ["gp", "bye", "fan", "pre", "act", "ros", "pass_comp", "pass_yards", "pass_tds",
             "interceptions", "rush_attempts", "rush_yards", "rush_tds", "tgt", "receptions",
             "receiving_yards", "receiving_tds", "ret_td", "two_pt", "fumbles_lost"]
FIELDS = FIELDS_V1
HEADER_LINE = re.compile(r"Roster Status.*Fan Pts.*%\s*Ros(.*)$")


def detect_fields(text, fname):
    """Pick the column map from the file's own header. Stops on an unknown layout."""
    layouts = set()
    for ln in text.split("\n"):
        m = HEADER_LINE.search(ln)
        if m:
            cols = m.group(1).split()
            layouts.add(tuple(cols))
    v1 = ("Yds", "TD", "Int", "Att*", "Yds", "TD", "Tgt*", "Rec", "Yds", "TD", "Yds", "TD", "2PT", "Lost")
    v2 = ("Comp", "Yds", "TD", "Int", "Att*", "Yds", "TD", "Tgt*", "Rec", "Yds", "TD", "TD", "2PT", "Lost")
    if layouts == {v2}:
        return FIELDS_V2, "V2 (Comp, no Ret Yds)"
    if layouts == {v1}:
        return FIELDS_V1, "V1 (Ret Yds)"
    sys.exit(f"STOP: unknown or mixed Yahoo column layout in {fname}: {sorted(layouts)}")


def valid_row(tokens, lead=(), strict=True):
    """Structural check: 20 tokens, %Ros ends with %, every non-dash numeric token is a
    plain number, every per-category stat has a decimal point (except pass_yards and
    the integer-rendered rec yards / ranks / GP / bye)."""
    if len(tokens) != 20:
        return False
    # leading roster-status text (fantasy team name / FA) must not contain numeric-looking tokens:
    # a stray number there means the 20-token slice is shifted by a split value.
    if any(NUM.match(t) or t.endswith("%") for t in lead):
        return False
    d = dict(zip(FIELDS, tokens))
    if not d["ros"].endswith("%") or not NUM.match(d["ros"][:-1]):
        return False
    for k in FIELDS:
        if k == "ros":
            continue
        v = d[k]
        if v == "-":
            continue
        if not NUM.match(v):
            return False
    for k in (("pass_comp",) if "pass_comp" in FIELDS else ()) + ("fan", "pass_tds", "interceptions", "rush_attempts", "rush_yards", "rush_tds",
              "tgt", "receptions", "receiving_tds", "two_pt", "fumbles_lost"):
        v = d[k]
        if strict and v != "-" and "." not in v:
            return False
    if d["fan"] == "-":
        return False
    for k in ("gp", "bye", "pre", "act"):
        if d[k] != "-" and "." in d[k]:
            return False
    return True


def points_match(tokens):
    """Week 16 (2026-12-24): a page-edge row can print a plain "1" where "1.0" is meant
    (Jalen Tolbert, 1 reception), which the strict check alone dropped. Such an RB/WR/TE row
    with no return yards is kept only if its stats recompute to Yahoo's own Fan Pts."""
    d = {k: (0.0 if v == "-" else float(v.rstrip("%").replace(",", ""))) for k, v in zip(FIELDS, tokens)}
    if d.get("ret_yds") or d["pass_yards"]:
        return False
    pts = (0.1 * (d["rush_yards"] + d["receiving_yards"]) + d["receptions"] - 2 * d["fumbles_lost"]
           + 6 * (d["rush_tds"] + d["receiving_tds"] + d["ret_td"]) + 2 * d["two_pt"])
    return abs(pts - d["fan"]) <= 0.25


def blocks(text):
    """Yield (name_line, header_match, tokens, page_idx) for every player block."""
    pages = text.split("\x0c")
    for pi, page in enumerate(pages):
        lines = page.split("\n")
        for i, ln in enumerate(lines):
            m = HDR.match(ln)
            if not m or i == 0:
                continue
            name = lines[i - 1].strip()
            if not name or HDR.match(lines[i - 1]):
                continue
            if "," in m.group(2):
                listed = m.group(2).split(",")
                choice = DUAL_POSITION_CHOICES.get(clean(name))
                if choice not in listed:
                    if (clean(name), m.group(1), m.group(2)) not in DUAL_HELD:
                        DUAL_HELD.append((clean(name), m.group(1), m.group(2)))
                    continue
                m = _Hdr(m, choice)
            toks = re.sub(r"[\ue000-\uf8ff]", " ", m.group(3)).split()
            toks = strip_pos_rank(toks)
            yield name, m, toks[-20:], toks, pi, i


# Week 14 (2026-12-10): Yahoo added a "Pos Rank" column after Fan Pts, printed as two
# tokens ("1 (RB)"), which shifted every row by two and failed all 450 rows. Pos Rank is
# not stored, so the pair is removed when present; files without it parse as before.
POS_RANK_TAG = re.compile(r"^\((QB|RB|WR|TE)\)$")


def strip_pos_rank(toks):
    if len(toks) >= 22 and POS_RANK_TAG.match(toks[-18]) and (toks[-19] == "-" or toks[-19].isdigit()):
        return toks[:-19] + toks[-17:]
    return toks


def clean(name):
    parts = name.split()
    while len(parts) > 1 and parts[-1] in STATUS_TAGS:
        parts.pop()
    return " ".join(parts)


def num(v):
    return None if v == "-" else float(v.replace(",", ""))


def main():
    players, glitched, recovered, dropped = {}, [], [], []
    global RELAXED_ALL
    RELAXED_ALL = []
    seen_order = []
    for f in sorted(glob.glob(os.path.join(TXT_DIR, "*.txt"))):
        text = open(f, encoding="utf-8").read()
        global FIELDS
        FIELDS, layout_name = detect_fields(text, os.path.basename(f))
        LAYOUTS_SEEN.setdefault(layout_name, []).append(os.path.basename(f))
        rows = list(blocks(text))
        by_page = {}
        for r in rows:
            by_page.setdefault(r[4], []).append(r[5])
        def is_strict(r):
            return r[5] in sorted(by_page[r[4]])[-2:]
        relaxed = []
        # clean rows keyed by (name, team, pos) from this file (first valid occurrence wins)
        clean_rows = {}
        for name, m, last20, alltoks, pi, i in rows:
            if valid_row(last20, alltoks[:-20], strict=is_strict((name, m, last20, alltoks, pi, i))):
                clean_rows.setdefault((name, m.group(1), m.group(2)), last20)
        done_in_file = set()
        for name, m, last20, alltoks, pi, i in rows:
            key = (name, m.group(1), m.group(2))
            if key in done_in_file:
                continue
            if valid_row(last20, alltoks[:-20], strict=is_strict((name, m, last20, alltoks, pi, i))):
                toks = last20
                if not valid_row(last20, alltoks[:-20], strict=True):
                    relaxed.append((os.path.basename(f), name))
            else:
                glitched.append((os.path.basename(f), name))
                # clean duplicate re-printed by Yahoo elsewhere in the same file
                alt = [r for r in rows if (r[0], r[1].group(1), r[1].group(2)) == key and valid_row(r[2], r[3][:-20], strict=is_strict(r))]
                if alt:
                    toks = alt[0][2]
                    recovered.append((os.path.basename(f), name))
                elif valid_row(last20, alltoks[:-20], strict=False) and points_match(last20):
                    toks = last20
                    print(f"kept page-edge row, Fan Pts recompute matches: {name} ({os.path.basename(f)})")
                else:
                    dropped.append((os.path.basename(f), name, last20))
                    done_in_file.add(key)
                    continue
            done_in_file.add(key)
            RELAXED_ALL.extend(x for x in relaxed if x[1] == name)
            d = dict(zip(FIELDS, toks))
            rec = {
                "clean_name": clean(name),
                "raw_name": name,
                "team_abbr": m.group(1),
                "position": m.group(2),
                "pre_season_rank": num(d["pre"]),
                "actual_rank": num(d["act"]),
                "pass_yards": num(d["pass_yards"]),
                "pass_tds": num(d["pass_tds"]),
                "interceptions": num(d["interceptions"]),
                "rush_attempts": num(d["rush_attempts"]),
                "rush_yards": num(d["rush_yards"]),
                "rush_tds": num(d["rush_tds"]),
                "receptions": num(d["receptions"]),
                "receiving_yards": num(d["receiving_yards"]),
                "receiving_tds": num(d["receiving_tds"]),
                "fumbles_lost": num(d["fumbles_lost"]),
                "_fan": num(d["fan"]),
            }
            players[(clean(name), m.group(1), m.group(2))] = rec
            seen_order.append((clean(name), m.group(1), m.group(2)))
    out = [players[k] for k in dict.fromkeys(seen_order)]
    out.sort(key=lambda r: -(r["_fan"] or 0))
    json.dump(out, open(OUT, "w"), indent=1)
    for name, files in LAYOUTS_SEEN.items():
        print(f"column layout {name}: {len(files)} file(s)")
    print(f"players parsed: {len(out)}")
    print(f"glitched rows detected: {len(glitched)}  recovered from clean duplicate: {len(recovered)}  dropped: {len(dropped)}")
    for g in glitched:
        print("  glitched:", g)
    for d in dropped:
        print("  DROPPED:", d)
    print(f"dual-position rows HELD (no approved position, NOT in output): {len(DUAL_HELD)}")
    for x in DUAL_HELD:
        print("  HELD:", x)
    used = [r for r in out if r["clean_name"] in DUAL_POSITION_CHOICES]
    print(f"dual-position rows emitted with an approved position: {len(used)}")
    for r in used:
        print("  ", r["clean_name"], r["team_abbr"], "->", r["position"])
    print(f"mid-page rows with whole-number renderings accepted (no decimal point): {len(RELAXED_ALL)}")
    for x in RELAXED_ALL:
        print("  ", x)
    tagged = [r for r in out if r["raw_name"] != r["clean_name"]]
    print(f"names with status tags stripped: {len(tagged)}")
    for r in tagged:
        print("  ", repr(r["raw_name"]), "->", r["clean_name"])


if __name__ == "__main__":
    main()
