"""The catalog service: browse, propose, decide, report; Lichess is faked."""
import json
from datetime import datetime, timedelta, timezone

import chess
import pytest
import requests

from catalogo.deposito import Deposito
from catalogo.identita import Identita, NonRaggiungibile
from catalogo.servizio import PREDEFINITA, carica_config, crea_app

APERTURA = '[Event "Italian"]\n[White "Rossi"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 {Giuoco Piano} *\n'
FINALE = '[Event "Two rooks"]\n[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1"]\n\n*\n'
TATTICA = [{"fen": "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "ok": "a1a8", "white": "Bianchi"}]


class Lichess:
    """The accounts of the tokens, as Lichess would answer."""
    def __init__(self):
        self.account = {"t-nino": {"id": "gaelazzo", "nome": "GaeLazzo"},
                        "t-anna": {"id": "anna", "nome": "Anna"},
                        "t-bruno": {"id": "bruno", "nome": "Bruno"}}
        self.spento = False

    def chi(self, token):
        if self.spento:
            raise NonRaggiungibile("down")
        return self.account.get(token)


class Orologio:
    def __init__(self):
        self.t = datetime(2027, 1, 10, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.t


@pytest.fixture
def ambiente(tmp_path):
    cfg = json.loads(json.dumps(PREDEFINITA))
    cfg["database"] = str(tmp_path / "catalogo.sqlite")
    cfg["amministratori"] = ["GaeLazzo"]
    cfg["cors_origins"] = ["https://chess.example"]
    cfg["limiti"]["richieste"] = "1000 per minute"
    cfg["limiti"]["proposte"] = "1000 per hour"
    orologio = Orologio()
    lichess = Lichess()
    deposito = Deposito(cfg["database"], adesso=orologio)
    app = crea_app(cfg, identita=lichess, deposito=deposito)
    return app.test_client(), lichess, orologio, deposito, cfg


def h(token):
    return {"Authorization": f"Bearer {token}"}


def proposta(**kw):
    d = {"genre": "openings", "title": "Italian Game", "description": "The first moves of the Italian",
         "level": "beginner", "themes": ["Development", "center"], "eco": ["c50"],
         "origin": "Written by me", "declaration": True, "content": APERTURA}
    d.update(kw)
    return d


def proponi(client, token="t-anna", **kw):
    return client.post("/api/proposals", json=proposta(**kw), headers=h(token))


def approva(client, id_):
    r = client.post(f"/api/admin/sets/{id_}/approve", headers=h("t-nino"))
    assert r.status_code == 200, r.json
    return r


def test_info_says_genres_levels_and_limits(ambiente):
    c, *_ = ambiente
    r = c.get("/api/info").json
    assert r["genres"] == ["openings", "tactics", "endgames"]
    assert r["limits"]["elements"]["tactics"] == 500 and r["limits"]["pending"] == 5


def test_a_proposal_is_cleaned_waits_and_appears_only_when_approved(ambiente):
    c, *_ = ambiente
    r = proponi(c)
    assert r.status_code == 201, r.json
    id_ = r.json["id"]
    assert r.json["state"] == "pending"
    rap = r.json["report"]
    assert rap["comments_removed"] == 1 and rap["headers_removed"] == 1 and rap["elements"] == 5
    assert "keys" not in rap
    assert c.get("/api/sets").json["sets"] == []                     # not yet public
    assert c.get(f"/api/sets/{id_}").status_code == 404
    assert c.get(f"/api/sets/{id_}/content").status_code == 404
    mio = c.get(f"/api/sets/{id_}", headers=h("t-anna")).json        # the author sees it
    assert mio["state"] == "pending" and mio["author"] == "Anna"
    assert c.get(f"/api/sets/{id_}", headers=h("t-bruno")).status_code == 404
    approva(c, id_)
    elenco = c.get("/api/sets").json["sets"]
    assert [s["id"] for s in elenco] == [id_]
    s = elenco[0]
    assert s["themes"] == ["center", "development"] and s["eco"] == ["C50"]
    assert "state" not in s and "report" not in s and s["approved"]
    k = c.get(f"/api/sets/{id_}/content").json
    assert k["format"] == "pgn" and "Rossi" not in k["content"] and "Giuoco" not in k["content"]
    assert "1. e4 e5 2. Nf3 Nc6 3. Bc4" in k["content"]
    assert c.get(f"/api/sets/{id_}").json["downloads"] == 1
    c.get(f"/api/sets/{id_}/content", headers=h("t-nino"))       # the administrator looking: not a download
    c.get(f"/api/sets/{id_}/content", headers=h("t-anna"))       # nor the author
    assert c.get(f"/api/sets/{id_}").json["downloads"] == 1
    c.get(f"/api/sets/{id_}/content", headers=h("t-bruno"))
    assert c.get(f"/api/sets/{id_}").json["downloads"] == 2


def test_tactics_and_endgames(ambiente):
    c, *_ = ambiente
    t = proponi(c, genre="tactics", title="Back rank", content=TATTICA, eco=[])
    f = proponi(c, genre="endgames", title="Rooks", content=FINALE, eco=[])
    assert t.status_code == 201 and f.status_code == 201, (t.json, f.json)
    assert t.json["report"]["fields_removed"] == 1 and t.json["report"]["without_game"] == 1
    approva(c, t.json["id"]); approva(c, f.json["id"])
    k = c.get(f"/api/sets/{t.json['id']}/content").json
    assert k["format"] == "positions" and k["content"] == [{"fen": TATTICA[0]["fen"], "ok": "a1a8", "moves": ""}]
    assert [s["title"] for s in c.get("/api/sets?genre=endgames").json["sets"]] == ["Rooks"]


def test_filters_and_order(ambiente):
    c, *_ = ambiente
    a = proponi(c, title="Italian Game").json["id"]
    b = proponi(c, title="Sicilian basics", level="intermediate", themes=["sharp"], eco=["B20"],
                content="1. e4 c5 2. Nf3 d6 *").json["id"]
    approva(c, a); approva(c, b)
    c.get(f"/api/sets/{a}/content")
    ids = lambda q: [s["id"] for s in c.get("/api/sets" + q).json["sets"]]
    assert ids("") == [a, b]                       # the most taken first
    assert ids("?order=new") == [b, a]
    assert ids("?level=intermediate") == [b]
    assert ids("?theme=sharp") == [b]
    assert ids("?eco=B") == [b] and ids("?eco=c50") == [a]
    assert ids("?q=sicil") == [b]
    for q in ("?genre=music", "?level=master", "?order=random", "?eco=Z9"):
        assert c.get("/api/sets" + q).status_code == 400


@pytest.mark.parametrize("cambio, messaggio", [
    ({"genre": "music"}, "genre"),
    ({"title": "ab"}, "Title: at least 3"),
    ({"title": "x" * 81}, "Title: at most 80"),
    ({"description": 5}, "Description: it must be text"),
    ({"level": "master"}, "level"),
    ({"themes": ["a"] * 11}, "Themes: at most 10"),
    ({"themes": ["no_underscores!"]}, "Themes: short words"),
    ({"eco": ["Z99"]}, "ECO: codes"),
    ({"eco": ["B"]}, "ECO: codes"),
    ({"origin": ""}, "Where the material comes from"),
    ({"declaration": False}, "Declare"),
    ({"declaration": "yes"}, "Declare"),
    ({"content": "1. e4 e5 2. Ke3 *"}, "Game 1"),
    ({"genre": "tactics", "content": [{"fen": chess.STARTING_FEN, "ok": "e2e5"}]}, "not legal"),
])
def test_a_proposal_is_checked(ambiente, cambio, messaggio):
    c, *_ = ambiente
    r = proponi(c, **cambio)
    assert r.status_code == 400 and messaggio in r.json["error"], r.json


def test_proposing_needs_a_valid_lichess_sign_in(ambiente):
    c, lichess, *_ = ambiente
    r = c.post("/api/proposals", json=proposta())
    assert r.status_code == 401 and "Sign in with Lichess" in r.json["error"]
    r = proponi(c, token="t-unknown")
    assert r.status_code == 401 and "no longer valid" in r.json["error"]
    lichess.spento = True
    r = proponi(c)
    assert r.status_code == 503 and "Lichess cannot be reached" in r.json["error"]
    assert c.get("/api/sets").status_code == 200       # browsing still works


def test_the_same_set_twice(ambiente):
    c, *_ = ambiente
    id_ = proponi(c).json["id"]
    r = proponi(c, token="t-bruno", content=APERTURA.replace("{Giuoco Piano} ", ""))
    assert r.status_code == 409 and "already been proposed" in r.json["error"]
    approva(c, id_)
    assert proponi(c, token="t-bruno").status_code == 409
    c.post(f"/api/admin/sets/{id_}/remove", json={"reason": "copied from a book"}, headers=h("t-nino"))
    r = proponi(c, token="t-bruno")
    assert r.status_code == 201 and r.json["report"]["same_content_before"] == {"removed": 1}


def test_limits_of_a_person(ambiente):
    c, _, orologio, _, cfg = ambiente
    cfg["limiti"]["proposte_in_attesa"] = 2
    cfg["limiti"]["proposte_30_giorni"] = 3
    linee = ["1. d4 *", "1. c4 *", "1. Nf3 *", "1. g3 *", "1. b3 *"]
    assert proponi(c, content=linee[0]).status_code == 201
    assert proponi(c, content=linee[1]).status_code == 201
    r = proponi(c, content=linee[2])
    assert r.status_code == 429 and "2 proposals waiting" in r.json["error"]
    for s in c.get("/api/admin/sets", headers=h("t-nino")).json["sets"]:
        approva(c, s["id"])
    assert proponi(c, content=linee[2]).status_code == 201
    r = proponi(c, content=linee[3])
    assert r.status_code == 429 and "3 proposals in 30 days" in r.json["error"]
    orologio.t += timedelta(days=31)
    assert proponi(c, content=linee[3]).status_code == 201


def test_too_big(ambiente, tmp_path):
    cfg = json.loads(json.dumps(PREDEFINITA))
    cfg["database"] = str(tmp_path / "piccolo.sqlite")
    cfg["limiti"]["byte_proposta"] = 1000
    c = crea_app(cfg, identita=Lichess()).test_client()
    r = proponi(c, content="1. e4 *" + " " * 2000)
    assert r.status_code == 413 and "at most 1 kB" in r.json["error"]


def test_administrators_decide(ambiente):
    c, *_ = ambiente
    a = proponi(c).json["id"]
    b = proponi(c, content="1. d4 *").json["id"]
    for percorso in (f"/api/admin/sets/{a}/approve", "/api/admin/reports", "/api/admin/log"):
        assert c.post(percorso, headers=h("t-anna")).status_code in (403, 405)
        assert c.get(percorso, headers=h("t-anna")).status_code in (403, 405)
    elenco = c.get("/api/admin/sets", headers=h("t-nino")).json["sets"]
    assert [s["id"] for s in elenco] == [a, b] and elenco[0]["author_id"] == "anna"
    assert elenco[0]["author_history"] == {"pending": 2} and elenco[0]["report"]["elements"] == 5
    r = c.post(f"/api/admin/sets/{b}/reject", json={}, headers=h("t-nino"))
    assert r.status_code == 400 and "Reason" in r.json["error"]
    r = c.post(f"/api/admin/sets/{b}/reject", json={"reason": "Only one move"}, headers=h("t-nino"))
    assert r.json["state"] == "rejected" and r.json["reason"] == "Only one move"
    assert c.post(f"/api/admin/sets/{b}/approve", headers=h("t-nino")).status_code == 409
    assert c.post("/api/admin/sets/999/approve", headers=h("t-nino")).status_code == 404
    approva(c, a)
    io = c.get("/api/me", headers=h("t-anna")).json
    assert io["user"] == "Anna" and not io["admin"]
    assert {p["id"]: p["state"] for p in io["proposals"]} == {a: "approved", b: "rejected"}
    assert [p["reason"] for p in io["proposals"] if p["id"] == b] == ["Only one move"]
    assert c.get("/api/me", headers=h("t-nino")).json["admin"] is True
    log = [(x["chi"], x["azione"], x["insieme"]) for x in c.get("/api/admin/log", headers=h("t-nino")).json["log"]]
    assert ("anna", "propose", a) in log and ("gaelazzo", "reject", b) in log and ("gaelazzo", "approve", a) in log


def test_reports_and_removal(ambiente):
    c, lichess, *_ = ambiente
    a = proponi(c).json["id"]
    assert c.post(f"/api/sets/{a}/report", json={"type": "rights", "text": "From my book"}).status_code == 404
    approva(c, a)
    r = c.post(f"/api/sets/{a}/report", json={"type": "rights", "text": "This comes from my book",
                                               "contact": "author@example.org"})
    assert r.status_code == 201                             # no sign-in needed
    r = c.post(f"/api/sets/{a}/report", json={"type": "mistake", "text": "Move 3 is wrong"}, headers=h("t-bruno"))
    assert r.status_code == 201
    assert c.post(f"/api/sets/{a}/report", json={"type": "spam", "text": "xxxxx"}).status_code == 400
    assert c.post(f"/api/sets/{a}/report", json={"type": "other", "text": "x"}).status_code == 400
    lichess.spento = True                                   # Lichess down: the report is anonymous
    assert c.post(f"/api/sets/{a}/report", json={"type": "other", "text": "Hello there"},
                  headers=h("t-bruno")).status_code == 201
    lichess.spento = False
    rep = c.get("/api/admin/reports", headers=h("t-nino")).json["reports"]
    assert [(x["type"], x["author"], x["reports_on_set"]) for x in rep] == [
        ("rights", None, 3), ("mistake", "bruno", 3), ("other", None, 3)]
    assert rep[0]["contact"] == "author@example.org"
    r = c.post(f"/api/admin/sets/{a}/remove", json={"reason": "Copied from a book"}, headers=h("t-nino"))
    assert r.json["state"] == "removed"
    assert c.get("/api/sets").json["sets"] == [] and c.get(f"/api/sets/{a}/content").status_code == 404
    r = c.post(f"/api/admin/reports/{rep[0]['id']}/close", json={"outcome": "Removed"}, headers=h("t-nino"))
    assert r.status_code == 200
    assert c.post(f"/api/admin/reports/{rep[0]['id']}/close", json={"outcome": "Again"},
                  headers=h("t-nino")).status_code == 404
    assert len(c.get("/api/admin/reports", headers=h("t-nino")).json["reports"]) == 2
    assert len(c.get("/api/admin/reports?state=all", headers=h("t-nino")).json["reports"]) == 3


def test_blocking_an_account(ambiente):
    c, *_ = ambiente
    assert c.post("/api/admin/users/carla/block", json={"reason": "spam"}, headers=h("t-nino")).status_code == 404
    proponi(c)
    r = c.post("/api/admin/users/Anna/block", json={"reason": "Copied material twice"}, headers=h("t-nino"))
    assert r.json == {"user": "anna", "blocked": True}
    r = proponi(c, content="1. d4 *")
    assert r.status_code == 403 and "Copied material twice" in r.json["error"]
    assert c.get("/api/admin/sets", headers=h("t-nino")).json["sets"][0]["author_blocked"] is True
    assert c.get("/api/me", headers=h("t-anna")).json["blocked"] is True
    c.post("/api/admin/users/anna/unblock", headers=h("t-nino"))
    assert proponi(c, content="1. d4 *").status_code == 201


def test_public_domain_positions_are_counted_for_the_administrator(ambiente):
    c, _, _, deposito, _ = ambiente
    assert deposito.aggiungi_noti([chess.Board(TATTICA[0]["fen"]).epd()], "lichess puzzles") == 1
    r = proponi(c, genre="tactics", content=TATTICA + [{"fen": chess.STARTING_FEN, "ok": "e2e4"}], eco=[])
    assert r.json["report"]["public"] == {"lichess puzzles": 1}


def test_the_page_of_the_site_may_call(ambiente):
    c, *_ = ambiente
    r = c.open("/api/proposals", method="OPTIONS", headers={
        "Origin": "https://chess.example", "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "authorization, content-type"})
    assert r.status_code == 204
    assert r.headers["Access-Control-Allow-Origin"] == "https://chess.example"
    assert "Authorization" in r.headers["Access-Control-Allow-Headers"]
    r = c.get("/api/sets", headers={"Origin": "https://other.example"})
    assert "Access-Control-Allow-Origin" not in r.headers
    r = proponi(c, token="t-unknown")
    assert r.status_code == 401


def test_too_many_requests(tmp_path):
    cfg = json.loads(json.dumps(PREDEFINITA))
    cfg["database"] = str(tmp_path / "limiti.sqlite")
    cfg["limiti"]["segnalazioni"] = "2 per hour"
    c = crea_app(cfg, identita=Lichess()).test_client()
    codici = [c.post("/api/sets/1/report", json={}).status_code for _ in range(3)]
    assert codici == [404, 404, 429]
    assert "Too many requests" in c.post("/api/sets/1/report", json={}).json["error"]


def test_configuration_file(tmp_path):
    f = tmp_path / "config.json"
    f.write_text(json.dumps({"amministratori": ["x"], "limiti": {"proposte_in_attesa": 1}}), encoding="utf-8")
    cfg = carica_config(str(f))
    assert cfg["database"] == str(tmp_path / "catalogo.sqlite")
    assert cfg["limiti"]["proposte_in_attesa"] == 1 and cfg["limiti"]["proposte_30_giorni"] == 10


class Risposta:
    def __init__(self, stato, dati=None):
        self.status_code, self._dati = stato, dati

    def json(self):
        return self._dati


class Sessione:
    def __init__(self, risposte):
        self.risposte, self.chiamate = list(risposte), []

    def get(self, url, **kw):
        self.chiamate.append((url, kw["headers"]["Authorization"]))
        r = self.risposte.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


def test_lichess_is_asked_once_in_a_while():
    t = [0.0]
    s = Sessione([Risposta(200, {"id": "GaeLazzo", "username": "GaeLazzo"}), Risposta(200, {"id": "gaelazzo"}),
                  Risposta(401), Risposta(500), requests.ConnectionError("no")])
    i = Identita("https://lichess.example/", sessione=s, durata=600, orologio=lambda: t[0])
    assert i.chi("tok") == {"id": "gaelazzo", "nome": "GaeLazzo"}
    assert i.chi("tok") == {"id": "gaelazzo", "nome": "GaeLazzo"} and len(s.chiamate) == 1
    assert s.chiamate[0] == ("https://lichess.example/api/account", "Bearer tok")
    t[0] = 601
    assert i.chi("tok") == {"id": "gaelazzo", "nome": "gaelazzo"} and len(s.chiamate) == 2
    assert i.chi("bad") is None
    with pytest.raises(NonRaggiungibile):
        i.chi("x")
    with pytest.raises(NonRaggiungibile):
        i.chi("y")
    assert i.chi("") is None
    assert all("tok" not in k for k in i._ricordati)       # only a fingerprint of the token
