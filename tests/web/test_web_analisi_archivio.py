"""The analysis board of the page (web/py/analisi.py), the folders and settings
(web/py/archivio.py), the page's door into Python (web/py/pagina.py) and the
stand-ins for the desktop-only modules (web/py/finti.py)."""
import asyncio
import json
import os
import sys

import chess
import pytest

from config import config
from LearningBase import LearningBase, learningBases

import analisi
import archivio
from conftest import esegui, scrivi_pgn

SCHOLAR = '[Event "s"]\n[White "A"]\n[Black "B"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n'


@pytest.fixture(autouse=True)
def nuova():
    analisi.nuova()
    yield
    analisi.nuova()


# ================================================================== analysis
def test_load_pgn_and_refuse_garbage():
    assert analisi.carica_pgn(SCHOLAR)["ok"]
    assert analisi.stato()["giocatori"]["White"] == "A"
    r = analisi.carica_pgn("this is not a game")
    assert not r["ok"] and r["stato"]["messaggio"] == "No moves found in the PGN"
    assert analisi.stato()["giocatori"]["White"] == "A"      # the open game stays


def test_engine_lines_are_shown_from_whites_point_of_view():
    b = chess.Board()
    b.push_uci("e2e4")
    r = analisi.linee_motore(b.fen(), [{"multipv": 1, "depth": 20, "cp": -40, "pv": ["e7e5", "g1f3"]},
                                       {"multipv": 2, "depth": 20, "cp": -300, "pv": ["f7f6"]}])
    assert r["eval"] == "+0.40" and r["migliore"] == "e5"
    assert r["righe"][0]["san"] == "1...e5 2.Nf3"
    assert r["unica"] == ["e7", "e5"]                         # only good move: the blue arrow
    r = analisi.linee_motore(chess.Board().fen(), [{"multipv": 1, "depth": 5, "mate": 2, "pv": ["e2e4"]}])
    assert r["eval"] == "+M2" and r["unica"] is None


def test_set_up_position_with_the_desktops_checks():
    assert analisi.posiziona("8/8/8/8/8/8/8/K7 w - - 0 1")["ok"] is False   # no black king
    assert not analisi.posiziona("nonsense")["ok"]
    r = analisi.posiziona("4k3/8/8/8/8/8/8/4K2R w K - 0 1")
    assert r["ok"] and r["stato"]["fen"] == "4k3/8/8/8/8/8/8/4K2R w K - 0 1"
    assert '[SetUp "1"]' in r["stato"]["pgn"]


def test_graphic_editor_as_the_desktop():
    analisi.carica_pgn(SCHOLAR)
    analisi.t.fine()
    e = analisi.editor_apri()                                 # from the current position, clocks cleared
    assert e["fen"].startswith("r1bqkb1r/pppp1Qpp/2n2n2/4p3/2B1P3/8/PPPP1PPP/RNB1K1NR b - - 0 1")
    e = analisi.editor_vuota()
    assert e["fen"].startswith("8/8/8/8/8/8/8/8 w")      # python-chess: clear() gives the move to White
    analisi.editor_metti("e1", "wk")
    analisi.editor_metti("e8", "bk")
    analisi.editor_metti("a2", "wq")
    e = analisi.editor_metti("a2")                            # the eraser
    assert e["fen"] == "4k3/8/8/8/8/8/8/4K3 w - - 0 1"
    assert analisi.editor_tratto()["tratto"] == "b"
    analisi.editor_metti("a1", "wr")
    assert analisi.editor_arrocchi("KQkq")["arrocchi"] == "Q"  # only the legal one stays
    analisi.editor_metti("a8", "wp")
    r = analisi.editor_applica()
    assert not r["ok"] and r["editor"]["errore"] == "pawns on the 1st or 8th rank"
    analisi.editor_metti("a8")
    r = analisi.editor_applica()
    assert r["ok"] and r["stato"]["fen"] == "4k3/8/8/8/8/8/8/R3K3 b Q - 0 1"
    assert analisi.editor_fen("nonsense")["errore"].startswith("invalid FEN")
    assert analisi.editor_iniziale()["fen"] == "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w - - 0 1"


def test_save_as_tactic():
    assert not analisi.tattica("t")["ok"]                      # no move yet
    analisi.carica_pgn(SCHOLAR)
    analisi.t.fine()
    assert analisi.tattica_anteprima()["san"] == "Qxf7#"
    r = analisi.tattica("mie")
    assert r["ok"] and "Qxf7#" in r["messaggio"]
    lb = learningBases["mie"]
    assert [p.ok for p in lb.positions.values()] == ["h5f7"]


def test_files_list_open_save_and_replace(cartelle):
    scrivi_pgn(cartelle / "pgn", "lib.pgn", SCHOLAR + "\n" + SCHOLAR.replace('"A"', '"C"'))
    r = analisi.partite("pgn", "lib")
    assert r["totale"] == 2 and r["partite"][1]["white"] == "C" and r["partite"][0]["mosse"] == 4
    s = analisi.apri("pgn", "lib", 1)["stato"]
    c = s["caricata"]
    assert s["giocatori"]["White"] == "C" and (c["cartella"], c["file"], c["indice"]) == ("pgn", "lib", 1)
    assert not c["modificata"]
    analisi.t.fine()
    analisi.t.gs.setMoveComment("mate")
    r = analisi.salva_pgn("pgn", "lib", {"White": "C", "Black": "B", "Result": "1-0"})
    assert r["messaggio"] == "Game #2 replaced in lib.pgn"
    assert analisi.partite("pgn", "lib")["totale"] == 2
    r = analisi.salva_pgn("pgn", "lib", {"White": "D"}, sostituisci=False)
    assert r["messaggio"] == "Saved as game #3 of lib.pgn"
    analisi.apri("pgn", "lib", 1)
    assert "{ mate }" in analisi.stato()["pgn"]
    assert not analisi.salva_pgn("pgn", " ", {})["ok"]


def test_a_game_of_a_file_is_saved_at_every_change(cartelle):
    lib = cartelle / "pgn" / "lib.pgn"
    scrivi_pgn(cartelle / "pgn", "lib.pgn", SCHOLAR + "\n" + SCHOLAR.replace('"A"', '"C"'))
    assert not analisi.salva_auto()["ok"]                       # a game of no file: the browser keeps it
    analisi.apri("pgn", "lib", 1)
    r = analisi.salva_auto()
    assert r["ok"] and not r["salvata"]                          # nothing changed, nothing written
    analisi.t.fine()
    analisi.t.gs.setMoveComment("mate")
    assert analisi.stato()["caricata"]["modificata"]
    r = analisi.salva_auto()
    assert r["salvata"] and r["messaggio"] == "Saved in lib.pgn (game #2)"
    assert not r["stato"]["caricata"]["modificata"]
    testo = lib.read_text(encoding="utf-8")
    assert testo.count("{ mate }") == 1 and '[White "A"]' in testo and analisi.partite("pgn", "lib")["totale"] == 2
    analisi.t.gs.setMoveComment("mate!")                         # again, over the same game
    assert analisi.salva_auto()["salvata"]
    testo = lib.read_text(encoding="utf-8")
    assert "{ mate! }" in testo and "{ mate }" not in testo and analisi.partite("pgn", "lib")["totale"] == 2

    # the page closes before writing the last change, then opens again with the game it kept
    analisi.t.gs.setMoveComment("not written yet")
    c = analisi.stato()["caricata"]
    bozza = analisi.stato()["pgn"]
    analisi.carica_pgn(bozza)
    assert analisi.stato()["caricata"] is None
    s = analisi.ricollega(c["cartella"], c["file"], c["indice"], c["mia"], c["nel_file"])["stato"]
    assert s["caricata"]["file"] == "lib" and s["caricata"]["modificata"]
    assert analisi.salva_auto()["salvata"]
    assert "{ not written yet }" in lib.read_text(encoding="utf-8")

    # the file was replaced (an upload): game #2 is another one, nothing is written over it
    c = analisi.stato()["caricata"]
    scrivi_pgn(cartelle / "pgn", "lib.pgn", SCHOLAR + "\n" + SCHOLAR.replace('"A"', '"E"'))
    analisi.t.fine()
    analisi.t.gs.setMoveComment("again")
    r = analisi.salva_auto()
    assert not r["ok"] and r["stato"]["caricata"] is None
    assert r["messaggio"] == ("Game #2 of lib.pgn is no longer the one you opened: nothing written there. "
                              "Save to file keeps your changes")
    assert "again" not in lib.read_text(encoding="utf-8")
    assert not analisi.ricollega(c["cartella"], c["file"], c["indice"], c["mia"], c["nel_file"])["ok"]


def test_the_repertoire_as_a_tree():
    from types import SimpleNamespace as N
    analisi.carica_pgn('[Event "r"]\n\n1. e4 (1. d4 d5) 1... e5 (1... c5 2. Nf3) 2. Nf3 Nc6 (2... d6 3. d4) 3. Bb5 *\n')
    a = analisi.albero()
    assert a["colore"] == "w" and (a["linee"], a["alternative"], a["lacune"], a["cercate"]) == (4, 1, 0, False)
    testi = lambda r: " ".join(m["testo"] for m in r["mosse"])
    e4, d4 = a["rami"]
    assert testi(e4) == "1.e4" and e4["linee"] == 3 and not e4["alternativa"]
    assert testi(d4) == "1.d4 d5" and d4["alternativa"] and d4["fine"] == "ends after 1...d5"
    e5, c5 = e4["figli"]
    assert testi(e5) == "1...e5 2.Nf3" and [m["tua"] for m in e5["mosse"]] == [False, True]
    assert testi(c5) == "1...c5 2.Nf3" and c5["fine"] == "ends after 2.Nf3" and c5["chiave"] == "e4 c5 Nf3"
    nc6, d6 = e5["figli"]
    assert testi(nc6) == "2...Nc6 3.Bb5" and nc6["fine"] == "ends after 3.Bb5" and testi(d6) == "2...d6 3.d4"
    # the ids are those of the move list: a click goes there
    bb5 = nc6["mosse"][1]
    analisi.t.vai(bb5["id"])
    assert analisi.t.gs.node.san() == "Bb5" and analisi.albero()["rami"][0]["figli"][0]["figli"][0]["mosse"][1]["cur"]
    # the gaps of X still without an answer go on the move after which they are missing
    dopo_nf3 = analisi.t.gs.pgn.variations[0].variations[0].variations[0]
    analisi.lacune_stato["gaps"] = [N(node=dopo_nf3, report=N(gaps=[
        N(uci="g8f6", san="Nf6", masters_share=0.31, games_count=5),
        N(uci="b8c6", san="Nc6", masters_share=0.5, games_count=9)]))]       # Nc6 has its answer now
    a = analisi.albero()
    assert a["cercate"] and a["lacune"] == 1
    assert a["rami"][0]["figli"][0]["mosse"][1]["lacune"] == [{"san": "Nf6", "maestri": 31, "partite": 5}]


def test_book_without_a_book(cartelle):
    """No book open: the page is told which books are already uploaded, to offer them."""
    r = analisi.libro()
    assert r["mosse"] is None and r["libri"] == []
    (cartelle / "books" / "mine.bin").write_bytes(b"")
    (cartelle / "books" / "notes.txt").write_text("x")
    assert analisi.libro()["libri"] == ["mine.bin"]


def test_your_games_missing_says_how_to_get_them():
    """Without Your games, Your games and the gaps say where they come from (Chess.com
    or Lichess), and mark it so that the page offers the download."""
    s = analisi.statistiche()
    assert not s["pronte"] and s["manca"] == "partite" and "Chess.com or Lichess" in s["righe"][0]
    r = esegui(analisi.indicizza())
    assert not r["ok"] and r["manca"] == "partite"


def test_lock_says_what_the_board_does():
    for _ in range(2):
        s = analisi.blocca()["stato"]
        assert s["messaggio"] == ("Board fixed: it stays as it is" if s["bloccata"] else "Board turns to the side to move")


def test_personal_stats_from_the_reference_db(cartelle, monkeypatch):
    p = scrivi_pgn(cartelle / "pgn", "mine.pgn", SCHOLAR + "\n" + SCHOLAR.replace("2. Qh5", "2. Nf3").replace("4. Qxf7# 1-0", "1/2-1/2"))
    monkeypatch.setattr(config, "reference_db", p)
    assert not analisi.statistiche()["pronte"]
    r = esegui(analisi.indicizza())
    assert r["ok"] and r["messaggio"] == "2 games indexed"
    analisi.carica_pgn('[Event "x"]\n\n1. e4 e5 *\n')
    analisi.t.fine()
    s = analisi.statistiche()
    assert s["totale"] == 2 and sorted(m["san"] for m in s["mosse"]) == ["Nf3", "Qh5"]
    assert esegui(analisi.indicizza())["messaggio"] == "Indexed"      # from the cache now


def test_ideas_are_saved_per_structure():
    analisi.carica_pgn('[Event "x"]\n\n1. d4 d5 2. c4 e6 *\n')
    analisi.t.fine()
    analisi.salva_idee("minority attack / Bd3", "e5 break")
    i = analisi.idee()
    assert i["plans_white"] == "minority attack / Bd3" and i["plans_black"] == "e5 break"


def test_coach_with_the_engine_facts_only(motore, monkeypatch):
    """The program is free: the coach puts the engine's facts into words by
    itself, it never asks a language model (Nino, 28/12/2026)."""
    import rete
    assert not hasattr(rete, "coach_llm")
    assert not esegui(analisi.coach())["ok"]
    analisi.carica_pgn(SCHOLAR)
    analisi.t.fine()
    r = esegui(analisi.coach())
    assert r["ok"] and r["titolo"] == "Coach - Qxf7#" and r["testo"]


def test_lichess_db_and_plans_need_the_network(internet, monkeypatch):
    import lichess_plans as LP
    internet[LP.LICHESS_DB_URL] = (200, {"white": 6, "draws": 2, "black": 2,
                                         "moves": [{"uci": "e2e4", "san": "e4", "white": 6, "draws": 2, "black": 2}]})
    r = esegui(analisi.db_lichess())
    assert r["ok"] and "e4" in r["testo"]

def test_lichess_refusing_asks_to_sign_in(internet, monkeypatch, cartelle):
    """Without a valid token Lichess answers 401: the Lichess database, the plans
    and the gaps say so and the page offers Sign in with Lichess."""
    import lichess_plans as LP
    monkeypatch.setattr(LP, "resolve_token", lambda *a: None)
    internet[LP.LICHESS_DB_URL] = (401, "")
    internet[LP.MASTERS_URL] = (401, "")
    analisi.carica_pgn('[Event "x"]\n\n1. e4 c5 *\n')
    analisi.t.fine()
    for r in (esegui(analisi.db_lichess()), esegui(analisi.piani())):
        assert not r["ok"] and r["accedi"] and "Sign in with Lichess" in r["testo"]
    assert esegui(analisi.piani())["piani"] == 0


def test_gaps_need_a_reference_db(monkeypatch):
    monkeypatch.setattr(config, "reference_db", "")
    r = esegui(analisi.lacune())
    assert not r["ok"] and r["manca"] == "partite" and "your games" in r["messaggio"]


# ================================================================== folders and settings
def test_learning_bases_create_list_reset_delete(cartelle):
    assert not archivio.crea_base("")["ok"]
    assert not archivio.crea_base("a/b")["ok"]
    assert archivio.crea_base("mia", 20, 100, 0.3, True)["ok"]
    assert not archivio.crea_base("mia")["ok"]
    b = archivio.basi()[0]
    assert (b["nome"], b["posizioni"], b["movesToAnalyze"], b["useBook"]) == ("mia", 0, 20, True)
    assert os.path.exists(cartelle / "data" / "base_mia.json")
    assert "No learned" in archivio.ripristina_imparate("mia")["messaggio"]
    assert archivio.togli_base("mia")
    assert archivio.basi() == [] and not os.path.exists(cartelle / "data" / "base_mia.json")


def test_files_of_a_folder_and_bases_reloaded_after_an_upload(cartelle):
    scrivi_pgn(cartelle / "pgn", "b.pgn", SCHOLAR)
    scrivi_pgn(cartelle / "pgn", "A.pgn", SCHOLAR)
    scrivi_pgn(cartelle / "pgn", "b.pgn.idx", "x")
    assert [f["nome"] for f in archivio.file("pgn")] == ["A.pgn", "b.pgn"]
    assert archivio.nomi_pgn("pgn") == ["A", "b"]
    archivio.togli("pgn", "b.pgn")
    assert archivio.nomi_pgn("pgn") == ["A"] and not os.path.exists(cartelle / "pgn" / "b.pgn.idx")
    # a base copied from the desktop into data/ appears
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName("copiata")
    lb.save()
    assert "copiata" in archivio.ricarica_basi()
    os.remove(cartelle / "data" / "base_copiata.json")
    assert "copiata" not in archivio.ricarica_basi()


def test_deleting_your_games_or_the_book_says_so_and_sets_none(cartelle, monkeypatch):
    mine = scrivi_pgn(cartelle / "pgn", "mine.pgn", SCHOLAR)
    scrivi_pgn(cartelle / "pgn", "other.pgn", SCHOLAR)
    (cartelle / "books" / "b.bin").write_bytes(b"")
    monkeypatch.setattr(config, "reference_db", mine)
    monkeypatch.setattr(config, "book", "b.bin")
    assert archivio.in_uso("pgn", "mine.pgn") == "Your games in Analysis"
    assert archivio.in_uso("books", "b.bin") == "the opening book chosen in Setup"
    assert archivio.in_uso("pgn", "other.pgn") == ""
    archivio.togli("pgn", "other.pgn")
    assert config.reference_db == mine
    archivio.togli("pgn", "mine.pgn")
    archivio.togli("books", "b.bin")
    assert config.reference_db == "" and config.book == ""
    salvato = json.load(open(cartelle / "data" / "config.json", encoding="utf-8"))
    assert salvato["reference_db"] == "" and salvato["book"] == ""


def test_the_files_of_the_user_and_of_a_base(cartelle):
    """Files & bases: the space of the user's files (not the settings), and the
    files of a base to take to the desktop."""
    archivio.imposta({"chesscom_user": "hires"})              # writes config.json
    assert archivio.file_utente() == 0
    scrivi_pgn(cartelle / "pgn", "a.pgn", SCHOLAR)
    archivio.crea_base("mia")
    assert archivio.file_utente() == os.path.getsize(cartelle / "pgn" / "a.pgn") + \
        os.path.getsize(cartelle / "data" / "base_mia.json") + os.path.getsize(cartelle / "data" / "mia.csv")
    assert archivio.file_base("mia") == ["base_mia.json", "mia.csv"]


def test_unroll_pgn(cartelle):
    scrivi_pgn(cartelle / "pgn", "rep.pgn", '[Event "r"]\n\n1. e4 e5 (1... c5 2. Nf3) 2. Nf3 *\n')
    archivio.crea_base("rep")
    r = archivio.srotola("rep", "rep", True)
    # White moves at the start, after 1...e5 and after 1...c5
    assert r["ok"] and r["messaggio"] == "3 positions added to rep"
    assert not archivio.srotola("rep", "none", True)["ok"]


def test_settings_round_trip(cartelle, monkeypatch):
    for k in archivio.IMPOSTAZIONI:
        monkeypatch.setattr(config, k, getattr(config, k))
    v = archivio.imposta({"correctsToSolve": "4", "plan_min_share": "0.2", "engine_usebook": True,
                          "lichess_token": "t", "nonsense": 1, "maxErrorsToConsider": "x"})
    assert v["correctsToSolve"] == 4 and v["plan_min_share"] == 0.2 and v["engine_usebook"] is True
    assert "nonsense" not in v
    salvato = json.load(open(cartelle / "data" / "config.json", encoding="utf-8"))
    assert salvato["correctsToSolve"] == 4 and salvato["lichess_token"] == "t"


def test_a_field_of_setup_is_saved_alone_and_checked(cartelle, monkeypatch):
    """Setup saves each field as it changes; a number out of its limits is
    refused and the old value stays."""
    for k in archivio.IMPOSTAZIONI:
        monkeypatch.setattr(config, k, getattr(config, k))
    assert archivio.imposta_campo("correctsToSolve", 4) == {"ok": True, "valore": 4}
    assert archivio.imposta_campo("correctsToSolve", -3) == {"ok": False, "da": 1, "a": 20, "valore": 4}
    assert not archivio.imposta_campo("correctsToSolve", 2.5)["ok"]
    assert not archivio.imposta_campo("correctsToSolve", None)["ok"]
    assert archivio.imposta_campo("plan_min_share", 0.25)["valore"] == 0.25
    assert archivio.imposta_campo("plan_min_share", 50) == {"ok": False, "da": 0.01, "a": 1, "valore": 0.25}
    assert archivio.imposta_campo("engine_usebook", True)["valore"] is True
    assert not archivio.imposta_campo("base_url", "http://x/")["ok"]           # the site's, not Setup's
    salvato = json.load(open(cartelle / "data" / "config.json", encoding="utf-8"))
    assert salvato["correctsToSolve"] == 4 and salvato["plan_min_share"] == 0.25


def test_your_accounts_are_kept_with_the_settings(cartelle):
    v = archivio.imposta({"chesscom_user": "hires", "lichess_user": "gaelazzo"})
    assert (v["chesscom_user"], v["lichess_user"]) == ("hires", "gaelazzo")
    salvato = json.load(open(cartelle / "data" / "config.json", encoding="utf-8"))
    assert (salvato["chesscom_user"], salvato["lichess_user"]) == ("hires", "gaelazzo")


def test_empty_until_something_of_the_user_is_there(cartelle):
    """The first-visit line of Analysis: shown while no PGN, book or base is there."""
    assert archivio.vuoto()
    (cartelle / "books" / "notes.txt").write_text("x")
    assert archivio.vuoto()
    (cartelle / "books" / "b.bin").write_bytes(b"")
    assert not archivio.vuoto()
    os.remove(cartelle / "books" / "b.bin")
    scrivi_pgn(cartelle / "openings", "rep.pgn", SCHOLAR)
    assert not archivio.vuoto()
    os.remove(cartelle / "openings" / "rep.pgn")
    archivio.crea_base("mia")
    assert not archivio.vuoto()


def test_downloaded_games_become_your_games_only_when_none_is_set(cartelle):
    assert not archivio.usa_come_partite("missing.pgn")
    assert config.reference_db == ""
    mine = scrivi_pgn(cartelle / "pgn", "mine.pgn", SCHOLAR)
    assert archivio.usa_come_partite("mine.pgn") and config.reference_db == mine
    scrivi_pgn(cartelle / "pgn", "other.pgn", SCHOLAR)
    assert not archivio.usa_come_partite("other.pgn") and config.reference_db == mine
    os.remove(mine)                                    # the file set is gone: the new one takes its place
    assert archivio.usa_come_partite("other.pgn") and config.reference_db.endswith("other.pgn")
    salvato = json.load(open(cartelle / "data" / "config.json", encoding="utf-8"))
    assert salvato["reference_db"].endswith("other.pgn")


def test_book_opens_when_chosen(cartelle, monkeypatch):
    import book
    monkeypatch.setattr(config, "book", "")
    assert not archivio.apri_libro()
    monkeypatch.setattr(config, "book", "missing.bin")
    assert not archivio.apri_libro()


# ================================================================== the page's door
def test_door_answers_json_and_errors(monkeypatch):
    import finti
    monkeypatch.setattr(finti, "install", lambda: None)       # pygame is real here: keep it
    sys.modules.pop("pagina", None)
    import pagina
    pagina.avvia()
    r = json.loads(pagina.chiama("analisi", "gioca", json.dumps(["e2", "e4"])))
    assert r["ok"] and r["stato"]["ultima"] == ["e2", "e4"]
    r = json.loads(pagina.chiama("archivio", "crea_base", json.dumps({"nome": "x"})))
    assert r["ok"]
    assert "KeyError" in json.loads(pagina.chiama("analisi", "nessuna"))["errore"]
    assert "TypeError" in json.loads(pagina.chiama("analisi", "vai", "[]"))["errore"]

    async def asincrona():
        f = pagina.chiama("gioco", "risposta", "[]")
        assert not isinstance(f, str)
        return json.loads(await f)
    assert asyncio.run(asincrona())["ok"]


def test_stand_ins_cover_the_desktop_only_modules():
    import finti
    trova = finti._Finder()
    assert trova.find_spec("pygame_gui.windows.ui_file_dialog") is not None
    assert trova.find_spec("BoardScreen") is not None
    assert trova.find_spec("chess") is None
    assert trova.find_spec("position_setup") is None          # imported for real: its checks are used
    m = trova.create_module(trova.find_spec("pygame"))
    x = m.display.set_mode((1, 1))
    assert not x and list(x) == [] and (x | 3) == 0

    class Figlia(m.sprite.Sprite):
        pass
    assert Figlia()
