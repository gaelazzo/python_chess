"""Endgame training: the list of the endings of the file under the keys."""
import chess.pgn

from modes.endgames import _ending_title, session_rows


def test_an_ending_is_named_by_its_headers():
    game = chess.pgn.Game()
    game.headers["White"], game.headers["Black"] = "King + Rook vs King", "the box"
    assert _ending_title(game, 2) == "King + Rook vs King - the box"
    empty = chess.pgn.Game()
    empty.headers["White"] = empty.headers["Black"] = ""
    empty.headers["Site"] = ""
    assert _ending_title(empty, 3) == "#3"


def test_the_list_says_how_each_ending_went():
    rows = session_rows(["A", "B", "C", "D"], {0: {"ended": True, "mistakes": 0},
                                              1: {"ended": False, "mistakes": 1},
                                              3: {"ended": True, "mistakes": 2}}, now=2)
    assert rows == [("A: done, no mistakes", "done"), ("B: skipped", "skipped"),
                    ("C: now", "now"), ("D: done, 2 mistakes", "done")]
    assert session_rows(["A", "B"], {}, now=1) == [("A", "todo"), ("B: now", "now")]
