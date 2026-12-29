"""The catalog's data: one SQLite file.

* ``utenti``: who signed in with Lichess at least once (id and name of the
  account), and whether the account is blocked;
* ``insiemi``: the sets, with who proposed them, when, the origin they
  declared, the cleaned content, the report of the cleaning, the state
  (pending, approved, rejected, removed) and who decided, when, why;
* ``segnalazioni``: the reports on a set (a wrong answer, a problem of rights);
* ``noti``: positions of public-domain collections, with the collection: they
  tell the administrator how much of a set comes from them;
* ``registro``: every proposal and every decision, who and when.
"""
import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

SCHEMA = """
CREATE TABLE IF NOT EXISTS utenti (
    id TEXT PRIMARY KEY,
    nome TEXT NOT NULL,
    bloccato INTEGER NOT NULL DEFAULT 0,
    motivo TEXT,
    primo TEXT NOT NULL,
    ultimo TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS insiemi (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    genere TEXT NOT NULL,
    titolo TEXT NOT NULL,
    descrizione TEXT NOT NULL DEFAULT '',
    livello TEXT NOT NULL,
    temi TEXT NOT NULL DEFAULT '[]',
    eco TEXT NOT NULL DEFAULT '[]',
    autore TEXT NOT NULL REFERENCES utenti(id),
    origine TEXT NOT NULL,
    creato TEXT NOT NULL,
    stato TEXT NOT NULL DEFAULT 'pending',
    deciso TEXT,
    deciso_da TEXT,
    motivo TEXT,
    formato TEXT NOT NULL,
    contenuto TEXT NOT NULL,
    elementi INTEGER NOT NULL,
    rapporto TEXT NOT NULL,
    impronta TEXT NOT NULL,
    scaricamenti INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS insiemi_stato ON insiemi(stato, genere);
CREATE INDEX IF NOT EXISTS insiemi_autore ON insiemi(autore, creato);
CREATE INDEX IF NOT EXISTS insiemi_impronta ON insiemi(impronta);
CREATE TABLE IF NOT EXISTS segnalazioni (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    insieme INTEGER NOT NULL REFERENCES insiemi(id),
    tipo TEXT NOT NULL,
    testo TEXT NOT NULL DEFAULT '',
    contatto TEXT NOT NULL DEFAULT '',
    autore TEXT,
    creato TEXT NOT NULL,
    stato TEXT NOT NULL DEFAULT 'open',
    esito TEXT,
    chiuso TEXT,
    chiuso_da TEXT
);
CREATE INDEX IF NOT EXISTS segnalazioni_stato ON segnalazioni(stato);
CREATE TABLE IF NOT EXISTS noti (
    chiave TEXT PRIMARY KEY,
    fonte TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS registro (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    quando TEXT NOT NULL,
    chi TEXT NOT NULL,
    azione TEXT NOT NULL,
    insieme INTEGER,
    nota TEXT NOT NULL DEFAULT ''
);
"""

STATI = ("pending", "approved", "rejected", "removed")


def _ora():
    return datetime.now(timezone.utc).replace(microsecond=0)


def _testo(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Deposito:
    def __init__(self, percorso: str, adesso=_ora):
        """
        Args:
            percorso: the SQLite file (created if missing)
            adesso: the clock, a datetime in UTC (a fake in the tests)
        """
        self.percorso = percorso
        self.adesso = adesso
        self._lock = threading.Lock()
        with self._db() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.percorso, timeout=30)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with self._lock:
                with db:
                    yield db
        finally:
            db.close()

    def _ora(self) -> str:
        return _testo(self.adesso())

    # ---- users

    def visto(self, chi: dict) -> dict:
        """Records that a Lichess account signed in; returns its row."""
        ora = self._ora()
        with self._db() as db:
            db.execute("INSERT INTO utenti(id, nome, primo, ultimo) VALUES (?, ?, ?, ?) "
                       "ON CONFLICT(id) DO UPDATE SET nome = excluded.nome, ultimo = excluded.ultimo",
                       (chi["id"], chi["nome"], ora, ora))
            return dict(db.execute("SELECT * FROM utenti WHERE id = ?", (chi["id"],)).fetchone())

    def utente(self, id_: str):
        with self._db() as db:
            r = db.execute("SELECT * FROM utenti WHERE id = ?", (id_.lower(),)).fetchone()
            return dict(r) if r else None

    def blocca(self, id_: str, bloccato: bool, motivo: str, chi: str) -> bool:
        """Blocks or unblocks an account; False when the account never signed in."""
        with self._db() as db:
            c = db.execute("UPDATE utenti SET bloccato = ?, motivo = ? WHERE id = ?",
                           (1 if bloccato else 0, motivo if bloccato else None, id_.lower()))
            if not c.rowcount:
                return False
            self._annota(db, chi, "block" if bloccato else "unblock", None, f"{id_.lower()}: {motivo}".strip(": "))
            return True

    # ---- sets

    def proposte_recenti(self, autore: str, giorni: int) -> int:
        dal = _testo(self.adesso() - timedelta(days=giorni))
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM insiemi WHERE autore = ? AND creato >= ?",
                              (autore, dal)).fetchone()[0]

    def in_attesa(self, autore: str) -> int:
        with self._db() as db:
            return db.execute("SELECT COUNT(*) FROM insiemi WHERE autore = ? AND stato = 'pending'",
                              (autore,)).fetchone()[0]

    def stessi(self, impronta: str) -> dict:
        """How many sets have this content, by state."""
        with self._db() as db:
            return {r["stato"]: r["n"] for r in db.execute(
                "SELECT stato, COUNT(*) AS n FROM insiemi WHERE impronta = ? GROUP BY stato", (impronta,))}

    def proponi(self, dati: dict, autore: str) -> int:
        """Stores a cleaned proposal as pending; returns its id.

        Args:
            dati: genere, titolo, descrizione, livello, temi, eco, origine,
                formato, contenuto, elementi, rapporto, impronta
            autore: the Lichess id of who proposes
        """
        ora = self._ora()
        with self._db() as db:
            c = db.execute(
                "INSERT INTO insiemi(genere, titolo, descrizione, livello, temi, eco, autore, origine, creato,"
                " formato, contenuto, elementi, rapporto, impronta) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (dati["genere"], dati["titolo"], dati["descrizione"], dati["livello"],
                 json.dumps(dati["temi"]), json.dumps(dati["eco"]), autore, dati["origine"], ora,
                 dati["formato"], dati["contenuto"] if isinstance(dati["contenuto"], str)
                 else json.dumps(dati["contenuto"]), dati["elementi"], json.dumps(dati["rapporto"]),
                 dati["impronta"]))
            self._annota(db, autore, "propose", c.lastrowid, dati["titolo"])
            return c.lastrowid

    def insieme(self, id_: int, contenuto=False):
        """A set as a dict (temi, eco, rapporto decoded), or None."""
        campi = "i.*" if contenuto else ", ".join(f"i.{c}" for c in _CAMPI_SENZA_CONTENUTO)
        with self._db() as db:
            r = db.execute(f"SELECT {campi}, u.nome AS nome_autore FROM insiemi i JOIN utenti u ON u.id = i.autore "
                           "WHERE i.id = ?", (id_,)).fetchone()
            return _insieme(r) if r else None

    def elenco(self, stato="approved", genere=None, livello=None, tema=None, eco=None, testo=None,
               autore=None, ordine="popular", limite=200):
        """The sets without their content, filtered."""
        dove, valori = [], []
        if stato:
            dove.append("i.stato = ?"); valori.append(stato)
        if genere:
            dove.append("i.genere = ?"); valori.append(genere)
        if livello:
            dove.append("i.livello = ?"); valori.append(livello)
        if autore:
            dove.append("i.autore = ?"); valori.append(autore)
        if tema:
            dove.append("EXISTS (SELECT 1 FROM json_each(i.temi) WHERE value = ?)"); valori.append(tema)
        if eco:
            dove.append("EXISTS (SELECT 1 FROM json_each(i.eco) WHERE value LIKE ?)"); valori.append(eco + "%")
        if testo:
            dove.append("(i.titolo LIKE ? OR i.descrizione LIKE ?)"); valori += [f"%{testo}%"] * 2
        ordina = {"popular": "i.scaricamenti DESC, i.id DESC", "new": "i.id DESC", "old": "i.id"}[ordine]
        campi = ", ".join(f"i.{c}" for c in _CAMPI_SENZA_CONTENUTO)
        sql = (f"SELECT {campi}, u.nome AS nome_autore FROM insiemi i JOIN utenti u ON u.id = i.autore"
               f"{' WHERE ' + ' AND '.join(dove) if dove else ''} ORDER BY {ordina} LIMIT ?")
        with self._db() as db:
            return [_insieme(r) for r in db.execute(sql, valori + [limite])]

    def scaricato(self, id_: int):
        with self._db() as db:
            db.execute("UPDATE insiemi SET scaricamenti = scaricamenti + 1 WHERE id = ?", (id_,))

    def decidi(self, id_: int, stato: str, motivo: str, chi: str, da=("pending",)) -> bool:
        """Changes the state of a set (approve, reject, remove); False when the
        set is not in one of the states ``da``."""
        assert stato in STATI
        with self._db() as db:
            c = db.execute(f"UPDATE insiemi SET stato = ?, deciso = ?, deciso_da = ?, motivo = ? "
                           f"WHERE id = ? AND stato IN ({','.join('?' * len(da))})",
                           (stato, self._ora(), chi, motivo or None, id_, *da))
            if not c.rowcount:
                return False
            self._annota(db, chi, {"approved": "approve", "rejected": "reject", "removed": "remove",
                                   "pending": "reopen"}[stato], id_, motivo or "")
            return True

    def storia_autore(self, autore: str) -> dict:
        with self._db() as db:
            return {r["stato"]: r["n"] for r in db.execute(
                "SELECT stato, COUNT(*) AS n FROM insiemi WHERE autore = ? GROUP BY stato", (autore,))}

    # ---- reports

    def segnala(self, insieme: int, tipo: str, testo: str, contatto: str, autore) -> int:
        with self._db() as db:
            c = db.execute("INSERT INTO segnalazioni(insieme, tipo, testo, contatto, autore, creato) "
                           "VALUES (?,?,?,?,?,?)", (insieme, tipo, testo, contatto, autore, self._ora()))
            self._annota(db, autore or "anonymous", "report", insieme, tipo)
            return c.lastrowid

    def segnalazioni(self, stato="open", limite=200):
        with self._db() as db:
            return [dict(r) for r in db.execute(
                "SELECT s.*, i.titolo, i.genere, i.stato AS stato_insieme, "
                "(SELECT COUNT(*) FROM segnalazioni t WHERE t.insieme = s.insieme) AS sullo_stesso "
                "FROM segnalazioni s JOIN insiemi i ON i.id = s.insieme "
                f"{'WHERE s.stato = ? ' if stato else ''}ORDER BY s.id LIMIT ?",
                ([stato] if stato else []) + [limite])]

    def chiudi_segnalazione(self, id_: int, esito: str, chi: str) -> bool:
        with self._db() as db:
            c = db.execute("UPDATE segnalazioni SET stato = 'closed', esito = ?, chiuso = ?, chiuso_da = ? "
                           "WHERE id = ? AND stato = 'open'", (esito, self._ora(), chi, id_))
            if c.rowcount:
                r = db.execute("SELECT insieme FROM segnalazioni WHERE id = ?", (id_,)).fetchone()
                self._annota(db, chi, "close report", r["insieme"], esito)
            return bool(c.rowcount)

    # ---- public-domain positions

    def aggiungi_noti(self, chiavi, fonte: str) -> int:
        """Records positions of a public-domain collection; returns how many are new."""
        with self._db() as db:
            prima = db.execute("SELECT COUNT(*) FROM noti").fetchone()[0]
            db.executemany("INSERT OR IGNORE INTO noti(chiave, fonte) VALUES (?, ?)", ((k, fonte) for k in chiavi))
            return db.execute("SELECT COUNT(*) FROM noti").fetchone()[0] - prima

    def quanti_noti(self, chiavi) -> dict:
        """How many of these positions are in the public-domain collections, by collection."""
        conti = {}
        chiavi = list(chiavi)
        with self._db() as db:
            for i in range(0, len(chiavi), 500):
                pezzo = chiavi[i:i + 500]
                for r in db.execute(f"SELECT fonte, COUNT(*) AS n FROM noti WHERE chiave IN "
                                    f"({','.join('?' * len(pezzo))}) GROUP BY fonte", pezzo):
                    conti[r["fonte"]] = conti.get(r["fonte"], 0) + r["n"]
        return conti

    # ---- log

    def _annota(self, db, chi, azione, insieme, nota):
        db.execute("INSERT INTO registro(quando, chi, azione, insieme, nota) VALUES (?,?,?,?,?)",
                   (self._ora(), chi, azione, insieme, nota or ""))

    def registro(self, limite=200):
        with self._db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM registro ORDER BY id DESC LIMIT ?", (limite,))]


_CAMPI_SENZA_CONTENUTO = ("id", "genere", "titolo", "descrizione", "livello", "temi", "eco", "autore", "origine",
                          "creato", "stato", "deciso", "deciso_da", "motivo", "formato", "elementi", "rapporto",
                          "impronta", "scaricamenti")


def _insieme(r) -> dict:
    d = dict(r)
    for k in ("temi", "eco", "rapporto"):
        d[k] = json.loads(d[k])
    if "contenuto" in d and d["formato"] == "positions":
        d["contenuto"] = json.loads(d["contenuto"])
    return d
