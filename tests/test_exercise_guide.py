"""The two lines under the board in the exercises: what to do, where you are."""
import pygame as p

import exercise_guide as G


def test_solve_positions_says_what_to_do_and_where_you_are():
    g = G.solve("w", None, False, 4, 25, None, 2)
    assert g.task == "Your move with White: find the best move."
    assert g.progress == "Position 4 of 25 · to review: 2"
    assert g.tone == G.PLAY
    # a missed one asked again: how many right answers still clear it
    g = G.solve("b", G.WRONG, False, 4, 25, 3, 3)
    assert "try again" in g.task and "H shows the solution" in g.task and g.tone == G.WRONG
    assert g.progress.startswith("Review: right 3 more times to clear it")
    assert G.solve("b", None, False, 4, 25, 1, 0).progress == "Review: right once more to clear it · nothing to review"
    # after the right move: how to go on
    g = G.solve("w", G.RIGHT, False, 4, 25, 2, 2)
    assert g.task.startswith("Right!") and "N: next position" in g.task and g.tone == G.RIGHT
    assert G.solve("w", G.RIGHT, True, 4, 25, None, 2).task.startswith("Cleared!")


def test_study_openings_counts_the_lines_and_the_mistakes():
    g = G.opening("b", False, 3, 1, 4)
    assert g.task == "Your move with Black: play your repertoire move."
    assert g.progress == "Line 3 · mistakes in this line: 1 · in the session: 4"
    assert G.opening("b", True, 3, 1, 4).tone == G.WRONG


def test_an_ending_says_what_to_get_from_it():
    assert G.ending("w", 2, False, 1, 2, 0).task == "Your move with White: win the ending."
    assert G.ending("b", 0, False, 1, 2, 0).task == "Your move with Black: hold the draw."
    assert G.ending("w", -2, False, 1, 2, 0).task.endswith("resist as long as you can.")
    assert G.ending("w", None, False, 1, 2, 0).task.endswith("find the best moves.")   # outside the tablebase
    g = G.ending("w", 2, True, 2, 12, 1)
    assert g.tone == G.WRONG and g.progress == "Ending 2 of 12 · mistakes: 1"


def test_a_brainmaster_question_gives_the_answer_after_a_wrong_move():
    assert G.question("w", None, False, 3, 10, 1).progress == "Question 3 of 10 · to review: 1"
    g = G.question("w", G.WRONG, False, 3, 10, 1, "Nxe5+")
    assert "it was Nxe5+" in g.task and g.tone == G.WRONG
    assert G.question("b", G.RIGHT, True, 10, 10, 0).progress == "Question 10 of 10 · nothing to review"


def test_every_line_fits_under_the_board():
    p.init()
    import BoardScreen as BS
    BS.init()
    surface = p.Surface((BS.SCREEN_WIDTH, BS.SCREEN_HEIGHT))
    guides = [G.solve("w", G.RIGHT, True, 14, 125, None, 12), G.solve("b", G.WRONG, False, 4, 25, 3, 3),
              G.opening("b", True, 13, 10, 41), G.ending("w", None, True, 2, 12, 1),
              G.question("b", G.RIGHT, True, 10, 10, 0), G.question("w", G.WRONG, False, 3, 10, 1, "Nxe5+")]
    width = BS.task.rect.width - 12
    for g in guides:
        assert BS.task._task_font.size(g.task)[0] <= width, g.task
        assert BS.task._progress_font.size(g.progress)[0] <= width, g.progress
    # drawn in the strip under the board, only when a mode set a guide
    BS.task.render(surface, guides[0])
    strip = BS.task.rect
    assert strip.top == BS.BOARD_Y + BS.BOARD_HEIGHT and strip.width == BS.BOARD_WIDTH
    assert surface.get_at((strip.x + 1, strip.y + 1))[:3] != (0, 0, 0)


def test_each_exercise_lists_its_keys():
    for mode in ("solve", "opening", "ending", "question"):
        keys = [k for k, _ in G.COMMANDS[mode]]
        assert keys[0] == "H" and keys[-1] == "Q"
    assert "F" in [k for k, _ in G.COMMANDS["opening"]]           # flip: openings and endings only
    assert "F" not in [k for k, _ in G.COMMANDS["solve"]]


def test_the_plus_of_more_moves_is_any_plus_key():
    assert G.is_plus(p.K_KP_PLUS, False, p)          # numeric keypad
    assert G.is_plus(p.K_PLUS, False, p)             # the "+" key of the Italian keyboard
    assert G.is_plus(p.K_EQUALS, True, p)            # Shift+"=" on the English one
    assert not G.is_plus(p.K_EQUALS, False, p)


def test_the_commands_fit_beside_the_board():
    p.init()
    import BoardScreen as BS
    BS.init()
    surface = p.Surface((BS.SCREEN_WIDTH, BS.SCREEN_HEIGHT))
    from panels.task_panel import _wrap
    panel = BS.commands
    font = panel._font
    for mode, commands in G.COMMANDS.items():
        key_w = max(font.size(k)[0] for k, _ in commands) + 10
        lines = sum(len(_wrap(t, font, panel.rect.width - 12 - key_w)) for _, t in commands)
        height = 6 + font.get_height() + 6 + lines * font.get_height() + 3 * len(commands)
        assert height <= panel.rect.height, mode
        panel.render(surface, commands)


def test_the_move_log_leaves_out_what_the_pgn_does_not_know():
    from panels.movelog_panel import shown_header
    header = ["Date", "????.??.??", "White", "?", "Black", "Carlsen", "Result", "*", "Event", "2025.??.??"]
    assert shown_header(header) == [("Black", "Carlsen"), ("Event", "2025.??.??")]
