"""Builds eco.json, the name of each ECO code for the Study advisor of the page.

Source: the lichess-org/chess-openings data set (a.tsv ... e.tsv,
https://github.com/lichess-org/chess-openings), public domain (CC0).

    python crea_eco.py <folder with a.tsv ... e.tsv>

The name of a code is the shortest line of its most frequent family ("B07"
has mostly Pirc lines: "Pirc Defense"); when no family has half of the lines,
the two most frequent followed by "…" ("C44": "Scotch Game, Ponziani Opening…").
"""
import collections
import csv
import glob
import json
import os
import sys


def nomi(cartella):
    per = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(cartella, "?.tsv"))):
        with open(f, encoding="utf-8") as fh:
            for r in csv.DictReader(fh, delimiter="\t"):
                per[r["eco"]].append(r)
    out = {}
    for eco, righe in sorted(per.items()):
        famiglie = collections.Counter(r["name"].split(":")[0] for r in righe)
        fam, n = famiglie.most_common(1)[0]
        if n * 2 <= len(righe) and len(famiglie) > 3:
            out[eco] = ", ".join(x for x, _ in famiglie.most_common(2)) + "…"
        else:
            out[eco] = min((r for r in righe if r["name"].split(":")[0] == fam),
                           key=lambda r: (len(r["pgn"].split()), r["name"]))["name"]
    return out


if __name__ == "__main__":
    dati = nomi(sys.argv[1])
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "eco.json"), "w",
              encoding="utf-8", newline="\n") as fh:
        json.dump(dati, fh, ensure_ascii=False, indent=0)
        fh.write("\n")
    print(len(dati), "codes")
