"""The test benches of the types: a LaTeX book, the puzzles of Lichess, the measure.

The book and the puzzle here are written for the test."""
import io

import zstandard

from tattiche import libro, lichess, misura

SOLUZIONI = r"""
\chapter{Soluzioni}
\mysection{L'ultima traversa}
\begin{enumerate}
\item
\newchessgame[setfen=6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 0]
\variation{ 1. Rd8# }
\item
\newchessgame[setfen= 6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1]
\variation{ 1. Rd7 h6 2.Rd8+ Kh7 }
\item
\newchessgame[setfen=6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1]
\variation{ 1. Rd9 }
\end{enumerate}
\mysection{Forchetta di cavallo}
\begin{enumerate}
\item
\newchessgame[setfen=r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1]
\variation{ 1. Nc7+ Kd7 2. Nxa8 }
\end{enumerate}
"""


def test_the_exercises_of_a_book(tmp_path):
    (tmp_path / "soluzioni.tex").write_text(SOLUZIONI, encoding="utf-8")
    esercizi, errori = libro.leggi(str(tmp_path))
    assert [(e["type"], e["number"], e["solution"]) for e in esercizi] == [
        ("backrank", 1, ["d1d8"]),
        ("backrank", 2, ["d1d7", "h7h6", "d7d8", "g8h7"]),
        ("knight_fork", 1, ["b5c7", "e8d7", "c7a8"]),
    ]
    assert esercizi[0]["fen"].endswith(" 0 1")         # the book's move 0 becomes 1
    assert len(errori) == 1 and "#3" in errori[0]


def test_a_puzzle_of_lichess():
    # the first move (Black's h1h2) comes before the puzzle: then White solves
    r = {"PuzzleId": "abc", "FEN": "r3k3/8/8/1N6/8/8/8/4K2r b - - 0 1", "Moves": "h1h2 b5c7 e8d7 c7a8",
         "Rating": "1200", "Themes": "fork short", "GameUrl": "", "OpeningTags": ""}
    e = lichess.riga(r)
    assert e["solution"] == ["b5c7", "e8d7", "c7a8"] and e["types"] == ["knight_fork"] and e["rating"] == 1200
    assert lichess.riga(dict(r, Themes="mateIn1 short")) is None
    csv = "PuzzleId,FEN,Moves,Rating,RatingDeviation,Popularity,NbPlays,Themes,GameUrl,OpeningTags\n" + \
        f"abc,{r['FEN']},{r['Moves']},1200,80,90,100,fork short,,\n" * 3
    dati = zstandard.ZstdCompressor().compress(csv.encode())
    assert len(lichess.leggi(io.BytesIO(dati), 2)) == 2


def test_the_measure():
    banco = [{"fen": "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "solution": ["b5c7", "e8d7", "c7a8"], "type": "knight_fork"},
             {"fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "solution": ["d1d8"], "types": ["clearance"]}]
    per_tipo, esiti = misura.misura(banco)
    assert per_tipo["knight_fork"]["found"] == 1 and per_tipo["clearance"]["found"] == 0
    assert per_tipo["backrank"]["given"] == 1 and per_tipo["backrank"]["right"] == 0
