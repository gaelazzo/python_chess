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
"""
import os
import random

import chess
import chess.polyglot

import modes.endgames as EG
import syzygy_helper as SH

import archivio
import motore_web
import rete
from tavola import Tavola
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
     "umano": True, "indice": 0, "messaggio": None, "finita": False, "titolo": ""}


def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    b = t.gs.board()
    wdl = None
    try:
        wdl = TABELLA.probe_wdl(b) if SH.is_in_tb_range(b) else None
    except KeyError:
        pass
    return t.stato(attiva=True, modo="finali", file=S["nome"], titolo=S["titolo"],
                   numero=S["indice"], totale=len(S["partite"]), finita=S["finita"],
                   umano=_tocca_a_me(), pezzi=SH.count_pieces(b), wdl=wdl,
                   colore="w" if S["umano"] else "b")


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
        return {"ok": False, "messaggio": f"No games in {nome}.pgn (endgames/ folder)"}
    mazzo = list(partite)
    random.shuffle(mazzo)
    S.update(nome=nome, partite=partite, mazzo=mazzo, lb=EG._get_or_create_endgame_base(nome))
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
    titolo = partita.headers.get("White", "") + " - " + partita.headers.get("Black", "")
    if not titolo.strip("- ?"):
        titolo = partita.headers.get("Site", "") or f"#{len(S['partite']) - len(S['mazzo'])}"
    t = Tavola(ModePolicy(), gs=gs)
    t.s.white_up = not b.turn
    S.update(tavola=t, partita=partita, umano=b.turn, finita=False, messaggio=None, titolo=titolo,
             indice=len(S["partite"]) - len(S["mazzo"]))
    await TABELLA.prepara(b)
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


def _fine_partita():
    b = S["tavola"].gs.board()
    if b.is_game_over(claim_draw=True):
        S["finita"] = True
        S["messaggio"] = EG._result_message(b.result(claim_draw=True), S["umano"])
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
    await _registra(board, m.move.uci(), ok)
    if not ok:
        breve = why.split(" (")[0] if why else "error"
        S["messaggio"] = f"Wrong move: {breve}"
        return {"ok": True, "esito": "sbagliata", "stato": stato()}
    S["messaggio"] = None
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
        S["messaggio"] = "No opponent move (TB+engine failed)"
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
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "esci": esci,
}
