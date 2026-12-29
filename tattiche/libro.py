"""The exercises of a chess book written in LaTeX with xskak, as a test bench.

The book is read, never written. It is expected to have, in the file of the
solutions, a section per tactic (``\\mysection{...}``) and, for each exercise,
the position and the solution:

    \\newchessgame[setfen=<FEN>]
    \\variation{ 1. Qxa8 Kf8 2. Rd8 f6 ... }

The section says the type of tactic: SEZIONI maps the titles of "Corso di
scacchi" (Gaetano Lazzo) to the types of tattiche/tipi.py.

Use:

    env\\Scripts\\python -m tattiche.libro "<the book folder>" -o banco.json

The bench stays on the computer: the exercises belong to the author of the book,
and are published only if he says so.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys

import chess

# section title (as in the book, lower case) -> type
SEZIONI = {
    "l'ultima traversa": "backrank",
    "l'inchiodatura e lo spiedo": "pin_skewer",
    "l'attacco di scoperta": "discovered",
    "l'attacco doppio": "double_attack",
    "diversione": "deflection",
    "sgombero": "clearance",
    "sovraccarico": "overloading",
    "forchetta di cavallo": "knight_fork",
    "attrazione": "attraction",
    "interferenza": "interference",
}

_SEZIONE = re.compile(r"\\mysection\{([^}]*)\}")
_ESERCIZIO = re.compile(r"\\newchessgame\[\s*setfen=\s*([^\],]+?)\s*[\],].*?\\variation\{([^}]*)\}", re.S)
_NUMERO = re.compile(r"^\d+\.+$|^\d+\.\.\.$")


def _scacchiera(fen: str) -> chess.Board:
    parti = fen.split()
    if len(parti) == 6 and parti[5] == "0":     # the book writes move 0
        parti[5] = "1"
    return chess.Board(" ".join(parti))


def _mosse(board: chess.Board, testo: str) -> list[str]:
    """The SAN moves of a variation, as UCI (the numbers are dropped)."""
    b = board.copy()
    uci = []
    for t in testo.split():
        t = re.sub(r"^\d+\.+", "", t)           # "1.e4" and "1...Rxc5" too
        if not t or _NUMERO.match(t) or t in ("*", "1-0", "0-1", "1/2-1/2"):
            continue
        m = b.parse_san(t.rstrip("!?"))
        uci.append(m.uci())
        b.push(m)
    return uci


def leggi(cartella: str, file: str = "soluzioni.tex"):
    """The exercises of the book.

    Returns:
        (list of {"fen", "solution" (UCI), "type", "section", "number"}, list of the errors)
    """
    with open(os.path.join(cartella, file), encoding="utf-8") as f:
        testo = f.read()
    esercizi, errori = [], []
    sezioni = list(_SEZIONE.finditer(testo))
    for i, s in enumerate(sezioni):
        titolo = s.group(1).strip()
        tipo = SEZIONI.get(titolo.lower())
        fine = sezioni[i + 1].start() if i + 1 < len(sezioni) else len(testo)
        for n, e in enumerate(_ESERCIZIO.finditer(testo, s.end(), fine), 1):
            try:
                board = _scacchiera(e.group(1).strip())
                linea = _mosse(board, e.group(2))
            except ValueError as x:
                errori.append(f"{titolo} #{n}: {x}")
                continue
            if not linea:
                errori.append(f"{titolo} #{n}: no moves")
                continue
            esercizi.append({"fen": board.fen(), "solution": linea, "type": tipo, "section": titolo, "number": n})
    return esercizi, errori


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="The exercises of a LaTeX chess book, as a test bench")
    a.add_argument("cartella", help="the folder of the book")
    a.add_argument("-o", "--output", required=True)
    x = a.parse_args(argv)
    esercizi, errori = leggi(x.cartella)
    with open(x.output, "w", encoding="utf-8") as f:
        json.dump(esercizi, f, ensure_ascii=False, indent=1)
    for e in errori:
        print("not read:", e, file=sys.stderr)
    print(f"{len(esercizi)} exercises -> {x.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
