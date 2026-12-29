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
    assert not r["ok"] and r["messaggio"] == "vuota has no positions yet"


def test_every_position_learned_says_so():
    lb = _base()
    for p in lb.positions.values():
        p.skip = True
    r = posizioni.inizia("tattiche")
    assert not r["ok"] and r["messaggio"] == "Every position of tattiche is learned"
    assert posizioni.inizia("tattiche", eco="C2")["messaggio"] == "Every position of tattiche with ECO C2 is learned"


def test_the_position_is_set_up_from_its_moves():
    _base()
    s = posizioni.inizia("tattiche")["stato"]
    assert s["fase"] == "risolvi" and s["umano"] and s["tocca"] == "White"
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
    assert r["stato"]["messaggio"] == "Not the right move: try again"
    assert r["stato"]["in_ripasso"] == 1
    assert r["stato"]["ultima"] == ["h5", "h7"]           # shown for a moment...
    s = posizioni.ritira()["stato"]
    assert s["ultima"] == ["f8", "f6"] or s["ultima"] == ["g8", "f6"]  # ...then taken back
    posizioni.mossa("h5", "g5")                           # a second miss in the same round
    s = posizioni.ritira()["stato"]
    assert s["sbagliate"] == 1                            # counts once
    assert posizioni.mossa("h5", "f7")["esito"] == "giusta"
    assert posizioni.stato()["in_ripasso"] == 1           # 1 of 2 right answers
    posizioni.prossima()
    assert posizioni.mossa("h5", "f7")["stato"]["messaggio"] == "Right: position solved for this session"
    s = posizioni.prossima()["stato"]
    assert s["fase"] == "fine"
    assert s["messaggio"] == "Session complete: every position has been reviewed. 2 right, 1 wrong."


def test_a_learned_position_retires(monkeypatch):
    lb = _base()
    monkeypatch.setattr(config, "correctsToLearn", 1)
    assert posizioni.inizia("tattiche")["ok"]
    assert posizioni.mossa("h5", "f7")["stato"]["messaggio"] == "Right: position learned, it retires"
    assert next(iter(lb.positions.values())).skip
    s = posizioni.prossima()["stato"]
    assert s["imparate"] == 1 and s["messaggio"].endswith("1 right, 0 wrong, 1 learned.")


def test_solution_counts_as_a_miss_and_more_moves():
    lb = _base()
    p = next(iter(lb.positions.values()))
    prima = (p.ntry, p.successful)
    posizioni.inizia("tattiche", num_mosse=0)
    s = posizioni.soluzione()["stato"]
    assert s["messaggio"] == "Solution: Qxf7#. Play it: the position comes back later"
    assert s["svelata"] and s["sbagliate"] == 1 and s["in_ripasso"] == 1
    assert (p.ntry, p.successful) == (prima[0] + 1, prima[1])     # the base records a miss
    posizioni.soluzione()                                         # once per round
    assert posizioni.stato()["sbagliate"] == 1 and p.ntry == prima[0] + 1
    r = posizioni.mossa("h5", "f7")
    assert r["esito"] == "giusta"
    assert r["stato"]["messaggio"] == "Right, but after the solution: the position comes back"
    assert r["stato"]["risolte"] == 0 and r["stato"]["in_ripasso"] == 1
    assert (p.ntry, p.successful) == (prima[0] + 1, prima[1])     # the move is not recorded
    assert posizioni.altre_mosse()["altre"] == 2
    # next round: the same position, a right answer counts again
    s = posizioni.prossima()["stato"]
    assert not s["svelata"]
    assert posizioni.mossa("h5", "f7")["stato"]["risolte"] == 1


def test_a_wrong_move_then_the_solution_is_one_miss():
    lb = _base()
    p = next(iter(lb.positions.values()))
    posizioni.inizia("tattiche")
    n = p.ntry
    posizioni.mossa("h5", "h7")
    posizioni.ritira()
    posizioni.soluzione()
    assert posizioni.stato()["sbagliate"] == 1 and p.ntry == n + 1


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
    assert not s["ok"] and s["messaggio"] == "No positions with ECO C99 in tattiche"
    s = posizioni.inizia("tattiche", eco="C20", ordine="priority")["stato"]
    assert s["restanti"] == 1
    s = posizioni.inizia("tattiche", eco=" c2 ")["stato"]          # the start of the code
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


def test_shift_p_gives_the_game_of_the_position():
    """Shift+P, as the desktop's pos.to_PgnString: the game up to the position."""
    assert posizioni.pgn() == ""
    _base()
    posizioni.inizia("tattiche")
    testo = posizioni.pgn()
    assert '[White "me"]' in testo and "3. Bc4 Nf6" in testo and "Qxf7" not in testo


def test_shift_p_of_a_position_set_from_its_fen():
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName("finali")
    learningBases["finali"] = lb
    g = chess.pgn.Game()
    g.headers["FEN"] = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
    g.headers["SetUp"] = "1"
    lb.updatePosition("d1d8", "d1d8", g, chess.Board(g.headers["FEN"]), severity=100)
    posizioni.inizia("finali")
    assert '[FEN "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"]' in posizioni.pgn()
