"""The help of the analysis over the whole window, and the hint line under the engine."""
import ast
from pathlib import Path

import pygame as p

import BoardScreen as BS
import help_screen as H
from toolbar import ToolbarAction

PLAY_GAME = Path(__file__).resolve().parent.parent / "modes" / "play_game.py"


def _action(label, tooltip, enabled=True, icon=None):
    return ToolbarAction(label, tooltip, lambda: None, enabled=lambda: enabled, icon=icon)


def test_the_tooltip_gives_text_key_and_whether_it_is_for_analysis_only():
    assert H.split_tooltip("Save game (S)") == ("Save game", "S", False)
    assert H.split_tooltip("Open / load game (O) -- analysis only") == ("Open / load game", "O", True)
    assert H.split_tooltip("Copy FEN to clipboard (Shift+F)") == ("Copy FEN to clipboard", "Shift+F", False)
    assert H.split_tooltip("No key here") == ("No key here", "", False)


def test_the_groups_come_from_the_buttons_and_the_keys_alone():
    actions = [_action("Save", "Save game (S)", icon="save"),
               _action("Open", "Open / load game (O) -- analysis only", enabled=False, icon="open")]
    groups = H.build_groups(actions, [
        ("Files", ["Open", "Save", ("R", "New game"), "NoSuchButton"]),
        ("Empty", ["NoSuchButton"]),
    ])
    assert [g for g, _ in groups] == ["Files"]                  # a group with nothing is left out
    rows = groups[0][1]
    assert [(r.key, r.text, r.enabled) for r in rows] == [
        ("O", "Open / load game (only in Analysis)", False),   # off while playing the computer: says why
        ("S", "Save game", True),
        ("R", "New game", True),
    ]
    assert rows[0].icon == "open" and rows[2].icon is None


def _play_game_help():
    """The labels of the analysis buttons, and the help groups, read from play_game."""
    tree = ast.parse(PLAY_GAME.read_text(encoding="utf-8"))
    labels = [c.args[0].value for c in ast.walk(tree)
              if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "ToolbarAction"]
    spec = next(ast.literal_eval(n.value) for n in ast.walk(tree)
                if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "help_spec")
    return labels, spec


def test_every_button_of_the_analysis_is_in_its_help():
    labels, spec = _play_game_help()
    in_help = [e for _, entries in spec for e in entries if isinstance(e, str)]
    assert sorted(in_help) == sorted(labels)                   # each once, none forgotten


def test_the_help_of_the_analysis_fits_the_window():
    p.init()
    surface = p.Surface((BS.SCREEN_WIDTH, BS.SCREEN_HEIGHT))
    labels, spec = _play_game_help()
    actions = [_action(label, f"{label} text (K)") for label in labels]
    groups = H.build_groups(actions, spec)
    H.draw_help(surface, "Analysis board: commands and keys", groups, H.HelpOverlay.FOOTER)
    cols = H._columns(groups)
    assert len(cols) == 2
    for col in cols:
        height = 58 + sum(28 + 24 * len(rows) + 8 for _, rows in col)
        assert height <= BS.SCREEN_HEIGHT


def test_the_overlay_puts_back_what_was_under_it():
    p.init()
    p.display.set_mode((200, 100))
    surface = p.Surface((200, 100))
    surface.fill((10, 20, 30))
    view = H.HelpOverlay("t", lambda: [])
    view.show(surface)
    assert view.shown
    surface.fill((255, 255, 255))                              # the help drawn over it
    view.hide(surface)
    assert not view.shown and surface.get_at((5, 5))[:3] == (10, 20, 30)


def test_the_last_line_says_how_the_help_was_opened():
    shown = []
    H.draw_help, old = (lambda surface, title, groups, footer: shown.append(footer)), H.draw_help
    try:
        p.init()
        p.display.set_mode((200, 100))
        surface = p.Surface((200, 100))
        view = H.HelpOverlay("t", lambda: [])
        view.show(surface)                      # with H
        view.draw(surface)
        view.hide(surface)
        view.show(surface, held=True)           # holding the right button down
        view.draw(surface)
    finally:
        H.draw_help = old
    assert shown == [H.HelpOverlay.FOOTER, H.HelpOverlay.HELD]


def test_the_idle_hint_names_the_keys_that_open_the_help():
    assert "H" in H.IDLE_HINT and "?" not in H.IDLE_HINT


def test_what_closes_the_help():
    key = lambda k: p.event.Event(p.KEYDOWN, key=k, mod=0)
    assert H.HelpOverlay.closes(key(p.K_h)) and H.HelpOverlay.closes(key(p.K_ESCAPE))
    assert H.HelpOverlay.closes(p.event.Event(p.MOUSEBUTTONDOWN, button=1, pos=(0, 0)))
    assert H.HelpOverlay.closes(p.event.Event(p.MOUSEBUTTONUP, button=3, pos=(0, 0)))
    assert not H.HelpOverlay.closes(key(p.K_s))


def test_the_hint_line_says_what_the_icon_under_the_pointer_does():
    assert H.hint_text(None) == H.IDLE_HINT
    assert H.hint_text(_action("Save", "Save game (S)")) == "S: Save game"
    off = _action("Open", "Open / load game (O) -- analysis only", enabled=False)
    assert H.hint_text(off) == "O: Open / load game  (only in Analysis)"


def test_the_engine_panel_stops_above_the_hint_line():
    from panels.engine_panel import EnginePanel
    engine = EnginePanel()
    try:
        BS.cpu_hint = H.HINT_HEIGHT
        assert engine.rect.bottom == H.hint_rect().top
    finally:
        BS.cpu_hint = 0
    assert engine.rect.height == BS.CPU_HEIGHT           # the other modes: the whole strip


def test_a_note_after_the_key_stays_with_the_text():
    assert H.split_tooltip("Next position (N) -- after a correct answer") == \
        ("Next position, after a correct answer", "N", False)


def test_the_help_of_an_exercise_has_its_buttons_then_the_keys_without_one():
    import exercise_guide as G
    actions = [_action("Solution", "Show solution (S)", icon="hint"),
               _action("CopyFEN", "Copy FEN to clipboard (Shift+F)", icon="copyfen"),
               _action("Menu", "Quit to menu (Q)", icon="home")]
    groups = H.exercise_groups(actions, G.COMMANDS["solve"])
    assert [g for g, _ in groups] == ["Buttons above the board", "Keys", "Help"]
    assert [r.key for r in groups[0][1]] == ["S", "Shift+F", "Q"]
    keys = [r.key for r in groups[1][1]]
    assert "S" not in keys and "Q" not in keys and "Shift+F" not in keys   # already with a button
    assert "H" not in keys                                                 # H is in Help
    assert [r.key for r in groups[2][1]] == ["H", "Right button"]
    assert "Shift+P" in keys and "N" in keys
    assert groups[1][1][0].text[0].isupper()


def test_every_exercise_shows_the_new_help():
    root = Path(__file__).resolve().parent.parent / "modes"
    for name, commands in [("replay", "solve"), ("openings", "opening"),
                           ("endgames", "ending"), ("brainmaster", "question")]:
        text = (root / f"{name}.py").read_text(encoding="utf-8")
        assert f'exercise_groups(toolbar.actions, G.COMMANDS["{commands}"])' in text, name
        assert "help_view.show(app.screen)" in text and "draw_help_overlay" not in text, name


def test_the_analysis_engine_strip_says_how_to_turn_it_on():
    text = PLAY_GAME.read_text(encoding="utf-8")
    start, end = text.index("BS.engine.off_text = BS.OFF_TEXTS"), text.index('BS.engine.off_text = ""')
    assert start < end                                    # set for the board, forgotten at the end
    assert "engine_panel.show_off(app.screen)" in text[start:end]
