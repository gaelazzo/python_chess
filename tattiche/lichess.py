"""The puzzles of Lichess (public domain), as a second test bench for tipi.py.

The database (https://database.lichess.org/#puzzles) is a CSV compressed with
zstd: PuzzleId, FEN, Moves, Rating, RatingDeviation, Popularity, NbPlays,
Themes, GameUrl, OpeningTags. The FEN is the position *before* the opponent's
move: the first of Moves is that move, the others are the solution.

The themes are those of Lichess's tagger; THEMES maps the ones that are types
of tipi.py. "fork" is split by the piece: knight_fork when a solver knight forks,
else double_attack.

Only the first N puzzles are read, as they come (the file is in no particular
order): the download stops there.

    env\\Scripts\\python -m tattiche.lichess -n 5000 -o banco_lichess.json [--file the .csv.zst]

Needs the zstandard module (requirements-dev.txt).
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys

import chess

URL = "https://database.lichess.org/lichess_db_puzzle.csv.zst"

THEMES = {
    "backRankMate": "backrank",
    "pin": "pin_skewer",
    "skewer": "pin_skewer",
    "discoveredAttack": "discovered",
    "doubleCheck": "discovered",
    "deflection": "deflection",
    "clearance": "clearance",
    "attraction": "attraction",
    "interference": "interference",
}


def _forchetta_di_cavallo(board: chess.Board, soluzione: list[str]) -> bool:
    b = board.copy(stack=False)
    for i, u in enumerate(soluzione):
        m = chess.Move.from_uci(u)
        cavallo = b.piece_type_at(m.from_square) == chess.KNIGHT
        b.push(m)
        if i % 2 == 0 and cavallo:
            presi = [t for t in b.attacks(m.to_square)
                     if b.color_at(t) == b.turn and b.piece_type_at(t) in
                     (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)]
            if len(presi) >= 2:
                return True
    return False


def riga(r: dict) -> dict | None:
    """A puzzle of the CSV as an exercise of the bench (None if it has no type of ours)."""
    temi = set(r["Themes"].split())
    board = chess.Board(r["FEN"])
    mosse = r["Moves"].split()
    if len(mosse) < 2:
        return None
    board.push_uci(mosse[0])
    soluzione = mosse[1:]
    tipi = {THEMES[t] for t in temi if t in THEMES}
    if "fork" in temi:
        tipi.add("knight_fork" if _forchetta_di_cavallo(board, soluzione) else "double_attack")
    if not tipi:
        return None
    return {"fen": board.fen(), "solution": soluzione, "types": sorted(tipi), "rating": int(r["Rating"]),
            "themes": sorted(temi), "number": r["PuzzleId"]}


def leggi(flusso, quanti: int) -> list[dict]:
    """The first `quanti` puzzles with a type of ours, from a binary zstd stream."""
    import zstandard
    testo = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(flusso), encoding="utf-8")
    esercizi = []
    for r in csv.DictReader(testo):
        e = riga(r)
        if e:
            esercizi.append(e)
            if len(esercizi) >= quanti:
                break
    return esercizi


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="The puzzles of Lichess as a test bench")
    a.add_argument("-n", type=int, default=5000, help="how many puzzles with a type of ours")
    a.add_argument("-o", "--output", required=True)
    a.add_argument("--file", default=None, help="the .csv.zst already downloaded (default: read from Lichess)")
    x = a.parse_args(argv)
    if x.file:
        with open(x.file, "rb") as f:
            esercizi = leggi(f, x.n)
    else:
        import requests
        with requests.get(URL, stream=True, timeout=60, headers={"User-Agent": "hires-chess-tactics-bench"}) as r:
            r.raise_for_status()
            esercizi = leggi(r.raw, x.n)
    with open(x.output, "w", encoding="utf-8") as f:
        json.dump(esercizi, f, ensure_ascii=False, indent=0)
    print(f"{len(esercizi)} puzzles -> {x.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
