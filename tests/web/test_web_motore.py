"""The page's engine seen from Python (web/py/motore_web.py): the worker's JSON
becomes the python-chess values the desktop code reads, and Registrato answers
desktop functions with the searches made beforehand."""
import json

import chess
import chess.engine

import motore_web
import move_review
from conftest import esegui


class Risponde:
    """js.lavoro with a fixed answer."""

    def __init__(self, risposta):
        self.risposta = risposta
        self.opzioni = None

    async def cerca(self, fen, opzioni):
        self.opzioni = json.loads(opzioni)
        return json.dumps(self.risposta)


def test_lines_become_infodicts(monkeypatch):
    import js
    monkeypatch.setattr(js, "lavoro", Risponde({"bestmove": "e2e4", "linee": [
        {"multipv": 2, "depth": 10, "cp": 20, "pv": ["d2d4"]},
        {"multipv": 1, "depth": 11, "cp": 35, "pv": ["e2e4", "e7e5"]}]}))
    infos, m = esegui(motore_web.cerca(chess.Board(), time=0.5, multipv=2))
    assert m == chess.Move.from_uci("e2e4")
    assert [i["multipv"] for i in infos] == [1, 2]
    assert infos[0]["score"].white() == chess.engine.Cp(35)
    assert infos[0]["pv"] == [chess.Move.from_uci("e2e4"), chess.Move.from_uci("e7e5")]
    assert js.lavoro.opzioni == {"movetime": 500, "multipv": 2}


def test_score_is_from_the_side_to_move(monkeypatch):
    import js
    b = chess.Board()
    b.push_uci("e2e4")
    monkeypatch.setattr(js, "lavoro", Risponde({"bestmove": "e7e5", "linee": [{"multipv": 1, "cp": -30, "pv": ["e7e5"]}]}))
    info = esegui(motore_web.valuta(b, 0.2))
    assert info["score"].white() == chess.engine.Cp(30)
    assert info["score"].pov(chess.BLACK) == chess.engine.Cp(-30)


def test_mate_and_illegal_pv_cut(monkeypatch):
    import js
    monkeypatch.setattr(js, "lavoro", Risponde({"bestmove": "e2e4", "linee": [
        {"multipv": 1, "mate": 3, "pv": ["e2e4", "e2e4", "d7d5"]}]}))
    info = esegui(motore_web.valuta(chess.Board()))
    assert info["score"].relative == chess.engine.Mate(3)
    assert info["pv"] == [chess.Move.from_uci("e2e4")]       # stops at the first illegal move


def test_no_move_in_a_finished_position(monkeypatch):
    import js
    monkeypatch.setattr(js, "lavoro", Risponde({"bestmove": "(none)", "linee": []}))
    b = chess.Board("7k/6Q1/6K1/8/8/8/8/8 b - - 0 1")
    assert esegui(motore_web.mossa(b)) is None
    assert esegui(motore_web.valuta(b))["pv"] == []


def test_options_for_strength_and_depth(monkeypatch):
    import js
    r = Risponde({"bestmove": "e2e4", "linee": []})
    monkeypatch.setattr(js, "lavoro", r)
    esegui(motore_web.mossa(chess.Board(), time=0.1, elo=1500))
    assert r.opzioni == {"movetime": 100, "multipv": 1, "elo": 1500}
    esegui(motore_web.cerca(chess.Board(), depth=12))
    assert r.opzioni == {"depth": 12, "multipv": 1}
    esegui(motore_web.cerca(chess.Board(), limit=chess.engine.Limit(nodes=5000)))
    assert r.opzioni == {"nodes": 5000, "multipv": 1}


def test_registrato_runs_a_desktop_function(motore):
    """move_review.analyse_move takes an engine: with the searches made
    beforehand it gives what it gives with the desktop engine."""
    before = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    mossa = chess.Move.from_uci("d1d8")
    after = before.copy()
    after.push(mossa)
    r = motore_web.Registrato()
    esegui(r.prepara(before, multipv=2, time=0.5))
    esegui(r.prepara(after, multipv=1, time=0.5))
    dalla_pagina = move_review.analyse_move(before, mossa, engine=r, time=0.5)
    dal_desktop = move_review.analyse_move(before, mossa, engine=motore, time=0.5)
    assert dalla_pagina == dal_desktop
    assert r.play(before).move == motore.play(before).move
