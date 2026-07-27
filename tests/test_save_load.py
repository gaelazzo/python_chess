from datetime import datetime

import chess.pgn

import save_load
import state


def test_header_includes_only_filled_fields():
    params = {"white": "Me", "black": "You", "event": "", "site": "Local", "result": ""}
    h = save_load.header_from_playparameters(params)
    # filled fields appear as key/value pairs, empty ones are skipped
    assert h[:6] == ["White", "Me", "Black", "You", "Site", "Local"]
    assert "Event" not in h
    assert "Result" not in h


def test_header_appends_date_and_round():
    h = save_load.header_from_playparameters({"white": "A"})
    assert "Round" in h and h[h.index("Round") + 1] == "*"
    assert "Date" in h
    assert h[h.index("Date") + 1] == datetime.today().strftime("%Y.%m.%d")


def _header_dict(params):
    h = save_load.header_from_playparameters(params)
    return dict(zip(h[::2], h[1::2]))


def _game(**headers):
    g = chess.pgn.Game()
    g.headers.update(headers)
    return g


def test_loading_a_game_adopts_its_headers():
    # stale data from a previous save must not survive the load
    state.playParameters.update(white="Old", black="Older", event="E", site="S",
                                result="1-0")
    save_load.playparameters_from_game(
        _game(White="Kasparov", Black="Karpov", Event="World Ch", Site="Seville",
              Result="1/2-1/2"))
    assert state.playParameters["white"] == "Kasparov"
    assert state.playParameters["black"] == "Karpov"
    assert state.playParameters["event"] == "World Ch"
    assert state.playParameters["site"] == "Seville"
    assert state.playParameters["result"] == "1/2-1/2"


def test_saving_a_loaded_game_keeps_its_date_and_round():
    # analysing a 1987 game and re-saving it must not restamp it as played today
    save_load.playparameters_from_game(
        _game(White="Kasparov", Date="1987.12.18", Round="24"))
    h = _header_dict(state.playParameters)
    assert h["Date"] == "1987.12.18"
    assert h["Round"] == "24"


def test_new_game_gets_today_after_a_loaded_one():
    save_load.playparameters_from_game(_game(Date="1987.12.18", Round="24"))
    save_load.clear_loaded_game_date()
    h = _header_dict(state.playParameters)
    assert h["Date"] == datetime.today().strftime("%Y.%m.%d")
    assert h["Round"] == "*"


def test_playing_a_new_game_keeps_the_configured_player_names():
    # white/black/event/site are menu preferences: starting a game must not
    # blank them, only the loaded game's date is dropped.
    state.playParameters.update(white="Me", black="Engine", event="Play",
                                site="Local")
    save_load.playparameters_from_game(_game(White="Kasparov", Date="1987.12.18"))
    save_load.clear_loaded_game_date()
    assert state.playParameters["white"] == "Kasparov"   # adopted from the load
    assert state.playParameters["date"] == ""            # but the date is reset


def test_setting_up_a_position_clears_the_loaded_game_headers():
    save_load.playparameters_from_game(
        _game(White="Kasparov", Black="Karpov", Event="World Ch", Site="Seville",
              Result="1/2-1/2", Date="1987.12.18", Round="24"))
    save_load.clear_loaded_game_headers(event="Position setup")
    h = _header_dict(state.playParameters)
    # no player / result carried over from the game that happened to be open
    assert "White" not in h and "Black" not in h and "Result" not in h
    assert h["Event"] == "Position setup"
    assert h["Date"] == datetime.today().strftime("%Y.%m.%d")
    assert h["Round"] == "*"


def test_unknown_pgn_placeholders_do_not_leak():
    # python-chess uses "?" / "????.??.??" for absent headers
    save_load.playparameters_from_game(_game())
    assert state.playParameters["white"] == ""
    h = _header_dict(state.playParameters)
    assert h["Date"] == datetime.today().strftime("%Y.%m.%d")
    assert h["Round"] == "*"


def test_position_setup_resets_the_headers_and_the_gameid():
    # the real entry point, not just the helper: building a game from the setup
    # board must detach it from the PGN game that was loaded before.
    import chess
    import position_setup
    save_load.playparameters_from_game(
        _game(White="Kasparov", Black="Karpov", Date="1987.12.18"))
    state.positionParameters["gameid"] = 7
    position_setup._build_game_from_board(chess.Board())
    assert state.positionParameters["gameid"] is None
    assert state.playParameters["white"] == ""
    assert state.playParameters["black"] == ""
    assert state.playParameters["date"] == ""


def test_partial_date_is_preserved():
    # "2024.??.??" still carries the year -- keep it rather than overwrite
    save_load.playparameters_from_game(_game(Date="2024.??.??", Round="3"))
    h = _header_dict(state.playParameters)
    assert h["Date"] == "2024.??.??"
    assert h["Round"] == "3"
