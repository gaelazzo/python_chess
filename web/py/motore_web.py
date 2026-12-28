"""The page's Stockfish, seen from Python as the desktop sees its engine.

On the desktop `UCIEngines.engine` is a python-chess SimpleEngine and the code
waits for it (`engine.analyse(board, limit)`). In the browser the engine is a
Web Worker and nothing can wait for it without freezing the page, so:

* `cerca(...)` is the async call: it asks the worker (through the page's
  `lavoro` object) and returns python-chess InfoDicts, the same values the
  desktop code reads (`info["score"].pov(color)`, `info["pv"]`).
* `Registrato` is an engine object with the desktop interface (`analyse`,
  `play`) that answers from results fetched beforehand with `cerca`: a desktop
  function that takes an `engine=` argument (move_review.analyse_move) runs
  unchanged once its positions have been searched.
"""
import json

import chess
import chess.engine
from chess.engine import Cp, Mate, PovScore

import js


def _limite(limit):
    """A chess.engine.Limit (or None) as the options of the page's engine."""
    if limit is None:
        return {}
    out = {}
    if limit.time:
        out["movetime"] = int(limit.time * 1000)
    if limit.depth:
        out["depth"] = int(limit.depth)
    if limit.nodes:
        out["nodes"] = int(limit.nodes)
    return out


def _mosse(board, pv):
    b = board.copy(stack=False)
    out = []
    for uci in pv:
        try:
            m = chess.Move.from_uci(uci)
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        out.append(m)
        b.push(m)
    return out


def _info(board, linea):
    punteggio = Mate(linea["mate"]) if "mate" in linea else Cp(linea.get("cp", 0))
    return {
        "score": PovScore(punteggio, board.turn),
        "pv": _mosse(board, linea.get("pv", [])),
        "depth": linea.get("depth", 0),
        "multipv": linea.get("multipv", 1),
    }


async def cerca(board, *, time=None, depth=None, multipv=1, elo=None, limit=None):
    """Search `board` with the page's engine. Returns (infos, bestmove): infos is
    the list of InfoDicts (one per line, best first), bestmove a chess.Move or None."""
    opzioni = _limite(limit) if limit is not None else {}
    if time:
        opzioni["movetime"] = int(time * 1000)
    if depth:
        opzioni["depth"] = int(depth)
    if not opzioni:
        opzioni["movetime"] = 500
    opzioni["multipv"] = multipv
    if elo:
        opzioni["elo"] = int(elo)
    r = json.loads(await js.lavoro.cerca(board.fen(), json.dumps(opzioni)))
    infos = [_info(board, l) for l in sorted(r.get("linee", []), key=lambda l: l.get("multipv", 1))]
    if not infos and board.is_game_over():
        # Stockfish says "mate 0" / "cp 0" with no pv there, and the page keeps
        # only lines with a pv: give the desktop code the score it would read
        infos = [{"score": PovScore(Mate(0) if board.is_checkmate() else Cp(0), board.turn),
                  "pv": [], "depth": 0, "multipv": 1}]
    mossa = None
    if r.get("bestmove") and r["bestmove"] not in ("(none)", "0000"):
        mossa = chess.Move.from_uci(r["bestmove"])
        if mossa not in board.legal_moves:
            mossa = None
    if mossa is None and infos and infos[0]["pv"]:
        mossa = infos[0]["pv"][0]
    return infos, mossa


async def valuta(board, time=0.5):
    """InfoDict of the best line (the desktop's `engine.analyse(board, Limit(time=...))`)."""
    infos, _ = await cerca(board, time=time)
    if not infos:
        return {"score": PovScore(Cp(0), board.turn), "pv": []}
    return infos[0]


async def mossa(board, time=0.5, elo=None):
    """The engine's move (the desktop's `engine.play(...)`), or None."""
    _, m = await cerca(board, time=time, elo=elo)
    return m


class Registrato:
    """Engine with the desktop interface, answering from searches already made.

    `await r.prepara(board, multipv=2, time=0.5)` searches the position; then
    `r.analyse(board, limit, multipv=2)` gives the stored result back, as
    python-chess would."""

    def __init__(self):
        self._risposte = {}

    async def prepara(self, board, multipv=1, time=0.5, depth=None):
        infos, mossa = await cerca(board, time=time, depth=depth, multipv=multipv)
        self._risposte[(board.fen(), multipv)] = (infos, mossa)

    def analyse(self, board, limit=None, multipv=None, info=None, **kwargs):
        infos, _ = self._risposte[(board.fen(), multipv or 1)]
        return infos if multipv else infos[0]

    def play(self, board, limit=None, **kwargs):
        chiave = next(k for k in self._risposte if k[0] == board.fen())
        return chess.engine.PlayResult(self._risposte[chiave][1], None)
