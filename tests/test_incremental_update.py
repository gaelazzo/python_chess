"""Incremental update: how many games an update actually has to analyze.

`analyzer.countGamesToAnalyze` must answer the question the user is really
asking ("what is left to do?"), not "how big is this file": a merged PGN holds
every nick and the whole history, so counting games is what made a routine
update look like a 35k-game job.
"""
from datetime import date

import analyzer
from LearningBase import LearningBase


def _game(white, black, gdate, eco="B01"):
    """Minimal but well-formed PGN game; `gdate` None -> '????.??.??'."""
    return (f'[Event "test"]\n'
            f'[Site "?"]\n'
            f'[Date "{gdate or "????.??.??"}"]\n'
            f'[White "{white}"]\n'
            f'[Black "{black}"]\n'
            f'[Result "1-0"]\n'
            f'[ECO "{eco}"]\n'
            f'\n'
            f'1. e4 e5 1-0\n\n')


def _pgn(tmp_path, *games):
    path = tmp_path / "games.pgn"
    path.write_text("".join(games), encoding="utf-8")
    return str(path)


def _base(**watermarks):
    lb = LearningBase(16, 80, 0.5, True)
    lb.setFileName("t")
    for nick, d in watermarks.items():
        lb.noteAnalyzed(nick, d)
    return lb


def test_counts_only_the_players_games_regardless_of_color(tmp_path):
    path = _pgn(tmp_path,
                _game("hires", "opp", "2026.07.10"),
                _game("opp", "HIRES", "2026.07.11"),     # black, different case
                _game("someone", "other", "2026.07.12"))  # not our games
    assert analyzer.countGamesToAnalyze(path, "hires", _base()) == 2


def test_watermark_leaves_only_the_games_after_it(tmp_path):
    path = _pgn(tmp_path,
                _game("hires", "opp", "2026.07.05"),   # before  -> done
                _game("hires", "opp", "2026.07.06"),   # the day itself -> done
                _game("hires", "opp", "2026.07.07"))   # after   -> to do
    lb = _base(hires=date(2026, 7, 6))
    assert analyzer.countGamesToAnalyze(path, "hires", lb) == 1


def test_count_is_independent_of_the_order_games_appear_in(tmp_path):
    # all.pgn merges chess.com and lichess, each with its own sort: a recent game
    # read first must not hide the older-but-still-new ones behind it.
    path = _pgn(tmp_path,
                _game("hires", "opp", "2026.07.20"),
                _game("hires", "opp", "2026.07.08"),
                _game("opp", "hires", "2026.07.15"))
    lb = _base(hires=date(2026, 7, 6))
    assert analyzer.countGamesToAnalyze(path, "hires", lb) == 3


def test_each_nick_is_counted_against_its_own_watermark(tmp_path):
    path = _pgn(tmp_path,
                _game("hires", "opp", "2026.07.10"),
                _game("gaelazzo", "opp", "2026.07.10"))
    lb = _base(hires=date(2026, 7, 30), gaelazzo=date(2026, 4, 8))
    assert analyzer.countGamesToAnalyze(path, "hires", lb) == 0
    assert analyzer.countGamesToAnalyze(path, "gaelazzo", lb) == 1


def test_undated_games_are_always_counted(tmp_path):
    # no date -> the watermark cannot rule them out, they are analyzed every run
    path = _pgn(tmp_path,
                _game("hires", "opp", None),
                _game("hires", "opp", "2026.07.01"))
    lb = _base(hires=date(2026, 7, 30))
    assert analyzer.countGamesToAnalyze(path, "hires", lb) == 1


def test_min_date_and_eco_narrow_the_count(tmp_path):
    path = _pgn(tmp_path,
                _game("hires", "opp", "2026.07.10", eco="B01"),
                _game("hires", "opp", "2026.07.11", eco="C42"),
                _game("hires", "opp", "2026.01.01", eco="B01"))
    lb = _base()
    assert analyzer.countGamesToAnalyze(path, "hires", lb, min_date=date(2026, 7, 1)) == 2
    assert analyzer.countGamesToAnalyze(path, "hires", lb, eco="b01") == 2
    assert analyzer.countGamesToAnalyze(path, "hires", lb,
                                        min_date=date(2026, 7, 1), eco="B01") == 1


def test_missing_file_counts_zero(tmp_path):
    assert analyzer.countGamesToAnalyze(str(tmp_path / "nope.pgn"), "hires", _base()) == 0
