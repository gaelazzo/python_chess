"""The catalog of Hires Chess: openings, tactics and endgames that anyone can
take, and that signed-in users can propose.

Browsing and taking a set needs nothing. Proposing a set needs the Lichess
sign-in of the page (Authorization: Bearer <the Lichess token>): the service
asks Lichess who it is (identita.py) and never stores the token. A proposal is
cleaned (pulizia.py: only positions and moves stay) and waits for an
administrator, a Lichess account listed in the configuration, who approves or
rejects it; an approved set can be reported by anyone (a wrong answer, a
problem of rights) and removed by an administrator.

The calls are listed in LEGGIMI.md. Every answer is JSON; an error is
{"error": "<what to tell the user>"} with its status.
"""
import json
import os
import re

from flask import Flask, jsonify, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import cors
from .deposito import Deposito
from .identita import Identita, NonRaggiungibile
from .pulizia import FORMATO, GENERI, Rifiuto, impronta, pulisci

LIVELLI = ("beginner", "intermediate", "advanced")
TIPI_SEGNALAZIONE = ("mistake", "rights", "other")
TEMA = re.compile(r"^[a-z0-9][a-z0-9 -]{0,29}$")
ECO = re.compile(r"^[A-E][0-9]{0,2}$")

PREDEFINITA = {
    "database": "catalogo.sqlite",
    "amministratori": [],
    "cors_origins": [],
    "lichess": "https://lichess.org",
    "host": "127.0.0.1",
    "porta": 8090,
    "proxy": 0,
    "limiti": {
        "byte_proposta": 2_000_000,
        "elementi": {"openings": 3000, "tactics": 500, "endgames": 200},
        "proposte_in_attesa": 5,
        "proposte_30_giorni": 10,
        "richieste": "300 per minute",
        "proposte": "10 per hour",
        "segnalazioni": "20 per hour",
    },
}


def carica_config(percorso: str) -> dict:
    """The configuration of a JSON file over the defaults; the database path is
    relative to the folder of the file."""
    with open(percorso, encoding="utf-8") as f:
        letta = json.load(f)
    cfg = json.loads(json.dumps(PREDEFINITA))
    for k, v in letta.items():
        if k == "limiti":
            cfg["limiti"].update(v)
        else:
            cfg[k] = v
    if not os.path.isabs(cfg["database"]):
        cfg["database"] = os.path.join(os.path.dirname(os.path.abspath(percorso)), cfg["database"])
    return cfg


class Errore(Exception):
    def __init__(self, stato: int, messaggio: str):
        super().__init__(messaggio)
        self.stato = stato
        self.messaggio = messaggio


def crea_app(cfg: dict, identita=None, deposito=None) -> Flask:
    """The Flask application.

    Args:
        cfg: the configuration (PREDEFINITA, carica_config)
        identita: who recognizes the tokens (Identita; a fake in the tests)
        deposito: the data (Deposito; one on cfg["database"] if missing)
    """
    limiti = cfg["limiti"]
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = int(limiti["byte_proposta"])
    app.json.ensure_ascii = False
    if cfg.get("proxy"):
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=int(cfg["proxy"]), x_proto=int(cfg["proxy"]))
    cors.installa(app, cfg.get("cors_origins"))
    limitatore = Limiter(get_remote_address, app=app, default_limits=[limiti["richieste"]],
                         storage_uri="memory://", headers_enabled=True)
    identita = identita or Identita(cfg.get("lichess", "https://lichess.org"))
    deposito = deposito or Deposito(cfg["database"])
    amministratori = {a.lower() for a in cfg.get("amministratori", [])}
    app.extensions["catalogo"] = {"deposito": deposito, "identita": identita}

    # ---- helpers

    def token():
        h = request.headers.get("Authorization", "")
        return h[7:].strip() if h.lower().startswith("bearer ") else ""

    def chi(obbligatorio=True):
        """The signed-in user (its row, with "admin"), or None when not
        required and not signed in or not recognized."""
        t = token()
        if not t:
            if obbligatorio:
                raise Errore(401, "Sign in with Lichess (in Setup) to do this")
            return None
        try:
            account = identita.chi(t)
        except NonRaggiungibile:
            if obbligatorio:
                raise Errore(503, "Lichess cannot be reached now, so the catalog cannot tell who you are: "
                                  "try again later")
            return None
        if account is None:
            if obbligatorio:
                raise Errore(401, "Your Lichess sign-in is no longer valid: sign in again in Setup")
            return None
        u = deposito.visto(account)
        u["admin"] = u["id"] in amministratori
        return u

    def amministratore():
        u = chi()
        if not u["admin"]:
            raise Errore(403, "Only an administrator of the catalog can do this")
        return u

    def corpo() -> dict:
        d = request.get_json(silent=True)
        if not isinstance(d, dict):
            raise Errore(400, "The request must be a JSON object")
        return d

    def testo(d, k, minimo, massimo, nome):
        v = d.get(k, "")
        if not isinstance(v, str):
            raise Errore(400, f"{nome}: it must be text")
        v = v.strip()
        if len(v) < minimo:
            raise Errore(400, f"{nome}: write it" if minimo <= 1 else f"{nome}: at least {minimo} characters")
        if len(v) > massimo:
            raise Errore(400, f"{nome}: at most {massimo} characters")
        return v

    def pubblico(s: dict, completo=False) -> dict:
        d = {"id": s["id"], "genre": s["genere"], "title": s["titolo"], "description": s["descrizione"],
             "level": s["livello"], "themes": s["temi"], "eco": s["eco"], "author": s["nome_autore"],
             "origin": s["origine"], "created": s["creato"], "elements": s["elementi"],
             "format": s["formato"], "downloads": s["scaricamenti"]}
        if s["stato"] == "approved":
            d["approved"] = s["deciso"]
        if completo:
            d.update({"state": s["stato"], "decided": s["deciso"], "reason": s["motivo"], "report": s["rapporto"]})
        return d

    def vede(s: dict, u) -> bool:
        """The author and the administrators see a set in any state."""
        return bool(u) and (u["admin"] or u["id"] == s["autore"])

    def da_vedere(id_: int, contenuto=False):
        s = deposito.insieme(id_, contenuto=contenuto)
        if not s:
            raise Errore(404, "There is no such set")
        u = None if s["stato"] == "approved" else chi(obbligatorio=False)
        if s["stato"] != "approved" and not vede(s, u):
            raise Errore(404, "There is no such set")
        return s, u

    # ---- errors

    @app.errorhandler(Errore)
    def _errore(e):
        return jsonify(error=e.messaggio), e.stato

    @app.errorhandler(HTTPException)
    def _http(e):
        messaggi = {404: "There is no such address in the catalog", 405: "This address does not take that request",
                    413: f"The set is too big: at most {limiti['byte_proposta'] // 1000} kB",
                    429: "Too many requests: wait a little and try again"}
        return jsonify(error=messaggi.get(e.code, e.description)), e.code

    # ---- public

    @app.get("/api/info")
    def info():
        return jsonify(genres=list(GENERI), levels=list(LIVELLI), report_types=list(TIPI_SEGNALAZIONE),
                       limits={"bytes": limiti["byte_proposta"], "elements": limiti["elementi"],
                               "pending": limiti["proposte_in_attesa"], "per_30_days": limiti["proposte_30_giorni"]})

    @app.get("/api/sets")
    def insiemi():
        a = request.args
        genere, livello = a.get("genre") or None, a.get("level") or None
        if genere and genere not in GENERI:
            raise Errore(400, f"genre: one of {', '.join(GENERI)}")
        if livello and livello not in LIVELLI:
            raise Errore(400, f"level: one of {', '.join(LIVELLI)}")
        ordine = a.get("order") or "popular"
        if ordine not in ("popular", "new"):
            raise Errore(400, "order: popular or new")
        eco = (a.get("eco") or "").strip().upper() or None
        if eco and not ECO.match(eco):
            raise Errore(400, "eco: a code such as B or B07")
        elenco = deposito.elenco(genere=genere, livello=livello, tema=(a.get("theme") or "").strip().lower() or None,
                                 eco=eco, testo=(a.get("q") or "").strip()[:80] or None, ordine=ordine)
        return jsonify(sets=[pubblico(s) for s in elenco])

    @app.get("/api/sets/<int:id_>")
    def insieme(id_):
        s, u = da_vedere(id_)
        return jsonify(pubblico(s, completo=vede(s, u)))

    @app.get("/api/sets/<int:id_>/content")
    def contenuto(id_):
        s, u = da_vedere(id_, contenuto=True)
        if s["stato"] == "approved" and token():
            u = chi(obbligatorio=False)
        if s["stato"] == "approved" and not vede(s, u):
            deposito.scaricato(id_)          # an administrator or the author looking at it is not a download
        return jsonify(id=s["id"], genre=s["genere"], title=s["titolo"], format=s["formato"],
                       content=s["contenuto"])

    @app.post("/api/sets/<int:id_>/report")
    @limitatore.limit(lambda: limiti["segnalazioni"])
    def segnala(id_):
        s = deposito.insieme(id_)
        if not s or s["stato"] != "approved":
            raise Errore(404, "There is no such set")
        d = corpo()
        tipo = d.get("type")
        if tipo not in TIPI_SEGNALAZIONE:
            raise Errore(400, f"type: one of {', '.join(TIPI_SEGNALAZIONE)}")
        spiega = testo(d, "text", 5, 2000, "What is wrong")
        contatto = testo(d, "contact", 0, 200, "Contact")
        u = chi(obbligatorio=False)
        n = deposito.segnala(id_, tipo, spiega, contatto, u["id"] if u else None)
        return jsonify(id=n), 201

    # ---- signed in

    @app.get("/api/me")
    def io():
        u = chi()
        return jsonify(user=u["nome"], admin=u["admin"], blocked=bool(u["bloccato"]), reason=u["motivo"],
                       proposals=[pubblico(s, completo=True) for s in deposito.elenco(stato=None, autore=u["id"],
                                                                                       ordine="new")])

    @app.post("/api/proposals")
    @limitatore.limit(lambda: limiti["proposte"])
    def proponi():
        u = chi()
        if u["bloccato"]:
            raise Errore(403, "Your account cannot propose sets" + (f": {u['motivo']}" if u["motivo"] else ""))
        d = corpo()
        genere = d.get("genre")
        if genere not in GENERI:
            raise Errore(400, f"genre: one of {', '.join(GENERI)}")
        titolo = testo(d, "title", 3, 80, "Title")
        descrizione = testo(d, "description", 0, 1000, "Description")
        livello = d.get("level")
        if livello not in LIVELLI:
            raise Errore(400, f"level: one of {', '.join(LIVELLI)}")
        temi = d.get("themes") or []
        if not isinstance(temi, list) or len(temi) > 10:
            raise Errore(400, "Themes: at most 10")
        temi = sorted({str(t).strip().lower() for t in temi if str(t).strip()})
        if any(not TEMA.match(t) for t in temi):
            raise Errore(400, "Themes: short words, letters and digits (at most 30 characters each)")
        eco = d.get("eco") or []
        if not isinstance(eco, list) or len(eco) > 30:
            raise Errore(400, "ECO: at most 30 codes")
        eco = sorted({str(e).strip().upper() for e in eco if str(e).strip()})
        if any(not ECO.match(e) or len(e) != 3 for e in eco):
            raise Errore(400, "ECO: codes such as B07")
        origine = testo(d, "origin", 5, 500, "Where the material comes from")
        if d.get("declaration") is not True:
            raise Errore(400, "Declare that the material is yours or free to use, and that it can be shared")
        if deposito.in_attesa(u["id"]) >= int(limiti["proposte_in_attesa"]):
            raise Errore(429, f"You have {limiti['proposte_in_attesa']} proposals waiting: "
                              "wait for the decision before proposing more")
        if deposito.proposte_recenti(u["id"], 30) >= int(limiti["proposte_30_giorni"]):
            raise Errore(429, f"At most {limiti['proposte_30_giorni']} proposals in 30 days")
        try:
            pulito, rapporto = pulisci(genere, d.get("content"), limiti["elementi"])
        except Rifiuto as e:
            raise Errore(400, str(e))
        firma = impronta(pulito)
        gia = deposito.stessi(firma)
        if gia.get("approved"):
            raise Errore(409, "The same set is already in the catalog")
        if gia.get("pending"):
            raise Errore(409, "The same set has already been proposed and is waiting for the decision")
        chiavi = rapporto.pop("keys")
        rapporto["public"] = deposito.quanti_noti(chiavi) if chiavi else {}
        rapporto["same_content_before"] = gia
        n = deposito.proponi({"genere": genere, "titolo": titolo, "descrizione": descrizione, "livello": livello,
                              "temi": temi, "eco": eco, "origine": origine, "formato": FORMATO[genere],
                              "contenuto": pulito, "elementi": rapporto["elements"], "rapporto": rapporto,
                              "impronta": firma}, u["id"])
        return jsonify(id=n, state="pending", report=rapporto), 201

    # ---- administrators

    @app.get("/api/admin/sets")
    def da_decidere():
        amministratore()
        stato = request.args.get("state", "pending")
        if stato not in ("pending", "approved", "rejected", "removed"):
            raise Errore(400, "state: pending, approved, rejected or removed")
        uscita = []
        for s in deposito.elenco(stato=stato, ordine="old" if stato == "pending" else "new", limite=500):
            d = pubblico(s, completo=True)
            autore = deposito.utente(s["autore"])
            d["author_id"] = s["autore"]
            d["author_history"] = deposito.storia_autore(s["autore"])
            d["author_blocked"] = bool(autore and autore["bloccato"])
            uscita.append(d)
        return jsonify(sets=uscita)

    def decisione(id_, stato, da, serve_motivo):
        u = amministratore()
        motivo = testo(corpo() if request.data else {}, "reason", 3 if serve_motivo else 0, 500, "Reason")
        if not deposito.insieme(id_):
            raise Errore(404, "There is no such set")
        if not deposito.decidi(id_, stato, motivo, u["id"], da=da):
            raise Errore(409, f"The set is not {' or '.join(da)}")
        return jsonify(pubblico(deposito.insieme(id_), completo=True))

    @app.post("/api/admin/sets/<int:id_>/approve")
    def approva(id_):
        return decisione(id_, "approved", ("pending",), False)

    @app.post("/api/admin/sets/<int:id_>/reject")
    def rifiuta(id_):
        return decisione(id_, "rejected", ("pending",), True)

    @app.post("/api/admin/sets/<int:id_>/remove")
    def togli(id_):
        return decisione(id_, "removed", ("approved", "pending"), True)

    @app.get("/api/admin/reports")
    def segnalazioni():
        amministratore()
        stato = request.args.get("state", "open")
        if stato not in ("open", "closed", "all"):
            raise Errore(400, "state: open, closed or all")
        return jsonify(reports=[{"id": r["id"], "set": r["insieme"], "set_title": r["titolo"],
                                 "set_state": r["stato_insieme"], "type": r["tipo"], "text": r["testo"],
                                 "contact": r["contatto"], "author": r["autore"], "created": r["creato"],
                                 "state": r["stato"], "outcome": r["esito"], "closed": r["chiuso"],
                                 "reports_on_set": r["sullo_stesso"]}
                                for r in deposito.segnalazioni(None if stato == "all" else stato)])

    @app.post("/api/admin/reports/<int:id_>/close")
    def chiudi(id_):
        u = amministratore()
        esito = testo(corpo(), "outcome", 3, 500, "Outcome")
        if not deposito.chiudi_segnalazione(id_, esito, u["id"]):
            raise Errore(404, "There is no such open report")
        return jsonify(id=id_, state="closed")

    @app.post("/api/admin/users/<nome>/block")
    def blocca(nome):
        u = amministratore()
        motivo = testo(corpo(), "reason", 3, 500, "Reason")
        if not deposito.blocca(nome, True, motivo, u["id"]):
            raise Errore(404, "This Lichess account never signed in to the catalog")
        return jsonify(user=nome.lower(), blocked=True)

    @app.post("/api/admin/users/<nome>/unblock")
    def sblocca(nome):
        u = amministratore()
        if not deposito.blocca(nome, False, "", u["id"]):
            raise Errore(404, "This Lichess account never signed in to the catalog")
        return jsonify(user=nome.lower(), blocked=False)

    @app.get("/api/admin/log")
    def registro():
        amministratore()
        return jsonify(log=deposito.registro())

    return app
