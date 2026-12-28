"""The page's network (web/py/rete.py): the Lichess explorer through the desktop's
cache, the tablebase service, the downloads of games with the desktop's dedup."""
import json
import os
import time

import chess
import pytest

import lichess_plans as LP
import pgngamelist
import rete
from conftest import esegui, RICHIESTE


def test_progress_and_stop_reach_the_page(pagina):
    rete.progresso("half way")
    assert pagina.righe == ["half way"]
    assert not rete.interrotto()
    pagina.ferma = True
    assert rete.interrotto()



def test_explorer_cache(internet, monkeypatch):
    from config import config
    monkeypatch.setattr(config, "lichess_token", "tok")
    fen = chess.Board().fen()
    internet[LP.MASTERS_URL] = (200, {"white": 10, "draws": 5, "black": 3, "moves": []})
    assert not rete.in_cache("masters", fen)
    raw = esegui(rete.explorer("masters", fen))
    assert raw["white"] == 10
    assert RICHIESTE[0][1]["headers"]["Authorization"] == "Bearer tok"
    assert rete.in_cache("masters", fen)
    # the desktop reads the same cache entry
    assert LP._cache_load()[f"12|{fen}"]["raw"] == raw
    RICHIESTE.clear()
    esegui(rete.explorer("masters", fen))
    assert RICHIESTE == []


@pytest.mark.parametrize("stato, parola", [(401, "token"), (429, "slow down"), (500, "500")])
def test_explorer_errors_say_what_to_do(internet, stato, parola):
    internet[LP.LICHESS_DB_URL] = (stato, "")
    with pytest.raises(RuntimeError, match=parola):
        esegui(rete.explorer("lichess", chess.Board().fen()))


def test_explore_in_rounds_fetches_every_missing_position(internet, monkeypatch, pagina):
    """lichess_plans.explore runs on the cache only; the positions it misses are
    fetched and it runs again, until the tree is complete."""
    def risposta(fen):
        b = chess.Board(fen)
        mosse = [m for m in sorted(b.legal_moves, key=lambda m: m.uci())][:2]
        return {"white": 50, "draws": 30, "black": 20,
                "moves": [{"uci": m.uci(), "san": b.san(m), "white": 25, "draws": 15, "black": 10} for m in mosse]}

    async def pyfetch(url, **kw):
        from urllib.parse import urlparse, parse_qs
        fen = parse_qs(urlparse(url).query)["fen"][0]
        from conftest import Risposta
        return Risposta(200, risposta(fen))
    monkeypatch.setattr(rete, "pyfetch", pyfetch)
    albero = esegui(rete.esplora(chess.Board().fen(), depth=2, min_share=0.1, min_games=1, max_branch=2))
    diretto = LP.explore(chess.Board().fen(), depth=2, min_share=0.1, min_games=1, max_branch=2,
                         fetch=lambda f: risposta(f), cache={}, throttle=0, max_nodes=600)
    assert json.dumps(albero, sort_keys=True, default=str) == json.dumps(diretto, sort_keys=True, default=str)
    assert any(r.startswith("Masters:") for r in pagina.righe)


def test_tablebase_answer_or_none(internet):
    internet["https://tablebase.lichess.ovh/"] = (200, {"category": "win", "dtz": 3, "moves": []})
    assert esegui(rete.tablebase("8/8/8/8/8/8/8/K6k w - - 0 1"))["category"] == "win"
    internet["https://tablebase.lichess.ovh/"] = (503, "")
    assert esegui(rete.tablebase("8/8/8/8/8/8/8/K6k w - - 0 1")) is None
    internet["https://tablebase.lichess.ovh/"] = OSError("offline")
    assert esegui(rete.tablebase("8/8/8/8/8/8/8/K6k w - - 0 1")) is None


PARTITA = """[Event "Rated blitz game"]
[Site "https://lichess.org/{id}"]
[Date "2026.12.{g}"]
[White "{w}"]
[Black "{b}"]
[Result "1-0"]
[UTCDate "2026.12.{g}"]
[UTCTime "10:00:00"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


def test_lichess_download_adds_only_new_games(internet, cartelle):
    p1 = PARTITA.format(id="aaaa1111", g="01", w="me", b="you")
    p2 = PARTITA.format(id="bbbb2222", g="02", w="you", b="me")
    internet["https://lichess.org/api/games/user/me"] = (200, p1 + "\n" + p2)
    assert esegui(rete.scarica_lichess("me", "me.pgn")) == 2
    assert esegui(rete.scarica_lichess("me", "me.pgn")) == 0
    testo = open(os.path.join(pgngamelist.PGN_FOLDER, "me.pgn"), encoding="utf-8").read()
    assert testo.count("[Event ") == 2
    url = RICHIESTE[-1][0]
    assert "since=" in url               # the second run starts after the last game in the file


def test_lichess_download_color_and_errors(internet):
    internet["https://lichess.org/api/games/user/me"] = (200, "")
    esegui(rete.scarica_lichess("me", "me.pgn", color="b", max_games=5))
    assert "color=black" in RICHIESTE[-1][0] and "max=5" in RICHIESTE[-1][0]
    internet["https://lichess.org/api/games/user/ghost"] = (404, "")
    with pytest.raises(RuntimeError, match="not found"):
        esegui(rete.scarica_lichess("ghost", "g.pgn"))


def test_chesscom_download_newest_first_with_limit(internet):
    archivi = ["https://api.chess.com/pub/player/me/games/2026/10", "https://api.chess.com/pub/player/me/games/2026/11"]
    internet["https://api.chess.com/pub/player/me/games/archives"] = (200, {"archives": archivi})
    giochi = lambda mese: {"games": [{"end_time": 1700000000 + k, "pgn": PARTITA.format(id=f"{mese}{k}", g=f"{k + 1:02d}", w="me", b="x")}
                                     for k in range(3)]}
    internet[archivi[1]] = (200, giochi("nov"))
    internet[archivi[0]] = (200, giochi("oct"))
    assert esegui(rete.scarica_chesscom("Me", "cc.pgn", max_games=4)) == 4
    testo = open(os.path.join(pgngamelist.PGN_FOLDER, "cc.pgn"), encoding="utf-8").read()
    assert testo.count("nov") == 3 and testo.count("oct") == 1


@pytest.mark.parametrize("mese", [(429, ""), (500, ""), OSError("offline")])
def test_chesscom_a_month_that_does_not_arrive_stops_without_writing(internet, mese):
    """Skipped, the month would stay out of the file for good: the next run
    starts from the last month saved."""
    archivi = ["https://api.chess.com/pub/player/me/games/2026/10", "https://api.chess.com/pub/player/me/games/2026/11"]
    internet["https://api.chess.com/pub/player/me/games/archives"] = (200, {"archives": archivi})
    internet[archivi[1]] = (200, {"games": [{"end_time": 1700000000, "pgn": PARTITA.format(id="nov", g="01", w="me", b="x")}]})
    internet[archivi[0]] = mese
    with pytest.raises(RuntimeError, match="did not answer for 2026-10.*nothing saved"):
        esegui(rete.scarica_chesscom("me", "cc.pgn"))
    assert not os.path.exists(os.path.join(pgngamelist.PGN_FOLDER, "cc.pgn"))


def test_chesscom_unknown_user(internet):
    internet["https://api.chess.com/pub/player/ghost/"] = (404, "")
    with pytest.raises(RuntimeError, match="not found"):
        esegui(rete.scarica_chesscom("ghost", "g.pgn"))


def test_coach_llm_without_key_or_with_an_error(internet, monkeypatch):
    from config import config
    monkeypatch.setattr(config, "anthropic_api_key", "")
    assert esegui(rete.coach_llm({}, "en")) is None
    monkeypatch.setattr(config, "anthropic_api_key", "k")
    internet["https://api.anthropic.com/"] = (200, {"content": [{"type": "text", "text": "Good move."}]})
    import coach_llm
    monkeypatch.setattr(coach_llm, "_facts_to_prompt", lambda facts, lang: "facts")
    assert esegui(rete.coach_llm({}, "en")) == "Good move."
    assert RICHIESTE[-1][1]["headers"]["anthropic-dangerous-direct-browser-access"] == "true"
    internet["https://api.anthropic.com/"] = (500, "")
    assert esegui(rete.coach_llm({}, "en")) is None
