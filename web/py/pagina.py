"""The page's single door into Python.

`chiama(modulo, nome, argomenti_json)` runs the action `nome` of the module
(analisi, posizioni, aperture, finali, gioco, lavori, archivio) with the JSON
arguments (a list, or an object for named ones) and gives back its result as
JSON; an async action gives back a Future that the page awaits. An error does
not break the page: it comes back as {"errore": ...}.
"""
import asyncio
import importlib
import inspect
import json
import traceback

import finti

finti.install()

import archivio  # noqa: E402  (after the stand-ins)

MODULI = ["analisi", "posizioni", "aperture", "finali", "gioco", "lavori", "lezioni", "catalogo_sito"]


def _archivio():
    return {
        "file": archivio.file,
        "nomi_pgn": archivio.nomi_pgn,
        "togli": archivio.togli,
        "in_uso": archivio.in_uso,
        "file_utente": archivio.file_utente,
        "file_base": archivio.file_base,
        "ricarica_basi": archivio.ricarica_basi,
        "basi": archivio.basi,
        "crea_base": archivio.crea_base,
        "togli_base": archivio.togli_base,
        "ripristina_imparate": archivio.ripristina_imparate,
        "srotola": archivio.srotola,
        "impostazioni": archivio.impostazioni,
        "imposta": archivio.imposta,
        "imposta_campo": archivio.imposta_campo,
        "apri_libro": archivio.apri_libro,
        "vuoto": archivio.vuoto,
        "usa_come_partite": archivio.usa_come_partite,
    }


AZIONI = {}


def avvia():
    """Load the bases and the book, and every module of the page."""
    archivio.ricarica_basi()
    archivio.apri_libro()
    AZIONI["archivio"] = _archivio()
    for m in MODULI:
        AZIONI[m] = importlib.import_module(m).AZIONI
    return json.dumps({"basi": len(archivio.basi())})


def _errore(e):
    traceback.print_exc()
    return json.dumps({"ok": False, "errore": f"{type(e).__name__}: {e}"})


def chiama(modulo, nome, argomenti_json="[]"):
    try:
        f = AZIONI[modulo][nome]
        a = json.loads(argomenti_json or "[]")
        r = f(**a) if isinstance(a, dict) else f(*a)
    except Exception as e:
        return _errore(e)
    if inspect.isawaitable(r):
        async def fine():
            try:
                return json.dumps(await r)
            except Exception as e:
                return _errore(e)
        return asyncio.ensure_future(fine())
    return json.dumps(r)
