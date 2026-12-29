"""Cleaning and checking a proposed set, before it is stored.

Only the free part is kept: positions and moves, which are facts. Everything
else is dropped and counted: comments and annotations (the author's text),
the names of the players, the dates, the tournament site, the statistics of a
base. What cannot be checked here (where the positions come from) becomes a
signal for the administrator, never a verdict.

Two formats:

* ``pgn`` for openings and endgames: games, with their variations. An opening
  set starts from the initial position; an endgame set is a list of positions
  (``FEN``), with the moves of the solution if any. ``Event`` stays as the name
  of the line or of the position (short), ``Result`` and ``ECO`` stay too.
* ``positions`` for tactics: a list of positions with the right move, as in a
  base of the program (``fen``, ``ok`` in UCI, ``moves`` the game up to the
  position in UCI, ``eco``). The other fields of a base row (players, date,
  the move played, the statistics) are dropped.
"""
import hashlib
import io
import json
import re

import chess
import chess.pgn

GENERI = ("openings", "tactics", "endgames")
FORMATO = {"openings": "pgn", "endgames": "pgn", "tactics": "positions"}

# the headers that are facts and stay; Event only as a short name
TENUTE = ("Event", "Result", "ECO")
RISULTATI = ("1-0", "0-1", "1/2-1/2", "*")
LUNGO_NOME = 80
ECO = re.compile(r"^[A-E][0-9][0-9]$")
UCI = re.compile(r"^[a-h][1-8][a-h][1-8][qrbn]?$")
# the fields of a row of a base that are not the position: dropped
CAMPI_BASE = ("white", "black", "gamedate", "date", "move", "successful", "ntry",
              "lastTry", "firstTry", "serie", "skip", "idquiz", "severity", "zobrist")


class Rifiuto(ValueError):
    """The set cannot be accepted; the message says why, for the user."""


def chiave(board: chess.Board) -> str:
    """The key of a position, the same for the same position whatever the
    move counters: pieces, side to move, castling, en passant."""
    return board.epd()


def impronta(contenuto) -> str:
    """The fingerprint of a cleaned content: the same set gives the same one."""
    testo = contenuto if isinstance(contenuto, str) else json.dumps(contenuto, sort_keys=True)
    return hashlib.sha256(testo.encode("utf-8")).hexdigest()


def _rapporto():
    return {"elements": 0, "comments_removed": 0, "symbols_removed": 0, "headers_removed": 0,
            "fields_removed": 0, "duplicates_removed": 0, "without_game": 0, "keys": []}


def _copia(origine, destinazione, rapporto):
    """Copies the moves of the tree below ``origine`` under ``destinazione``,
    without comments and symbols. Returns the number of moves copied."""
    n = 0
    for v in origine.variations:
        if v.comment:
            rapporto["comments_removed"] += 1
        if v.starting_comment:
            rapporto["comments_removed"] += 1
        rapporto["symbols_removed"] += len(v.nags)
        nuovo = destinazione.add_variation(v.move)
        n += 1 + _copia(v, nuovo, rapporto)
    return n


def pulisci_pgn(testo: str, genere: str, massimo: int):
    """Cleans the PGN of an openings or endgames set.

    Args:
        testo: the PGN as proposed
        genere: "openings" or "endgames"
        massimo: the most elements (moves for openings, positions for endgames)
    Returns:
        (the cleaned PGN, the report)
    Raises:
        Rifiuto: an empty file, a game with an illegal move, an opening line
            that does not start from the initial position, too many elements
    """
    if not isinstance(testo, str) or not testo.strip():
        raise Rifiuto("The file has no games")
    rapporto = _rapporto()
    puliti = []
    flusso = io.StringIO(testo)
    numero = 0
    while True:
        partita = chess.pgn.read_game(flusso)
        if partita is None:
            break
        numero += 1
        if partita.errors:
            raise Rifiuto(f"Game {numero}: {partita.errors[0]}")
        h = partita.headers
        con_fen = "FEN" in h
        board = partita.board()
        if genere == "openings" and board.fen() != chess.STARTING_FEN:
            raise Rifiuto(f"Game {numero}: an opening line starts from the initial position")
        if genere == "endgames":
            if not con_fen:
                raise Rifiuto(f"Game {numero}: an endgame needs its position (FEN)")
            if not board.is_valid():
                raise Rifiuto(f"Game {numero}: the position is not possible")
        nuovo = chess.pgn.Game()
        if con_fen:
            nuovo.setup(board)
        for k, v in h.items():
            if k in ("FEN", "SetUp"):
                continue
            tenuto = k in TENUTE and v.strip() not in ("", "?")
            if k == "Event" and len(v) > LUNGO_NOME:
                tenuto = False
            if k == "Result" and v not in RISULTATI:
                tenuto = False
            if k == "ECO" and not ECO.match(v):
                tenuto = False
            if tenuto:
                nuovo.headers[k] = v.strip()
            elif k not in chess.pgn.TAG_ROSTER or v.strip() not in ("", "?", "????.??.??", "*"):
                rapporto["headers_removed"] += 1
        if partita.comment:
            rapporto["comments_removed"] += 1
        mosse = _copia(partita, nuovo, rapporto)
        if genere == "openings":
            if not mosse:
                raise Rifiuto(f"Game {numero}: an opening line has no moves")
            rapporto["elements"] += mosse
        else:
            rapporto["elements"] += 1
            rapporto["without_game"] += 1
            rapporto["keys"].append(chiave(board))
        puliti.append(nuovo.accept(chess.pgn.StringExporter(headers=True, variations=True, comments=False)))
        if rapporto["elements"] > massimo:
            raise Rifiuto(f"Too many {'moves' if genere == 'openings' else 'positions'}: at most {massimo} in one set")
    if not puliti:
        raise Rifiuto("The file has no games")
    return "\n\n".join(puliti) + "\n", rapporto


def pulisci_posizioni(posizioni, massimo: int):
    """Cleans the positions of a tactics set.

    Args:
        posizioni: a list of {"fen", "ok", "moves"?, "eco"?} (other fields are dropped)
        massimo: the most positions
    Returns:
        (the cleaned list, the report)
    Raises:
        Rifiuto: no positions, a position that is not possible, a right move
            that is not legal, a game that does not reach the position
    """
    if not isinstance(posizioni, list) or not posizioni:
        raise Rifiuto("The set has no positions")
    if len(posizioni) > massimo:
        raise Rifiuto(f"Too many positions: at most {massimo} in one set")
    rapporto = _rapporto()
    viste = set()
    puliti = []
    for i, p in enumerate(posizioni, 1):
        if not isinstance(p, dict):
            raise Rifiuto(f"Position {i}: it is not a position")
        try:
            board = chess.Board(p.get("fen") or "")
        except ValueError:
            raise Rifiuto(f"Position {i}: the FEN is not valid")
        if not board.is_valid():
            raise Rifiuto(f"Position {i}: the position is not possible")
        ok = str(p.get("ok") or "").strip()
        if not UCI.match(ok) or chess.Move.from_uci(ok) not in board.legal_moves:
            raise Rifiuto(f"Position {i}: the right move is not legal")
        storia = str(p.get("moves") or "").split()
        if storia:
            dalla = chess.Board()
            for m in storia:
                if not UCI.match(m) or chess.Move.from_uci(m) not in dalla.legal_moves:
                    raise Rifiuto(f"Position {i}: the game has an illegal move ({m})")
                dalla.push_uci(m)
            if chiave(dalla) != chiave(board):
                raise Rifiuto(f"Position {i}: the game does not reach the position")
        k = chiave(board)
        if k in viste:
            rapporto["duplicates_removed"] += 1
            continue
        viste.add(k)
        if not storia:
            rapporto["without_game"] += 1
        eco = str(p.get("eco") or "").strip()
        riga = {"fen": board.fen(), "ok": ok, "moves": " ".join(storia)}
        if ECO.match(eco):
            riga["eco"] = eco
        rapporto["fields_removed"] += sum(1 for c in p if c not in ("fen", "ok", "moves", "eco")
                                          and p[c] not in (None, "", 0, "0", "?", False))
        puliti.append(riga)
        rapporto["keys"].append(k)
    rapporto["elements"] = len(puliti)
    return puliti, rapporto


def pulisci(genere: str, contenuto, massimi: dict):
    """Cleans a set of any genre (see the functions above)."""
    if genere not in GENERI:
        raise Rifiuto(f"The genre must be one of: {', '.join(GENERI)}")
    massimo = int(massimi[genere])
    if genere == "tactics":
        return pulisci_posizioni(contenuto, massimo)
    return pulisci_pgn(contenuto, genere, massimo)
