"""Endgame training (modes/endgames.py).

The desktop judges with the Syzygy files on disk (syzygy_helper), the page with
the Lichess tablebase service: one request per position gives WDL and DTZ of the
position and of every position one move away, which is all that the desktop's
judge (_judge_user_move), its opponent (best_tb_move) and its hint read. So the
service's answers go into a table with the interface of python-chess's
Tablebase, syzygy_helper hands that table out, and the desktop's functions run
unchanged. Out of the tablebase (more than 7 pieces, or no answer) the desktop
falls back to the engine: same rule here (2 s evaluations, drop over BLUNDER_CP),
with the page's engine.

The web differs from the desktop in one rule (Nino, 28/12/2026): a move that
keeps the win but is not the fastest is accepted, with a note ("Wins, but Qc6
was faster"); wrong is only a move that throws away the win or the draw (if
slow play runs into the 50-move rule, the win slips away and that move is
wrong). The page also says the goal of the position (from the tablebase: win,
hold the draw), whether it was reached, and the verdicts in plain words.
"""
import os
import random
import re

import chess
import chess.polyglot

import modes.endgames as EG
import syzygy_helper as SH

import archivio
import motore_web
import rete
from tavola import Tavola, linea
from GameState import GameState
from modes.board_session import ModePolicy

CATEGORIA = {"win": 2, "maybe-win": 1, "cursed-win": 1, "draw": 0,
             "blessed-loss": -1, "maybe-loss": -1, "loss": -2}


def _chiave(board):
    # the tablebase ignores the move counters
    return " ".join(board.fen().split()[:4])


class TabellaWeb:
    """The service's answers with the probe interface of chess.syzygy.Tablebase:
    a position not (yet) asked raises KeyError, as a missing table would."""

    def __init__(self):
        self.valori = {}        # key -> (wdl, dtz)
        self.chieste = set()
        self.irraggiungibile = False   # the last request found no service

    def _metti(self, chiave, dati):
        wdl = CATEGORIA.get(dati.get("category"))
        if wdl is not None:
            self.valori[chiave] = (wdl, dati.get("dtz"))

    async def prepara(self, board):
        """Ask the service for `board` and the positions one move away."""
        if not SH.is_in_tb_range(board) or board.is_game_over():
            return
        k = _chiave(board)
        if k in self.chieste:
            return
        r = await rete.tablebase(board.fen())
        self.irraggiungibile = r is None
        if r is None:
            return
        self.chieste.add(k)
        self._metti(k, r)
        for m in r.get("moves", []):
            try:
                mv = chess.Move.from_uci(m["uci"])
            except (KeyError, ValueError):
                continue
            nb = board.copy(stack=False)
            nb.push(mv)
            self._metti(_chiave(nb), m)

    def probe_wdl(self, board):
        return self.valori[_chiave(board)][0]

    def probe_dtz(self, board):
        dtz = self.valori[_chiave(board)][1]
        if dtz is None:
            raise KeyError("dtz")
        return dtz

    def close(self):
        pass


TABELLA = TabellaWeb()
# syzygy_helper hands out the page's table instead of opening files on disk
SH.open_tablebase = lambda: TABELLA

S = {"tavola": None, "nome": "", "partite": [], "mazzo": [], "partita": None, "lb": None,
     "umano": True, "indice": 0, "messaggio": None, "finita": False, "titolo": "",
     "obiettivo": None, "errori": 0, "fatte": 0, "riuscite": 0, "sbagliate": 0}


def _wdl(b):
    try:
        return TABELLA.probe_wdl(b) if SH.is_in_tb_range(b) else None
    except KeyError:
        return None


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    b = t.gs.board()
    wdl = _wdl(b)
    return t.stato(attiva=True, modo="finali", file=S["nome"], titolo=S["titolo"],
                   numero=S["indice"], totale=len(S["partite"]), finita=S["finita"],
                   umano=_tocca_a_me(), pezzi=SH.count_pieces(b), wdl=wdl,
                   colore="w" if S["umano"] else "b",
                   tocca="White" if S["umano"] else "Black", obiettivo=S["obiettivo"],
                   senza_rete=SH.is_in_tb_range(b) and wdl is None and TABELLA.irraggiungibile,
                   linea=linea(t.gs), base=f"endgames_{S['nome']}",
                   fatte=S["fatte"], riuscite=S["riuscite"], sbagliate=S["sbagliate"])


def _titolo(partita, numero):
    """The name of the position: White - Black, otherwise Event or Site."""
    h = partita.headers
    utile = lambda v: v and v.strip() not in ("?", "", "Endgame study")
    bianco, nero = h.get("White", ""), h.get("Black", "")
    if utile(bianco) or utile(nero):
        return " - ".join(v for v in (bianco, nero) if utile(v))
    for k in ("Event", "Site"):
        if utile(h.get(k, "")):
            return h[k]
    return f"Position {numero}"


def _perche(why, board):
    """The verdict of the judge in plain words."""
    nomi = {2: "win", 1: "win", 0: "draw", -1: "loss", -2: "loss"}
    m = re.match(r"WDL drop ([+-]\d)->([+-]\d)", why or "")
    if m:
        prima, dopo = int(m.group(1)), int(m.group(2))
        if prima == 2 and dopo == 1:
            return "the win slips away: the 50-move rule saves the defender"
        return f"it turns the {nomi[prima]} into a {nomi[dopo]}"
    if (why or "").startswith("stalemate"):
        return "stalemate, a draw"
    if (why or "").startswith("insufficient material"):
        return "not enough material left, a draw"
    if (why or "").startswith("draw"):
        return "it allows a draw"
    m = re.match(r"Eng (-?\d+)cp -> (-?\d+)cp", why or "")
    if m:
        return (f"the engine's evaluation drops from {int(m.group(1)) / 100:+.1f} "
                f"to {int(m.group(2)) / 100:+.1f}")
    return "not the right move"


def _tocca_a_me():
    t = S["tavola"]
    return t is not None and not S["finita"] and t.gs.board().turn == S["umano"]


async def inizia(nome):
    nome = (nome or "").strip()
    if nome.lower().endswith(".pgn"):
        nome = nome[:-4]
    partite = EG._load_games(os.path.join(EG.ENDGAMES_FOLDER, nome + ".pgn"))
    if not partite:
        S["tavola"] = None
        return {"ok": False, "messaggio": f"{nome or 'The file'} has no positions"}
    mazzo = list(partite)
    random.shuffle(mazzo)
    S.update(nome=nome, partite=partite, mazzo=mazzo, lb=EG._get_or_create_endgame_base(nome),
             fatte=0, riuscite=0, sbagliate=0)
    return await prossima()


async def prossima():
    """Next position: drawn without replacement, then the deck starts over."""
    for _ in range(len(S["partite"]) + 1):
        if not S["mazzo"]:
            S["mazzo"] = list(S["partite"])
            random.shuffle(S["mazzo"])
        partita = S["mazzo"].pop()
        gs = GameState()
        gs.setPgn(partita)
        if not gs.node.board().is_game_over():
            break
    else:
        return {"ok": False, "messaggio": "Every position of the file is already over"}
    b = gs.node.board()
    indice = len(S["partite"]) - len(S["mazzo"])
    t = Tavola(ModePolicy(), gs=gs)
    t.s.white_up = not b.turn
    S.update(tavola=t, partita=partita, umano=b.turn, finita=False, messaggio=None,
             titolo=_titolo(partita, indice), indice=indice, errori=0)
    await TABELLA.prepara(b)
    wdl = _wdl(b)
    S["obiettivo"] = None if wdl is None else ("win" if wdl == 2 else "lose" if wdl == -2 else "draw")
    return {"ok": True, "stato": stato()}


async def _giudica(board, move):
    """(ok, why) as endgames._judge_user_move, with the page's tablebase and engine."""
    await TABELLA.prepara(board)
    if SH.probe_wdl(board) is not None:
        return EG._judge_user_move(board, move)
    turno = board.turn
    prima = EG._format_score_cp((await motore_web.valuta(board, EG.ENGINE_JUDGE_TIME))["score"], turno)
    nb = board.copy(stack=False)
    nb.push(move)
    if nb.is_checkmate():
        return True, "checkmate"
    if nb.is_game_over():
        # a draw at once: the engine has no move to search there, so it is
        # judged by the evaluation before (a draw is 0)
        return (prima is None or prima - EG.BLUNDER_CP <= 0), f"draw (Eng {prima}cp before)"
    dopo_avv = EG._format_score_cp((await motore_web.valuta(nb, EG.ENGINE_JUDGE_TIME))["score"], not turno)
    if prima is None or dopo_avv is None:
        return True, "Engine unavailable -- unjudged"
    dopo = -dopo_avv
    calo = prima - dopo
    return calo <= EG.BLUNDER_CP, f"Eng {prima}cp -> {dopo}cp (drop {calo})"


async def _migliore(board, tempo=EG.ENGINE_REPLY_TIME):
    """endgames._best_move_for_position: tablebase-optimal, otherwise the engine."""
    await TABELLA.prepara(board)
    mv = SH.best_tb_move(board)
    if mv is not None:
        return mv
    return await motore_web.mossa(board, time=tempo)


async def _registra(board, giocata, ok):
    """endgames._log_user_move_to_base, with the correct move found by the page."""
    lb = S["lb"]
    if lb is None:
        return
    z = chess.polyglot.zobrist_hash(board)
    if not ok:
        giusta = await _migliore(board)
        if giusta is not None:
            lb.updatePosition(giocata, giusta.uci(), S["partita"], board, severity=EG.TB_ERROR_SEVERITY)
            lb.save()
    elif z in lb.positions:
        lb.updatePosition(giocata, lb.positions[z].ok, S["partita"], board)
        lb.save()
    archivio.salva()


def _esito(risultato, obiettivo):
    """(message, goal reached) at the end of the game."""
    if risultato == "1/2-1/2":
        fatto = "draw"
    elif (risultato == "1-0") == bool(S["umano"]):
        fatto = "win"
    else:
        fatto = "loss"
    parola = {"win": "Won", "draw": "Drawn", "loss": "Lost"}[fatto]
    if obiettivo == "win":
        return (f"{parola}: goal reached", True) if fatto == "win" else (f"{parola}: the goal was to win", False)
    if obiettivo == "draw":
        if fatto == "win":
            return "Won: even better than the draw", True
        return (f"{parola}: goal reached", True) if fatto == "draw" else (f"{parola}: the goal was to hold the draw", False)
    return parola, fatto != "loss"


def _fine_partita():
    b = S["tavola"].gs.board()
    if b.is_game_over(claim_draw=True):
        S["finita"] = True
        S["messaggio"], riuscita = _esito(b.result(claim_draw=True), S["obiettivo"])
        S["fatte"] += 1
        S["riuscite"] += riuscita
        return True
    return False


async def mossa(da, a, pezzo=None):
    t = S["tavola"]
    if t is None or not _tocca_a_me():
        return {"ok": False, "stato": stato()}
    m = t.scegli(da, a, pezzo)
    if m is None:
        return {"ok": False, "stato": stato()}
    board = t.gs.node.board()
    ok, why = await _giudica(board, m.move)
    nota = None
    if not ok and (why or "").startswith("not optimal"):
        # it keeps the win: accepted on the page, with the faster move
        ok = True
        veloce = SH.best_tb_move(board)
        nota = f"Wins, but {board.san(veloce)} was faster" if veloce is not None else "Wins, but slower"
    await _registra(board, m.move.uci(), ok)
    if not ok:
        S["errori"] += 1
        S["sbagliate"] += 1
        perche = _perche(why, board)
        if S["errori"] == 1:
            S["messaggio"] = f"Wrong move: {perche}. Saved in endgames_{S['nome']}, to review in Solve positions"
        else:
            S["messaggio"] = f"Wrong move: {perche}"
        return {"ok": True, "esito": "sbagliata", "stato": stato()}
    S["messaggio"] = nota
    t.gs.makeChessMove(m.move)
    t.s.refresh()
    _fine_partita()
    return {"ok": True, "esito": "giusta", "stato": stato()}


async def risposta():
    """The opponent's move: tablebase-optimal if possible, otherwise the engine."""
    t = S["tavola"]
    if t is None or S["finita"] or _tocca_a_me():
        return {"ok": True, "stato": stato()}
    b = t.gs.node.board()
    mv = await _migliore(b)
    if mv is None:
        S["finita"] = True
        S["messaggio"] = "No answer from the opponent: neither the tablebase nor the engine replied"
        return {"ok": True, "stato": stato()}
    t.gs.makeChessMove(mv)
    t.s.refresh()
    if not _fine_partita():
        await TABELLA.prepara(t.gs.node.board())
    return {"ok": True, "stato": stato()}


async def suggerimento():
    t = S["tavola"]
    if t is None or not _tocca_a_me():
        return {"ok": False, "stato": stato()}
    b = t.gs.node.board()
    mv = await _migliore(b)
    S["messaggio"] = f"Hint: {b.san(mv)}" if mv is not None else "No hint available"
    return {"ok": True, "stato": stato()}


def esci():
    S["tavola"] = None
    return {"ok": True}


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "inizia": inizia,
    "prossima": prossima,
    "bersagli": lambda da: S["tavola"].bersagli(da) if _tocca_a_me() else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "risposta": risposta,
    "suggerimento": suggerimento,
    "pgn": lambda: S["tavola"].gs.to_PgnString() if S["tavola"] is not None else "",
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
