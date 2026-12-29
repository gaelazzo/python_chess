"""Solve positions (modes/replay.py): review the positions of a learning base.

Same session as the desktop: at most config.maxErrorsToConsider positions in
play; each round either a fresh position from the base or one of the missed
ones, chosen at random; a missed position leaves the session after
config.correctsToSolve consecutive correct answers; the base's own stats (and
the "Learned" retirement) are recorded by analyzer.updateInfoStats on each
answer. After a correct answer the engine shows "Num moves to show" half-moves.

The web differs from the desktop in two things (Nino, 28/12/2026): Solution
counts as a miss (once per round: the position goes back into review, and the
base records a wrong attempt), and a move played after it is not recorded as
right; the ECO filter takes the start of a code ("C2" finds C20-C29).
"""
import random
from datetime import datetime

import chess
import chess.pgn

import analyzer as AN
from config import config
from GameState import GameState
from LearningBase import learningBases
from modes.board_session import TacticsDrillPolicy

import archivio
import motore_web
from tavola import Tavola

S = {
    "tavola": None, "lb": None, "ll": [], "errori": [], "conteggi": [], "pos": None,
    "nuova": True, "indice": 0, "fase": "fine", "da_mostrare": 0, "intro": [],
    "intro_animata": False, "num_mosse": 0, "intestazione": "", "messaggio": None,
    "risolte": 0, "sbagliate": 0, "nome": "", "imparate": 0,
    "svelata": False, "mancata": False,
}


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    return t.stato(
        attiva=True, modo="posizioni", fase=S["fase"], base=S["nome"],
        intestazione=S["intestazione"], restanti=len(S["ll"]), in_ripasso=len(S["errori"]),
        risolte=S["risolte"], sbagliate=S["sbagliate"], imparate=S["imparate"],
        introduzione=len(S["intro"]), svelata=S["svelata"],
        tocca="White" if t.gs.board().turn == chess.WHITE else "Black",
        umano=S["fase"] == "risolvi",
    )


def posizioni(lb, eco=None, ordine="random"):
    """The positions to review: not learned, with an ECO that starts with `eco`."""
    eco = (eco or "").strip().upper()
    tutte = AN.getPositions(lb, {"eco": None, "color": None}, order=ordine)
    return [p for p in tutte if (p.eco or "").upper().startswith(eco)] if eco else tutte


def perche_nessuna(base, lb, eco):
    """Why there is nothing to review, in words."""
    eco = (eco or "").strip().upper()
    if not lb.positions:
        return f"{base} has no positions yet"
    if eco and not any((p.eco or "").upper().startswith(eco) for p in lb.positions.values()):
        return f"No positions with ECO {eco} in {base}"
    return f"Every position of {base}{' with ECO ' + eco if eco else ''} is learned"


def inizia(base, eco=None, ordine="random", introduzione="skip", num_mosse=0):
    if base not in learningBases:
        return {"ok": False, "messaggio": "Choose a learning base"}
    lb = learningBases[base]
    S.update(lb=lb, nome=base, ll=posizioni(lb, eco, ordine), errori=[], conteggi=[],
             num_mosse=int(num_mosse or 0), intro_animata=(introduzione == "replay"),
             risolte=0, sbagliate=0, imparate=0)
    if not S["ll"]:
        S.update(tavola=None, fase="fine")
        return {"ok": False, "messaggio": perche_nessuna(base, lb, eco)}
    return prossima()


def _giudica(s):
    """The judge of the move: after Solution the base records nothing."""
    if S["svelata"]:
        return s.gs.moveLog[-1].uci == S["pos"].ok
    return AN.updateInfoStats(s.gs.node.board(), S["lb"])


def _in_ripasso():
    """The position of this round goes (back) into review."""
    if S["nuova"]:
        S["indice"] = len(S["errori"])
        S["errori"].append(S["pos"])
        S["conteggi"].append(config.correctsToSolve or 3)
        S["nuova"] = False
    else:
        S["conteggi"][S["indice"]] = config.correctsToSolve or 3


def prossima():
    """Next round: as solvePositionsFromBase picks it."""
    if not S["ll"] and not S["errori"]:
        S["fase"] = "fine"
        imparate = f", {S['imparate']} learned" if S["imparate"] else ""
        S["messaggio"] = (f"Session complete: every position has been reviewed. "
                          f"{S['risolte']} right, {S['sbagliate']} wrong{imparate}.")
        return {"ok": True, "stato": stato()}
    S.update(svelata=False, mancata=False)
    massimo = config.maxErrorsToConsider or 10
    k = random.randint(0, massimo - 1)
    if k >= len(S["errori"]) and S["ll"]:
        pos = S["ll"].pop()
        S["nuova"] = True
    else:
        if k >= len(S["errori"]):
            k = len(S["errori"]) - 1
        pos = S["errori"][k]
        S["nuova"] = False
    S["indice"] = k
    S["pos"] = pos

    parti = []
    for label, value in (("White", pos.white), ("Black", pos.black), ("ECO", pos.eco)):
        if value and value != "?":
            parti.append(f"{label}: {value}")
    if pos.gamedate is not None:
        parti.append(f"Date: {pos.gamedate.strftime('%d-%m-%Y')}")
    if pos.ok != pos.move:
        parti.append("mistake was " + pos.move)
    S["intestazione"] = "   ".join(parti)

    # The final position is always pos.fen; the moves are replayed when they
    # lead there from the start (history, Replay lead-in), otherwise the
    # position is set up directly (endgame studies, custom FEN).
    mosse = pos.moves.split() if pos.moves else []
    try:
        prova = chess.Board()
        for u in mosse:
            m = chess.Move.from_uci(u)
            if not prova.is_pseudo_legal(m):
                raise ValueError(u)
            prova.push(m)
        rigiocabile = (prova.fen().split()[0] == pos.fen.split()[0]
                       and prova.turn == chess.Board(pos.fen).turn)
    except (ValueError, AssertionError):
        rigiocabile = False
    gs = GameState()
    if not rigiocabile:
        seme = chess.pgn.Game()
        seme.headers["FEN"] = pos.fen
        seme.headers["SetUp"] = "1"
        gs.setPgn(seme)
        mosse = []
    bianco = pos.fen.split()[1] == "w"
    t = Tavola(TacticsDrillPolicy(judge=_giudica, user_white=bianco), gs=gs)
    t.s.white_up = not bianco
    S["tavola"] = t
    S["messaggio"] = None
    if S["intro_animata"]:
        S["intro"] = list(mosse)
        S["fase"] = "introduzione" if mosse else "risolvi"
    else:
        for u in mosse:
            gs.makeChessMove(chess.Move.from_uci(u))
        t.dopo_salto()
        S["intro"] = []
        S["fase"] = "risolvi"
    t.s.white_up = not bianco
    return {"ok": True, "stato": stato()}


def passo_introduzione():
    """Replay lead-in: one more move of the original game."""
    t = S["tavola"]
    if S["fase"] == "introduzione" and S["intro"]:
        t.gs.makeChessMove(chess.Move.from_uci(S["intro"].pop(0)))
        t.s.refresh()
        if not S["intro"]:
            S["fase"] = "risolvi"
    return {"ok": True, "stato": stato()}


def mossa(da, a, pezzo=None):
    t = S["tavola"]
    if t is None or S["fase"] != "risolvi":
        return {"ok": False, "stato": stato()}
    fatta = t.gioca(da, a, pezzo)
    if fatta is None:
        return {"ok": False, "stato": stato()}
    archivio.salva()
    pol = t.s.policy
    if not pol.last_wrong:
        if S["svelata"]:
            msg = "Right, but after the solution: the position comes back"
        else:
            msg = "Right"
            S["risolte"] += 1
            if S["pos"].skip:
                S["imparate"] += 1
                msg = "Right: position learned, it retires"
            if not S["nuova"]:
                k = S["indice"]
                S["conteggi"][k] -= 1
                if S["conteggi"][k] == 0:
                    del S["conteggi"][k]
                    del S["errori"][k]
                    if not S["pos"].skip:
                        msg = "Right: position solved for this session"
        S["messaggio"] = msg
        S["da_mostrare"] = S["num_mosse"]
        S["fase"] = "continua"
        return {"ok": True, "esito": "giusta", "stato": stato()}
    S["messaggio"] = "Not the right move: try again"
    if not S["mancata"]:
        S["sbagliate"] += 1
        S["mancata"] = True
    _in_ripasso()
    return {"ok": True, "esito": "sbagliata", "stato": stato()}


def ritira():
    """Take the wrong move back (after it has been shown for a moment)."""
    t = S["tavola"]
    if t is not None and t.s.policy.last_wrong:
        t.gs.undoMove()
        t.s.refresh()
        t.s.policy.last_wrong = False
    return {"ok": True, "stato": stato()}


async def continua():
    """One half-move of the continuation after a correct answer (engine, 1 s)."""
    t = S["tavola"]
    if S["fase"] == "continua" and S["da_mostrare"] > 0:
        m = await motore_web.mossa(t.gs.board(), time=1.0)
        if m is None:
            S["da_mostrare"] = 0
        else:
            t.gs.makeChessMove(m)
            t.s.refresh()
            S["da_mostrare"] -= 1
    return {"ok": True, "altre": S["da_mostrare"], "stato": stato()}


def altre_mosse():
    """+ : two more half-moves of the continuation."""
    if S["fase"] == "continua":
        S["da_mostrare"] += 2
    return {"ok": True, "altre": S["da_mostrare"], "stato": stato()}


def soluzione():
    pos = S["pos"]
    if pos is None or S["fase"] != "risolvi":
        return {"ok": False, "stato": stato()}
    try:
        b = chess.Board(pos.fen)
        san = b.san(chess.Move.from_uci(pos.ok))
    except Exception:
        san = pos.ok
    if not S["mancata"]:                   # a miss, once per round, also in the base
        S["sbagliate"] += 1
        S["mancata"] = True
        S["lb"].updatePositionStats(pos, "0000", datetime.now().date())
        S["lb"].save()
        archivio.salva()
    S["svelata"] = True
    _in_ripasso()
    S["messaggio"] = f"Solution: {san}. Play it: the position comes back later"
    return {"ok": True, "stato": stato()}


def pgn():
    """Shift+P: the game of the position (pos.to_PgnString, as the desktop); a
    position set up from its FEN gives the board's own PGN, with the FEN."""
    t, pos = S["tavola"], S["pos"]
    if t is None or pos is None:
        return ""
    if t.gs.getPgn().headers.get("FEN"):
        return t.gs.to_PgnString()
    return pos.to_PgnString()


def esci():
    S.update(tavola=None, fase="fine")
    return {"ok": True}


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "inizia": inizia,
    "prossima": prossima,
    "passo_introduzione": passo_introduzione,
    "bersagli": lambda da: S["tavola"].bersagli(da) if S["tavola"] is not None and S["fase"] == "risolvi" else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "ritira": ritira,
    "continua": continua,
    "altre_mosse": altre_mosse,
    "soluzione": soluzione,
    "pgn": pgn,
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
