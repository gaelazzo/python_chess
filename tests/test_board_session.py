"""E2E tests for the headless mode controller (BoardSession + policies, POC).

Drives the controller like the game loop would (clicks + commands) and asserts on
view_model() -- no display, no engine. Shows that two very different modes (free
analysis vs solve-the-position) share ONE core and differ only in a small policy.
"""
import chess

from GameState import Move
from modes.board_session import (BoardSession, AnalysisPolicy, SolvePolicy,
                                  ModePolicy, TacticsDrillPolicy)
from modes.commands import ScriptedInput, click as cmd_click

_R = Move.ranksToRows
_C = Move.filesToCols


def sq(name):
    """'e2' -> (row, col) in the board's internal coordinates."""
    return (_R[name[1]], _C[name[0]])


# ---------------------------- analysis policy ---------------------------- #
def test_analysis_click_move_updates_view():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("e2"))
    vm = s.view_model()
    assert vm.selected == sq("e2")
    assert sq("e4") in vm.move_targets
    s.click(*sq("e4"))
    vm = s.view_model()
    assert vm.turn == "b"
    assert "e4" in vm.notation
    assert vm.extra["mode"] == "analysis"


def test_click_promotion_defaults_to_queen():
    s = BoardSession(AnalysisPolicy())
    s.gs.setFen("8/4P3/8/8/8/8/8/4k2K w - - 0 1")    # White pawn e7 ready to promote
    s.click(*sq("e7"))                                # select the pawn
    moved = s.click(*sq("e8"))                        # complete -> auto-queen
    assert moved is not None and moved.uci == "e7e8q"
    assert "e8=Q" in s.view_model().notation


def test_click_promotion_uses_the_port():
    s = BoardSession(AnalysisPolicy())
    s.gs.setFen("8/4P3/8/8/8/8/8/4k2K w - - 0 1")
    s.click(*sq("e7"))
    moved = s.click(*sq("e8"), ask_promotion=lambda color: "n")   # underpromote
    assert moved is not None and moved.uci == "e7e8n"


def test_analysis_orientation_locked_then_unlocked():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("e2")); s.click(*sq("e4"))
    assert s.view_model().white_up is False         # locked by default
    s.do("analyze")                                 # unlock -> follow side to move
    assert s.view_model().white_up is True          # Black to move


def test_flip_command_is_manual_and_unconditional():
    s = BoardSession(AnalysisPolicy())              # locked by default
    assert s.view_model().white_up is False
    s.do("flip")
    assert s.view_model().white_up is True          # manual flip works even when locked
    s.do("flip")
    assert s.view_model().white_up is False


def test_orientation_stays_fixed_against_a_cpu_even_when_unlocked():
    s = BoardSession(AnalysisPolicy(), black_cpu=True)
    s.do("analyze")                                 # unlock the lock...
    s.click(*sq("e2")); s.click(*sq("e4"))          # ...but a CPU keeps the board fixed
    assert s.view_model().white_up is False


def test_reorient_method_applies_policy_rule():
    s = BoardSession(AnalysisPolicy())
    s.gs.makeChessMove(chess.Move.from_uci("e2e4"))  # Black to move
    s.policy.locked = False
    s.reorient()
    assert s.view_model().white_up is True           # unlocked -> follows side to move
    s.policy.locked = True
    s.gs.makeChessMove(chess.Move.from_uci("e7e5"))  # White to move
    s.reorient()
    assert s.view_model().white_up is True           # locked -> unchanged


# ----- play-loop behaviours now covered headlessly (panels, flip, undo) ----- #
def test_panel_visibility_toggles_via_the_session():
    s = BoardSession(AnalysisPolicy())
    assert s.view_model().panels == {"book": False, "pgn": False, "cpu": False, "dbstats": False}
    s.do("book")
    assert s.view_model().panels["book"] is True
    s.do("pgn")
    assert s.view_model().panels["pgn"] is True
    s.do("dbstats")
    assert s.view_model().panels["dbstats"] is True
    s.do("book")
    assert s.view_model().panels["book"] is False        # toggles back off


def test_panel_visibility_persists_across_a_move():
    s = BoardSession(AnalysisPolicy())
    s.do("book")
    s.click(*sq("e2")); s.click(*sq("e4"))               # a move must not reset the toggle
    assert s.view_model().panels["book"] is True


def test_view_model_exposes_the_analysis_lock():
    s = BoardSession(AnalysisPolicy())
    assert s.view_model().extra["locked"] is True        # analysis (board fixed) by default
    s.do("analyze")
    assert s.view_model().extra["locked"] is False


def test_undo_reorients_when_unlocked():
    s = BoardSession(AnalysisPolicy())
    s.do("analyze")                                      # unlocked -> follow side to move
    s.click(*sq("e2")); s.click(*sq("e4"))               # Black to move
    assert s.view_model().white_up is True
    s.do("undo")                                         # back to White to move
    assert s.view_model().white_up is False              # undo re-orients too


def test_manual_flip_persists_across_a_move_when_locked():
    s = BoardSession(AnalysisPolicy())                   # locked
    s.do("flip")
    s.click(*sq("e2")); s.click(*sq("e4"))
    assert s.view_model().white_up is True               # locked -> the manual flip survives


def test_unlocked_orientation_follows_side_to_move_despite_flips():
    s = BoardSession(AnalysisPolicy())
    s.do("analyze")                                      # unlocked
    s.do("flip"); s.do("flip"); s.do("flip")             # arbitrary manual flip state
    s.click(*sq("e2")); s.click(*sq("e4"))               # Black to move
    assert s.view_model().white_up is True               # the flip is transient...
    s.click(*sq("e7")); s.click(*sq("e5"))               # White to move
    assert s.view_model().white_up is False              # ...orientation tracks side to move


def test_pick_returns_candidate_without_applying():
    s = BoardSession(AnalysisPolicy())
    assert s.pick(*sq("e2")) is None                   # first click selects
    cand = s.pick(*sq("e4"))                            # completes a legal move
    assert cand is not None and cand.uci == "e2e4"
    assert s.gs.moveLog == []                           # NOT applied (validate before play)
    assert s.selected is None                           # selection cleared after a candidate


def test_pick_illegal_move_returns_none():
    s = BoardSession(AnalysisPolicy())
    s.pick(*sq("e2"))
    assert s.pick(*sq("e5")) is None                    # e2-e5 illegal -> no candidate
    assert s.gs.moveLog == []


def test_pick_candidate_can_be_applied_by_the_mode():
    s = BoardSession(AnalysisPolicy())
    s.pick(*sq("e2"))
    cand = s.pick(*sq("e4"))
    s.gs.makeMove(cand)                                 # the mode accepts and plays it
    assert "e4" in s.view_model().notation


def test_base_policy_is_an_inert_free_play_core():
    """The 'dumb' core that free modes (e.g. replay) drive: clicks build the game,
    but the base policy adds no judging and no auto-orientation -- the mode owns
    those in its own loop."""
    s = BoardSession(ModePolicy())
    s.click(*sq("e2")); moved = s.click(*sq("e4"))
    assert moved is not None and "e4" in s.view_model().notation
    assert s.view_model().white_up is False          # inert policy -> no reorient
    s.click(*sq("d7")); s.click(*sq("d5"))            # any legal move is just applied
    assert "d5" in s.view_model().notation


def test_new_game_resets_to_the_initial_position():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("e2")); s.click(*sq("e4"))
    s.click(*sq("e7"))                          # also leave a half-made selection
    assert s.gs.moveLog and s.selected is not None
    gs2 = s.new_game()
    assert gs2 is s.gs                          # returns the fresh GameState to rebind
    assert s.gs.moveLog == []                   # back to the initial position
    assert s.selected is None                   # selection cleared
    assert len(s.validMoves) == 20              # 20 legal moves at the start
    assert s.view_model().turn == "w"


def test_next_move_follows_mainline_by_default():
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    for _ in range(3):
        s.do("undo")                              # back to the start
    assert s.gs.moveLog == []
    m = s.next_move()                             # no port -> main line
    assert m.uci() == "e2e4"


def test_next_move_uses_variation_picker_port():
    s = BoardSession(AnalysisPolicy())
    s.gs.makeChessMove(chess.Move.from_uci("e2e4")); s.do("undo")
    s.gs.makeChessMove(chess.Move.from_uci("d2d4")); s.do("undo")
    seen = {}

    def port(moves, board):
        seen["count"] = len(moves)
        return moves[1]                           # choose the variation, not the main line

    m = s.next_move(pick_variation=port)
    assert seen["count"] == 2 and m.uci() == "d2d4"


def test_next_move_cancel_does_nothing():
    s = BoardSession(AnalysisPolicy())
    s.gs.makeChessMove(chess.Move.from_uci("e2e4")); s.do("undo")
    s.gs.makeChessMove(chess.Move.from_uci("d2d4")); s.do("undo")
    assert s.next_move(pick_variation=lambda moves, board: None) is None  # cancelled
    assert s.gs.moveLog == []                      # nothing was played


def test_analysis_truncate_and_delete():
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.do("undo")
    s.do("truncate")
    assert s.gs.is_end()
    s.do("delete")
    assert len(s.gs.moveLog) == 1


# ------------------- solve policy (same core, new rules) ----------------- #
def test_solve_wrong_move_is_removed_and_counted():
    s = BoardSession(SolvePolicy([{"setup": [], "correct": "e2e4"}]))
    s.click(*sq("d2")); s.click(*sq("d4"))          # wrong
    vm = s.view_model()
    assert vm.extra["attempts"] == 1
    assert "try again" in vm.message.lower()
    assert "d4" not in vm.notation                  # wrong move removed from the tree


def test_solve_correct_move_advances_and_finishes():
    s = BoardSession(SolvePolicy([
        {"setup": [], "correct": "e2e4"},
        {"setup": ["e2e4", "e7e5"], "correct": "g1f3"},
    ]))
    s.click(*sq("e2")); s.click(*sq("e4"))          # solves #1 -> loads #2
    assert s.view_model().extra["solved"] == 1
    assert "e5" in s.view_model().notation          # now on problem 2
    s.click(*sq("g1")); s.click(*sq("f3"))          # solves #2 -> done
    vm = s.view_model()
    assert vm.extra["solved"] == 2 and vm.extra["done"] is True
    assert vm.message == "Done!"


def test_solve_hint_reveals_correct_move():
    s = BoardSession(SolvePolicy([{"setup": [], "correct": "e2e4"}]))
    s.do("hint")
    assert s.view_model().message.startswith("Hint:")


def test_analysis_delete_whole_variation_line():
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.gs.undoMove()
    s.gs.makeChessMove(chess.Move.from_uci("f1c4"))   # enter a variation
    assert s.gs.isInVariation() is True
    s.do("delete_line")
    assert s.gs.isInVariation() is False              # whole variation removed
    assert "Bc4" not in s.view_model().notation


def test_solve_board_is_fixed_to_user_side():
    white = BoardSession(SolvePolicy([{"setup": [], "correct": "e2e4"}], user_white=True))
    black = BoardSession(SolvePolicy([{"setup": [], "correct": "e2e4"}], user_white=False))
    assert white.view_model().white_up is False
    assert black.view_model().white_up is True


# -------- tactics drill policy (replay), driven by a command stream -------- #
def test_tactics_wrong_move_is_judged_and_left_for_the_mode_to_revert():
    s = BoardSession(TacticsDrillPolicy(correct_uci="e2e4"))
    for c in ScriptedInput([cmd_click(*sq("d2")), cmd_click(*sq("d4"))]).poll():
        s.apply(c)                                   # wrong move, via the command path
    vm = s.view_model()
    assert vm.extra["attempts"] == 1 and vm.extra["wrong"] is True
    assert vm.extra["solved"] is False
    assert "d4" in vm.notation                       # judge-only: NOT reverted here


def test_tactics_correct_move_solves_and_stays_on_board():
    s = BoardSession(TacticsDrillPolicy(correct_uci="e2e4"))
    for c in ScriptedInput([cmd_click(*sq("e2")), cmd_click(*sq("e4"))]).poll():
        s.apply(c)
    vm = s.view_model()
    assert vm.extra["solved"] is True
    assert "e4" in vm.notation                       # correct move kept (show continuation)


def test_tactics_wrong_then_mode_reverts_then_correct():
    s = BoardSession(TacticsDrillPolicy(correct_uci="e2e4"))
    s.apply(cmd_click(*sq("d2"))); s.apply(cmd_click(*sq("d4")))   # wrong, left on board
    assert s.view_model().extra["wrong"] is True
    s.do("undo")                                                  # the mode reverts it
    s.apply(cmd_click(*sq("e2"))); s.apply(cmd_click(*sq("e4")))   # correct
    vm = s.view_model()
    assert vm.extra["attempts"] == 1 and vm.extra["solved"] is True


def test_tactics_board_fixed_to_user_side():
    s = BoardSession(TacticsDrillPolicy(correct_uci="e2e4"))   # startpos: White to move
    assert s.view_model().white_up is False          # user is White -> White at the bottom


def test_tactics_uses_an_injected_judge_while_move_is_on_board():
    """A mode (e.g. replay) injects its own authority -- run with the move still on
    the board (so it can record stats), before any revert."""
    seen = {}

    def judge(s):
        seen["on_board"] = bool(s.gs.moveLog)        # called before the revert
        return s.gs.moveLog[-1].uci == "d2d4"        # custom notion of "correct"

    s = BoardSession(TacticsDrillPolicy(judge=judge))
    for c in ScriptedInput([cmd_click(*sq("d2")), cmd_click(*sq("d4"))]).poll():
        s.apply(c)
    assert seen["on_board"] is True
    assert s.view_model().extra["solved"] is True    # the injected judge accepted d2d4


# ---------------------------- jumps through the game ---------------------------- #
def _transposing_game():
    """Main line 1.Nf3 d5 2.d4 and the variation 1.d4 d5 2.Nf3: the same position twice."""
    s = BoardSession(AnalysisPolicy())
    for u in ("g1f3", "d7d5", "d2d4", "g8f6"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.gs.gotoFirstMove()
    for u in ("d2d4", "d7d5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.refresh()
    return s


def test_first_and_last_move_through_the_game():
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.click(*sq("b8"))                              # a half-made selection
    s.do("first")
    assert s.gs.moveLog == [] and s.selected is None and len(s.validMoves) == 20
    s.do("last")
    assert [m.uci for m in s.gs.moveLog] == ["e2e4", "e7e5", "g1f3"]
    assert s.view_model().turn == "b"


def test_the_original_occurrence_of_a_transposed_position():
    s = _transposing_game()
    variation = s.gs.node
    assert s.go_to_original() == "Jumped to the original occurrence"
    assert s.gs.node is not variation and s.gs.node.board().epd() == variation.board().epd()
    assert s.gs.getNextMoves()                      # the continuations live on the original
    assert s.go_to_original() == "No earlier occurrence of this position"


def test_the_twins_of_a_position_and_the_command():
    s = _transposing_game()
    start = s.gs.node
    s.do("twin")
    assert s.view_model().message == "Moved to a twin (transposition)"
    assert s.gs.node is not start and s.gs.node.board().epd() == start.board().epd()
    s.gs.gotoFirstMove(); s.refresh()
    s.do("twin")
    assert s.view_model().message == "No other occurrence of this position"


def test_a_position_found_by_its_fen():
    s = _transposing_game()
    fen = s.gs.node.board().fen()
    s.first()
    assert s.go_to_fen(fen) == "Jumped to the position from the FEN"
    assert s.gs.node.board().epd() == chess.Board(fen).epd()
    assert s.go_to_fen("8/8/8/8/8/8/8/K6k w - - 0 1").startswith("FEN not found")
    assert s.go_to_fen("").startswith("FEN not found")


# ---------------------------- symbols and comments ---------------------------- #
def test_annotate_the_move_just_played_through_the_port():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("e2")); s.click(*sq("e4"))
    seen = []

    def choose(current):
        seen.append(set(current))
        return 1                                     # "!"
    assert s.annotate(choose) is True
    assert s.gs.node.nags == {1} and seen == [set()]
    assert s.annotate(lambda current: (seen.append(set(current)), 4)[1]) is True
    assert s.gs.node.nags == {4} and seen[-1] == {1}  # one symbol per move: it replaces
    assert s.annotate(lambda current: None) is False  # cancelled
    assert s.gs.node.nags == {4}
    assert s.annotate(lambda current: 0) is True      # remove them all
    assert s.gs.node.nags == set()


def test_comment_the_move_just_played_through_the_port():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("e2")); s.click(*sq("e4"))
    assert s.comment(lambda text: "the centre") is True
    assert s.gs.getMoveComment() == "the centre"
    assert s.comment(lambda text: None) is False      # cancelled
    assert s.comment(lambda text: text + "\nand space") is True
    assert s.gs.getMoveComment() == "the centre\nand space"
    assert s.comment(lambda text: "") is True         # empty removes it
    assert s.gs.getMoveComment() == ""


def test_no_symbol_or_comment_before_the_first_move():
    s = BoardSession(AnalysisPolicy())
    asked = []
    assert s.annotate(lambda current: asked.append(1) or 1) is False
    assert s.comment(lambda text: asked.append(1) or "x") is False
    assert asked == []                                # the port is not even asked
    assert s.view_model().message == "No move to annotate yet"


def test_the_exercises_do_not_edit_symbols_or_comments():
    s = BoardSession(TacticsDrillPolicy("e2e4"))
    s.click(*sq("e2")); s.click(*sq("e4"))
    assert s.annotate(lambda current: 1) is False
    assert s.comment(lambda text: "x") is False
    assert s.gs.node.nags == set() and s.gs.getMoveComment() == ""


# ---------------------------- the game on disk ---------------------------- #
def _pgn_folder(tmp_path, monkeypatch):
    import pgngamelist
    monkeypatch.setattr(pgngamelist, "BASE_PATH", str(tmp_path))
    monkeypatch.setattr(pgngamelist, "PGN_FOLDER", str(tmp_path / "pgn"), raising=False)
    (tmp_path / "pgn").mkdir(exist_ok=True)
    return pgngamelist


def _play(s, *ucis):
    for u in ucis:
        s.click(*sq(u[:2])); s.click(*sq(u[2:]))


def test_unsaved_changes_follow_the_game():
    s = BoardSession(AnalysisPolicy())
    assert s.has_unsaved() is False                  # a new game has nothing to save
    _play(s, "e2e4")
    assert s.has_unsaved() is True
    s.do("undo")
    assert s.has_unsaved() is True                   # the move is still in the game
    s.mark_saved()
    assert s.has_unsaved() is False
    s.do("next")
    assert s.has_unsaved() is False                  # moving through the game is no change
    s.annotate(lambda current: 1)
    assert s.has_unsaved() is True                   # a symbol is a change too
    s.new_game()
    assert s.has_unsaved() is False


def test_save_a_new_game_then_over_it_and_load_it_back(tmp_path, monkeypatch):
    pgngamelist = _pgn_folder(tmp_path, monkeypatch)
    s = BoardSession(AnalysisPolicy())
    _play(s, "e2e4", "e7e5")
    first = s.save("session_test")
    assert first == 0 and s.has_unsaved() is False
    _play(s, "g1f3")
    assert s.has_unsaved() is True
    assert s.save("session_test", gameid=first) == first      # over the same game
    s.new_game(); _play(s, "d2d4")
    assert s.save("session_test") == 1                        # a second game, at the end

    games = pgngamelist.PgnGameList("session_test")
    assert len(games.games) == 2
    t = BoardSession(AnalysisPolicy())
    t.click(*sq("b1"))                                        # a half-made selection
    assert t.load(games, 0) is True
    assert t.gs.moveLog == [] and t.selected is None          # at the first move
    assert len(t.validMoves) == 20 and t.has_unsaved() is False
    assert [m.uci() for m in t.gs.pgn.mainline_moves()] == ["e2e4", "e7e5", "g1f3"]
    assert t.load(games, 5) is False                          # no such game


def test_quitting_asks_only_when_the_session_has_unsaved_changes():
    import game_loop_common as glc
    s = BoardSession(AnalysisPolicy())
    try:
        glc.begin_pgn_edit(s)
        assert glc.has_unsaved_pgn() is False
        _play(s, "e2e4")
        assert glc.has_unsaved_pgn() is True
        s.mark_saved()
        assert glc.has_unsaved_pgn() is False
    finally:
        glc.end_pgn_edit()
    _play(s, "e7e5")
    assert glc.has_unsaved_pgn() is False                     # nothing is being edited


# ---------------------------- what the board draws ---------------------------- #
def test_move_targets_follow_the_live_position():
    s = BoardSession(AnalysisPolicy())
    assert s.move_targets() == []                              # nothing selected
    s.click(*sq("g1"))
    assert sorted(s.move_targets()) == sorted([sq("f3"), sq("h3")])
    s.gs.makeChessMove(chess.Move.from_uci("e2e4"))           # a move the session did not make
    s.gs.makeChessMove(chess.Move.from_uci("e7e5"))
    assert sq("e2") in s.move_targets()                        # the knight may now go to e2 too
    assert s.view_model().move_targets == s.move_targets()


def test_undo_leaves_no_selection_behind():
    s = BoardSession(AnalysisPolicy())
    _play(s, "e2e4")
    s.click(*sq("e7"))
    s.do("undo")
    assert s.selected is None and s.move_targets() == []
    assert s.gs.moveLog == []


# ---------------------------- repertoire gaps ---------------------------- #
def _repertoire_with_gaps():
    """1.e4 e5 2.Nf3 (main line) and 1.e4 c5 (variation), with two made-up gaps:
    after 1.e4 (d5 and e6 unanswered) and after 2.Nf3 (Nf6 unanswered)."""
    import repertoire_gaps as RG
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.gs.gotoFirstMove(); s.gs.makeChessMove(chess.Move.from_uci("e2e4"))
    s.gs.makeChessMove(chess.Move.from_uci("c7c5"))
    s.gs.gotoFirstMove(); s.refresh()
    root = s.gs.pgn
    after_e4 = root.variations[0]
    after_nf3 = after_e4.variations[0].variations[0]

    def reply(san, share, count):
        return RG.Reply(uci="", san=san, games_count=count, results={}, status=RG.GAP, masters_share=share)
    gaps = [RG.GapNode(fen="", path_san=["e4"], node=after_e4,
                       report=RG.NodeReport(fen="", replies=[reply("d5", 0.12, 40), reply("e6", 0.2, 9)])),
            RG.GapNode(fen="", path_san=["e4", "e5", "Nf3"], node=after_nf3,
                       report=RG.NodeReport(fen="", replies=[reply("Nf6", 0.3, 7)]))]
    order, n = {}, 0

    def visit(node):
        nonlocal n
        order[id(node)] = n; n += 1
        for child in node.variations:
            visit(child)
    visit(root)
    return s, gaps, order, after_e4, after_nf3


def test_the_gaps_are_visited_in_order_and_start_again():
    s, gaps, order, after_e4, after_nf3 = _repertoire_with_gaps()
    seen = []
    assert s.gaps_searched is False and s.next_gap() is None
    assert s.scan_gaps(lambda game: (seen.append(game), (gaps, order, True))[1]) == 2
    assert seen == [s.gs.pgn]                                   # the port gets the live tree
    assert s.next_gap() == "GAP 1/2 @ e4: d5  masters 12% (40x) +1 more   -   X next, Esc close"
    assert s.gs.node is after_e4 and s.selected is None
    assert s.next_gap() == "GAP 2/2 @ e4 e5 Nf3: Nf6  masters 30% (7x)   -   X next, Esc close"
    assert s.gs.node is after_nf3
    assert s.next_gap().startswith("GAP 1/2")                  # after the last, the first again
    assert s.gs.node is after_e4


def test_the_next_gap_is_the_one_after_the_current_position():
    s, gaps, order, after_e4, after_nf3 = _repertoire_with_gaps()
    s.scan_gaps(lambda game: (gaps, order, True))
    s.gs.goToNode(after_e4.variations[0])                      # on 1...e5, past the first gap
    assert s.next_gap().startswith("GAP 2/2")


def test_no_gaps_does_not_break_the_next_press():
    s = BoardSession(AnalysisPolicy())
    assert s.scan_gaps(lambda game: ([], {}, False)) == 0
    assert s.gaps_searched is True and s.gaps_masters_ok is False
    assert s.next_gap() is None                                 # used to fail on gaps[0]
    assert s.next_gap() is None


def test_another_game_forgets_the_gaps(tmp_path, monkeypatch):
    s, gaps, order, *_ = _repertoire_with_gaps()
    s.scan_gaps(lambda game: (gaps, order, True))
    s.new_game()
    assert s.gaps_searched is False and s.next_gap() is None
    pgngamelist = _pgn_folder(tmp_path, monkeypatch)
    _play(s, "d2d4")
    s.save("gaps_test")
    s.scan_gaps(lambda game: (gaps, order, True))
    assert s.load(pgngamelist.PgnGameList("gaps_test"), 0) is True
    assert s.gaps_searched is False


# ---------------------------- the computer's moves ---------------------------- #
def _no_engine(board):
    raise AssertionError("the engine must not be asked")


def test_the_computer_plays_its_side_only():
    s = BoardSession(AnalysisPolicy(), black_cpu=True)
    assert s.computer_to_move() is False                       # White (the user) to move
    assert s.computer_move(book=lambda b: "e7e5", engine=_no_engine) is None
    _play(s, "e2e4")
    assert s.computer_to_move() is True
    assert s.computer_move(book=lambda b: "e7e5", engine=_no_engine).uci() == "e7e5"
    assert [m.uci for m in s.gs.moveLog] == ["e2e4", "e7e5"]
    assert s.computer_to_move() is False and len(s.validMoves) > 0


def test_off_the_repertoire_the_engine_moves():
    s = BoardSession(AnalysisPolicy(), white_cpu=True)
    asked = []

    def engine(board):
        asked.append(board.fen())
        return chess.Move.from_uci("d2d4")
    assert s.computer_move(book=lambda b: None, engine=engine).uci() == "d2d4"
    assert asked == [chess.STARTING_FEN]


def test_no_answer_or_an_illegal_one_plays_nothing():
    s = BoardSession(AnalysisPolicy(), white_cpu=True)
    assert s.computer_move(book=lambda b: None, engine=lambda b: None) is None
    assert s.computer_move(book=lambda b: "e2e5", engine=_no_engine) is None   # not a legal move
    assert s.gs.moveLog == []


def test_in_analysis_and_after_mate_the_computer_does_not_move():
    s = BoardSession(AnalysisPolicy())
    assert s.computer_to_move() is False
    m = BoardSession(AnalysisPolicy(), white_cpu=True, black_cpu=True)
    for u in ("f2f3", "e7e5", "g2g4", "d8h4"):                 # fool's mate
        m.gs.makeChessMove(chess.Move.from_uci(u))
    assert m.game_over is True and m.computer_to_move() is False


# ---------------------------- editing the variations ---------------------------- #
def _with_variation():
    """1.e4 e5 2.Nf3, and 2.Bc4 as a variation; the board on 2.Bc4."""
    s = BoardSession(AnalysisPolicy())
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.gs.undoMove()
    s.gs.makeChessMove(chess.Move.from_uci("f1c4"))
    s.refresh()
    return s


def test_nothing_to_do_asks_nothing():
    s = BoardSession(AnalysisPolicy())
    _play(s, "e2e4")
    asked = []
    confirm = lambda q: asked.append(q) or True
    assert s.edit_tree("truncate", confirm) is None          # no moves after here
    assert s.edit_tree("delete_line", confirm) is None       # on the main line
    assert s.edit_tree("promote") is None
    assert asked == []


def test_cutting_the_moves_after_here_asks_first():
    s = _with_variation()
    s.gs.gotoFirstMove(); s.refresh()
    asked = []
    assert s.edit_tree("truncate", lambda q: asked.append(q) or False) is False
    assert asked == ["Delete moves after here?"] and s.gs.node.variations   # kept
    assert s.edit_tree("truncate", lambda q: True) is True
    assert not s.gs.node.variations and s.gs.is_end()


def test_deleting_and_promoting_the_variation():
    s = _with_variation()
    assert s.edit_tree("promote") is True                    # no question for promote
    assert [m.uci() for m in s.gs.pgn.mainline_moves()] == ["e2e4", "e7e5", "f1c4"]   # Bc4 is now the main line
    s.do("undo"); s.gs.makeChessMove(chess.Move.from_uci("b1c3")); s.refresh()
    asked = []
    assert s.edit_tree("delete_line", lambda q: asked.append(q) or True) is True
    assert asked == ["Delete this variation?"]
    assert "Nc3" not in s.gs.to_PgnString() and not s.gs.isInVariation()


def test_against_the_computer_the_game_is_not_edited():
    s = BoardSession(AnalysisPolicy(), black_cpu=True)
    for u in ("e2e4", "e7e5", "g1f3"):
        s.gs.makeChessMove(chess.Move.from_uci(u))
    s.gs.gotoFirstMove(); s.refresh()
    assert s.is_analysis is False and s.edits_game is False
    assert s.edit_tree("truncate", lambda q: True) is None
    s.gs.goToLastMove(); s.refresh()
    assert s.annotate(lambda current: 1) is False
    assert s.comment(lambda text: "x") is False
    assert s.gs.node.nags == set() and s.gs.getMoveComment() == ""


# ---------------------------- following another board ---------------------------- #
def _moves(*ucis):
    return [chess.Move.from_uci(u) for u in ucis]


def test_following_plays_the_moves_read():
    s = BoardSession(AnalysisPolicy())
    s.click(*sq("b1"))                                          # a half-made selection
    assert s.follow(_moves("e2e4", "e7e5")) == 2
    assert [m.uci for m in s.gs.moveLog] == ["e2e4", "e7e5"] and s.selected is None
    assert s.follow([]) == 0


def test_a_move_that_does_not_fit_stops_following():
    s = BoardSession(AnalysisPolicy())
    import pytest
    with pytest.raises(ValueError):
        s.follow(_moves("e2e4", "e2e4"))                        # the second is not legal
    assert [m.uci for m in s.gs.moveLog] == ["e2e4"]           # the first stays


def test_rebuild_from_the_standard_start():
    s = BoardSession(AnalysisPolicy())
    _play(s, "d2d4")
    board = chess.Board()
    for u in ("e2e4", "c7c5", "g1f3"):
        board.push_uci(u)
    gs = s.rebuild(board)
    assert gs is s.gs and [m.uci for m in gs.moveLog] == ["e2e4", "c7c5", "g1f3"]
    assert s.has_unsaved() is True                              # the moves are new
    assert s.gaps_searched is False


def test_rebuild_from_a_position_read_mid_game():
    start = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    s = BoardSession(AnalysisPolicy())
    s.rebuild(start)
    assert s.gs.board().fen() == start.fen() and s.has_unsaved() is False   # the start counts as saved
    board = start.copy()
    board.push_uci("f1b5")
    s.rebuild(board)
    assert s.gs.board().board_fen() == board.board_fen()
    assert [m.uci for m in s.gs.moveLog] == ["f1b5"]


def test_rebuild_with_a_wrong_move_keeps_the_good_part():
    import pytest
    board = chess.Board()
    board.push_uci("e2e4")
    board.move_stack.append(chess.Move.from_uci("e2e4"))        # a move that cannot follow
    s = BoardSession(AnalysisPolicy())
    with pytest.raises(ValueError):
        s.rebuild(board)
    assert [m.uci for m in s.gs.moveLog] == ["e2e4"]


# ---------------------------- the shared key table ---------------------------- #
def test_jumps_between_occurrences_only_in_analysis():
    s = _transposing_game()
    s.do("original")
    assert s.view_model().message == "Jumped to the original occurrence"
    c = _transposing_game()
    c.black_cpu = True                                          # a game against the computer
    where = c.gs.node
    c.do("original"); c.do("twin")
    assert c.gs.node is where and c.view_model().message is None
    c.do("first")
    assert c.gs.moveLog == []                                   # first / last stay allowed


def test_a_key_command_dismisses_the_last_status_line():
    from modes.commands import do as cmd_do
    s = _transposing_game()
    s.do("twin")
    assert s.view_model().message
    s.apply(cmd_do("flip"))
    assert s.view_model().message is None


def test_the_analysis_keys_reach_the_session():
    import pygame as p
    from modes.pygame_input import PygameInput
    import modes.play_game as pg
    import inspect
    src = inspect.getsource(pg.playAGame)
    for key, name in (("K_HOME", "first"), ("K_END", "last"), ("K_j", "original"), ("K_n", "twin")):
        assert f'p.{key}: "{name}"' in src                      # in the key table of the analysis
    table = PygameInput({p.K_j: "original"})
    plain = p.event.Event(p.KEYDOWN, key=p.K_j, mod=0)
    shifted = p.event.Event(p.KEYDOWN, key=p.K_j, mod=p.KMOD_SHIFT)
    assert table.translate(plain).name == "original"
    assert table.translate(shifted) is None                     # Shift+J stays the FEN search


def test_an_exercise_with_labels_in_the_headers_starts():
    # Solve positions and BrainMaster put labels like "Your mistake" in the
    # headers; PGN refuses them, and the session used to fail on start.
    from GameState import GameState
    gs = GameState()
    gs.makeChessMove(chess.Move.from_uci("e2e4"))
    gs.setHeader(["Your mistake", "Nf3"])
    s = BoardSession(TacticsDrillPolicy("e7e5"), gs=gs)
    assert s.has_unsaved() is False
    s.gs.makeChessMove(chess.Move.from_uci("e7e5"))
    assert s.has_unsaved() is True
