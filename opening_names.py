"""opening_names.py -- the names of the openings, from the positions.

The names are those of Lichess's list of openings (opening_names.tsv: ECO
code, name, moves; https://github.com/lichess-org/chess-openings, in the
public domain, CC0). A name is "family: variation, subvariation": the family
("Ruy Lopez", "Sicilian Defense") is what tells one opening from another.

A book of openings prints each opening in sections, every one from 1. e4 again
(book_import): a section goes into the game of the opening being read when it
passes through the position where that opening begins (anchor).
"""
from __future__ import annotations

import os
import re
import sys
from typing import Dict, Optional, Tuple

import chess
import chess.pgn

NAMES_FILE = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), "opening_names.tsv")

Key = Tuple[str, bool]
_names: Optional[Dict[Key, str]] = None
_eco_names: Optional[Dict[str, Optional[str]]] = None


def key(board: chess.Board) -> Key:
    """A position as the names know it: the pieces and the side to move (a
    position reached by other moves has the same name)."""
    return board.board_fen(), board.turn


def _load() -> Dict[Key, str]:
    global _names
    if _names is None:
        names: Dict[Key, str] = {}
        with open(NAMES_FILE, encoding="utf-8") as f:
            next(f)                             # eco, name, pgn
            for line in f:
                parts = line.rstrip("\n").split("\t")
                if len(parts) != 3:
                    continue
                board = chess.Board()
                for token in parts[2].split():
                    if not token[0].isdigit():  # "1." the move numbers
                        board.push_san(token)
                names.setdefault(key(board), parts[1])
        _names = names
    return _names


def name(board: chess.Board) -> Optional[str]:
    """The name of a position, None if it has none."""
    return _load().get(key(board))


def eco_name(code: str) -> Optional[str]:
    """The opening an ECO code stands for: the family with the most lines of
    that code ("B07" -> "Pirc Defense"), when it has at least 40% of them and
    no other as many; None otherwise (A00: Van Geet, Polish, Grob...) or for
    an unknown code. Without the file of the names (the web page does not
    download it) every code is unknown."""
    global _eco_names
    if _eco_names is None:
        counts: Dict[str, Dict[str, int]] = {}
        try:
            with open(NAMES_FILE, encoding="utf-8") as f:
                next(f)                         # eco, name, pgn
                for line in f:
                    parts = line.rstrip("\n").split("\t")
                    if len(parts) == 3:
                        families = counts.setdefault(parts[0], {})
                        families[family(parts[1])] = families.get(family(parts[1]), 0) + 1
        except OSError:
            pass
        names: Dict[str, Optional[str]] = {}
        for eco, families in counts.items():
            ranked = sorted(families.values(), reverse=True)
            best = max(families, key=families.get)
            clear = len(ranked) == 1 or ranked[0] > ranked[1]
            names[eco] = best if clear and ranked[0] >= 0.4 * sum(ranked) else None
        _eco_names = names
    return _eco_names.get((code or "").upper())


def is_eco_code(text) -> bool:
    """"B12" yes; "Caro-Kann Defense" (a family) no."""
    return bool(re.fullmatch(r"[A-Ea-e]\d\d", (text or "").strip()))


def eco_matches(wanted: str, eco) -> bool:
    """Whether a position with the ECO code `eco` is of the opening `wanted`:
    an ECO code ("B12") or a family ("Caro-Kann Defense", every code of it)."""
    if is_eco_code(wanted):
        return (eco or "").strip().upper() == wanted.strip().upper()
    return eco_name(eco) == wanted


def title(wanted) -> str:
    """How an opening filter is named: "B12 Caro-Kann Defense", "A00", or the
    family alone ("Caro-Kann Defense") when it takes every code of it."""
    if not is_eco_code(wanted):
        return wanted
    code = wanted.strip().upper()
    name = eco_name(code)
    return f"{code} {name}" if name else code


def family(opening: str) -> str:
    """"Ruy Lopez: Steinitz Defense Deferred" -> "Ruy Lopez"."""
    return opening.split(":")[0].strip()


def anchor(game: chess.pgn.Game) -> Optional[Key]:
    """Where the opening of a game begins, along its main line: the first
    position named as the family of the last one with a name ("Ruy Lopez" from
    3. Bb5 on, for 1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 d6). None if the game
    does not start from the initial position or no position of it has a name."""
    if game.board().fen() != chess.STARTING_FEN:
        return None
    named = []
    for node in game.mainline():
        n = name(node.board())
        if n:
            named.append((key(node.board()), family(n)))
    if not named:
        return None
    last = named[-1][1]
    return next(k for k, f in named if f == last)
