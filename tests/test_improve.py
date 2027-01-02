"""Account resolution for the "Improve from your games" wizard.

The wizard covers Chess.com and Lichess, and the same person normally has a
different handle on each: which accounts a run works on comes from the Site
selector plus whichever handle fields are filled in.
"""
from modes.improve import _accounts


def test_single_site_uses_only_its_own_handle():
    assert _accounts("hires", "gaelazzo", "chesscom") == [("chesscom", "hires")]
    assert _accounts("hires", "gaelazzo", "lichess") == [("lichess", "gaelazzo")]


def test_both_runs_the_two_accounts_in_menu_order():
    assert _accounts("hires", "gaelazzo", "both") == [("chesscom", "hires"),
                                                      ("lichess", "gaelazzo")]


def test_both_with_one_handle_missing_still_runs_the_other():
    # a lichess-only player leaves the Chess.com field empty: that must not be
    # an error, it is simply one account
    assert _accounts("", "gaelazzo", "both") == [("lichess", "gaelazzo")]
    assert _accounts("hires", None, "both") == [("chesscom", "hires")]


def test_blank_handles_are_stripped_and_dropped():
    assert _accounts("   ", "gaelazzo", "both") == [("lichess", "gaelazzo")]
    assert _accounts(" hires ", "", "chesscom") == [("chesscom", "hires")]


def test_no_usable_handle_yields_nothing_to_do():
    # the caller turns this into "Enter the user name for the site you chose"
    assert _accounts("", "", "both") == []
    assert _accounts("", "gaelazzo", "chesscom") == []   # wrong field filled in
    assert _accounts(None, None, "lichess") == []


def test_the_menu_shows_the_user_field_of_the_site_chosen():
    from modes.improve import _sites_of
    assert _sites_of("chesscom") == ["chesscom"]
    assert _sites_of("lichess") == ["lichess"]
    assert _sites_of("both") == ["chesscom", "lichess"]


def test_the_menu_opens_on_the_last_site_chosen():
    from modes.improve import _default_site
    assert _default_site("both", "hires", None) == "both"
    assert _default_site(None, None, "gaelazzo") == "lichess"      # the first time: the one user known
    assert _default_site(None, "hires", "gaelazzo") == "chesscom"
    assert _default_site("nonsense", None, None) == "chesscom"


def test_site_first_then_only_its_user(monkeypatch):
    import pygame as p
    import state
    from modes import improve
    p.init()
    p.display.set_mode((400, 300))
    monkeypatch.setattr(state, "save_user_prefs", lambda: None)
    monkeypatch.setitem(improve.positionParameters, "improve_site", "lichess")
    menu = improve.buildImproveMenu(400, 300)
    widgets = [w for w in menu.get_widgets() if w.get_title().endswith(": ")]
    titles = [w.get_title() for w in widgets]
    assert titles[:3] == ["Site: ", "Chess.com user: ", "Lichess user: "]
    site, chesscom, lichess = widgets[:3]
    assert lichess.is_visible() and not chesscom.is_visible()
    site.set_value(2)                                  # Both
    site.change(*site.get_value()[0][1:])              # as when the user moves it
    assert lichess.is_visible() and chesscom.is_visible()
    assert improve.positionParameters["improve_site"] == "both"
    site.set_value(0)                                  # Chess.com
    site.change(*site.get_value()[0][1:])
    assert chesscom.is_visible() and not lichess.is_visible()
