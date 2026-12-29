"""How well tipi.py recognizes the type, on a test bench of exercises with a known type.

The bench is a JSON list of {"fen", "solution", "type"} or {..., "types": [...]}
(tattiche/libro.py writes one from a book, tattiche/lichess.py from the puzzles
of Lichess). For each type:

* found: of the exercises of that type, how many got it;
* given: how many times the rules gave it, and how many of those were right
  (on a bench where an exercise has one type only, a "wrong" one can be a
  second motif really there: the book's chapters give one type each).

    env\\Scripts\\python -m tattiche.misura banco.json [--threats minacce.json] [--plies N] [--list type]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import sys

import chess
import chess.engine

from tattiche.tipi import TIPI, minacce, tipi


def attesi(e) -> list[str]:
    return e.get("types") or [e["type"]]


def misura(esercizi, semimosse=None, minacce_=None):
    """{type: {"n", "found", "given", "right", "others": Counter}} and the list of (exercise, types).

    minacce_: one dict of threats per exercise (tipi.minacce), or None."""
    per_tipo = collections.defaultdict(lambda: {"n": 0, "found": 0, "given": 0, "right": 0,
                                                "others": collections.Counter()})
    esiti = []
    for i, e in enumerate(esercizi):
        linea = e["solution"][:semimosse] if semimosse else e["solution"]
        m = {int(k): v for k, v in minacce_[i].items() if not semimosse or int(k) < semimosse} if minacce_ else None
        dati = tipi(chess.Board(e["fen"]), linea, m)
        esiti.append((e, dati))
        giusti = attesi(e)
        for t in giusti:
            per_tipo[t]["n"] += 1
            per_tipo[t]["found"] += t in dati
            per_tipo[t]["others"].update(x for x in dati if x not in giusti)
        for x in dati:
            if x in TIPI:
                per_tipo[x]["given"] += 1
                per_tipo[x]["right"] += x in giusti
    return per_tipo, esiti


def _calcola_minacce(esercizi):
    from tattiche.generatore import _motore_di_config
    percorso, opzioni = _motore_di_config()
    motore = chess.engine.SimpleEngine.popen_uci(percorso)
    try:
        motore.configure({k: v for k, v in opzioni.items() if k in motore.options})
        return [minacce(motore, chess.Board(e["fen"]), e["solution"]) for e in esercizi]
    finally:
        motore.quit()


def main(argv=None) -> int:
    a = argparse.ArgumentParser()
    a.add_argument("banco")
    a.add_argument("--plies", type=int, default=None, help="only the first N plies of each solution")
    a.add_argument("--list", default=None, help="print the exercises of this type with what was found")
    a.add_argument("--threats", default=None,
                   help="a JSON file of the threats of the quiet moves: read if it exists, "
                        "else computed with the engine of config.json and written")
    x = a.parse_args(argv)
    with open(x.banco, encoding="utf-8") as f:
        esercizi = json.load(f)
    minacce_ = None
    if x.threats and os.path.isfile(x.threats):
        with open(x.threats, encoding="utf-8") as f:
            minacce_ = json.load(f)
    elif x.threats:
        minacce_ = _calcola_minacce(esercizi)
        with open(x.threats, "w", encoding="utf-8") as f:
            json.dump(minacce_, f)
    per_tipo, esiti = misura(esercizi, x.plies, minacce_)
    tot_n = tot_f = 0
    print(f"{'type':14} {'found':>13}   {'given right':>16}   also given")
    for k in TIPI:
        t = per_tipo.get(k)
        if not t or not t["n"]:
            continue
        tot_n += t["n"]
        tot_f += t["found"]
        altri = ", ".join(f"{a} {c}" for a, c in t["others"].most_common(4))
        giusti = f"{t['right']}/{t['given']} {100 * t['right'] / max(t['given'], 1):3.0f}%"
        print(f"{k:14} {t['found']:4}/{t['n']:<4} {100 * t['found'] / t['n']:3.0f}%   {giusti:>16}   {altri}")
    print(f"{'all':14} {tot_f:4}/{tot_n:<4} {100 * tot_f / max(tot_n, 1):3.0f}%")
    if x.list:
        for e, dati in esiti:
            if x.list in attesi(e):
                b = chess.Board(e["fen"])
                san = []
                for u in (e["solution"][:x.plies] if x.plies else e["solution"]):
                    m = chess.Move.from_uci(u)
                    san.append(b.san(m))
                    b.push(m)
                print(f"#{e.get('number')}: {'OK ' if x.list in dati else '-- '} {' '.join(dati) or '(none)'} | "
                      f"{' '.join(san)} | {e['fen']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
