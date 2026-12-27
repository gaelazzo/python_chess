"""Incremental maintenance of the reference-DB index.

The reference DB is usually the user's own archive (pgn/all.pgn), so SAVING a
game changes the very file the index was built from. Rebuilding it from scratch
costs minutes on 35k games -- and it used to happen inside the redraw that
follows a save, which looked like the app hanging. These tests pin the cheap
path: append -> extend, rewrite -> rebuild, never block the drawing code.
"""
import chess

import position_stats


GAME_1 = '[Event "1"]\n[Result "1-0"]\n\n1. e4 e5 2. Nf3 1-0\n\n'
GAME_2 = '[Event "2"]\n[Result "0-1"]\n\n1. d4 d5 0-1\n\n'


def _db(tmp_path, text=GAME_1):
    p = tmp_path / "games.pgn"
    p.write_text(text, encoding="utf-8")
    return str(p)


def _fresh():
    position_stats.invalidate_cache()


def _count(path, ucis=()):
    board = chess.Board()
    for u in ucis:
        board.push_uci(u)
    return position_stats.lookup_position(path, board)["total"]


def _no_rebuild_allowed(*_a, **_k):
    raise AssertionError("full rebuild where the index could just be extended")


def test_appended_game_is_indexed_without_a_full_rebuild(tmp_path, monkeypatch):
    _fresh()
    path = _db(tmp_path)
    assert _count(path) == 1

    with open(path, "a", encoding="utf-8") as fh:
        fh.write(GAME_2)

    # A full rebuild here would be the bug: only the appended bytes may be read.
    monkeypatch.setattr(position_stats, "build_index", _no_rebuild_allowed)
    assert _count(path) == 2
    assert _count(path, ["d2d4"]) == 1          # the new game really is indexed


def test_rewritten_prefix_forces_a_rebuild(tmp_path):
    _fresh()
    path = _db(tmp_path, GAME_1 + GAME_2)
    assert _count(path) == 2

    # Game 1 replaced by a longer, different one: the prefix no longer matches,
    # so the index cannot be extended -- it must be rebuilt to stay correct.
    (tmp_path / "games.pgn").write_text(
        '[Event "1b"]\n[Result "1-0"]\n\n1. c4 c5 2. Nc3 Nc6 1-0\n\n' + GAME_2,
        encoding="utf-8")
    assert _count(path, ["c2c4"]) == 1
    assert _count(path, ["e2e4"]) == 0          # the old game is gone, not doubled


def test_no_rebuild_when_the_caller_forbids_it(tmp_path):
    _fresh()
    path = _db(tmp_path, GAME_1)
    assert _count(path) == 1                    # first call builds the index

    # Prefix rewritten (cannot extend) + rebuild forbidden: the drawing code
    # gets the previous figures, it does NOT pay for a rebuild.
    (tmp_path / "games.pgn").write_text(GAME_2, encoding="utf-8")
    stats = position_stats.lookup_position(path, chess.Board(), rebuild=False)
    assert stats["total"] == 1
    assert "e2e4" in stats["moves"]             # stale on purpose, not empty


def test_cold_start_uses_the_disk_index_and_extends_it(tmp_path):
    _fresh()
    path = _db(tmp_path, GAME_1)
    assert _count(path) == 1                    # builds and writes <pgn>.idx
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(GAME_2)

    _fresh()                                    # new session: RAM cache empty
    assert _count(path) == 2                    # disk index + appended game
