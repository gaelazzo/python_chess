"""Play against the computer (modes/play_game.py with a CPU side).

As on the desktop: the user's colour (White, Black or random), the engine's
strength (ELO, or ELO MAX for full strength), and optionally an opening of
openings/ that the engine follows (guide_book: a random booked reply, with the
occasional deviation) until it runs out. The engine plays as
UCIEngines.bestMove: the reference book first when "engine uses book" is set,
then 0.1 s of search with UCI_Elo. The finished game can be moved to the
analysis board.
"""
import random

import chess

import book
import guide_book
from config import config
from modes.board_session import AnalysisPolicy

import motore_web
from tavola import Tavola

S = {"tavola": None, "colore": "w", "elo": 2000, "indice": {}, "apertura": None, "messaggio": None}


def _computer_muove():
    t = S["tavola"]
    b = t.gs.board()
    return not b.is_game_over() and (("w" if b.turn else "b") != S["colore"])


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    b = t.gs.board()
    risultato = None
    if b.is_game_over(claim_draw=True):
        r = b.result(claim_draw=True)
        if r == "1/2-1/2":
            risultato = "Draw"
        elif (r == "1-0") == (S["colore"] == "w"):
            risultato = "You win"
        else:
            risultato = "The computer wins"
    return t.stato(attiva=True, modo="gioco", colore=S["colore"], elo=S["elo"], apertura=S["apertura"],
                   umano=not _computer_muove() and not b.is_game_over(), risultato=risultato)


def inizia(colore="w", elo=2000, elo_max=False, apertura=None):
    if colore not in ("w", "b"):
        colore = random.choice(("w", "b"))
    t = Tavola(AnalysisPolicy())
    t.s.white_up = colore == "b"
    g = t.gs.getPgn()
    g.headers["Event"] = "Game against the computer"
    nome = "Hires Chess" + ("" if elo_max else f" {int(elo)}")
    g.headers["White"], g.headers["Black"] = ("You", nome) if colore == "w" else (nome, "You")
    S.update(tavola=t, colore=colore, elo=None if elo_max else int(elo), apertura=apertura or None,
             indice=guide_book.load_index_for(apertura) if apertura else {}, messaggio=None)
    return {"ok": True, "stato": stato()}


async def risposta():
    """The computer's move, if it is its turn."""
    t = S["tavola"]
    if t is None or not _computer_muove():
        return {"ok": True, "stato": stato()}
    b = t.gs.board()
    uci = guide_book.book_move(S["indice"], b)
    m = chess.Move.from_uci(uci) if uci is not None else None
    if m is None and config.engine_usebook and book.book is not None:
        voci = book.getMovesFromBook(b)
        if voci:
            m = voci[0].move
    if m is None:
        m = await motore_web.mossa(b, time=0.1, elo=S["elo"])
    if m is not None:
        t.gs.makeChessMove(m)
        t.s.refresh()
    S["messaggio"] = None
    return {"ok": True, "stato": stato()}


def mossa(da, a, pezzo=None):
    t = S["tavola"]
    if t is None or _computer_muove():
        return {"ok": False, "stato": stato()}
    fatta = t.gioca(da, a, pezzo)
    S["messaggio"] = None
    return {"ok": fatta is not None, "stato": stato()}


def indietro():
    """Take back up to the user's previous turn."""
    t = S["tavola"]
    if t is None:
        return {"ok": False}
    t.gs.undoMove()
    while t.gs.moveLog and _computer_muove():
        t.gs.undoMove()
    t.s.refresh()
    return {"ok": True, "stato": stato()}


def pgn():
    t = S["tavola"]
    b = t.gs.board()
    if b.is_game_over(claim_draw=True):
        t.gs.getPgn().headers["Result"] = b.result(claim_draw=True)
    return t.gs.to_PgnString()


def esci():
    S["tavola"] = None
    return {"ok": True}


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "inizia": inizia,
    "risposta": risposta,
    "bersagli": lambda da: S["tavola"].bersagli(da) if S["tavola"] is not None and not _computer_muove() else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "indietro": indietro,
    "pgn": pgn,
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
