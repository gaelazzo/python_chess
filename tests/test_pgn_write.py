"""Byte-level PGN writing (pgngamelist.append_game / replace_game).

Saving must not read back and re-export the whole target file: on a personal
archive (pgn/all.pgn, 70 MB / 35k games) that took minutes and looked like a
freeze. These tests pin the two properties that make the fast path safe:
the new game lands at the right index, and the games around it are left
untouched byte for byte.
"""
import chess

import pgngamelist


def _game(ucis, white="W", black="B"):
    from GameState import GameState
    gs = GameState()
    for u in ucis:
        gs.makeChessMove(chess.Move.from_uci(u))
    gs.setHeader(["White", white, "Black", black])
    return gs


def _read_games(path):
    games = []
    with open(path, encoding="utf-8") as f:
        while True:
            g = chess.pgn.read_game(f)
            if g is None:
                break
            games.append(g)
    return games


def test_append_creates_file_and_returns_index(tmp_path):
    idx = pgngamelist.append_game(_game(["e2e4"], white="First"), "t", folder=str(tmp_path))
    assert idx == 0
    idx = pgngamelist.append_game(_game(["d2d4"], white="Second"), "t", folder=str(tmp_path))
    assert idx == 1

    games = _read_games(tmp_path / "t.pgn")
    assert [g.headers["White"] for g in games] == ["First", "Second"]
    assert [m.uci() for m in games[1].mainline_moves()] == ["d2d4"]


def test_append_to_file_without_trailing_blank_line(tmp_path):
    # A file cut short (no final newline) must not get its last game glued to
    # the new one.
    path = tmp_path / "t.pgn"
    path.write_text('[Event "x"]\n[White "First"]\n\n1. e4 *', encoding="utf-8")

    assert pgngamelist.append_game(_game(["d2d4"], white="Second"), "t",
                                   folder=str(tmp_path)) == 1
    assert [g.headers["White"] for g in _read_games(path)] == ["First", "Second"]


def test_count_games_without_parsing(tmp_path):
    for i in range(3):
        pgngamelist.append_game(_game(["e2e4"], white="P%d" % i), "t", folder=str(tmp_path))
    assert pgngamelist.count_games("t", folder=str(tmp_path)) == 3
    assert pgngamelist.count_games("missing", folder=str(tmp_path)) == 0


def test_replace_leaves_the_other_games_byte_identical(tmp_path):
    path = tmp_path / "t.pgn"
    for i in range(3):
        pgngamelist.append_game(_game(["e2e4"], white="P%d" % i), "t", folder=str(tmp_path))
    before = path.read_text(encoding="utf-8")

    assert pgngamelist.replace_game(_game(["g1f3", "g8f6"], white="Replaced"), 1,
                                    "t", folder=str(tmp_path)) == 1

    games = _read_games(path)
    assert [g.headers["White"] for g in games] == ["P0", "Replaced", "P2"]
    assert [m.uci() for m in games[1].mainline_moves()] == ["g1f3", "g8f6"]
    # untouched neighbours: the same TEXT as before, not merely the same moves
    chunks_before = before.split("[Event ")
    chunks_after = path.read_text(encoding="utf-8").split("[Event ")
    assert chunks_after[1] == chunks_before[1]   # game 0
    assert chunks_after[3] == chunks_before[3]   # game 2


def test_replace_last_game(tmp_path):
    for i in range(2):
        pgngamelist.append_game(_game(["e2e4"], white="P%d" % i), "t", folder=str(tmp_path))
    assert pgngamelist.replace_game(_game(["d2d4"], white="Last"), 1, "t",
                                    folder=str(tmp_path)) == 1
    games = _read_games(tmp_path / "t.pgn")
    assert [g.headers["White"] for g in games] == ["P0", "Last"]


def test_replace_in_a_file_starting_with_a_bom(tmp_path):
    # Files saved by Windows editors start with a UTF-8 BOM (openings/*.pgn do).
    # The first game must still be counted, or replacing game N overwrites N+1.
    path = tmp_path / "t.pgn"
    path.write_bytes(b"\xef\xbb\xbf" + '[Event "?"]\n[White "P0"]\n\n1. e4 *\n\n'
                     '[Event "?"]\n[White "P1"]\n\n1. d4 *\n\n'.encode("utf-8"))
    assert pgngamelist.count_games("t", folder=str(tmp_path)) == 2

    assert pgngamelist.replace_game(_game(["c2c4"], white="Replaced"), 0, "t",
                                    folder=str(tmp_path)) == 0
    assert path.read_bytes().startswith(b"\xef\xbb\xbf[Event ")   # BOM kept
    with open(path, encoding="utf-8-sig") as f:
        games = []
        while (g := chess.pgn.read_game(f)) is not None:
            games.append(g)
    assert [g.headers["White"] for g in games] == ["Replaced", "P1"]


def test_replace_with_stale_index_appends(tmp_path):
    # The index may point past the end (file changed under us): the game must
    # still be saved, as a new one, instead of being lost.
    pgngamelist.append_game(_game(["e2e4"], white="P0"), "t", folder=str(tmp_path))
    assert pgngamelist.replace_game(_game(["d2d4"], white="New"), 7, "t",
                                    folder=str(tmp_path)) == 1
    assert [g.headers["White"] for g in _read_games(tmp_path / "t.pgn")] == ["P0", "New"]
