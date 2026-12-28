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
    assert pagina.righe[-1] == "test: analyzing 3/3"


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


def test_download_tool_names_the_file(internet, cartelle):
    internet["https://lichess.org/api/games/user/me"] = (200, PARTITE)
    r = esegui(lavori.scarica("lichess", "me", "mine"))
    assert r["ok"] and r["messaggio"].endswith("mine.pgn")
    assert os.path.exists(cartelle / "pgn" / "mine.pgn")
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


def test_improve_reports_a_site_without_games(internet):
    internet["https://lichess.org/api/games/user/me"] = (200, "")
    r = esegui(lavori.migliora("", None, "tactics", "quick", None, "me", "lichess"))
    assert r["risultati"] == [] and "No games" in r["avvisi"][0]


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
    assert not lavori.consiglio("", None, "games")["ok"]
    assert not lavori.consiglio("me", None, "missing")["ok"]
    y = esegui(lavori.consiglio_apertura("C20", "me", None, "games"))
    assert y["base"] == "me_C20"
    lb = learningBases["me_C20"]
    assert (lb.movesToAnalyze, lb.blunderValue, lb.ponderTime, lb.useBook) == (16, 80, 0.5, True)
    assert not esegui(lavori.consiglio_apertura("A00", "me", None, "games"))["ok"]
