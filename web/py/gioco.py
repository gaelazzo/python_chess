"""Play against the computer (modes/play_game.py with a CPU side).

As on the desktop: the user's colour (White, Black or random), the engine's
strength (ELO, or ELO MAX for full strength), and optionally an opening of
openings/ that the engine follows (guide_book: a random booked reply, with the
occasional deviation) until it runs out. The engine plays as
UCIEngines.bestMove: the reference book first when "engine uses book" is set,
then 0.1 s of search with UCI_Elo. The finished game can be moved to the
analysis board.

During the game, as on the desktop: the coach on the move shown (C), the game
saved into a file of pgn/ (S), and the moves looked at again (Home, End, the
arrows, a click on a move). While an earlier position is shown the game waits:
End goes back to it, "Play from here" drops the moves after the position shown
and the game goes on from there (the desktop makes it a variation; here the
game stays one line, as for Take back).
"""
import os
import random

import chess

import book
import guide_book
import pgngamelist
from config import config
from modes.board_session import AnalysisPolicy

import archivio
import motore_web
from tavola import Tavola

S = {"tavola": None, "colore": "w", "elo": 2000, "indice": {}, "apertura": None, "messaggio": None, "abbandonata": False}


def _ultima():
    """The board at the end of the game, whatever position is shown."""
    return S["tavola"].gs.pgn.end().board()


def _alla_fine():
    """The position shown is the last one of the game."""
    return not S["tavola"].gs.getNextMoves()


def _finita(b):
    return S["abbandonata"] or b.is_game_over(claim_draw=True)


def _turno_del_computer(b):
    return ("w" if b.turn else "b") != S["colore"]


def _computer_muove():
    b = _ultima()
    return _alla_fine() and not _finita(b) and _turno_del_computer(b)


def _tocca_a_te():
    return _alla_fine() and not _finita(_ultima()) and not _turno_del_computer(_ultima())


def _risultato_pgn(b):
    """1-0, 0-1 or 1/2-1/2 once the game is over (a resignation is a loss), else None."""
    if S["abbandonata"]:
        return "0-1" if S["colore"] == "w" else "1-0"
    if b.is_game_over(claim_draw=True):
        return b.result(claim_draw=True)
    return None


def _mosse_tue():
    n = sum(1 for _ in S["tavola"].gs.pgn.mainline_moves())
    primo_bianco = S["tavola"].gs.pgn.board().turn == chess.WHITE
    return any(((i % 2 == 0) == primo_bianco) == (S["colore"] == "w") for i in range(n))


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    b = _ultima()
    fine = _alla_fine()
    t.messaggio = S["messaggio"] if fine else \
        "Looking back at the game: End goes back to it, Play from here goes on from this position"
    risultato = None
    r = _risultato_pgn(b)
    if S["abbandonata"]:
        risultato = "You resigned: the computer wins"
    elif r == "1/2-1/2":
        risultato = "Draw"
    elif r is not None:
        risultato = "You win" if (r == "1-0") == (S["colore"] == "w") else "The computer wins"
    return t.stato(attiva=True, modo="gioco", colore=S["colore"], elo=S["elo"], apertura=S["apertura"],
                   umano=_tocca_a_te(), risultato=risultato,
                   finita=_finita(b), abbandonata=S["abbandonata"], alla_fine=fine,
                   mosse_tue=_mosse_tue())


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
    if t is None or _finita(_ultima()):
        return False
    return _mosse_tue()


def abbandona():
    t = S["tavola"]
    if t is None or _finita(_ultima()):
        return {"ok": False, "stato": stato() if t is not None else {"attiva": False}}
    t.fine()
    S["abbandonata"] = True
    S["messaggio"] = None
    return {"ok": True, "stato": stato()}


async def risposta():
    """The computer's move, if it is its turn."""
    t = S["tavola"]
    if t is None or not _computer_muove():
        return {"ok": True, "stato": stato() if t is not None else {"attiva": False}}
    b = t.gs.board()
    uci = guide_book.book_move(S["indice"], b)
    m = chess.Move.from_uci(uci) if uci is not None else None
    if m is None and config.engine_usebook and book.book is not None:
        voci = book.getMovesFromBook(b)
        if voci:
            m = voci[0].move
    if m is None:
        m = await motore_web.mossa(b, time=0.1, elo=S["elo"])
    if m is not None and _computer_muove():      # the user may have gone back meanwhile
        t.gs.makeChessMove(m)
        t.s.refresh()
    S["messaggio"] = None
    return {"ok": True, "stato": stato()}


def mossa(da, a, pezzo=None):
    t = S["tavola"]
    if t is None or not _tocca_a_te():
        return {"ok": False, "stato": stato() if t is not None else {"attiva": False}}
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
    if S["abbandonata"] or not _mosse_tue():        # nothing of the user's to take back
        return {"ok": False, "stato": stato()}
    t.fine()
    t.gs.undoMove()
    while t.gs.moveLog and _turno_del_computer(t.gs.board()):
        t.gs.undoMove()
    t.gs.truncateAfterCurrent()
    t.s.refresh()
    S["messaggio"] = None
    return {"ok": True, "stato": stato()}


def da_qui():
    """Play from the position shown: the moves after it are dropped."""
    t = S["tavola"]
    if t is None or _alla_fine():
        return {"ok": False, "stato": stato() if t is not None else {"attiva": False}}
    t.gs.truncateAfterCurrent()
    t.s.refresh()
    S.update(abbandonata=False, messaggio=None)
    return {"ok": True, "stato": stato()}


def _vista(fn):
    """A move of the view (Home, End, the arrows, a click on a move): the game waits."""
    def azione(*argomenti):
        t = S["tavola"]
        if t is None:
            return {"ok": False, "stato": {"attiva": False}}
        fn(t, *argomenti)
        return {"ok": True, "stato": stato()}
    return azione


async def coach():
    """C: the coach on the move that reached the position shown, as in Analysis."""
    import analisi
    t = S["tavola"]
    if t is None:
        return {"ok": False, "titolo": "Coach", "testo": "No game yet."}
    return await analisi.coach(t.gs.node)


def pgn():
    t = S["tavola"]
    g = t.gs.getPgn()
    r = _risultato_pgn(_ultima())
    if r is not None:
        g.headers["Result"] = r
    if S["abbandonata"]:
        g.headers["Termination"] = "You resigned"
    return t.gs.to_PgnString()


def salva(nome):
    """S: the game, as it is now, added to a PGN file of the folder pgn."""
    t = S["tavola"]
    nome = os.path.basename((nome or "").strip())
    if nome.lower().endswith(".pgn"):
        nome = nome[:-4]
    if t is None:
        return {"ok": False, "messaggio": "No game to save"}
    if not nome:
        return {"ok": False, "messaggio": "Give the file a name"}
    pgn()                                           # the result and the resignation into the headers
    g = t.gs.getPgn()
    if g.headers.get("Date", "????.??.??") == "????.??.??":
        import datetime
        g.headers["Date"] = datetime.date.today().strftime("%Y.%m.%d")
    indice = pgngamelist.append_game(t.gs, nome, folder=os.path.join(archivio.RADICE, "pgn"))
    archivio.salva()
    return {"ok": True, "messaggio": f"Saved as game #{indice + 1} of {nome}.pgn"}


def esci():
    S["tavola"] = None
    return {"ok": True}


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "inizia": inizia,
    "risposta": risposta,
    "bersagli": lambda da: S["tavola"].bersagli(da) if S["tavola"] is not None and _tocca_a_te() else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "indietro": indietro,
    "abbandona": abbandona,
    "in_corso": in_corso,
    "pgn": pgn,
    "salva": salva,
    "coach": coach,
    "da_qui": da_qui,
    "inizio": _vista(lambda t: t.inizio()),
    "fine": _vista(lambda t: t.fine()),
    "guarda_indietro": _vista(lambda t: t.indietro()),
    "avanti": _vista(lambda t: t.avanti()),
    "vai": _vista(lambda t, i: t.vai(int(i))),
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
