"""Prova di fattibilita': il controller delle modalita' (BoardSession + GameState)
dentro il browser, con Pyodide.

Lo esegue web/prova/index.html dopo aver copiato i moduli nel disco virtuale.
Non cambia niente del programma desktop: usa i suoi moduli cosi' come sono
e misura quanto costano i comandi.
Restituisce un JSON con i passi, i tempi e lo stato finale.
"""
import dataclasses
import json
import sys
import time

risultati = []


def passo(nome, f):
    """Esegue f, registra tempo ed esito; un errore non ferma la prova."""
    t = time.perf_counter()
    try:
        valore = f()
        esito = "ok"
    except Exception as e:  # noqa: BLE001 - la prova deve arrivare in fondo
        valore = None
        esito = f"errore: {type(e).__name__}: {e}"
    risultati.append({"passo": nome,
                      "ms": round((time.perf_counter() - t) * 1000, 1),
                      "esito": esito})
    return valore


def casella(nome):
    """'e2' -> (riga, colonna) come le usa GameState: riga 0 = traversa 8."""
    return 8 - int(nome[1]), "abcdefgh".index(nome[0])


# La voce sta in voce.py, solo per il desktop: GameState si importa cosi' com'e'.
def importa():
    import GameState  # noqa: F401


passo("import di GameState", importa)

from modes.board_session import BoardSession  # noqa: E402
from modes.commands import click, do  # noqa: E402

sessione = passo("BoardSession di analisi", lambda: BoardSession())
if sessione is not None:
    sessione.guard_transpositions = True


def muovi(da, a):
    """Una mossa come due clic, come fa oggi pygame."""
    sessione.apply(click(*casella(da)))
    mossa = sessione.apply(click(*casella(a)))
    if mossa is None:
        raise ValueError(f"mossa {da}{a} rifiutata: {sessione.message}")
    return mossa.prettyChessNotation()


def partita():
    for da, a in [("e2", "e4"), ("e7", "e5"), ("g1", "f3"), ("b8", "c6"), ("f1", "b5")]:
        muovi(da, a)
    return sessione.gs.to_PgnString()


passo("cinque mosse con i clic: 1.e4 e5 2.Nf3 Nc6 3.Bb5", partita)


def variante():
    sessione.apply(do("undo"))      # indietro a 2...Nc6
    sessione.apply(do("undo"))      # indietro a 2.Nf3
    muovi("d7", "d6")              # 2...d6 diventa una variante
    muovi("d2", "d4")
    sessione.gs.setMoveNag(5)       # 3.d4!?
    sessione.gs.setMoveComment("La spinta centrale")
    return sessione.gs.to_PgnString()


passo("variante 2...d6 3.d4!? con commento", variante)


def promuovi():
    sessione.apply(do("promote"))
    return sessione.gs.to_PgnString()


passo("promuovi la variante a linea principale", promuovi)


def trasposizione():
    s = BoardSession()
    s.guard_transpositions = True
    global sessione
    vecchia, sessione = sessione, s
    try:
        for da, a in [("g1", "f3"), ("d7", "d5"), ("d2", "d4")]:
            muovi(da, a)
        for _ in range(3):
            s.apply(do("undo"))
        for da, a in [("d2", "d4"), ("d7", "d5"), ("g1", "f3")]:
            muovi(da, a)
        return s.message
    finally:
        sessione = vecchia


avviso = passo("trasposizione: 1.Nf3 d5 2.d4 e poi 1.d4 d5 2.Nf3", trasposizione)


def tempi_comandi(n=200):
    """Media di un giro completo come lo farebbe la pagina: mossa, vista,
    indietro, vista."""
    s = BoardSession()
    t = time.perf_counter()
    for _ in range(n):
        s.apply(click(*casella("e2")))
        s.apply(click(*casella("e4")))
        s.view_model()
        s.apply(do("undo"))
        s.view_model()
    return round((time.perf_counter() - t) * 1000 / n, 2)


ms_giro = passo("200 giri di mossa + vista + indietro + vista", tempi_comandi)

vista = passo("vista finale (view_model)",
              lambda: dataclasses.asdict(sessione.view_model()))

json.dumps({
    "passi": risultati,
    "ms_per_giro": ms_giro,
    "avviso_trasposizione": avviso,
    "pgn": sessione.gs.to_PgnString() if sessione else None,
    "fen": sessione.gs.board().fen() if sessione else None,
    "vista": vista,
    "python": sys.version.split()[0],
}, ensure_ascii=False, default=str)
