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


def _base(*positions):
    from types import SimpleNamespace
    return SimpleNamespace(positions={i: SimpleNamespace(eco=eco, skip=skip)
                                      for i, (eco, skip) in enumerate(positions)})


def test_an_eco_code_has_the_name_of_its_opening():
    import opening_names
    assert opening_names.eco_name("B07") == "Pirc Defense"
    assert opening_names.eco_name("b12") == "Caro-Kann Defense"
    assert opening_names.eco_name("A00") is None       # Van Geet, Polish, Grob...: no one name
    assert opening_names.eco_name("Z99") is None and opening_names.eco_name(None) is None
    assert mh.opening_title(None) == "all"
    assert mh.opening_title("B12") == "B12 Caro-Kann Defense" and mh.opening_title("A00") == "A00"


def test_the_opening_filter_lists_the_openings_of_the_base_by_family():
    base = _base(("B12", False), ("B12", False), ("B13", False), ("A00", False), ("C42", False),
                 ("B12", True), (None, False))
    choices = mh.opening_choices(base)
    assert choices[0] == ("All openings (6 positions)", None, None)   # the learned one left out
    assert choices[1] == ("A00 (1)", "A00", None)                     # no family: the code alone
    text, value, codes = choices[2]
    assert (text, value) == ("Caro-Kann Defense · B12, B13 (3)", "Caro-Kann Defense")
    assert codes == [("All Caro-Kann Defense (3 positions)", "Caro-Kann Defense"),
                     ("B12 (2)", "B12"), ("B13 (1)", "B13")]
    assert choices[3] == ("Petrov's Defense · C42 (1)", "C42", None)  # one code: chosen at once
    assert len(choices) == 4                                          # no code: only in "all"
    assert mh.opening_choices(_base(("C42", False)))[0] == ("All openings (1 position)", None, None)
    # codes far apart by name: a range A42-B06 would take the ones between
    assert mh.opening_choices(_base(("A42", False), ("B06", False)))[1][0] == "Modern Defense · A42, B06 (2)"


def test_a_family_filter_takes_every_code_of_it():
    import opening_names as O
    assert O.eco_matches("B12", "b12") and not O.eco_matches("B12", "B13")
    assert O.eco_matches("Caro-Kann Defense", "B12") and O.eco_matches("Caro-Kann Defense", "B18")
    assert not O.eco_matches("Caro-Kann Defense", "C42") and not O.eco_matches("Caro-Kann Defense", None)
    assert mh.opening_title("Caro-Kann Defense") == "Caro-Kann Defense"


def test_solve_keeps_only_the_positions_of_the_family(monkeypatch):
    import analyzer
    from types import SimpleNamespace as N
    rows = [N(eco=e, skip=False, fen="x w", ntry=0, successful=0, severity=0) for e in ("B12", "B13", "C42")]
    base = N(positions=dict(enumerate(rows)))
    assert {r.eco for r in analyzer.getPositions(base, {"eco": "Caro-Kann Defense", "color": None})} == {"B12", "B13"}
    assert [r.eco for r in analyzer.getPositions(base, {"eco": "C42", "color": None})] == ["C42"]


def test_changing_base_forgets_an_opening_it_does_not_have(monkeypatch):
    import pygame_menu
    from LearningBase import learningBases
    _menus()
    monkeypatch.setattr(state, "save_user_prefs", lambda: None)
    monkeypatch.setitem(learningBases, "__caro", _base(("B12", False)))
    monkeypatch.setitem(learningBases, "__petrov", _base(("C42", False)))
    monkeypatch.setitem(mh.positionParameters, "base", "__caro")
    monkeypatch.setitem(mh.positionParameters, "eco", "B12")
    menu = pygame_menu.Menu("Solve", 400, 300)
    refresh = mh.addChooseOpening(menu)
    button = menu.get_widgets()[0]
    assert button.get_title() == "Opening: B12 Caro-Kann Defense"
    mh.positionParameters["base"] = "__petrov"
    refresh()
    assert mh.positionParameters["eco"] is None and button.get_title() == "Opening: all"


def test_in_solve_positions_the_base_comes_before_its_openings():
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "chessMain.py").read_text(encoding="utf-8")
    start = text.index("title='Solve positions'")
    assert text.index("addChooseBaseFile(solvePositionsMenu", start) < text.index("addChooseOpening(solvePositionsMenu", start)
    assert "ECO code" not in text[start:text.index("solvePositionsMenu.add.button('Play'", start)]


def test_the_main_menu_has_groups_and_plain_names():
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parent.parent / "chessMain.py").read_text(encoding="utf-8")
    main = text[text.index("app.main_menu = pygame_menu.Menu("):text.index("'Quit', quit_program")]
    assert "add_menu_intro(app.main_menu" in main
    assert re.findall(r'add_heading\(app\.main_menu, "([^"]+)"', main) == ["Play and train", "Your games", "Program"]
    entries = re.findall(r"app\.main_menu\.add\.button\('([^']+)'", main)
    assert "Analysis board" in entries and "What to study next" in entries
    assert not any("/" in e or "Suggestion" in e for e in entries)
