"""How hard a tactics problem is: first of all, how long the engine must think.

For every solver move of the solution, the depth from which the engine chooses
it and does not change its mind any more (a fresh search, the hash cleared, one
thread: the same position gives the same depth on any computer). A move the
engine never prefers by ``PROFONDITA_MASSIMA`` counts as one more than that
(it happens with mates: any mate is right).

Besides the depth, the facts of the problem that make it harder or easier
(``caratteristiche``): how many solver moves, how many of them are quiet (no
capture, no check), whether the first one is quiet, a sacrifice, a mate, how
many pieces on the board, the nodes the engine needed.

``tara`` fits a rating from the facts (least squares) on puzzles that have one
(Lichess), and says how well it follows them on puzzles it was not fitted on.

    env\\Scripts\\python -m tattiche.difficolta banco_lichess.json -n 1000 --features fatiche.json
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from typing import Optional

import chess
import chess.engine

from tattiche.tipi import Linea, sacrificio

PROFONDITA_MASSIMA = 20
NODI_MASSIMI = 3_000_000      # a few positions would take minutes to reach the depth


def profondita(motore, board: chess.Board, mossa: chess.Move, massima: int = PROFONDITA_MASSIMA):
    """(depth, nodes) from which the engine keeps choosing `mossa`; (massima + 1, nodes) if never
    (also when the nodes run out first)."""
    trovata: Optional[tuple[int, int]] = None
    nodi = 0
    with motore.analysis(board, chess.engine.Limit(depth=massima, nodes=NODI_MASSIMI), game=object()) as analisi:
        for info in analisi:
            if "pv" not in info or "depth" not in info or not info["pv"]:
                continue
            nodi = info.get("nodes", nodi)
            if info["pv"][0] == mossa:
                if trovata is None:
                    trovata = (info["depth"], nodi)
            else:
                trovata = None
    return trovata or (massima + 1, nodi)


def _in_parallelo(esercizi, massima: int, quanti: int):
    """The features of every exercise, with `quanti` engines side by side (one thread each)."""
    from concurrent.futures import ThreadPoolExecutor
    from tattiche.generatore import _motore_di_config
    percorso, _ = _motore_di_config()
    fatti = [0]
    partenza = time.time()

    def parte(pezzo):
        motore = motore_per_misurare(percorso)
        try:
            uscita = []
            for e in pezzo:
                r = caratteristiche(motore, chess.Board(e["fen"]), e["solution"], massima)
                r["rating"] = e.get("rating")
                uscita.append(r)
                fatti[0] += 1
                print(f"\r{fatti[0]}/{len(esercizi)} {time.time() - partenza:.0f} s", end="", file=sys.stderr,
                      flush=True)
            return uscita
        finally:
            motore.quit()

    pezzi = [esercizi[i::quanti] for i in range(quanti)]
    with ThreadPoolExecutor(quanti) as pool:
        risultati = list(pool.map(parte, pezzi))
    print(file=sys.stderr)
    # back in the order of the exercises
    righe = [None] * len(esercizi)
    for i, r in enumerate(risultati):
        for j, x in enumerate(r):
            righe[i + j * quanti] = x
    return righe


def caratteristiche(motore, board: chess.Board, soluzione: list[str], massima: int = PROFONDITA_MASSIMA) -> dict:
    linea = Linea(board, soluzione)
    profondita_, nodi = [], []
    tranquille = 0
    for k in linea.del_solutore():
        prima, m = linea.prima[k], linea.mosse[k]
        tranquilla = not prima.is_capture(m) and not prima.gives_check(m)
        tranquille += tranquilla
        d, n = profondita(motore, prima, m, massima)
        profondita_.append(d)
        nodi.append(n)
    return {
        "depth": max(profondita_),
        "depth_first": profondita_[0],
        "nodes_log": round(math.log10(max(max(nodi), 1)), 3),
        "moves": len(profondita_),
        "quiet": tranquille,
        "first_quiet": int(not board.is_capture(linea.mosse[0]) and not board.gives_check(linea.mosse[0])),
        "sacrifice": int(sacrificio(linea)),
        "mate": int(linea.matto()),
        "pieces": len(board.piece_map()),
    }


NOMI = ("depth", "depth_first", "nodes_log", "moves", "quiet", "first_quiet", "sacrifice", "mate", "pieces")

# Fitted on 1000 puzzles of Lichess (29/12/2026, Stockfish 17, one thread, hash 64): on the
# half it was not fitted on it follows their rating with rank correlation +0.74, mean error
# about 300 points. The nodes count most: the depth alone saturates, Stockfish finds 71% of
# the puzzles at depth 1.
MODELLO = {"intercept": -50.0, "weights": {
    "depth": -48.8, "depth_first": -18.1, "nodes_log": 498.3, "moves": 167.8, "quiet": 98.6,
    "first_quiet": 157.8, "sacrifice": 34.0, "mate": -181.1, "pieces": 9.7}}

# the levels of the catalog, by estimated rating
LIVELLI = ((1300, "beginner"), (1800, "intermediate"), (10_000, "advanced"))


def punteggio(caratteristiche_: dict, modello: dict = MODELLO) -> int:
    """The estimated rating (Lichess-like), between 400 and 3000."""
    return int(round(min(3000, max(400, stima(modello, caratteristiche_)))))


def livello(punteggio_: int) -> str:
    return next(nome for soglia, nome in LIVELLI if punteggio_ < soglia)


def motore_per_misurare(percorso: str):
    """The engine as it was when the model was fitted: one thread, hash 64."""
    motore = chess.engine.SimpleEngine.popen_uci(percorso)
    motore.configure({"Threads": 1, "Hash": 64})
    return motore


def _ranghi(v):
    ordine = sorted(range(len(v)), key=lambda i: v[i])
    r = [0.0] * len(v)
    i = 0
    while i < len(ordine):
        j = i
        while j + 1 < len(ordine) and v[ordine[j + 1]] == v[ordine[i]]:
            j += 1
        for x in range(i, j + 1):
            r[ordine[x]] = (i + j) / 2
        i = j + 1
    return r


def spearman(a, b) -> float:
    """Rank correlation (-1..1): 1 when b grows exactly as a does."""
    ra, rb = _ranghi(a), _ranghi(b)
    n = len(a)
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return cov / (va * vb) if va and vb else 0.0


def tara(righe, punteggi, nomi=NOMI):
    """Least squares: rating = c0 + sum(c_i * feature_i).

    Returns:
        {"intercept", "weights": {name: c}}"""
    import numpy as np
    x = np.array([[1.0] + [float(r[n]) for n in nomi] for r in righe])
    y = np.array(punteggi, dtype=float)
    c, *_ = np.linalg.lstsq(x, y, rcond=None)
    return {"intercept": float(c[0]), "weights": {n: float(v) for n, v in zip(nomi, c[1:])}}


def stima(modello, r) -> float:
    return modello["intercept"] + sum(c * float(r[n]) for n, c in modello["weights"].items())


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="How hard the puzzles are, against their rating")
    a.add_argument("banco", help="a bench with ratings (tattiche/lichess.py)")
    a.add_argument("-n", type=int, default=1000)
    a.add_argument("--features", required=True, help="JSON of the features: read if it exists, else computed")
    a.add_argument("--max-depth", type=int, default=PROFONDITA_MASSIMA)
    a.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2), help="engines side by side")
    x = a.parse_args(argv)
    with open(x.banco, encoding="utf-8") as f:
        esercizi = [e for e in json.load(f) if "rating" in e][:x.n]
    if os.path.isfile(x.features):
        with open(x.features, encoding="utf-8") as f:
            righe = json.load(f)
    else:
        righe = _in_parallelo(esercizi, x.max_depth, x.jobs)
        with open(x.features, "w", encoding="utf-8") as f:
            json.dump(righe, f)
    punteggi = [r["rating"] for r in righe]
    print(f"{len(righe)} puzzles, rating {min(punteggi)}..{max(punteggi)}")
    print("rank correlation with the rating, one feature at a time:")
    for n in NOMI:
        print(f"  {n:12} {spearman([r[n] for r in righe], punteggi):+.2f}")
    # fitted on the even ones, judged on the odd ones
    pari, dispari = righe[::2], righe[1::2]
    for nomi in (("depth",), NOMI):
        m = tara(pari, [r["rating"] for r in pari], nomi)
        stime = [stima(m, r) for r in dispari]
        veri = [r["rating"] for r in dispari]
        errore = sum(abs(s - v) for s, v in zip(stime, veri)) / len(veri)
        print(f"model {'+'.join(nomi) if len(nomi) < 3 else 'all'}: rank correlation {spearman(stime, veri):+.2f}, "
              f"mean error {errore:.0f} points")
    m = tara(righe, punteggi)
    print("weights (all):", {k: round(v, 1) for k, v in m["weights"].items()}, "intercept", round(m["intercept"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
