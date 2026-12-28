"""The board as the page sees it (web/py/tavola.py): squares, moves, the move
list as tokens with variations and comments, and the state sent to the page."""
import chess

from GameState import GameState
from modes.board_session import AnalysisPolicy
from tavola import Tavola, rc, casella


def test_squares_and_rows_match_boardsession():
    assert rc("a8") == (0, 0)
    assert rc("e2") == (6, 4)
    assert rc("h1") == (7, 7)
    assert all(casella(*rc(q)) == q for q in ("a1", "d4", "h8", "e5"))


def test_targets_of_a_piece_and_of_an_empty_square():
    t = Tavola(AnalysisPolicy())
    assert sorted(t.bersagli("g1")) == ["f3", "h3"]
    assert t.bersagli("e4") == []
    assert t.bersagli("e7") == []          # Black cannot move first


def test_a_move_is_played_and_drawn():
    t = Tavola(AnalysisPolicy())
    assert t.gioca("e2", "e4") is not None
    s = t.stato()
    assert s["ultima"] == ["e2", "e4"]
    assert s["tratto"] == "b"
    assert [x["san"] for x in s["token"] if x["t"] == "m"] == ["e4"]
    assert s["pgn"].strip().endswith("1. e4 *")


def test_an_illegal_move_is_refused():
    t = Tavola(AnalysisPolicy())
    assert t.gioca("e2", "e5") is None
    assert t.stato()["token"] == []


def test_choose_does_not_play_the_move():
    t = Tavola(AnalysisPolicy())
    m = t.scegli("e2", "e4")
    assert m is not None and m.move == chess.Move.from_uci("e2e4")
    assert t.gs.board().fen() == chess.STARTING_FEN


def test_variation_tokens_and_comment():
    t = Tavola(AnalysisPolicy())
    t.gioca("e2", "e4")
    t.gioca("e7", "e5")
    t.indietro()
    t.gioca("c7", "c5")                     # a second Black reply: a variation
    t.gs.setMoveComment("Sicilian")
    token = t.stato()["token"]
    tipi = [x["t"] for x in token]
    assert tipi == ["m", "m", "(", "m", "c", ")"]
    assert token[3]["num"] == "1..." and token[3]["san"] == "c5" and token[3]["cur"]
    assert token[4]["text"] == "Sicilian"
    assert t.stato()["in_variante"]


def test_going_to_a_token_and_the_continuations():
    t = Tavola(AnalysisPolicy())
    t.gioca("e2", "e4")
    t.gioca("e7", "e5")
    t.indietro()
    t.gioca("c7", "c5")
    t.inizio()
    t.avanti()
    s = t.stato()
    assert [x["san"] for x in s["seguenti"]] == ["e5", "c5"]
    t.seguente(1)
    assert t.gs.board().peek().uci() == "c7c5"
    t.vai(1)                                 # token id 1 is e5
    assert t.gs.board().peek().uci() == "e7e5"
    t.fine()
    assert t.gs.board().peek().uci() == "e7e5"


def test_promotion_is_detected_and_the_chosen_piece_played():
    gs = GameState()
    gs.setFen("8/P6k/8/8/8/8/8/K7 w - - 0 1")
    t = Tavola(AnalysisPolicy(), gs=gs)
    assert t.e_promozione("a7", "a8")
    assert not t.e_promozione("a1", "a2")
    t.gioca("a7", "a8", "n")
    assert t.gs.board().piece_at(chess.A8).piece_type == chess.KNIGHT


def test_check_and_mate_in_the_state():
    t = Tavola(AnalysisPolicy())
    for da, a in (("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")):
        t.gioca(da, a)
    s = t.stato()
    assert s["scacco"] == "e1"
    assert s["esito"] == "Checkmate"


def test_flip_and_new_game():
    t = Tavola(AnalysisPolicy())
    t.gioca("e2", "e4")
    t.gira()
    assert t.stato()["nero_sotto"]
    t.nuova()
    assert t.stato()["token"] == [] and t.stato()["nero_sotto"]
