"""Study openings, Endgames and Play on the page (web/py/aperture.py,
finali.py, gioco.py): the desktop's rules with the page's engine and the
Lichess tablebase service."""
import json

import chess
import pytest

from LearningBase import learningBases

import aperture
import finali
import gioco
from conftest import esegui, scrivi_pgn

REPERTORIO = """[Event "rep"]

1. e4 e5 (1... c5 2. Nf3) 2. Nf3 Nc6 (2... d6 3. d4) 3. Bb5 *
"""


@pytest.fixture(autouse=True)
def chiudi():
    yield
    aperture.esci()
    finali.esci()
    gioco.esci()
    finali.TABELLA.valori.clear()
    finali.TABELLA.chieste.clear()


# ================================================================== openings
def test_colour_from_the_file_and_replay_from_the_start(cartelle):
    scrivi_pgn(cartelle / "openings", "rep.pgn", REPERTORIO)
    assert aperture.colore_del_file("rep") == "w"
    s = aperture.inizia("rep", salta=False)["stato"]
    assert s["colore"] == "w" and s["umano"] and s["fen"] == chess.STARTING_FEN
    assert "openings_rep" in learningBases


def test_right_move_gets_a_stored_reply_and_wrong_moves_are_logged(cartelle):
    scrivi_pgn(cartelle / "openings", "rep.pgn", REPERTORIO)
    aperture.inizia("rep", salta=False, num_mosse=0)
    r = aperture.mossa("d2", "d4")
    assert r["esito"] == "sbagliata" and r["stato"]["fen"] == chess.STARTING_FEN
    assert r["stato"]["messaggio"] == "Not the right move: saved in openings_rep, to review in Solve positions"
    lb = learningBases["openings_rep"]
    assert [p.ok for p in lb.positions.values()] == ["e2e4"]
    r = aperture.mossa("d2", "d4")
    assert r["stato"]["messaggio"] == "Not the right move: try again"
    r = aperture.mossa("d2", "d4")
    assert r["casella"] == "e2" and r["stato"]["messaggio"] == "Not the right move. Hint: the piece on e2"
    assert r["stato"]["sbagliate"] == 3 and r["stato"]["base"] == "openings_rep"
    r = aperture.mossa("e2", "e4")
    assert r["esito"] == "giusta"
    risposta = chess.Board(r["stato"]["fen"])
    assert risposta.turn == chess.WHITE                    # the computer answered
    assert r["stato"]["ultima"] in (["e7", "e5"], ["c7", "c5"])
    assert r["stato"]["linea"] in ("1.e4 e5", "1.e4 c5") and r["stato"]["tocca"] == "White"


def test_line_to_the_end_then_complete_and_counted(cartelle):
    scrivi_pgn(cartelle / "openings", "rep.pgn", "[Event \"r\"]\n\n1. e4 e5 2. Nf3 *\n")
    aperture.inizia("rep", salta=False, num_mosse=0)
    aperture.mossa("e2", "e4")
    r = aperture.mossa("g1", "f3")
    s = r["stato"]
    assert s["finita"] and s["messaggio"] == "Line complete" and s["linea"] == "1.e4 e5 2.Nf3"
    assert (s["linee"], s["al_primo"], s["sbagliate"]) == (1, 1, 0)
    aperture.prossima()
    aperture.mossa("d2", "d4")                             # a miss: the line is not right at the first try
    aperture.mossa("e2", "e4")
    s = aperture.mossa("g1", "f3")["stato"]
    assert (s["linee"], s["al_primo"], s["sbagliate"]) == (2, 1, 1)
    s = aperture.inizia("rep", salta=False)["stato"]       # Start: a new session
    assert (s["linee"], s["al_primo"], s["sbagliate"]) == (0, 0, 0)


def test_continuation_past_the_book_uses_the_engine(cartelle, motore):
    scrivi_pgn(cartelle / "openings", "rep.pgn", "[Event \"r\"]\n\n1. e4 e5 *\n")
    aperture.inizia("rep", salta=True, num_mosse=2)
    r = aperture.mossa("e2", "e4")
    assert r["stato"]["in_continua"] and not r["stato"]["fuori_libro"]
    c = esegui(aperture.continua())                         # 1...e5 from the line
    assert c["altre"] == 1 and c["stato"]["fuori_libro"]
    c = esegui(aperture.continua())                         # then the engine
    assert c["altre"] == 0 and c["stato"]["finita"]
    assert len(motore.chiamate) == 1 and motore.chiamate[0][1]["movetime"] == 1000


def test_hint_and_missing_file(cartelle):
    r = aperture.inizia("none")
    assert not r["ok"] and r["messaggio"] == "none has no games"
    assert aperture.colore_del_file("") is None
    scrivi_pgn(cartelle / "openings", "rep.pgn", REPERTORIO)
    aperture.inizia("rep", salta=False)
    assert aperture.suggerimento()["stato"]["messaggio"] == "Hint: e4"


def test_skip_lead_in_starts_at_a_user_turn(cartelle):
    scrivi_pgn(cartelle / "openings", "rep.pgn", REPERTORIO)
    for _ in range(10):
        s = aperture.inizia("rep", salta=True)["stato"]
        assert s["umano"] and chess.Board(s["fen"]).turn == chess.WHITE


# ================================================================== endgames
KQK = "[Event \"kqk\"]\n[FEN \"8/8/8/4k3/8/8/8/4K2Q w - - 0 1\"]\n[SetUp \"1\"]\n\n*\n"


def _risposta_tb(board, ottimale):
    """A service answer: every move a draw except `ottimale` (win, short dtz)
    and the one that hangs the queen... kept simple: the position is a win."""
    mosse = []
    for m in board.legal_moves:
        b = board.copy()
        b.push(m)
        if m.uci() == ottimale:
            cat, dtz = "loss", -5
        elif b.is_stalemate() or b.is_insufficient_material():
            cat, dtz = "draw", 0
        else:
            cat, dtz = "loss", -11
        mosse.append({"uci": m.uci(), "category": cat, "dtz": dtz})
    return {"category": "win", "dtz": 6, "moves": mosse}


def test_tablebase_answers_are_probed_like_syzygy(internet):
    b = chess.Board("8/8/8/4k3/8/8/8/4K2Q w - - 0 1")
    internet["https://tablebase.lichess.ovh/"] = (200, _risposta_tb(b, "h1h5"))
    esegui(finali.TABELLA.prepara(b))
    assert finali.TABELLA.probe_wdl(b) == 2 and finali.TABELLA.probe_dtz(b) == 6
    figlio = b.copy()
    figlio.push_uci("h1h5")
    assert finali.TABELLA.probe_wdl(figlio) == -2 and finali.TABELLA.probe_dtz(figlio) == -5
    import syzygy_helper as SH
    assert SH.best_tb_move(b).uci() == "h1h5"               # the desktop's choice, on the page's table
    with pytest.raises(KeyError):
        finali.TABELLA.probe_wdl(chess.Board())
    assert SH.probe_wdl(chess.Board("8/8/8/8/8/8/8/K6k w - - 0 1")) is None   # not asked: None, as a missing table


def test_endgame_judges_by_the_tablebase_and_logs_mistakes(internet, cartelle):
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", KQK)
    b = chess.Board("8/8/8/4k3/8/8/8/4K2Q w - - 0 1")
    internet["https://tablebase.lichess.ovh/"] = (200, _risposta_tb(b, "h1h5"))
    s = esegui(finali.inizia("kqk"))["stato"]
    assert s["umano"] and s["wdl"] == 2 and s["pezzi"] == 3
    r = esegui(finali.mossa("h1", "h2"))                   # keeps the win but slower: not optimal
    assert r["esito"] == "sbagliata" and r["stato"]["messaggio"].startswith("Wrong move: not optimal")
    assert r["stato"]["fen"] == b.fen()                     # never pushed
    lb = learningBases["endgames_kqk"]
    assert [p.ok for p in lb.positions.values()] == ["h1h5"]
    r = esegui(finali.mossa("h1", "h5"))
    assert r["esito"] == "giusta" and not r["stato"]["umano"]


def test_endgame_opponent_and_engine_fallback(internet, motore, cartelle):
    """Without the service the desktop rule applies: the engine judges (2 s
    evaluations) and replies (0.5 s)."""
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", KQK)
    internet["https://tablebase.lichess.ovh/"] = (503, "")
    esegui(finali.inizia("kqk"))
    r = esegui(finali.mossa("h1", "h5"))
    assert r["esito"] == "giusta"
    assert {c[1]["movetime"] for c in motore.chiamate} == {2000}
    motore.chiamate.clear()
    r = esegui(finali.risposta())
    assert r["stato"]["umano"]
    assert motore.chiamate[0][1]["movetime"] == 500
    h = esegui(finali.suggerimento())["stato"]["messaggio"]
    assert h.startswith("Hint: ")


def test_endgame_hanging_the_queen_is_wrong_for_the_engine(internet, motore, cartelle):
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", "[Event \"x\"]\n[FEN \"8/8/8/4k3/8/8/8/4K2Q w - - 0 1\"]\n[SetUp \"1\"]\n\n*\n")
    internet["https://tablebase.lichess.ovh/"] = (503, "")
    esegui(finali.inizia("kqk"))
    r = esegui(finali.mossa("h1", "e4"))                   # Qe4+?? Kxe4
    assert r["esito"] == "sbagliata"


def test_endgame_file_missing():
    assert not esegui(finali.inizia("none"))["ok"]


# ================================================================== play
def test_play_white_then_the_engine_answers_with_the_strength(motore):
    s = gioco.inizia("w", 1500)["stato"]
    assert s["umano"] and s["giocatori"]["White"] == "You" and s["giocatori"]["Black"] == "Hires Chess 1500"
    assert gioco.mossa("e2", "e4")["ok"]
    assert not gioco.mossa("d2", "d4")["ok"]               # not your turn
    s = esegui(gioco.risposta())["stato"]
    assert s["umano"] and chess.Board(s["fen"]).turn == chess.WHITE
    assert motore.chiamate[-1][1] == {"movetime": 100, "multipv": 1, "elo": 1500}


def test_play_black_elo_max_take_back(motore):
    s = gioco.inizia("b", 2000, elo_max=True)["stato"]
    assert s["nero_sotto"] and not s["umano"]
    s = esegui(gioco.risposta())["stato"]
    assert "elo" not in motore.chiamate[-1][1]
    mossa = [m for m in chess.Board(s["fen"]).legal_moves][0]
    gioco.mossa(chess.square_name(mossa.from_square), chess.square_name(mossa.to_square))
    esegui(gioco.risposta())
    s = gioco.indietro()["stato"]
    # back to your turn after the engine's first move; the moves taken back are
    # gone (one line, as a game against the computer on the sites)
    assert s["umano"] and chess.Board(s["fen"]).fullmove_number == 1
    assert [x["cur"] for x in s["token"] if x["t"] == "m"] == [True]
    assert not s["mosse_tue"]
    r = gioco.indietro()                       # nothing of yours left: the engine's first move stays
    assert not r["ok"] and r["stato"]["fen"] == s["fen"]


def test_take_back_then_another_move_leaves_one_line(motore):
    gioco.inizia("w", 1500)
    gioco.mossa("e2", "e4")
    esegui(gioco.risposta())
    gioco.indietro()
    gioco.mossa("d2", "d4")
    s = esegui(gioco.risposta())["stato"]
    assert not any(x["t"] == "(" for x in s["token"])
    assert [x["san"] for x in s["token"] if x["t"] == "m"][0] == "d4"
    assert "e4" not in gioco.pgn()


def test_resign_ends_the_game(motore):
    gioco.inizia("b", 1500)
    assert not gioco.in_corso()                     # no move of yours yet: nothing to lose
    esegui(gioco.risposta())
    b = chess.Board(gioco.stato()["fen"])
    m = next(iter(b.legal_moves))
    gioco.mossa(chess.square_name(m.from_square), chess.square_name(m.to_square))
    assert gioco.in_corso()
    s = gioco.abbandona()["stato"]
    assert s["finita"] and s["abbandonata"] and not s["umano"]
    assert s["risultato"] == "You resigned: the computer wins"
    assert not gioco.in_corso()
    assert not gioco.abbandona()["ok"] and not gioco.indietro()["ok"]
    assert not gioco.mossa("e7", "e5")["ok"]
    assert esegui(gioco.risposta())["stato"]["fen"] == s["fen"]       # the computer does not move either
    testo = gioco.pgn()
    assert '[Result "1-0"]' in testo and '[Termination "You resigned"]' in testo


def test_play_follows_the_opening_book(cartelle, monkeypatch):
    scrivi_pgn(cartelle / "openings", "rep.pgn", "[Event \"r\"]\n\n1. e4 c5 *\n")
    import guide_book
    monkeypatch.setattr(guide_book, "DEVIATION", 0.0)
    gioco.inizia("w", 1500, apertura="rep")
    gioco.mossa("e2", "e4")
    s = esegui(gioco.risposta())["stato"]
    assert s["ultima"] == ["c7", "c5"]


def test_play_result_and_pgn(motore):
    gioco.inizia("b", 1500)
    for da, a in (("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")):
        gioco.S["tavola"].gioca(da, a)
    s = gioco.stato()
    assert s["risultato"] == "You win" and not s["umano"]
    assert '[Result "0-1"]' in gioco.pgn()
