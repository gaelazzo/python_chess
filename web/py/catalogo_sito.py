"""The catalog of the site: openings, tactics and endgames shared by everyone
(the service in catalogo/ of the repository, see catalogo/LEGGIMI.md).

The address is the site's (web/sito.json, "catalogo"), as for BrainMaster: the
user does not choose it. Browsing and taking a set needs nothing; proposing one
needs the Lichess sign-in of Setup, whose token goes to the service, which asks
Lichess who it is.

A set taken from the catalog becomes what the program already uses:
* openings: a repertoire, openings/<title>.pgn, for Study openings;
* endgames: endgames/<title>.pgn, for Endgames;
* tactics: a learning base <title>, for Solve positions.
data/catalog.json remembers which set became which file or base.
"""
import json
import os

import chess
import chess.pgn
from pyodide.http import pyfetch

import json_helper
from config import config
from LearningBase import LearningBase, learningBases, DATA_FOLDER

import archivio

NESSUN_SERVIZIO = "The catalog is not available on this site yet"
GENERI = {"openings": "Openings", "tactics": "Tactics", "endgames": "Endgames"}
LIVELLI = {"beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced"}
# where a set goes, and the screen that uses it
DOVE = {"openings": ("openings", "aperture", "Study openings"),
        "endgames": ("endgames", "finali", "Endgames"),
        "tactics": ("data", "posizioni", "Solve positions")}
VIETATI = '\\/:*?"<>|'

PREDEFINITO = {"url": ""}


class Servizio(RuntimeError):
    """The catalog cannot be reached or refused the call: the message says why."""


# --------------------------------------------------------------------------- #
# the service
# --------------------------------------------------------------------------- #
def indirizzo():
    url = PREDEFINITO["url"].strip()
    return url if not url or url.endswith("/") else url + "/"


def predefinito(url):
    """The page tells the site's catalog address (web/sito.json)."""
    PREDEFINITO["url"] = (url or "").strip()
    return {"ok": True, "indirizzo": indirizzo()}


def _token():
    return (getattr(config, "lichess_token", "") or "").strip()


def servizio():
    """Where the catalog is, and whether the user is signed in with Lichess."""
    return {"indirizzo": indirizzo(), "entrato": bool(_token()), "generi": GENERI, "livelli": LIVELLI}


async def _chiama(percorso, corpo=None, accesso=False):
    """The answer of the service as JSON; Servizio when it fails."""
    if not indirizzo():
        raise Servizio(NESSUN_SERVIZIO)
    h = {"Accept": "application/json"}
    kw = {"method": "GET"}
    if corpo is not None:
        h["Content-Type"] = "application/json"
        kw = {"method": "POST", "body": json.dumps(corpo)}
    if accesso and _token():
        h["Authorization"] = f"Bearer {_token()}"
    try:
        r = await pyfetch(indirizzo() + "api/" + percorso, headers=h, **kw)
        testo = await r.string()
    except Exception:
        raise Servizio("The catalog cannot be reached now: try again later")
    try:
        dati = json.loads(testo)
    except ValueError:
        dati = None
    if not 200 <= r.status < 300:
        errore = dati.get("error") if isinstance(dati, dict) else None
        raise Servizio(errore or f"The catalog answered {r.status}")
    return dati


# --------------------------------------------------------------------------- #
# what was taken (data/catalog.json)
# --------------------------------------------------------------------------- #
def _registro_file():
    return os.path.join(DATA_FOLDER, "catalog.json")


def _registro():
    p = _registro_file()
    try:
        return json_helper.read_struct(p) if os.path.isfile(p) else {}
    except Exception:
        return {}


def _esiste(voce):
    if voce["genere"] == "tactics":
        return voce["nome"] in learningBases
    cartella = DOVE[voce["genere"]][0]
    return os.path.isfile(os.path.join(archivio.RADICE, cartella, voce["nome"] + ".pgn"))


def preso(id_):
    """What a set became here (its name), or None: a file or base removed since does not count."""
    voce = _registro().get(str(id_))
    return voce["nome"] if voce and _esiste(voce) else None


def _ricorda(id_, genere, nome, titolo):
    r = _registro()
    r[str(id_)] = {"genere": genere, "nome": nome, "titolo": titolo}
    with open(_registro_file(), "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)


def _nome_libero(titolo, genere):
    """A name for the file or the base from the title, not taken yet."""
    base = "".join(c for c in titolo if c not in VIETATI and c >= " ").strip().rstrip(".")[:60] or "catalog"
    nome, n = base, 1
    while True:
        if genere == "tactics":
            preso_ = nome in learningBases
        else:
            preso_ = os.path.isfile(os.path.join(archivio.RADICE, DOVE[genere][0], nome + ".pgn"))
        if not preso_:
            return nome
        n += 1
        nome = f"{base} ({n})"


# --------------------------------------------------------------------------- #
# browse and take
# --------------------------------------------------------------------------- #
async def elenco(genere="", livello="", tema="", eco="", testo="", ordine="popular"):
    """The approved sets, with what each became here."""
    q = {"genre": genere, "level": livello, "theme": tema, "eco": eco, "q": testo, "order": ordine}
    from urllib.parse import urlencode
    try:
        dati = await _chiama("sets?" + urlencode({k: v for k, v in q.items() if v}))
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    insiemi = dati.get("sets", [])
    for s in insiemi:
        s["preso"] = preso(s["id"])
        s["schermata"] = DOVE[s["genre"]][1]
    return {"ok": True, "insiemi": insiemi}


async def aggiungi(id_):
    """Takes a set: a repertoire, an endgame file or a learning base."""
    try:
        dati = await _chiama(f"sets/{int(id_)}/content")
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    genere, titolo = dati["genre"], dati["title"]
    nome = _nome_libero(titolo, genere)
    if genere == "tactics":
        lb = LearningBase(16, 80, 0.5, False)
        lb.setFileName(nome)
        for p in dati["content"]:
            board = chess.Board()
            mosse = (p.get("moves") or "").split()
            if mosse:
                for m in mosse:
                    board.push_uci(m)
            else:
                board = chess.Board(p["fen"])
            partita = chess.pgn.Game()
            if p.get("eco"):
                partita.headers["ECO"] = p["eco"]
            lb.addPosition(partita, board, p["ok"])
        learningBases[nome] = lb
        lb.save()
        n = len(lb.positions)
        cosa = f"the learning base {nome}, {n} position{'' if n == 1 else 's'}"
    else:
        cartella = DOVE[genere][0]
        with open(os.path.join(archivio.RADICE, cartella, nome + ".pgn"), "w", encoding="utf-8") as f:
            f.write(dati["content"])
        cosa = f"{nome} in {cartella}"
    _ricorda(id_, genere, nome, titolo)
    archivio.salva()
    _, schermata, etichetta = DOVE[genere]
    return {"ok": True, "nome": nome, "schermata": schermata,
            "messaggio": f"Added: {cosa}. Open it in {etichetta}."}


async def segnala(id_, tipo, testo, contatto=""):
    try:
        await _chiama(f"sets/{int(id_)}/report", {"type": tipo, "text": testo, "contact": contatto}, accesso=True)
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    return {"ok": True, "messaggio": "Thank you: the report goes to the administrators of the catalog"}


# --------------------------------------------------------------------------- #
# propose
# --------------------------------------------------------------------------- #
def sorgenti(genere):
    """What can be proposed for a genre: the repertoires, the endgame files, the bases."""
    if genere == "tactics":
        return [n for n in sorted(learningBases, key=str.lower) if learningBases[n].positions]
    return archivio.nomi_pgn(DOVE.get(genere, ("openings",))[0])


def _posizioni(nome):
    """The positions of a base as the catalog takes them; the game up to the
    position only when it starts from the initial position."""
    out = []
    for p in learningBases[nome].positions.values():
        mosse = (p.moves or "").strip()
        if mosse:
            b = chess.Board()
            try:
                for m in mosse.split():
                    b.push_uci(m)
                if b.epd() != chess.Board(p.fen).epd():
                    mosse = ""
            except ValueError:
                mosse = ""
        out.append({"fen": p.fen, "ok": p.ok, "moves": mosse, "eco": p.eco or ""})
    return out


def frase(r):
    """The report of the cleaning in words."""
    tolti = [(r.get("comments_removed", 0), "comment", "comments"),
             (r.get("symbols_removed", 0), "symbol", "symbols"),
             (r.get("headers_removed", 0), "header (names, dates, places)", "headers (names, dates, places)"),
             (r.get("fields_removed", 0), "field (names, dates, statistics)", "fields (names, dates, statistics)"),
             (r.get("duplicates_removed", 0), "repeated position", "repeated positions")]
    parti = [f"{n} {uno if n == 1 else tanti}" for n, uno, tanti in tolti if n]
    return "Removed: " + ", ".join(parti) + "." if parti else "Nothing to remove."


async def proponi(genere, sorgente, titolo, descrizione, livello, temi, eco, origine, dichiarazione):
    """Proposes a repertoire, an endgame file or a base to the catalog."""
    if not _token():
        return {"ok": False, "accesso": True, "messaggio": "Sign in with Lichess to propose a set"}
    if genere not in GENERI:
        return {"ok": False, "messaggio": "Choose what you propose: openings, tactics or endgames"}
    if genere == "tactics":
        if sorgente not in learningBases:
            return {"ok": False, "messaggio": "Choose a learning base"}
        contenuto = _posizioni(sorgente)
    else:
        p = os.path.join(archivio.RADICE, DOVE[genere][0], (sorgente or "") + ".pgn")
        if not sorgente or not os.path.isfile(p):
            return {"ok": False, "messaggio": "Choose a file"}
        with open(p, encoding="utf-8", errors="replace") as f:
            contenuto = f.read()
    corpo = {"genre": genere, "title": titolo or "", "description": descrizione or "", "level": livello,
             "themes": [t.strip() for t in (temi or "").replace(";", ",").split(",") if t.strip()],
             "eco": [e.strip() for e in (eco or "").replace(";", ",").replace(" ", ",").split(",") if e.strip()],
             "origin": origine or "", "declaration": dichiarazione is True, "content": contenuto}
    try:
        r = await _chiama("proposals", corpo, accesso=True)
    except Servizio as e:
        return {"ok": False, "messaggio": str(e), "accesso": "Lichess" in str(e) and "sign" in str(e).lower()}
    return {"ok": True, "id": r["id"], "rapporto": r["report"],
            "messaggio": f"Proposed: an administrator looks at it before it appears in the catalog. "
                         f"{frase(r['report'])}"}


async def mie():
    """Who the catalog sees, and the user's proposals with their state."""
    if not _token():
        return {"ok": True, "entrato": False, "proposte": []}
    try:
        r = await _chiama("me", accesso=True)
    except Servizio as e:
        return {"ok": False, "entrato": True, "messaggio": str(e)}
    return {"ok": True, "entrato": True, "utente": r["user"], "admin": r["admin"], "bloccato": r["blocked"],
            "motivo": r.get("reason"), "proposte": r["proposals"]}


# --------------------------------------------------------------------------- #
# administrators (the Lichess accounts of the service's configuration)
# --------------------------------------------------------------------------- #
def segnali(s):
    """The facts an administrator decides on, in words: what the cleaning
    removed, where the positions come from, the same content before, the author."""
    r = s.get("report") or {}
    n = s.get("elements", 0)
    cosa = "move" if s.get("genre") == "openings" else "position"
    out = [frase(r)]
    senza = r.get("without_game", 0)
    if senza:
        out.append(f"{senza} of {n} {cosa}s without the game they come from: they could be composed studies or "
                   "problems, check the origin")
    pubblici = r.get("public") or {}
    if pubblici:
        out.append(f"{sum(pubblici.values())} of {n} {cosa}s are in public-domain collections (" +
                   ", ".join(f"{k} {v}" for k, v in sorted(pubblici.items())) + ")")
    prima = r.get("same_content_before") or {}
    parole = {"rejected": "rejected", "removed": "removed"}
    gia = [f"{parole[k]} {v} time{'' if v == 1 else 's'}" for k, v in sorted(prima.items()) if k in parole and v]
    if gia:
        out.append("The same content was " + " and ".join(gia) + " before")
    storia = s.get("author_history") or {}
    if storia:
        nomi = {"approved": "approved", "pending": "waiting", "rejected": "rejected", "removed": "removed"}
        out.append(f"{s.get('author')}: " + ", ".join(f"{storia[k]} {nomi[k]}" for k in nomi if storia.get(k)))
    if s.get("author_blocked"):
        out.append(f"{s.get('author')} is blocked")
    return out


async def _amministra(percorso, corpo=None):
    try:
        return {"ok": True, **(await _chiama(percorso, corpo, accesso=True) or {})}
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}


async def insiemi_da_decidere(stato="pending"):
    """The sets of a state, with the facts to decide on."""
    r = await _amministra(f"admin/sets?state={stato}")
    if r["ok"]:
        for s in r["sets"]:
            s["segnali"] = segnali(s)
    return r


async def contenuto(id_):
    """The content of a set in any state (administrators and the author), as text."""
    r = await _amministra(f"sets/{int(id_)}/content")
    if not r["ok"]:
        return r
    if r["format"] == "positions":
        righe = []
        for k, p in enumerate(r["content"], 1):
            b = chess.Board(p["fen"])
            mossa = b.san(chess.Move.from_uci(p["ok"]))
            da = f" · after {len(p['moves'].split())} moves of a game" if p.get("moves") else " · no game"
            righe.append(f"{k}. {p['fen']}  →  {mossa}{da}")
        r["testo"] = "\n".join(righe)
    else:
        r["testo"] = r["content"]
    return r


async def decidi(id_, azione, motivo=""):
    """Approve, reject or remove a set (a reason to reject or remove)."""
    if azione not in ("approve", "reject", "remove"):
        return {"ok": False, "messaggio": "approve, reject or remove"}
    r = await _amministra(f"admin/sets/{int(id_)}/{azione}", {"reason": motivo or ""})
    if r["ok"]:
        fatto = {"approve": "approved: it is in the catalog", "reject": "rejected",
                 "remove": "removed from the catalog"}[azione]
        r["messaggio"] = f"{r['title']} {fatto}"
    return r


async def segnalazioni(stato="open"):
    return await _amministra(f"admin/reports?state={stato}")


async def chiudi_segnalazione(id_, esito):
    r = await _amministra(f"admin/reports/{int(id_)}/close", {"outcome": esito or ""})
    if r["ok"]:
        r["messaggio"] = "Report closed"
    return r


async def blocca(account, motivo="", bloccato=True):
    account = (account or "").strip().lower()
    if not account:
        return {"ok": False, "messaggio": "Write the Lichess account"}
    from urllib.parse import quote
    r = await _amministra(f"admin/users/{quote(account)}/{'block' if bloccato else 'unblock'}",
                          {"reason": motivo or ""})
    if r["ok"]:
        r["messaggio"] = f"{account} {'blocked: it cannot propose sets' if bloccato else 'can propose sets again'}"
    return r


async def registro():
    return await _amministra("admin/log")


AZIONI = {
    "insiemi_da_decidere": insiemi_da_decidere,
    "contenuto": contenuto,
    "decidi": decidi,
    "segnalazioni": segnalazioni,
    "chiudi_segnalazione": chiudi_segnalazione,
    "blocca": blocca,
    "registro": registro,
    "segnali": segnali,
    "predefinito": predefinito,
    "servizio": servizio,
    "elenco": elenco,
    "aggiungi": aggiungi,
    "segnala": segnala,
    "sorgenti": sorgenti,
    "proponi": proponi,
    "mie": mie,
    "preso": preso,
}
