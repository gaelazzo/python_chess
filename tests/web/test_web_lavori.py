"""The long jobs of the page (web/py/lavori.py).

The analysis of games is a port of analyzer.PgnAnalyzer where only the waits
for the engine are async: on the same engine answers it must build the same
learning base as the desktop, move the same per-nick watermark, and stop as
the desktop stops."""
import json
import os
from datetime import date

import analyzer
import pgngamelist
from LearningBase import LearningBase, learningBases

import lavori
from conftest import esegui, scrivi_pgn

PARTITE = """[Event "g1"]
[White "me"]
[Black "other"]
[Result "0-1"]
[Date "2026.11.01"]
[ECO "C20"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Nd4 4. Nxe5 Qg5 5. Nxf7 Qxg2 6. Rf1 Qxe4+ 7. Be2 Nf3# 0-1

[Event "g2"]
[White "other"]
[Black "me"]
[Result "1-0"]
[Date "2026.11.05"]
[ECO "C50"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. O-O Qh4 5. Nxh4 Bxf2+ 6. Rxf2 d6 1-0

[Event "g3"]
[White "me"]
[Black "other"]
[Result "1-0"]
[Date "2026.12.10"]
[ECO "C20"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


def _base(nome, use_book=False):
    lb = LearningBase(20, 80, 0.1, use_book)
    lb.setFileName(nome)
    learningBases[nome] = lb
    return lb


def _istantanea(lb):
    return sorted((z, json.dumps(vars(p), sort_keys=True, default=str)) for z, p in lb.positions.items())


def test_same_base_as_the_desktop(motore, pagina, cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    desktop, web = _base("desk"), _base("web")
    analyzer.analyzePgn("games", "me", desktop)
    esegui(lavori.analizza_pgn("games", "me", web, "test", 3))
    assert _istantanea(web) == _istantanea(desktop)
    assert len(web.positions) > 0
    # the game and, after two games, the time left
    assert pagina.righe[-3:] == ["test: game 1 of 3", "test: game 2 of 3", "test: game 3 of 3 · less than a minute left"]


def test_same_watermark_and_rerun_dedup(motore, cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    desktop, web = _base("desk"), _base("web")
    analyzer.analyzePgn("games", "me", desktop, use_analyzed_range=True)
    esegui(lavori.analizza_pgn("games", "me", web, "x", 3, use_analyzed_range=True))
    assert web.lastAnalyzed("me") == desktop.lastAnalyzed("me") == date(2026, 12, 10)
    assert analyzer.countGamesToAnalyze(os.path.join(pgngamelist.PGN_FOLDER, "games.pgn"), "me", web) == 0


def test_eco_filter_and_min_date(motore, cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    for kw in ({"eco": "C50"}, {"min_date": date(2026, 12, 1)}):
        desktop, web = _base("desk"), _base("web")
        analyzer.analyzePgn("games", "me", desktop, **kw)
        esegui(lavori.analizza_pgn("games", "me", web, "x", 0, **kw))
        assert _istantanea(web) == _istantanea(desktop)


def test_stop_keeps_what_was_done_and_does_not_move_the_watermark(motore, pagina, cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    web = _base("web")
    pagina.ferma = True
    fermato = esegui(lavori.analizza_pgn("games", "me", web, "x", 3, use_analyzed_range=True))
    assert fermato
    assert web.lastAnalyzed("me") is None
    assert os.path.exists(cartelle / "data" / "base_web.json")


def test_book_moves_are_not_asked_to_the_engine(motore, monkeypatch, cartelle):
    """useBook: a position in the book is answered by the book (0, book move)."""
    import book
    import chess

    class Libro:
        def get(self, board):
            if board.fullmove_number <= 2:
                return type("E", (), {"move": next(iter(sorted(board.legal_moves, key=lambda m: m.uci())))})()
            return None
    monkeypatch.setattr(book, "book", Libro())
    lb = _base("libro", use_book=True)
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    a = lavori.PgnAnalizzatore("me", "games", lb)
    b = chess.Board()
    assert esegui(a.valuta(b, chess.WHITE))[0] == 0
    assert motore.chiamate == []
    b.push_uci("e2e4"); b.push_uci("e7e5"); b.push_uci("g1f3"); b.push_uci("b8c6")
    esegui(a.valuta(b, chess.WHITE))
    assert len(motore.chiamate) == 1
    a.pgn.close()


def test_update_learning_base_tool(motore, cartelle):
    assert not esegui(lavori.aggiorna_base("", "b", "me"))["ok"]
    assert "base" in esegui(lavori.aggiorna_base("games", "nope", "me"))["messaggio"]
    _base("b")
    assert "player" in esegui(lavori.aggiorna_base("games", "b", " "))["messaggio"]
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    r = esegui(lavori.aggiorna_base("games", "b", "me"))
    assert r["ok"] and "analyzed up to 2026-12-10" in r["messaggio"]
    r = esegui(lavori.aggiorna_base("games", "b", "me"))
    assert "already up to date" in r["messaggio"]
    # a player who is not in the file is not "up to date": the names that are
    r = esegui(lavori.aggiorna_base("games", "b", "nobody"))
    assert not r["ok"] and r["messaggio"] == "No games of 'nobody' in games.pgn: the names that play most there are me, other"


def test_download_tool_names_the_file(internet, cartelle):
    """The first download also becomes Your games, and the message says so."""
    from config import config
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    r = esegui(lavori.scarica("lichess", "me", "mine"))
    righe = r["messaggio"].split("\n")
    assert r["ok"] and righe[0].endswith("mine.pgn") and "now Your games" in righe[1]
    assert os.path.exists(cartelle / "pgn" / "mine.pgn")
    assert config.reference_db.endswith("mine.pgn")
    r = esegui(lavori.scarica("lichess", "me", "again"))
    assert "Your games" not in r["messaggio"] and config.reference_db.endswith("mine.pgn")
    assert not esegui(lavori.scarica("lichess", "me", " "))["ok"]
    internet["https://lichess.org/api/games/user/ghost"] = (404, "")
    assert "not found" in esegui(lavori.scarica("lichess", "ghost", "g.pgn"))["messaggio"]


def test_improve_wizard_builds_the_two_bases(motore, internet, cartelle):
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    r = esegui(lavori.migliora("", None, "both", "quick", None, "me", "lichess"))
    assert r["ok"] and not r["avvisi"]
    assert [x["base"] for x in r["risultati"]] == ["me_tactics", "me_openings"]
    assert learningBases["me_tactics"].movesToAnalyze == 40          # the desktop preset
    assert learningBases["me_openings"].useBook
    assert not esegui(lavori.migliora("", None, "both", "quick", None, "", "lichess"))["ok"]


def test_download_my_games_from_your_accounts(internet, cartelle, monkeypatch):
    """Analysis > Your games: the games of both accounts of Setup in one file,
    which becomes Your games."""
    from config import config
    r = esegui(lavori.scarica_mie())
    assert not r["ok"] and not r["account"] and "Your accounts" in r["messaggio"]
    monkeypatch.setattr(config, "chesscom_user", "me")
    monkeypatch.setattr(config, "lichess_user", "me")
    archivio = "https://api.chess.com/pub/player/me/games/2026/11"
    internet["https://api.chess.com/pub/player/me/games/archives"] = (200, {"archives": [archivio]})
    partita = PARTITE.split('[Event "g2"]')[0]
    internet[archivio] = (200, {"games": [{"end_time": 1700000000, "pgn": partita}]})
    internet["https://lichess.org/api/games/user/me"] = (200, '[Event "g3"]' + PARTITE.split('[Event "g3"]')[1])
    r = esegui(lavori.scarica_mie())
    assert r["ok"], r["messaggio"]
    assert "Chess.com: 1 new games of me" in r["messaggio"] and "Lichess: 1 new games of me" in r["messaggio"]
    assert config.reference_db.endswith("my_games.pgn")
    testo = open(cartelle / "pgn" / "my_games.pgn", encoding="utf-8").read()
    assert '"g1"' in testo and '"g3"' in testo


def test_improve_makes_your_games_when_none_is_set(motore, internet, cartelle):
    from config import config
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    esegui(lavori.migliora("", None, "tactics", "quick", None, "me", "lichess"))
    assert config.reference_db.endswith("me_games.pgn")


def test_improve_reports_a_site_without_games(internet):
    internet["https://lichess.org/api/games/user/me"] = (200, "")
    r = esegui(lavori.migliora("", None, "tactics", "quick", None, "me", "lichess"))
    assert r["risultati"] == [] and r["avvisi"] == ["Lichess: 'me' has no games"] and r["titolo"] == ""


def test_improve_says_what_it_read_and_the_second_time_that_nothing_is_new(motore, internet, cartelle):
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    r = esegui(lavori.migliora("", None, "both", "quick", None, "me", "lichess"))
    assert r["titolo"] == "Analysis complete"
    assert r["letture"] == ["Lichess: 3 new games of me", "me_games.pgn is now Your games in Analysis"]
    tattica = r["risultati"][0]
    assert tattica["lette"] == 3 and tattica["nuovi_errori"] == tattica["posizioni"] == tattica["da_ripassare"] > 0
    r = esegui(lavori.migliora("", None, "both", "quick", None, "me", "lichess"))
    assert r["titolo"] == "No new games since the last time: your bases are as before"
    assert r["letture"] == ["Lichess: no new games of me"]
    assert [(x["lette"], x["nuovi_errori"]) for x in r["risultati"]] == [(0, 0), (0, 0)]
    assert r["risultati"][0]["da_ripassare"] == tattica["da_ripassare"]


def test_improve_a_user_that_does_not_exist_and_no_names(internet):
    internet["https://lichess.org/api/games/user/ghost"] = (404, "")
    r = esegui(lavori.migliora("", None, "tactics", "quick", None, "ghost", "lichess"))
    assert r["avvisi"] == ["Lichess: there is no user 'ghost'"] and r["risultati"] == [] and r["titolo"] == ""
    assert esegui(lavori.migliora("", None, "tactics", "quick", None, "", "lichess"))["messaggio"] == "Write your Lichess user"
    assert esegui(lavori.migliora("", None, "tactics", "quick", None, "", "both"))["messaggio"] == \
        "Write your Chess.com or Lichess user"


def test_improve_estimate_in_plain_words():
    """Measured in the page on real games: about 10 seconds a game with Quick
    and both kinds of analysis, about 18 with Balanced."""
    assert lavori.durata(30) == "less than a minute"
    assert lavori.durata(600) == "about 10 minutes"
    assert lavori.durata(9000) == "about 2.5 hours"
    assert lavori.stima(100, "both", "quick") == "about 16 minutes"
    assert lavori.stima(100, "both", "balanced") == "about 34 minutes"
    assert lavori.stima(None, "both", "quick") == ""


def test_improve_bases_already_made_for_who_comes_back(motore, internet, cartelle):
    assert lavori.basi_di("", "me", "lichess") == []
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    esegui(lavori.migliora("", None, "both", "quick", None, "me", "lichess"))
    b = lavori.basi_di("", "me", "lichess")
    assert [(x["base"], x["etichetta"], x["fino"]) for x in b] == [
        ("me_tactics", "Tactics", "2026-12-10"), ("me_openings", "Openings", "2026-12-10")]
    assert b[0]["da_ripassare"] == b[0]["posizioni"] > 0
    assert lavori.basi_di("someone", "", "chesscom") == []


def test_stop_during_a_chesscom_download_writes_nothing(internet, cartelle, monkeypatch):
    """Stop after the newest month: saving it would move the starting month
    forward, and the older months would never be asked again."""
    import rete
    archivi = ["https://api.chess.com/pub/player/me/games/2026/10", "https://api.chess.com/pub/player/me/games/2026/11"]
    internet["https://api.chess.com/pub/player/me/games/archives"] = (200, {"archives": archivi})
    partita = PARTITE.split('[Event "g2"]')[0]
    for url in archivi:
        internet[url] = (200, {"games": [{"end_time": 1700000000, "pgn": partita.replace("g1", url[-2:])}]})
    domande = iter([False, True, True, True])
    monkeypatch.setattr(rete, "interrotto", lambda: next(domande))
    r = esegui(lavori.scarica("chesscom", "me", "mine"))
    assert not r["ok"] and r["messaggio"] == "Stopped: nothing saved"
    assert not os.path.exists(cartelle / "pgn" / "mine.pgn")
    domande = iter([False, True, True, True])
    r = esegui(lavori.migliora("me", None, "tactics", "quick", None, None, "chesscom"))
    assert r["fermato"] and r["risultati"] == [] and r["avvisi"] == ["Chess.com: Stopped: nothing saved"]
    assert not os.path.exists(cartelle / "pgn" / "me_games.pgn")


def test_study_advisor_and_focused_analysis(motore, cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    r = lavori.consiglio("me", None, "games")
    assert r["ok"]
    righe = {x["eco"]: x for x in r["righe"]}
    assert righe["C20"]["partite"] == 2 and righe["C50"]["partite"] == 1
    assert righe["C20"]["base"] == "me_C20" and righe["C20"]["da_ripassare"] is None
    assert r["partite"] == 3
    assert lavori.consiglio("", None, "games")["messaggio"] == "Write your user name"
    assert lavori.consiglio("me", None, "missing")["messaggio"] == "Choose the file of your games"
    assert lavori.consiglio("me", None, "")["messaggio"] == "Choose the file of your games"
    y = esegui(lavori.consiglio_apertura("C20", "me", None, "games"))
    assert y["base"] == "me_C20" and y["da_ripassare"] == y["posizioni"] > 0
    lb = learningBases["me_C20"]
    assert (lb.movesToAnalyze, lb.blunderValue, lb.ponderTime, lb.useBook) == (16, 80, 0.5, True)
    assert not esegui(lavori.consiglio_apertura("A00", "me", None, "games"))["ok"]
    # the row now says how many positions are to practise
    assert {x["eco"]: x for x in lavori.consiglio("me", None, "games")["righe"]}["C20"]["da_ripassare"] == y["da_ripassare"]


def test_study_advisor_a_name_not_in_the_file_gets_the_names_that_are(cartelle):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)
    r = lavori.consiglio("nobody", None, "games")
    assert r["ok"] and r["righe"] == []
    assert r["messaggio"] == "No games of 'nobody' in games.pgn: the names that play most there are me, other"


def test_study_advisor_no_mistake_in_the_first_moves_says_where_to_look(cartelle, monkeypatch):
    scrivi_pgn(cartelle / "pgn", "games.pgn", PARTITE)

    async def niente(*a, **k):
        return False
    monkeypatch.setattr(lavori, "analizza_pgn", niente)
    y = esegui(lavori.consiglio_apertura("C20", "me", None, "games"))
    assert not y["ok"] and y["a_improve"]
    assert y["messaggio"] == ("In the first 16 moves of your 2 C20 games the engine finds no mistake of yours: "
                              "the points were lost later. Improve looks for the mistakes in the whole game.")


def test_the_names_of_the_eco_codes():
    """web/dati/eco.json, from the Lichess openings (public domain): the shortest
    line of the most frequent family of each code."""
    with open(os.path.join(os.path.dirname(lavori.__file__), "..", "dati", "eco.json"), encoding="utf-8") as fh:
        nomi = json.load(fh)
    assert len(nomi) == 500 and min(nomi) == "A00" and max(nomi) == "E99"
    assert nomi["B07"] == "Pirc Defense" and nomi["C20"] == "King's Pawn Game" and nomi["B20"] == "Sicilian Defense"
    assert nomi["C44"] == "Scotch Game, Ponziani Opening…"
