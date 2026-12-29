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


def _risposta_tb(board, ottimale, patta=None):
    """A service answer: the position is a win; `ottimale` wins fastest, every
    other move wins slower, `patta` (one that hangs the queen) draws."""
    mosse = []
    for m in board.legal_moves:
        b = board.copy()
        b.push(m)
        if m.uci() == ottimale:
            cat, dtz = "loss", -5
        elif m.uci() == patta or b.is_stalemate() or b.is_insufficient_material():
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
    internet["https://tablebase.lichess.ovh/"] = (200, _risposta_tb(b, "h1h5", patta="h1e4"))
    s = esegui(finali.inizia("kqk"))["stato"]
    assert s["umano"] and s["wdl"] == 2 and s["pezzi"] == 3
    assert s["obiettivo"] == "win" and s["tocca"] == "White" and s["titolo"] == "kqk"
    assert not s["senza_rete"] and s["base"] == "endgames_kqk"
    r = esegui(finali.mossa("h1", "e4"))                   # Qe4+?? Kxe4: a draw
    assert r["esito"] == "sbagliata"
    assert r["stato"]["messaggio"] == ("Wrong move: it turns the win into a draw. "
                                       "Saved in endgames_kqk, to review in Solve positions")
    assert r["stato"]["fen"] == b.fen()                     # never pushed
    assert r["stato"]["sbagliate"] == 1
    r = esegui(finali.mossa("h1", "e4"))                   # the second time: no "saved"
    assert r["stato"]["messaggio"] == "Wrong move: it turns the win into a draw"
    lb = learningBases["endgames_kqk"]
    assert [p.ok for p in lb.positions.values()] == ["h1h5"]


def test_endgame_a_slower_win_is_accepted_with_a_note(internet, cartelle):
    """The web's rule: a move that keeps the win is right, the faster one is named."""
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", KQK)
    b = chess.Board("8/8/8/4k3/8/8/8/4K2Q w - - 0 1")
    internet["https://tablebase.lichess.ovh/"] = (200, _risposta_tb(b, "h1h5"))
    esegui(finali.inizia("kqk"))
    r = esegui(finali.mossa("h1", "h2"))                   # keeps the win, but slower
    assert r["esito"] == "giusta" and not r["stato"]["umano"]
    assert r["stato"]["messaggio"] == "Wins, but Qh5+ was faster"
    assert r["stato"]["sbagliate"] == 0 and r["stato"]["linea"] == "1.Qh2+"
    assert not learningBases["endgames_kqk"].positions       # nothing to review


def test_endgame_goal_and_result():
    finali.S.update(umano=chess.WHITE)
    assert finali._esito("1-0", "win") == ("Won: goal reached", True)
    assert finali._esito("1/2-1/2", "win") == ("Drawn: the goal was to win", False)
    assert finali._esito("1/2-1/2", "draw") == ("Drawn: goal reached", True)
    assert finali._esito("0-1", "draw") == ("Lost: the goal was to hold the draw", False)
    assert finali._esito("1-0", "draw") == ("Won: even better than the draw", True)
    finali.S.update(umano=chess.BLACK)
    assert finali._esito("0-1", None) == ("Won", True)


def test_endgame_verdicts_in_plain_words():
    b = chess.Board()
    assert finali._perche("WDL drop +2->+0 (DTZ 5->0)", b) == "it turns the win into a draw"
    assert finali._perche("WDL drop +0->-2 (DTZ 0->3)", b) == "it turns the draw into a loss"
    assert finali._perche("WDL drop +2->+1 (DTZ 5->90)", b) == "the win slips away: the 50-move rule saves the defender"
    assert finali._perche("stalemate forced (WDL pre +2) -- ERROR", b) == "stalemate, a draw"
    assert finali._perche("Eng 500cp -> 120cp (drop 380)", b) == "the engine's evaluation drops from +5.0 to +1.2"


def test_endgame_title_from_the_file():
    import chess.pgn
    g = chess.pgn.Game()
    g.headers.update(Event="Lucena: build a bridge")
    assert finali._titolo(g, 3) == "Lucena: build a bridge"
    g.headers.update(White="King + Queen vs King", Black="mate technique")
    assert finali._titolo(g, 3) == "King + Queen vs King - mate technique"
    assert finali._titolo(chess.pgn.Game(), 3) == "Position 3"


def test_the_basic_endgames_are_legal_and_named():
    """web/dati/basic_endgames.pgn, offered to every visitor: each position legal,
    not over, with its name."""
    import io
    import pathlib
    import chess.pgn
    testo = (pathlib.Path(__file__).resolve().parents[2] / "web" / "dati" / "basic_endgames.pgn").read_text("utf-8")
    pgn = io.StringIO(testo)
    nomi = []
    while (g := chess.pgn.read_game(pgn)) is not None:
        b = g.board()
        assert b.is_valid() and not b.is_game_over(), g.headers["Event"]
        assert len(b.piece_map()) <= 7
        nomi.append(finali._titolo(g, 0))
    assert len(nomi) == 15 and "Lucena: build a bridge" in nomi


def test_endgame_opponent_and_engine_fallback(internet, motore, cartelle):
    """Without the service the desktop rule applies: the engine judges (2 s
    evaluations) and replies (0.5 s)."""
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", KQK)
    internet["https://tablebase.lichess.ovh/"] = (503, "")
    s = esegui(finali.inizia("kqk"))["stato"]
    assert s["senza_rete"] and s["obiettivo"] is None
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
    r = esegui(finali.inizia("none"))
    assert not r["ok"] and r["messaggio"] == "none has no positions"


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


# ================================================================== what the desktop had and the page lacked (29/12/2026)
def test_openings_take_back_to_play_the_move_again(cartelle):
    """Z or Left on the desktop: back to the user's previous turn; the line is counted once."""
    scrivi_pgn(cartelle / "openings", "rep.pgn", "[Event \"r\"]\n\n1. e4 e5 2. Nf3 *\n")
    aperture.inizia("rep", salta=False, num_mosse=0)
    aperture.mossa("e2", "e4")
    s = aperture.mossa("g1", "f3")["stato"]
    assert s["finita"] and s["linee"] == 1
    s = aperture.indietro()["stato"]
    assert s["umano"] and not s["finita"] and s["linea"] == "1.e4 e5"
    s = aperture.indietro()["stato"]                       # past the computer's reply, to your first move
    assert s["umano"] and s["fen"] == chess.STARTING_FEN
    aperture.mossa("e2", "e4")
    s = aperture.mossa("g1", "f3")["stato"]
    assert s["finita"] and (s["linee"], s["al_primo"]) == (1, 1)
    assert "1. e4 e5 2. Nf3" in aperture.pgn()
    aperture.prossima()
    while aperture.indietro()["ok"]:
        pass
    assert not aperture.indietro()["ok"]


def test_openings_take_back_as_black_lets_the_computer_play_again(cartelle):
    scrivi_pgn(cartelle / "openings", "rep.pgn", "[Event \"r\"]\n\n1. e4 e5 2. Nf3 Nc6 *\n")
    aperture.inizia("rep", colore="b", salta=False, num_mosse=0)
    aperture.mossa("e7", "e5")
    s = aperture.indietro()["stato"]
    assert s["umano"] and s["linea"] == "1.e4"           # the computer's 1.e4 is played again


# a repertoire for Black: the variations are White's alternatives
NERO = """[Event "sicilian"]

1. e4 (1. d4 d5) 1... c5 2. Nf3 (2. c3 d5) 2... d6 *
"""


def test_study_as_opening_the_game_of_analysis(cartelle):
    """Study as opening: the game of Analysis as it is, not saved, with its variations."""
    import analisi
    try:
        analisi.nuova()
        r = aperture.inizia_partita()
        assert not r["ok"] and r["messaggio"].startswith("The game has no moves")
        analisi.carica_pgn(NERO)
        r = aperture.inizia_partita(salta=False, num_mosse=0)
        s = r["stato"]
        assert r["ok"] and s["colore"] == "b" and s["file"] == "analysis" and s["cartella"] is None
        assert s["messaggio"] == "You play Black: the main line is yours, the variations are the opponent's answers"
        assert s["umano"] and s["linea"] in ("1.e4", "1.d4")   # the computer played one of White's moves
        assert "openings_analysis" in learningBases
        if s["linea"] == "1.e4":
            s = aperture.mossa("c7", "c5")["stato"]
            assert s["linea"] in ("1.e4 c5 2.Nf3", "1.e4 c5 2.c3")
        # the game of a file keeps the file's name, for the base of the mistakes
        scrivi_pgn(cartelle / "pgn", "mie.pgn", NERO)
        assert analisi.apri("pgn", "mie", 0)["ok"]
        s = aperture.inizia_partita(colore="w", salta=False)["stato"]
        assert s["file"] == "mie" and s["colore"] == "w" and s["messaggio"] is None and "openings_mie" in learningBases
    finally:
        analisi.nuova()


def test_games_with_variations_of_the_folder_pgn_are_repertoires(cartelle):
    import analisi
    scrivi_pgn(cartelle / "pgn", "con.pgn", "[Event \"a\"]\n\n1. e4 e5 *\n\n" + REPERTORIO)
    scrivi_pgn(cartelle / "pgn", "senza.pgn", "[Event \"b\"]\n\n1. e4 e5 2. Nf3 *\n")
    assert aperture.con_varianti("pgn") == ["con"]
    assert aperture.colore_del_file("con", "pgn") == "w"
    s = aperture.inizia("con", salta=False, cartella="pgn")["stato"]
    assert s["cartella"] == "pgn" and s["file"] == "con" and s["colore"] == "w" and s["umano"]
    assert s["messaggio"].startswith("You play White: the main line is yours")
    # in the list of the games of a file (O) the games with variations are marked
    assert [p["varianti"] for p in analisi.partite("pgn", "con")["partite"]] == [False, True]
    assert [p["varianti"] for p in analisi.partite("pgn", "senza")["partite"]] == [False]


def test_drills_give_their_pgn(cartelle):
    scrivi_pgn(cartelle / "endgames", "kqk.pgn", "[Event \"x\"]\n[FEN \"8/8/8/4k3/8/8/8/4K2Q w - - 0 1\"]\n[SetUp \"1\"]\n\n*\n")
    esegui(finali.inizia("kqk"))
    assert '[FEN "8/8/8/4k3/8/8/8/4K2Q w - - 0 1"]' in finali.AZIONI["pgn"]()
    finali.esci()
    assert finali.AZIONI["pgn"]() == ""


def test_play_look_back_the_game_waits_then_goes_on(motore):
    gioco.inizia("w", 1500)
    gioco.mossa("e2", "e4")
    esegui(gioco.risposta())
    gioco.mossa("d2", "d4")
    esegui(gioco.risposta())
    fine = gioco.stato()["fen"]
    s = gioco.AZIONI["inizio"]()["stato"]
    assert s["fen"] == chess.STARTING_FEN and not s["alla_fine"] and not s["umano"]
    assert s["messaggio"].startswith("Looking back")
    assert not gioco.mossa("e2", "e4")["ok"]               # the game waits
    assert gioco.AZIONI["bersagli"]("e2") == []
    before = len(motore.chiamate)
    esegui(gioco.risposta())
    assert len(motore.chiamate) == before                  # the computer waits too
    s = gioco.AZIONI["avanti"]()["stato"]
    assert s["ultima"] == ["e2", "e4"]
    s = gioco.AZIONI["guarda_indietro"]()["stato"]
    assert s["fen"] == chess.STARTING_FEN
    s = gioco.AZIONI["fine"]()["stato"]
    assert s["fen"] == fine and s["alla_fine"] and s["umano"]
    s = gioco.AZIONI["vai"](0)["stato"]
    assert s["ultima"] == ["e2", "e4"]
    s = gioco.indietro()["stato"]                          # Take back while looking back: from the end
    assert s["alla_fine"] and len([x for x in s["token"] if x["t"] == "m"]) == 2


def test_play_from_an_earlier_position(motore):
    gioco.inizia("w", 1500)
    gioco.mossa("e2", "e4")
    esegui(gioco.risposta())
    gioco.mossa("d2", "d4")
    esegui(gioco.risposta())
    gioco.AZIONI["vai"](1)                                 # after 1...(reply): your move
    s = gioco.da_qui()["stato"]
    assert s["alla_fine"] and s["umano"] and len([x for x in s["token"] if x["t"] == "m"]) == 2
    assert not gioco.da_qui()["ok"]                        # already at the end
    gioco.AZIONI["vai"](0)                                 # after 1.e4: the computer's turn
    s = gioco.da_qui()["stato"]
    assert not s["umano"] and not s["finita"]
    s = esegui(gioco.risposta())["stato"]
    assert s["umano"] and len([x for x in s["token"] if x["t"] == "m"]) == 2


def test_play_save_into_a_file_and_coach(motore, cartelle):
    gioco.inizia("w", 1500)
    gioco.mossa("e2", "e4")
    esegui(gioco.risposta())
    assert not gioco.salva(" ")["ok"]
    r = gioco.salva("vs_computer.pgn")
    assert r["ok"] and r["messaggio"].endswith("of vs_computer.pgn")
    testo = (cartelle / "pgn" / "vs_computer.pgn").read_text(encoding="utf-8")
    assert '[White "You"]' in testo and "1. e4" in testo and '[Date "????.??.??"]' not in testo
    r = esegui(gioco.coach())
    assert r["ok"] and r["titolo"].startswith("Coach - ") and r["testo"]
    gioco.AZIONI["inizio"]()
    assert not esegui(gioco.coach())["ok"]                 # the start: no move to review
