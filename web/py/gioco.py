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

S = {"tavola": None, "colore": "w", "elo": 2000, "indice": {}, "apertura": None, "messaggio": None, "abbandonata": False}


def _finita(b):
    return S["abbandonata"] or b.is_game_over(claim_draw=True)


def _computer_muove():
    t = S["tavola"]
    b = t.gs.board()
    return not _finita(b) and (("w" if b.turn else "b") != S["colore"])


def _risultato_pgn(b):
    """1-0, 0-1 or 1/2-1/2 once the game is over (a resignation is a loss), else None."""
    if S["abbandonata"]:
        return "0-1" if S["colore"] == "w" else "1-0"
    if b.is_game_over(claim_draw=True):
        return b.result(claim_draw=True)
    return None


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    b = t.gs.board()
    risultato = None
    r = _risultato_pgn(b)
    if S["abbandonata"]:
        risultato = "You resigned: the computer wins"
    elif r == "1/2-1/2":
        risultato = "Draw"
    elif r is not None:
        risultato = "You win" if (r == "1-0") == (S["colore"] == "w") else "The computer wins"
    return t.stato(attiva=True, modo="gioco", colore=S["colore"], elo=S["elo"], apertura=S["apertura"],
                   umano=not _computer_muove() and not _finita(b), risultato=risultato,
                   finita=_finita(b), abbandonata=S["abbandonata"],
                   mosse_tue=any((i % 2 == 0) == (S["colore"] == "w") for i in range(len(t.gs.moveLog))))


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
             indice=guide_book.load_index_for(apertura) if apertura else {}, messaggio=None, abbandonata=False)
    return {"ok": True, "stato": stato()}


def in_corso():
    """A game started and not over, with at least one move of the user: Play asks
    before replacing it."""
    t = S["tavola"]
    if t is None or _finita(t.gs.board()):
        return False
    return stato()["mosse_tue"]


def abbandona():
    t = S["tavola"]
    if t is None or _finita(t.gs.board()):
        return {"ok": False, "stato": stato() if t is not None else {"attiva": False}}
    S["abbandonata"] = True
    S["messaggio"] = None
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
    """Take back up to the user's previous turn. The moves taken back are gone:
    the game stays one line, as a game against the computer on the sites (the
    desktop's undo keeps them in the tree as a variation)."""
    t = S["tavola"]
    if t is None:
        return {"ok": False, "stato": {"attiva": False}}
    if S["abbandonata"] or not stato()["mosse_tue"]:        # nothing of the user's to take back
        return {"ok": False, "stato": stato()}
    t.gs.undoMove()
    while t.gs.moveLog and _computer_muove():
        t.gs.undoMove()
    t.gs.truncateAfterCurrent()
    t.s.refresh()
    S["messaggio"] = None
    return {"ok": True, "stato": stato()}


def pgn():
    t = S["tavola"]
    r = _risultato_pgn(t.gs.board())
    if r is not None:
        t.gs.getPgn().headers["Result"] = r
    if S["abbandonata"]:
        t.gs.getPgn().headers["Termination"] = "You resigned"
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
    "abbandona": abbandona,
    "in_corso": in_corso,
    "pgn": pgn,
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
