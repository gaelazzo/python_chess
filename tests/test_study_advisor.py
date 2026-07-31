"""Multi-nick matching for the Study Advisor.

A player whose games span sites (different lichess/chess.com handles, merged into
one PGN) can enter several nicks, comma/semicolon separated, and have games under
any of them counted. These cover the pure matching helpers headless.
"""
from datetime import date
from dataclasses import asdict

from modes.study_advisor import _parse_nicks, _user_color
from analyzer import _same_player
from LearningBase import LearningBase, LearningBaseData


def test_parse_nicks_splits_on_comma_and_semicolon():
    assert _parse_nicks("alice, bob; carol") == ["alice", "bob", "carol"]


def test_parse_nicks_strips_spaces_and_drops_empties():
    assert _parse_nicks("  alice ,, ; bob ;") == ["alice", "bob"]
    assert _parse_nicks("") == []
    assert _parse_nicks(None) == []


def test_parse_nicks_keeps_original_case():
    # original case is kept (analyzePgn matches case-sensitively per nick)
    assert _parse_nicks("Gaelazzo, FAAILIX") == ["Gaelazzo", "FAAILIX"]


def test_user_color_matches_any_nick_case_insensitive():
    nicks = {n.lower() for n in _parse_nicks("Alice, Bob")}
    assert _user_color("alice", "someone", nicks) == "w"     # White matches
    assert _user_color("someone", "BOB", nicks) == "b"       # Black matches (case-insensitive)
    assert _user_color("ALICE", "bob", nicks) == "w"         # White wins when both match
    assert _user_color("x", "y", nicks) is None              # neither
    assert _user_color(None, None, nicks) is None            # missing headers


def test_same_player_is_case_insensitive():
    # the base build (analyzer.analyzePgn) matches the same way as the ranking
    assert _same_player("Gaelazzo", "gaelazzo")
    assert _same_player("FAAILIX", "faailix")
    assert not _same_player("alice", "bob")
    assert not _same_player(None, "bob")                     # missing header


# --- Re-run dedup: per-nick "analyzed up to" watermark -----------------------

def _base():
    lb = LearningBase(16, 80, 0.5, True)
    lb.setFileName("x_C01")
    return lb


def test_watermark_moves_forward_only_and_is_case_insensitive():
    lb = _base()
    lb.noteAnalyzed("Gaelazzo", date(2024, 5, 10))
    lb.noteAnalyzed("gaelazzo", date(2024, 1, 2))    # same nick, older -> ignored
    assert lb.analyzedUpTo == {"gaelazzo": date(2024, 5, 10)}
    lb.noteAnalyzed("GAELAZZO", date(2024, 9, 1))    # newer -> moves forward
    assert lb.analyzedUpTo == {"gaelazzo": date(2024, 9, 1)}
    assert lb.lastAnalyzed("Gaelazzo") == date(2024, 9, 1)


def test_already_analyzed_covers_the_watermark_day_and_everything_before():
    lb = _base()
    lb.noteAnalyzed("gaelazzo", date(2024, 9, 1))
    assert lb.isAlreadyAnalyzed("GAELAZZO", date(2024, 9, 1)) is True   # the day itself
    assert lb.isAlreadyAnalyzed("gaelazzo", date(2024, 1, 2)) is True   # older
    assert lb.isAlreadyAnalyzed("gaelazzo", date(2024, 9, 2)) is False  # the day after
    assert lb.isAlreadyAnalyzed("other", date(2024, 9, 1)) is False     # unknown nick


def test_each_nick_has_its_own_watermark():
    # chess.com and lichess handles live in the same base without interfering
    lb = _base()
    lb.noteAnalyzed("hires", date(2026, 7, 6))
    lb.noteAnalyzed("gaelazzo", date(2026, 4, 8))
    assert lb.isAlreadyAnalyzed("hires", date(2026, 5, 1)) is True
    assert lb.isAlreadyAnalyzed("gaelazzo", date(2026, 5, 1)) is False


def test_watermark_survives_serialization_roundtrip():
    lb = _base()
    lb.noteAnalyzed("gaelazzo", date(2024, 9, 1))
    data = asdict(lb._to_dict())
    assert data["analyzedUpTo"] == {"gaelazzo": "2024-09-01"}
    lb2 = LearningBase._from_dict(LearningBaseData(**data))
    assert lb2.analyzedUpTo == lb.analyzedUpTo


def test_legacy_analyzed_ranges_migrate_to_the_upper_bound():
    # bases written before the watermark kept a [first, last] window: only `last`
    # survives, so nothing between first and last is claimed as analyzed anymore
    old = {"movesToAnalyze": 16, "blunderValue": 80, "ponderTime": 0.5,
           "useBook": True, "filename": "old",
           "analyzedRanges": {"hires": ["2025-11-05", "2026-07-06"]}}
    lb = LearningBase._from_dict(LearningBaseData(**old))
    assert lb.analyzedUpTo == {"hires": date(2026, 7, 6)}
    assert lb.isAlreadyAnalyzed("hires", date(2026, 7, 7)) is False
    # and it is not written back in the legacy shape
    assert asdict(lb._to_dict())["analyzedRanges"] is None


def test_old_base_without_any_watermark_loads_empty():
    old = {"movesToAnalyze": 16, "blunderValue": 80, "ponderTime": 0.5,
           "useBook": True, "filename": "old"}
    lb = LearningBase._from_dict(LearningBaseData(**old))
    assert lb.analyzedUpTo == {}
