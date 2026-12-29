"""The catalog in the page (web/py/catalogo_sito.py), talking to the real
catalog service (catalogo/servizio.py) with Lichess faked: browse, take,
report, propose, the user's proposals."""
import json
import os

import chess
import chess.pgn
import pytest

from conftest import Risposta, esegui, scrivi_pgn

import catalogo_sito as K
from catalogo.servizio import PREDEFINITA, crea_app
from config import config
from LearningBase import LearningBase, learningBases

SITO = "https://catalog.test/"
REPERTORIO = ('[Event "Italian"]\n[White "Rossi, Mario"]\n[Black "Bianchi"]\n\n'
              '1. e4 e5 2. Nf3 Nc6 3. Bc4 {my favourite} Bc5 (3... Nf6 $1) *\n')
FINALI = ('[Event "Lucena"]\n[SetUp "1"]\n[FEN "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"]\n\n1. Rd1+ {check} Ke7 1-0\n')


class Lichess:
    def chi(self, token):
        return {"t-nino": {"id": "gaelazzo", "nome": "GaeLazzo"},
                "t-anna": {"id": "anna", "nome": "Anna"}}.get(token)


@pytest.fixture
def servizio(tmp_path, monkeypatch):
    """The real service behind the page's fetch; the site's address set."""
    cfg = json.loads(json.dumps(PREDEFINITA))
    cfg["database"] = str(tmp_path / "catalogo.sqlite")
    cfg["amministratori"] = ["gaelazzo"]
    cfg["limiti"]["richieste"] = cfg["limiti"]["proposte"] = "1000 per minute"
    client = crea_app(cfg, identita=Lichess()).test_client()
    chiamate = []

    async def pyfetch(url, method="GET", headers=None, body=None):
        assert url.startswith(SITO), url
        chiamate.append((method, url[len(SITO):], dict(headers or {})))
        r = client.open(url[len(SITO) - 1:], method=method, headers=headers or {}, data=body)
        return Risposta(r.status_code, r.get_data(as_text=True))

    monkeypatch.setattr(K, "pyfetch", pyfetch)
    monkeypatch.setattr(config, "lichess_token", "", raising=False)
    K.predefinito(SITO.rstrip("/"))
    yield client, chiamate
    K.predefinito("")


def entra(monkeypatch, token="t-anna"):
    monkeypatch.setattr(config, "lichess_token", token, raising=False)


def approva_tutto(client):
    for s in client.get("/api/admin/sets", headers={"Authorization": "Bearer t-nino"}).json["sets"]:
        assert client.post(f"/api/admin/sets/{s['id']}/approve", headers={"Authorization": "Bearer t-nino"}).status_code == 200


def proponi(genere, sorgente, titolo, **kw):
    a = {"descrizione": "", "livello": "beginner", "temi": "", "eco": "",
         "origine": "My own analysis", "dichiarazione": True}
    a.update(kw)
    return esegui(K.proponi(genere, sorgente, titolo, a["descrizione"], a["livello"], a["temi"], a["eco"],
                            a["origine"], a["dichiarazione"]))


def test_without_the_site_address_there_is_no_catalog():
    K.predefinito("")
    assert K.servizio()["indirizzo"] == ""
    r = esegui(K.elenco())
    assert r == {"ok": False, "messaggio": K.NESSUN_SERVIZIO}


def test_proposing_needs_the_lichess_sign_in(servizio, cartelle):
    scrivi_pgn(cartelle / "openings", "italian.pgn", REPERTORIO)
    r = proponi("openings", "italian", "Italian Game")
    assert r["ok"] is False and r["accesso"] is True and "Sign in with Lichess" in r["messaggio"]
    assert esegui(K.mie()) == {"ok": True, "entrato": False, "proposte": []}


def test_a_repertoire_proposed_approved_and_taken(servizio, cartelle, monkeypatch, pagina):
    client, chiamate = servizio
    scrivi_pgn(cartelle / "openings", "italian.pgn", REPERTORIO)
    entra(monkeypatch)
    assert K.sorgenti("openings") == ["italian"]
    r = proponi("openings", "italian", "Italian Game", temi="development, center", eco="C50")
    assert r["ok"], r
    assert "Removed: 1 comment, 1 symbol, 2 headers (names, dates, places)." in r["messaggio"]
    assert chiamate[-1][2]["Authorization"] == "Bearer t-anna"
    m = esegui(K.mie())
    assert m["utente"] == "Anna" and [(p["title"], p["state"]) for p in m["proposte"]] == [("Italian Game", "pending")]
    assert esegui(K.elenco())["insiemi"] == []                 # not before the approval
    approva_tutto(client)
    monkeypatch.setattr(config, "lichess_token", "")            # taking needs no sign-in
    e = esegui(K.elenco(genere="openings", eco="C"))
    assert [(s["title"], s["themes"], s["preso"], s["schermata"]) for s in e["insiemi"]] == [
        ("Italian Game", ["center", "development"], None, "aperture")]
    salvataggi = pagina.salvataggi
    a = esegui(K.aggiungi(e["insiemi"][0]["id"]))
    assert a["ok"] and a["nome"] == "Italian Game" and a["schermata"] == "aperture"
    assert "Open it in Study openings" in a["messaggio"] and pagina.salvataggi > salvataggi
    testo = (cartelle / "openings" / "Italian Game.pgn").read_text(encoding="utf-8")
    assert "Rossi" not in testo and "favourite" not in testo and "3. Bc4 Bc5 ( 3... Nf6 )" in testo
    assert esegui(K.elenco())["insiemi"][0]["preso"] == "Italian Game"
    assert esegui(K.aggiungi(e["insiemi"][0]["id"]))["nome"] == "Italian Game (2)"   # never over a file
    os.remove(cartelle / "openings" / "Italian Game (2).pgn")
    assert K.preso(e["insiemi"][0]["id"]) is None              # removed here: it can be taken again


def _base_con_posizioni(nome):
    lb = LearningBase(16, 80, 0.5, False)
    lb.setFileName(nome)
    g = chess.pgn.Game()
    g.headers["White"], g.headers["Black"], g.headers["ECO"] = "Rossi", "Bianchi", "C57"
    b = chess.Board()
    for m in "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6".split():
        b.push_uci(m)
    lb.updatePosition("f3g5", "f3g5", g, b)
    da_fen = chess.pgn.Game()
    da_fen.setup("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1")
    b2 = da_fen.board()
    b2.push_uci("g1f1")
    b2.push_uci("g8f8")                                  # a game from a FEN: its moves do not start at move 1
    lb.updatePosition("a1a8", "a1a8", da_fen, b2)
    learningBases[nome] = lb
    lb.save()
    return lb


def test_a_learning_base_proposed_and_taken_as_tactics(servizio, cartelle, monkeypatch):
    client, chiamate = servizio
    _base_con_posizioni("my tactics")
    entra(monkeypatch)
    assert K.sorgenti("tactics") == ["my tactics"]
    r = proponi("tactics", "my tactics", "Two tactics", livello="intermediate")
    assert r["ok"], r
    assert r["rapporto"]["without_game"] == 1 and r["rapporto"]["elements"] == 2
    approva_tutto(client)
    insieme = esegui(K.elenco(genere="tactics"))["insiemi"][0]
    assert insieme["level"] == "intermediate" and insieme["elements"] == 2 and insieme["author"] == "Anna"
    a = esegui(K.aggiungi(insieme["id"]))
    assert a["nome"] == "Two tactics" and a["schermata"] == "posizioni"
    presa = learningBases["Two tactics"]
    giuste = sorted((p.fen.split(" ")[0], p.ok, p.moves, p.white) for p in presa.positions.values())
    assert giuste == sorted([
        ("r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R", "f3g5", "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6", "?"),
        ("5k2/5ppp/8/8/8/8/5PPP/R4K2", "a1a8", "", "?")])
    assert os.path.isfile(cartelle / "data" / "base_Two tactics.json")
    assert K.preso(insieme["id"]) == "Two tactics"


def test_an_endgame_file(servizio, cartelle, monkeypatch):
    client, _ = servizio
    scrivi_pgn(cartelle / "endgames", "rooks.pgn", FINALI)
    entra(monkeypatch)
    assert proponi("endgames", "rooks", "Lucena")["ok"]
    approva_tutto(client)
    a = esegui(K.aggiungi(esegui(K.elenco())["insiemi"][0]["id"]))
    assert a["schermata"] == "finali" and "Open it in Endgames" in a["messaggio"]
    testo = (cartelle / "endgames" / "Lucena.pgn").read_text(encoding="utf-8")
    assert '[FEN "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"]' in testo and "check" not in testo


def test_what_the_service_refuses_is_said(servizio, cartelle, monkeypatch):
    scrivi_pgn(cartelle / "openings", "italian.pgn", REPERTORIO)
    entra(monkeypatch)
    assert proponi("openings", "italian", "Italian Game", origine="")["messaggio"].startswith(
        "Where the material comes from")
    assert "Declare" in proponi("openings", "italian", "Italian Game", dichiarazione=False)["messaggio"]
    assert proponi("openings", "missing", "x")["messaggio"] == "Choose a file"
    assert proponi("tactics", "missing", "x")["messaggio"] == "Choose a learning base"
    assert proponi("openings", "italian", "Italian Game")["ok"]
    r = proponi("openings", "italian", "Again")
    assert not r["ok"] and "already been proposed" in r["messaggio"]
    entra(monkeypatch, "t-gone")
    r = proponi("openings", "italian", "Italian Game")
    assert not r["ok"] and r["accesso"] and "sign in again" in r["messaggio"]
    m = esegui(K.mie())
    assert m["ok"] is False and m["entrato"] and "sign in again" in m["messaggio"]


def test_a_report(servizio, cartelle, monkeypatch):
    client, chiamate = servizio
    scrivi_pgn(cartelle / "openings", "italian.pgn", REPERTORIO)
    entra(monkeypatch)
    proponi("openings", "italian", "Italian Game")
    approva_tutto(client)
    id_ = esegui(K.elenco())["insiemi"][0]["id"]
    monkeypatch.setattr(config, "lichess_token", "")
    r = esegui(K.segnala(id_, "rights", "Copied from my book", "me@example.org"))
    assert r["ok"] and "administrators" in r["messaggio"]
    assert "Authorization" not in chiamate[-1][2]
    assert "at least 5" in esegui(K.segnala(id_, "mistake", "x"))["messaggio"]
    rep = client.get("/api/admin/reports", headers={"Authorization": "Bearer t-nino"}).json["reports"]
    assert [(x["type"], x["text"], x["contact"]) for x in rep] == [("rights", "Copied from my book", "me@example.org")]


def test_the_administrator_decides(servizio, cartelle, monkeypatch):
    client, chiamate = servizio
    scrivi_pgn(cartelle / "openings", "italian.pgn", REPERTORIO)
    scrivi_pgn(cartelle / "endgames", "rooks.pgn", FINALI)
    _base_con_posizioni("my tactics")
    entra(monkeypatch)
    proponi("openings", "italian", "Italian Game")
    proponi("endgames", "rooks", "Lucena")
    proponi("tactics", "my tactics", "Two tactics")
    # not an administrator: the service refuses
    r = esegui(K.insiemi_da_decidere())
    assert r == {"ok": False, "messaggio": "Only an administrator of the catalog can do this"}
    entra(monkeypatch, "t-nino")
    assert esegui(K.mie())["admin"] is True
    r = esegui(K.insiemi_da_decidere())
    assert [s["title"] for s in r["sets"]] == ["Italian Game", "Lucena", "Two tactics"]
    it, lucena, tattiche = r["sets"]
    assert it["segnali"] == ["Removed: 1 comment, 1 symbol, 2 headers (names, dates, places).", "Anna: 3 waiting"]
    assert lucena["segnali"][1] == ("1 of 1 positions without the game they come from: they could be composed "
                                    "studies or problems, check the origin")
    assert tattiche["segnali"][1].startswith("1 of 2 positions without the game")
    # look at the content: PGN as it is, positions in words
    g = esegui(K.contenuto(it["id"]))
    assert g["ok"] and g["testo"].startswith('[Event "Italian"]')
    t = esegui(K.contenuto(tattiche["id"]))
    assert "→  Ng5 · after 6 moves of a game" in t["testo"] and "→  Ra8+ · no game" in t["testo"]
    # approve, reject without and with a reason, remove
    assert esegui(K.decidi(it["id"], "approve"))["messaggio"] == "Italian Game approved: it is in the catalog"
    r = esegui(K.decidi(lucena["id"], "reject", ""))
    assert not r["ok"] and "Reason" in r["messaggio"]
    assert esegui(K.decidi(lucena["id"], "reject", "A composed study: whose?"))["messaggio"] == "Lucena rejected"
    assert esegui(K.decidi(it["id"], "remove", "Copied"))["messaggio"] == "Italian Game removed from the catalog"
    assert [s["title"] for s in esegui(K.insiemi_da_decidere("removed"))["sets"]] == ["Italian Game"]
    assert esegui(K.decidi(1, "delete"))["ok"] is False
    # the reports
    esegui(K.decidi(tattiche["id"], "approve"))
    esegui(K.segnala(tattiche["id"], "mistake", "Ra8 is not mate"))
    s = esegui(K.segnalazioni())
    assert [(x["set_title"], x["type"], x["author"]) for x in s["reports"]] == [("Two tactics", "mistake", "gaelazzo")]
    assert esegui(K.chiudi_segnalazione(s["reports"][0]["id"], "Right, it is check"))["messaggio"] == "Report closed"
    assert esegui(K.segnalazioni())["reports"] == []
    # the accounts
    assert esegui(K.blocca("", "x"))["messaggio"] == "Write the Lichess account"
    assert "Reason" in esegui(K.blocca("anna", ""))["messaggio"]
    assert esegui(K.blocca("Anna", "Copied twice"))["messaggio"] == "anna blocked: it cannot propose sets"
    entra(monkeypatch, "t-anna")
    assert "Copied twice" in proponi("openings", "italian", "Again")["messaggio"]
    entra(monkeypatch, "t-nino")
    assert esegui(K.blocca("anna", "", False))["messaggio"] == "anna can propose sets again"
    log = esegui(K.registro())["log"]
    assert [x["azione"] for x in log][:3] == ["unblock", "block", "close report"]


def test_the_facts_for_the_administrator_in_words():
    s = {"genre": "tactics", "elements": 40, "author": "Anna", "author_blocked": True,
         "author_history": {"approved": 2, "rejected": 1},
         "report": {"fields_removed": 3, "without_game": 5, "public": {"lichess puzzles": 12},
                    "same_content_before": {"rejected": 1, "removed": 2}}}
    assert K.segnali(s) == [
        "Removed: 3 fields (names, dates, statistics).",
        "5 of 40 positions without the game they come from: they could be composed studies or problems, check the origin",
        "12 of 40 positions are in public-domain collections (lichess puzzles 12)",
        "The same content was rejected 1 time and removed 2 times before",
        "Anna: 2 approved, 1 rejected",
        "Anna is blocked"]


def test_the_catalog_cannot_be_reached(monkeypatch):
    async def giu(url, **kw):
        raise OSError("down")
    monkeypatch.setattr(K, "pyfetch", giu)
    K.predefinito(SITO)
    try:
        assert esegui(K.elenco()) == {"ok": False, "messaggio": "The catalog cannot be reached now: try again later"}
        assert esegui(K.aggiungi(1))["messaggio"] == "The catalog cannot be reached now: try again later"
    finally:
        K.predefinito("")


def test_the_report_of_the_cleaning_in_words():
    assert K.frase({}) == "Nothing to remove."
    assert K.frase({"comments_removed": 2, "fields_removed": 1, "duplicates_removed": 1}) == (
        "Removed: 2 comments, 1 field (names, dates, statistics), 1 repeated position.")
