"""Speech of the move comments, after moving Voce out of GameState.

GameState no longer knows about speech: it notifies GameState.comment_listener,
and voce.py (desktop only) plugs the TTS worker in. These tests pin that the
desktop still reads the same text at the same moments as before the split, with
a fake reader instead of the speakers.
"""
import chess
import pygame as p

import game_loop_common as glc
import voce
from GameState import GameState
from move_speech import expand_moves_for_speech

COMMENT = "Best by test, then Qe2 and 0-0"


class FakeVoce:
    def __init__(self):
        self.letti = []
        self.fermate = 0

    def leggi(self, testo):
        self.letti.append(testo)

    def stop(self):
        self.fermate += 1


def _commented_move_then_back(gs):
    gs.makeChessMove(chess.Move.from_uci("e2e4"))
    gs.setMoveComment(COMMENT)
    gs.undoMove()


def test_replaying_a_commented_move_notifies_its_comment(monkeypatch):
    heard = []
    monkeypatch.setattr(GameState, "comment_listener", heard.append)
    gs = GameState()
    _commented_move_then_back(gs)
    assert heard == []                      # a new move is not read

    gs.makeChessMove(chess.Move.from_uci("e2e4"))
    assert heard == [COMMENT]               # the replayed one is


def test_moves_without_comment_are_silent(monkeypatch):
    heard = []
    monkeypatch.setattr(GameState, "comment_listener", heard.append)
    gs = GameState()
    gs.makeChessMove(chess.Move.from_uci("d2d4"))
    gs.undoMove()
    gs.makeChessMove(chess.Move.from_uci("d2d4"))
    assert heard == []


def test_without_listener_game_state_works_alone(monkeypatch):
    # The web version and the headless tests: nobody listens, nothing breaks.
    monkeypatch.setattr(GameState, "comment_listener", None)
    gs = GameState()
    _commented_move_then_back(gs)
    gs.makeChessMove(chess.Move.from_uci("e2e4"))
    assert gs.getMoveComment() == COMMENT


def test_importing_voce_connects_the_desktop_reader():
    assert GameState.comment_listener is voce.leggi_commento


def test_desktop_reads_the_comment_with_moves_in_words(monkeypatch):
    fake = FakeVoce()
    monkeypatch.setattr(voce, "voce", fake)
    gs = GameState()
    _commented_move_then_back(gs)
    gs.makeChessMove(chess.Move.from_uci("e2e4"))
    assert fake.letti == [expand_moves_for_speech(COMMENT)]
    assert "Queen" in fake.letti[0]


def test_key_or_click_stops_the_reading_other_events_do_not(monkeypatch):
    fake = FakeVoce()
    monkeypatch.setattr(voce, "voce", fake)
    glc.stop_speech_on_input(p.event.Event(p.KEYDOWN, key=p.K_a))
    glc.stop_speech_on_input(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))
    glc.stop_speech_on_input(p.event.Event(p.MOUSEMOTION, pos=(1, 1)))
    assert fake.fermate == 2


def test_setup_speed_slider_still_reaches_the_reader():
    # chessMain's TTS speed slider calls voce.refresh_rate() on the object it
    # imported: it must be the one the comments are read with.
    import chessMain
    assert chessMain.voce is voce.voce
    assert callable(voce.voce.refresh_rate)
