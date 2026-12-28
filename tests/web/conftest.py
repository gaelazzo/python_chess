"""Setup for the tests of the web page's Python (web/py).

In the browser those modules talk to the page through Pyodide's `js` module
(the engine worker, the browser storage, the progress line) and fetch with
`pyodide.http.pyfetch`. Here both are stand-ins:

* `js.lavoro.cerca` is a small deterministic engine (`MotoreFinto`): material
  count from the side to move, best move = mate if there is one, else the
  biggest capture, else the first legal move in UCI order. The same engine,
  with the python-chess interface, stands in for the desktop's
  `UCIEngines.engine`, so a test can run the desktop function and the page's
  port on the same answers and compare them.
* `pyodide.http.pyfetch` answers from `RETE` (url prefix -> (status, body)).

The program's folders (data, pgn, openings, endgames, books) are redirected to
a temporary folder for every test, and the learning bases loaded at import are
set aside, so nothing touches the repository's own data.
"""
import asyncio
import json
import os
import sys
import types

import chess
import chess.engine
import pytest
from chess.engine import Cp, PovScore

QUI = os.path.dirname(os.path.abspath(__file__))
WEB_PY = os.path.join(QUI, "..", "..", "web", "py")
if WEB_PY not in sys.path:
    sys.path.insert(0, os.path.abspath(WEB_PY))

VALORE = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 300, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}


def materiale(board):
    """Material from the side to move's point of view, in centipawns."""
    v = 0
    for _, p in board.piece_map().items():
        v += VALORE[p.piece_type] * (1 if p.color == board.turn else -1)
    return v


def mosse_ordinate(board):
    def chiave(m):
        b = board.copy(stack=False)
        b.push(m)
        matto = b.is_checkmate()
        presa = board.piece_at(m.to_square)
        return (not matto, -(VALORE[presa.piece_type] if presa else 0), m.uci())
    return sorted(board.legal_moves, key=chiave)


class MotoreFinto:
    """The fake engine, in both shapes: JSON for the page, InfoDicts for the desktop."""

    def __init__(self):
        self.chiamate = []

    def linee(self, board, multipv=1):
        if board.is_game_over():
            return [], None
        mosse = mosse_ordinate(board)
        out = []
        for k, m in enumerate(mosse[:multipv]):
            b = board.copy(stack=False)
            b.push(m)
            if b.is_checkmate():
                out.append({"multipv": k + 1, "depth": 12, "mate": 1, "pv": [m.uci()]})
            else:
                out.append({"multipv": k + 1, "depth": 12, "cp": -materiale(b), "pv": [m.uci()]})
        return out, mosse[0]

    # ---- the page's engine (js.lavoro.cerca)
    async def cerca(self, fen, opzioni_json):
        opzioni = json.loads(opzioni_json)
        self.chiamate.append((fen, opzioni))
        board = chess.Board(fen)
        linee, migliore = self.linee(board, opzioni.get("multipv", 1))
        return json.dumps({"bestmove": migliore.uci() if migliore else "(none)", "linee": linee})

    # ---- the desktop's engine (UCIEngines.engine)
    def analyse(self, board, limit=None, multipv=None, info=None, **kw):
        linee, _ = self.linee(board, multipv or 1)
        infos = []
        for l in linee:
            s = Cp(l["cp"]) if "cp" in l else chess.engine.Mate(l["mate"])
            infos.append({"score": PovScore(s, board.turn), "pv": [chess.Move.from_uci(u) for u in l["pv"]],
                          "depth": l["depth"]})
        if not infos:     # as Stockfish in a finished position: mate 0 or 0, no pv
            s = chess.engine.Mate(0) if board.is_checkmate() else Cp(0)
            infos = [{"score": PovScore(s, board.turn), "pv": [], "depth": 0, "multipv": 1}]
        return infos if multipv else infos[0]

    def play(self, board, limit=None, **kw):
        return chess.engine.PlayResult(self.linee(board)[1], None)


class Pagina:
    """js.pagina and js.archivio: what Python tells the page."""

    def __init__(self):
        self.righe = []
        self.salvataggi = 0
        self.ferma = False

    def progresso(self, testo):
        self.righe.append(testo)

    def fermato(self):
        return self.ferma

    def salva(self):
        self.salvataggi += 1


class Risposta:
    def __init__(self, status, corpo):
        self.status = status
        self.ok = 200 <= status < 300
        self._corpo = corpo

    async def string(self):
        return self._corpo if isinstance(self._corpo, str) else json.dumps(self._corpo)

    async def json(self):
        return json.loads(await self.string())


RETE = {}          # url prefix -> (status, body) or an exception
RICHIESTE = []


async def pyfetch(url, **kw):
    RICHIESTE.append((url, kw))
    for prefisso, risposta in RETE.items():
        if url.startswith(prefisso):
            if isinstance(risposta, Exception):
                raise risposta
            return Risposta(*risposta)
    raise OSError("no network in the tests: " + url)


MOTORE = MotoreFinto()
PAGINA = Pagina()

_js = types.ModuleType("js")
_js.lavoro = MOTORE
_js.pagina = PAGINA
_js.archivio = PAGINA
sys.modules["js"] = _js
_pyodide = types.ModuleType("pyodide")
_http = types.ModuleType("pyodide.http")
_http.pyfetch = pyfetch
_pyodide.http = _http
sys.modules["pyodide"] = _pyodide
sys.modules["pyodide.http"] = _http


def esegui(coro):
    """Run a coroutine of the page to the end (pytest-asyncio is not a dependency)."""
    return asyncio.run(coro)


@pytest.fixture
def motore():
    MOTORE.chiamate.clear()
    return MOTORE


@pytest.fixture
def pagina():
    PAGINA.righe.clear()
    PAGINA.salvataggi = 0
    PAGINA.ferma = False
    return PAGINA


@pytest.fixture
def internet():
    """The answers of the network: {url prefix: (status, body) or an exception}."""
    RETE.clear()
    RICHIESTE.clear()
    yield RETE
    RETE.clear()


@pytest.fixture(autouse=True)
def cartelle(tmp_path, monkeypatch):
    """The program's folders in a temporary folder; no learning base from the repo."""
    for c in ("data", "pgn", "openings", "endgames", "books"):
        (tmp_path / c).mkdir()
    import LearningBase
    import analyzer
    import book
    import config as config_mod
    import pgngamelist
    import modes.openings as OP
    import modes.endgames as EG
    import opening_ideas
    import archivio
    import UCIEngines
    monkeypatch.setattr(LearningBase, "DATA_FOLDER", str(tmp_path / "data"))
    monkeypatch.setattr(analyzer, "DATA_FOLDER", str(tmp_path / "data"), raising=False)
    monkeypatch.setattr(analyzer, "folder", str(tmp_path / "data"), raising=False)
    import Quiz
    monkeypatch.setattr(Quiz, "folder", str(tmp_path / "data"))
    monkeypatch.setattr(pgngamelist, "PGN_FOLDER", str(tmp_path / "pgn"))
    monkeypatch.setattr(OP, "OPENINGS_FOLDER", str(tmp_path / "openings"))
    monkeypatch.setattr(EG, "ENDGAMES_FOLDER", str(tmp_path / "endgames"))
    monkeypatch.setattr(book, "BOOKS_FOLDER", str(tmp_path / "books"))
    monkeypatch.setattr(opening_ideas, "DATA_FOLDER", str(tmp_path / "data"), raising=False)
    monkeypatch.setattr(config_mod, "CONFIG_FILE", str(tmp_path / "data" / "config.json"))
    monkeypatch.setattr(archivio, "RADICE", str(tmp_path))
    monkeypatch.setattr(archivio, "DATA_FOLDER", str(tmp_path / "data"))
    monkeypatch.setattr(UCIEngines, "engine", MOTORE, raising=False)
    import lichess_plans as LP
    monkeypatch.setattr(LP, "_CACHE_PATH", str(tmp_path / "data" / "cache" / "lichess_cache.json"))
    monkeypatch.setattr(LP, "_cache", None)
    monkeypatch.setattr(LP, "_cache_dirty", False)
    monkeypatch.setattr(book, "book", None)
    # the settings the page writes by itself (Your accounts, Your games, the book):
    # empty in every test, as in a new browser, and given back afterwards
    from config import config
    for k in ("reference_db", "chesscom_user", "lichess_user", "book"):
        monkeypatch.setattr(config, k, "", raising=False)
    PAGINA.righe.clear()
    PAGINA.salvataggi = 0
    PAGINA.ferma = False
    MOTORE.chiamate.clear()
    vecchie = dict(LearningBase.learningBases)
    LearningBase.learningBases.clear()
    yield tmp_path
    LearningBase.learningBases.clear()
    LearningBase.learningBases.update(vecchie)


def scrivi_pgn(cartella, nome, testo):
    p = os.path.join(str(cartella), nome)
    with open(p, "w", encoding="utf-8") as f:
        f.write(testo)
    return p
