"""The program's folders and settings, kept in the browser.

The page mounts the desktop folders (data/, pgn/, openings/, endgames/, books/)
on the browser's storage, so the desktop modules read and write them as they
do on disk: a learning base is still base_<name>.json + <name>.csv in data/,
config.json is data/config.json. This module lists them for the page, creates
and resets learning bases, unrolls PGNs, and reads/writes the Setup values.
After every write the page copies the folders back to the browser storage.
"""
import json
import os

import js

import analyzer
import book
import config as config_mod
import pgngamelist
from config import config
from LearningBase import LearningBase, learningBases, stripBaseName, DATA_FOLDER

RADICE = "/app"
CARTELLE = ["pgn", "openings", "endgames", "books", "data"]
ESTENSIONI = {"pgn": (".pgn",), "openings": (".pgn",), "endgames": (".pgn",), "books": (".bin",),
              "data": (".json", ".csv")}


def salva():
    """Copy the folders to the browser storage (the page does it a moment later,
    once for a burst of writes)."""
    js.archivio.salva()


# --------------------------------------------------------------------------- #
# files
# --------------------------------------------------------------------------- #
def file(cartella):
    """Files of a folder: [{nome, byte}] (names without the folder)."""
    percorso = os.path.join(RADICE, cartella)
    out = []
    for nome in sorted(os.listdir(percorso), key=str.lower):
        p = os.path.join(percorso, nome)
        if os.path.isfile(p) and not nome.endswith((".idx", ".tmp")):
            out.append({"nome": nome, "byte": os.path.getsize(p)})
    return out


def nomi_pgn(cartella):
    """PGN names without extension, as the desktop menus give them."""
    return [f["nome"][:-4] for f in file(cartella) if f["nome"].lower().endswith(".pgn")]


def vuoto():
    """True while the browser holds nothing of the user's: no PGN, no book, no
    learning base. The page then says where things come from."""
    if learningBases:
        return False
    if any(nomi_pgn(c) for c in ("pgn", "openings", "endgames")):
        return False
    return not any(f["nome"].lower().endswith(".bin") for f in file("books"))


def usa_come_partite(nome_file):
    """The downloaded games become Your games (the reference DB of Analysis) when
    no reference DB is set yet, or the one set is gone. True when it changed."""
    attuale = (config.reference_db or "").strip()
    if attuale and os.path.isfile(attuale):
        return False
    p = os.path.join(pgngamelist.PGN_FOLDER, os.path.basename(nome_file))
    if not os.path.isfile(p):
        return False
    config.reference_db = p
    config_mod.save_config()
    salva()
    return True


def in_uso(cartella, nome):
    """What the program uses this file for, said before deleting it: "" if nothing."""
    nome = os.path.basename(nome)
    if cartella == "pgn" and os.path.basename(config.reference_db or "") == nome:
        return "Your games in Analysis"
    if cartella == "books" and os.path.basename(config.book or "") == nome:
        return "the opening book chosen in Setup"
    return ""


def togli(cartella, nome):
    """Deletes a file; Your games or the book of Setup go back to None with it."""
    uso = in_uso(cartella, nome)
    p = os.path.join(RADICE, cartella, os.path.basename(nome))
    if os.path.isfile(p):
        os.remove(p)
    if os.path.isfile(p + ".idx"):
        os.remove(p + ".idx")
    if cartella == "data":
        ricarica_basi()
    if uso:
        if cartella == "pgn":
            config.reference_db = ""
        else:
            config.book = ""
            book.book = None
        config_mod.save_config()
    salva()
    return True


INTERNI = ("config.json", "catalog.json")


def file_utente():
    """The files of the user in the folders shown by Files & bases (data/ holds
    the settings and the bases, which have their own table): bytes in all."""
    return sum(f["byte"] for c in CARTELLE if c != "data" for f in file(c)) + \
        sum(f["byte"] for f in file("data") if f["nome"] not in INTERNI)


def file_base(nome):
    """The files of a learning base, to take it to the desktop."""
    return [f for f in (f"base_{nome}.json", f"{nome}.csv", f"lessons_{nome}.json")
            if os.path.isfile(os.path.join(DATA_FOLDER, f))]


def ricarica_basi():
    """Load the bases that appeared in data/ (an import) and forget the removed ones."""
    presenti = {stripBaseName(n) for n in os.listdir(DATA_FOLDER)
                if n.startswith("base_") and n.endswith(".json")}
    for nome in list(learningBases):
        if nome not in presenti:
            del learningBases[nome]
    for nome in sorted(presenti):
        if nome not in learningBases:
            try:
                learningBases[nome] = LearningBase.load("base_" + nome)
            except Exception as e:
                print(f"base {nome}: {e}")
    return sorted(learningBases)


# --------------------------------------------------------------------------- #
# learning bases
# --------------------------------------------------------------------------- #
def basi():
    out = []
    for nome in sorted(learningBases, key=str.lower):
        lb = learningBases[nome]
        pos = lb.positions.values()
        imparate = sum(1 for p in pos if p.skip)
        out.append({
            "nome": nome,
            "posizioni": len(lb.positions),
            "imparate": imparate,
            "da_ripassare": len(lb.positions) - imparate,
            "movesToAnalyze": lb.movesToAnalyze,
            "blunderValue": lb.blunderValue,
            "ponderTime": lb.ponderTime,
            "useBook": lb.useBook,
        })
    return out


def crea_base(nome, movesToAnalyze=16, blunderValue=80, ponderTime=0.5, useBook=False):
    nome = (nome or "").strip()
    if not nome:
        return {"ok": False, "messaggio": "Give the base a name"}
    if any(c in nome for c in '\\/:*?"<>|'):
        return {"ok": False, "messaggio": "The name cannot contain \\ / : * ? \" < > |"}
    if nome in learningBases:
        return {"ok": False, "messaggio": f"A base called {nome} already exists"}
    lb = LearningBase(int(movesToAnalyze), int(blunderValue), float(ponderTime), bool(useBook))
    lb.setFileName(nome)
    learningBases[nome] = lb
    lb.save()
    salva()
    return {"ok": True, "messaggio": f"Base {nome} created"}


def togli_base(nome):
    if nome not in learningBases:
        return False
    for f in (f"base_{nome}.json", f"{nome}.csv", f"lessons_{nome}.json"):
        p = os.path.join(DATA_FOLDER, f)
        if os.path.isfile(p):
            os.remove(p)
    del learningBases[nome]
    salva()
    return True


def ripristina_imparate(nome):
    """Tools > Review learned positions again."""
    n = learningBases[nome].reviveLearned()
    salva()
    return {"ok": True, "messaggio": f"{n} learned positions are back in review" if n
            else "No learned positions in this base"}


def srotola(pgn, nome_base, bianco, come_lezione=False):
    """Tools > Positions from a PGN file (and PGN file as a BrainMaster lesson): every position of the PGN where the
    chosen colour moves becomes a position of the base, with the move of the PGN."""
    if nome_base not in learningBases:
        return {"ok": False, "messaggio": "Choose a learning base"}
    lb = learningBases[nome_base]
    prima = len(lb.positions)
    if come_lezione:
        analyzer.unrollPgn_as_lesson(pgn + ".pgn", lb, bool(bianco))
    else:
        analyzer.unrollPgn(pgn, lb, bool(bianco))
    salva()
    return {"ok": True, "messaggio": f"{len(lb.positions) - prima} positions added to {nome_base}"}


# --------------------------------------------------------------------------- #
# settings (config.json in data/)
# --------------------------------------------------------------------------- #
IMPOSTAZIONI = {
    "book": str, "reference_db": str, "lichess_token": str,
    "maxErrorsToConsider": int, "correctsToSolve": int, "correctsToLearn": int,
    "plan_depth": int, "plan_min_share": float, "plan_min_games": int, "plan_max_branch": int,
    "plan_min_support": float, "plan_max_shown": int, "lichess_cache_days": int,
    "engine_usebook": bool, "admin_token": str,
    # Your accounts: written once in Setup, read by Download games, Improve, the
    # Study advisor and Analysis (Your games)
    "chesscom_user": str, "lichess_user": str,
}
# The BrainMaster address is not here: it is the site's (web/sito.json, lezioni.predefinito).

# The numbers of Setup and what they may be (each field is saved as soon as it changes)
LIMITI = {
    "lichess_cache_days": (1, 3650), "maxErrorsToConsider": (1, 50), "correctsToSolve": (1, 20),
    "correctsToLearn": (1, 50), "plan_depth": (2, 30), "plan_min_share": (0.01, 1), "plan_min_games": (1, 100000),
    "plan_max_branch": (1, 10), "plan_min_support": (0.01, 1), "plan_max_shown": (1, 10),
}


def impostazioni():
    return {k: getattr(config, k) for k in IMPOSTAZIONI}


def imposta(valori):
    vecchio_libro = config.book
    for k, v in (valori or {}).items():
        if k in IMPOSTAZIONI:
            try:
                setattr(config, k, IMPOSTAZIONI[k](v) if v is not None else None)
            except (TypeError, ValueError):
                pass
    config_mod.save_config()
    if config.book != vecchio_libro:
        apri_libro()
    salva()
    return impostazioni()


def imposta_campo(chiave, valore):
    """One field of Setup, saved as soon as it changes. A number out of its
    limits is refused: {"ok": False, "da", "a"} and the value stays as it was."""
    if chiave not in IMPOSTAZIONI:
        return {"ok": False, "valore": None}
    if chiave in LIMITI:
        da, a = LIMITI[chiave]
        try:
            numero = IMPOSTAZIONI[chiave](valore)
        except (TypeError, ValueError):
            numero = None
        if numero is None or not da <= numero <= a or (IMPOSTAZIONI[chiave] is int and numero != float(valore)):
            return {"ok": False, "da": da, "a": a, "valore": getattr(config, chiave)}
    imposta({chiave: valore})
    return {"ok": True, "valore": getattr(config, chiave)}


def apri_libro():
    """Open the Polyglot book chosen in Setup (books/), as the desktop at startup."""
    book.close_book()
    if config.book and os.path.isfile(os.path.join(book.BOOKS_FOLDER, config.book)):
        book.open_book()
    return book.book is not None
