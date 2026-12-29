"""Study openings (modes/openings.py): play your repertoire against the PGN.

A random game of the chosen file in openings/; the user must always play the
main line, the computer answers with one of the stored variations (weighted by
the lines below them, GameState.makeNextMove). Skip lead-in: start at a user
turn chosen uniformly along the line; Replay: from the first move. A wrong move
goes into the base openings_<file> (the desktop's _log_user_move_to_base); after
3 wrong tries the hint shows the square of the piece to move. When the line is
solved, "Num moves to show" half-moves are played: along the line, then by the
engine past the end of the book.

The page also shows the moves of the line, says whether the continuation is
still the stored line or the engine, and counts the lines of the session (done,
right at the first try, wrong moves).
"""
import os
import random

import chess

import pgngamelist
from GameState import GameState
from modes.board_session import ModePolicy
import modes.openings as OP

import archivio
import motore_web
from tavola import Tavola, linea

S = {"tavola": None, "nome": "", "colore": "w", "lista": None, "lb": None, "partita": None,
     "salta": True, "num_mosse": 4, "continua": 0, "in_continua": False, "errori": 0,
     "fine": False, "messaggio": None,
     "linee": 0, "al_primo": 0, "sbagliate": 0, "errata": False, "contata": False}


def colore_del_file(nome):
    """'w', 'b' or None, as the desktop detects it from the variations."""
    if not nome:
        return None
    return OP.detect_user_color_from_pgn(os.path.join(OP.OPENINGS_FOLDER, nome + ".pgn"))


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    gs = t.gs
    return t.stato(attiva=True, modo="aperture", file=S["nome"], colore=S["colore"],
                   umano=_tocca_a_me(), finita=S["fine"], in_continua=S["in_continua"],
                   tocca="White" if gs.board().turn == chess.WHITE else "Black",
                   linea=linea(gs), altre=S["continua"],
                   fuori_libro=S["in_continua"] and gs.getNextMainMove() is None,
                   base=f"openings_{S['nome']}", linee=S["linee"], al_primo=S["al_primo"],
                   sbagliate=S["sbagliate"])


def _finita():
    """The line is over: counted once, also when it is taken back and played again."""
    S["fine"] = True
    if not S["contata"]:
        S["contata"] = True
        S["linee"] += 1
        if not S["errata"]:
            S["al_primo"] += 1
    S["messaggio"] = "Line complete"


def _tocca_a_me():
    t = S["tavola"]
    return t is not None and not S["fine"] and not S["in_continua"] and t.gs.colorToMove() == S["colore"]


def inizia(nome, colore=None, salta=True, num_mosse=4):
    nome = (nome or "").strip()
    if nome.lower().endswith(".pgn"):
        nome = nome[:-4]
    lista = pgngamelist.PgnGameList(nome, folder=OP.OPENINGS_FOLDER)
    if lista.isEmpty():
        S["tavola"] = None
        return {"ok": False, "messaggio": f"{nome or 'The repertoire'} has no games"}
    avviso = None
    if not colore:
        colore = colore_del_file(nome)
        if colore is None:
            colore = "w"
            avviso = "The file does not say which colour you play: you play White (change it in You play)"
    S.update(nome=nome, colore=colore, lista=lista, lb=OP._get_or_create_opening_base(nome),
             salta=bool(salta), num_mosse=int(num_mosse or 0), linee=0, al_primo=0, sbagliate=0)
    r = prossima()
    if avviso:
        S["messaggio"] = avviso
        r["stato"] = stato()
    return r


def prossima():
    gs = GameState()
    partita = S["lista"].chooseRandomGame()
    gs.setPgn(partita)
    S["partita"] = partita
    if S["salta"]:
        # = the Skip lead-in of playOpeningLine: uniform among the user turns
        bianco = gs.node.board().turn
        turni = 0
        nodo = gs.node
        while True:
            nxt = nodo.next()
            if nxt is None:
                break
            if ("w" if bianco else "b") == S["colore"]:
                turni += 1
            bianco = not bianco
            nodo = nxt
        obiettivo = random.randint(1, turni) if turni > 0 else 0
        visti = 0
        altre = True
        while altre:
            if gs.colorToMove() == S["colore"]:
                avanzata = gs.doNextMainMove()
                if avanzata:
                    visti += 1
                    if visti >= obiettivo:
                        break
                altre = avanzata
            else:
                altre = gs.makeNextMove() is not None
        gs.undoMove()
    t = Tavola(ModePolicy(), gs=gs)
    t.s.white_up = S["colore"] == "b"
    S.update(tavola=t, continua=0, in_continua=False, errori=0, fine=False, messaggio=None, errata=False,
             contata=False)
    _risposte()
    return {"ok": True, "stato": stato()}


def _risposte():
    """The computer's moves along the stored line, until it is the user's turn."""
    gs = S["tavola"].gs
    while not S["in_continua"] and gs.colorToMove() != S["colore"] and gs.getNextMainMove() is not None:
        gs.makeNextMove()
    if not S["in_continua"] and gs.getNextMainMove() is None and len(gs.moveLog) > 0:
        # Replay: the whole line has been played, the continuation begins
        S["in_continua"] = True
        S["continua"] = S["num_mosse"]
    S["tavola"].s.refresh()
    if S["in_continua"] and S["continua"] == 0:
        _finita()


def mossa(da, a, pezzo=None):
    t = S["tavola"]
    if t is None or not _tocca_a_me():
        return {"ok": False, "stato": stato()}
    m = t.scegli(da, a, pezzo)
    if m is None:
        return {"ok": False, "stato": stato()}
    gs = t.gs
    prima = gs.node.board()
    giusta = gs.getNextMainMove()
    giusta_uci = giusta.uci() if giusta else None
    if gs.checkNextMove(m.move):
        OP._log_user_move_to_base(S["lb"], S["partita"], prima, m.move.uci(), giusta_uci, ok=True)
        S["errori"] = 0
        S["messaggio"] = None
        gs.doNextMainMove()
        if S["salta"]:
            S["in_continua"] = True
            S["continua"] = S["num_mosse"]
        _risposte()
        archivio.salva()
        return {"ok": True, "esito": "giusta", "stato": stato()}
    OP._log_user_move_to_base(S["lb"], S["partita"], prima, m.move.uci(), giusta_uci, ok=False)
    archivio.salva()
    S["errori"] += 1
    S["sbagliate"] += 1
    S["errata"] = True
    if S["errori"] == 1:
        S["messaggio"] = f"Not the right move: saved in openings_{S['nome']}, to review in Solve positions"
    else:
        S["messaggio"] = "Not the right move: try again"
    suggerimento = None
    if S["errori"] >= 3 and giusta is not None:
        suggerimento = chess.square_name(giusta.from_square)
        S["messaggio"] = f"Not the right move. Hint: the piece on {suggerimento}"
    return {"ok": True, "esito": "sbagliata", "casella": suggerimento, "stato": stato()}


async def continua():
    """One half-move of the continuation: the stored line, then the engine (1 s)."""
    t = S["tavola"]
    if t is None or not S["in_continua"] or S["fine"]:
        return {"ok": True, "altre": 0, "stato": stato()}
    gs = t.gs
    if S["continua"] > 0:
        if gs.getNextMainMove() is not None:
            gs.makeNextMove()
            S["continua"] -= 1
        else:
            m = await motore_web.mossa(gs.board(), time=1.0)
            if m is None:
                S["continua"] = 0
            else:
                gs.makeChessMove(m)
                S["continua"] -= 1
        t.s.refresh()
    if S["continua"] == 0:
        _finita()
    return {"ok": True, "altre": S["continua"], "stato": stato()}


def suggerimento():
    t = S["tavola"]
    if t is None or not _tocca_a_me():
        return {"ok": False, "stato": stato()}
    m = t.gs.getNextMainMove()
    if m is not None:
        try:
            san = t.gs.node.board().san(m)
        except Exception:
            san = m.uci()
        S["messaggio"] = f"Hint: {san}"
    return {"ok": True, "stato": stato()}


def indietro():
    """Z or Left: take back to the user's previous turn, as the desktop's undo (one
    half-move, then the computer's answer is taken back too, so the user can play
    again). The line is counted once even when it is played again."""
    t = S["tavola"]
    if t is None or not t.gs.moveLog:
        return {"ok": False, "stato": stato()}
    t.gs.undoMove()
    while t.gs.moveLog and t.gs.colorToMove() != S["colore"]:
        t.gs.undoMove()
    S.update(fine=False, in_continua=False, continua=0, errori=0, messaggio=None)
    _risposte()                     # back at the start with the computer to move: it plays again
    return {"ok": True, "stato": stato()}


def pgn():
    """Shift+P: the game of the repertoire being studied."""
    t = S["tavola"]
    return t.gs.to_PgnString() if t is not None else ""


def esci():
    S["tavola"] = None
    return {"ok": True}


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "colore_del_file": colore_del_file,
    "inizia": inizia,
    "prossima": prossima,
    "bersagli": lambda da: S["tavola"].bersagli(da) if _tocca_a_me() else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "continua": continua,
    "suggerimento": suggerimento,
    "indietro": indietro,
    "pgn": pgn,
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
