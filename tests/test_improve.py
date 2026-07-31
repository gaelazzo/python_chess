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
