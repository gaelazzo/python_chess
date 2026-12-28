"""Solve positions on the page (web/py/posizioni.py), the session of
modes/replay.py: a wrong answer brings the position back until it is answered
right correctsToSolve times in a row; the base's stats come from
analyzer.updateInfoStats; after a right answer the engine shows the
continuation."""
import chess
import chess.pgn
import pytest

from config import config
from LearningBase import LearningBase, learningBases

import posizioni
from conftest import esegui

# Scholar's mate: before 4.Qxf7#, the right move is h5f7
MOSSE = ["e2e4", "e7e5", "d1h5", "b8c6", "f1c4", "g8f6"]


def _base(nome="tattiche", n=1):
    """n=1: the position before 4.Qxf7#; n=2: also the one before 3...Nf6
    (Black to move, right move Qe7)."""
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName(nome)
    learningBases[nome] = lb
    for mosse, giusta in ((MOSSE, "h5f7"), (MOSSE[:5], "d8e7"))[:n]:
        g = chess.pgn.Game()
        g.headers.update(White="me", Black="you", ECO="C20", Date="2026.12.01")
        b = chess.Board()
        nodo = g
        for u in mosse:
            nodo = nodo.add_variation(chess.Move.from_uci(u))
            b.push_uci(u)
        lb.updatePosition(giusta, giusta, g, b, severity=100)
    lb.save()
    return lb


@pytest.fixture(autouse=True)
def sessione(monkeypatch):
    monkeypatch.setattr(config, "maxErrorsToConsider", 1)      # always the new position first
    monkeypatch.setattr(config, "correctsToSolve", 2)
    yield
    posizioni.esci()


def test_no_base_or_empty_base():
    assert not posizioni.inizia("missing")["ok"]
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName("vuota")
    learningBases["vuota"] = lb
    r = posizioni.inizia("vuota")
    assert not r["ok"] and r["messaggio"] == "No positions found"


def test_the_position_is_set_up_from_its_moves():
    _base()
    s = posizioni.inizia("tattiche")["stato"]
    assert s["fase"] == "risolvi" and s["umano"]
    assert s["fen"].startswith("r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3")
    assert not s["nero_sotto"]
    assert "White: me" in s["intestazione"] and "ECO: C20" in s["intestazione"]
    assert len(s["token"]) >= 6           # the moves that led there are kept


def test_right_answer_and_continuation(motore):
    lb = _base()
    posizioni.inizia("tattiche", num_mosse=2)
    r = posizioni.mossa("h5", "f7")
    assert r["esito"] == "giusta" and r["stato"]["fase"] == "continua"
    assert r["stato"]["messaggio"] == "Right"
    p = next(iter(lb.positions.values()))
    assert p.ntry == 2                    # updateInfoStats counted the try
    # the position is mate: the continuation stops at once
    c = esegui(posizioni.continua())
    assert c["altre"] == 0


def test_wrong_answer_comes_back_until_solved():
    _base()
    posizioni.inizia("tattiche")
    r = posizioni.mossa("h5", "h7")                       # Qxh7: not the move
    assert r["esito"] == "sbagliata"
    assert r["stato"]["in_ripasso"] == 1
    assert r["stato"]["ultima"] == ["h5", "h7"]           # shown for a moment...
    s = posizioni.ritira()["stato"]
    assert s["ultima"] == ["f8", "f6"] or s["ultima"] == ["g8", "f6"]  # ...then taken back
    assert posizioni.mossa("h5", "f7")["esito"] == "giusta"
    assert posizioni.stato()["in_ripasso"] == 1           # 1 of 2 right answers
    posizioni.prossima()
    assert posizioni.mossa("h5", "f7")["stato"]["messaggio"] == "Position solved"
    s = posizioni.prossima()["stato"]
    assert s["fase"] == "fine" and "Session complete" in s["messaggio"]


def test_solution_and_more_moves():
    _base()
    posizioni.inizia("tattiche", num_mosse=0)
    assert posizioni.soluzione()["stato"]["messaggio"] == "Solution: Qxf7#"
    posizioni.mossa("h5", "f7")
    assert posizioni.altre_mosse()["altre"] == 2


def test_replay_lead_in_plays_the_game_first():
    _base()
    s = posizioni.inizia("tattiche", introduzione="replay")["stato"]
    assert s["fase"] == "introduzione" and s["introduzione"] == 6
    assert s["fen"] == chess.STARTING_FEN
    assert posizioni.mossa("e2", "e4")["ok"] is False      # not yet
    for _ in range(6):
        s = posizioni.passo_introduzione()["stato"]
    assert s["fase"] == "risolvi" and s["fen"].startswith("r1bqkb1r/pppp1ppp/2n2n2")


def test_black_to_move_turns_the_board_and_eco_filter():
    _base(n=2)
    s = posizioni.inizia("tattiche", eco="C99")
    assert not s["ok"]
    s = posizioni.inizia("tattiche", eco="C20", ordine="priority")["stato"]
    assert s["restanti"] == 1
    if s["tratto"] == "b":
        assert s["nero_sotto"]


def test_a_position_without_its_moves_is_set_from_the_fen():
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName("finali")
    learningBases["finali"] = lb
    g = chess.pgn.Game()
    g.headers["FEN"] = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    g.headers["SetUp"] = "1"
    b = chess.Board(g.headers["FEN"])
    lb.updatePosition("d1d8", "d1d8", g, b, severity=100)
    s = posizioni.inizia("finali", introduzione="replay")["stato"]
    assert s["fen"] == b.fen() and s["fase"] == "risolvi"
    assert posizioni.mossa("d1", "d8")["esito"] == "giusta"
