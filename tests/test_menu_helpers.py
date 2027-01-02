import menu_helpers as mh
import state


def test_make_updater_casts_int_into_dict():
    d = {}
    upd = mh.make_updater("x", int, target_dict=d)
    upd("5")
    assert d["x"] == 5


def test_make_updater_swallows_bad_cast():
    d = {"x": 5}
    upd = mh.make_updater("x", int, target_dict=d)
    upd("not-a-number")           # ValueError is swallowed
    assert d["x"] == 5            # unchanged


def test_make_updater_empty_string_becomes_none():
    d = {}
    upd = mh.make_updater("name", str, target_dict=d)
    upd("Bob")
    assert d["name"] == "Bob"
    upd("")
    assert d["name"] is None


def test_make_updater_validator_rejects():
    d = {}
    upd = mh.make_updater("v", int, target_dict=d, validator=lambda v: v > 0)
    upd("3")
    assert d["v"] == 3
    upd("-1")                     # rejected by validator
    assert d["v"] == 3


def test_make_updater_writes_to_state_when_no_dict():
    upd = mh.make_updater("num_moves_to_show", int)   # target_dict None -> state
    upd("7")
    assert state.num_moves_to_show == 7               # restored by autouse fixture


def test_make_selector_updater():
    d = {}
    upd = mh.make_selector_updater("k", target_dict=d)
    upd([("White", 1)], 0)
    assert d["k"] == 1


def test_make_bool_selector_updater():
    d = {}
    upd = mh.make_bool_selector_updater("b", d)
    upd([("On", 1)], 0)
    assert d["b"] is True
    upd([("Off", 0)], 0)
    assert d["b"] is False


def test_get_current_color_index():
    state.positionParameters["color"] = "w"
    assert mh.getCurrentColorIndex() == 0
    state.positionParameters["color"] = "b"
    assert mh.getCurrentColorIndex() == 1
    state.positionParameters["color"] = None
    assert mh.getCurrentColorIndex() == 2


def _menus():
    import pygame as p
    import pygame_menu
    p.init()
    p.display.set_mode((400, 300))
    root = pygame_menu.Menu("Root", 400, 300)
    sub = pygame_menu.Menu("Sub", 400, 300)
    sub.add.text_input("Player: ")
    back = sub.add.button("Back", pygame_menu.events.BACK)
    root.add.button("Go", sub)
    root.add.button("Quit")
    return root, sub, back


def test_a_q_typed_in_a_field_is_a_letter():
    root, sub, back = _menus()
    assert not mh.typing_in(root)            # on a button: "q" quits the program
    root.get_selected_widget().apply()       # opens the submenu, on its text field
    assert root.get_current() is sub
    assert mh.typing_in(root)                # "q" is a letter of the name
    sub.select_widget(back)
    assert not mh.typing_in(root)


def test_the_lichess_token_is_not_shown():
    import ast
    from pathlib import Path
    tree = ast.parse((Path(__file__).resolve().parent.parent / "chessMain.py").read_text(encoding="utf-8"))
    calls = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "text_input"
             and "Lichess token" in ast.unparse(c.args[0])]
    assert calls
    for c in calls:
        kw = {k.arg: k.value for k in c.keywords}
        assert getattr(kw.get("password"), "value", None) is True     # asterisks while typing
        assert getattr(kw.get("default"), "value", None) == ""        # the token saved is not put in the field


def test_a_choice_shows_what_is_chosen_on_its_button():
    import pygame_menu
    _menus()
    menu = pygame_menu.Menu("Choice", 400, 300)
    labels = []
    button = mh.add_choice(menu, "Learning base: ", "hires_openings", lambda: None, labels)
    assert button.get_title() == "Learning base: hires_openings"
    labels[0].set_title("openings")           # what the choosers do after a pick
    assert button.get_title() == "Learning base: openings"
    empty = mh.add_choice(menu, "Course: ", None, lambda: None, [])
    assert empty.get_title() == "Course: none (click to choose)"
    assert len(menu.get_widgets()) == 2        # one button each, no label under it


def test_a_slider_says_its_value_in_its_name():
    import pygame_menu
    _menus()
    menu = pygame_menu.Menu("Slider", 400, 300)
    seen = []
    slider = mh.value_slider(menu, "Plans shown", 3, seen.append, range_values=(1, 6), increment=1)
    assert slider.get_title() == "Plans shown: 3"
    slider.set_value(5)
    slider.change()                            # as when the user moves it
    assert slider.get_title() == "Plans shown: 5"
    assert seen == [5]
    share = mh.value_slider(menu, "Share", 0.15, range_values=(0.05, 0.4), increment=0.01,
                            value_format=lambda x: f"{x*100:.0f}%")
    assert share.get_title() == "Share: 15%"


def test_menu_entries_are_words_not_names_of_the_code():
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "chessMain.py").read_text(encoding="utf-8")
    titles = re.findall(r"\.add\.(?:text_input|selector|button|range_slider)\(\s*['\"]([^'\"]+)", text)
    titles += re.findall(r"value_slider\(\w+, ['\"]([^'\"]+)", text)
    assert titles
    for t in titles:
        assert not re.search(r"[a-z][A-Z]|_", t.replace("BrainMaster", "")), t   # movesToAnalyze, base_url
        assert not t[0].islower(), t                          # "player:"
