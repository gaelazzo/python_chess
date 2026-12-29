"""The generator of tactics problems from real games.

It is a different thing from the analysis of one's own games (analyzer.py,
Improve and the learning bases), which stays as it is: that one looks for where
*you* went wrong, to not go wrong again; this one looks, in anybody's games, for
the positions that make a good problem for everyone.

A problem is a position of a real game, right after a move that handed the side
to move a clear chance (the opponent's mistake), where:

* the side to move (the solver) is now clearly better: at least
  ``Regole.vantaggio_minimo`` winning chance, and the opponent's move gave away
  at least ``Regole.salto_minimo`` points of it;
* the winning move is the only one: the second best move is at least
  ``Regole.distacco_minimo`` points of winning chance behind, otherwise the
  solver would be punished for a move that also wins;
* the solution goes on while the solver's move is again the only good one,
  with the opponent's best answers in between, and ends with a solver's move
  (at most ``Regole.mosse_massime`` solver moves).

Only the first chance of each game counts, as in the analysis of one's own
games: after the first mistake the game is decided. It can be for either
player, and it counts whether it was taken in the game or missed: ``taken``
says which.

Not problems: a first move that is the only legal one, a single recapture on
the square where the opponent has just taken, a position the deeper analysis
does not confirm. A move that mates at once is always right, even when there
are other mates: there the uniqueness is not asked.

The winning chance is the one of move_review (the Lichess model), so that a
"clear" edge means the same in the whole program.

Use (the engine is the one of config.json, in the folder engines):

    env\\Scripts\\python -m tattiche.generatore partite.pgn -o problemi.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, asdict, field
from typing import Callable, Optional

import chess
import chess.engine
import chess.pgn

from move_review import MATE_CP, win_percent
from tattiche import difficolta, tipi as tipi_

VERSIONE = 2


@dataclass
class Regole:
    """The thresholds of the generator (winning chance in points, 0..100)."""
    nodi_scorsa: int = 300_000        # engine nodes for every position of the game
    nodi_verifica: int = 2_000_000    # engine nodes for the candidates and the solution
    salto_minimo: float = 20.0        # what the opponent's move gave away (a mistake, as in move_review)
    vantaggio_minimo: float = 70.0    # the solver's chance after it (about +2.3 pawns)
    distacco_minimo: float = 20.0     # best move against the second best (as move_review.ONLY_MOVE_WIN_GAP)
    mosse_massime: int = 8            # solver moves in one solution


@dataclass
class Rapporto:
    """What happened, for the summary and to tune the thresholds."""
    partite: int = 0
    posizioni: int = 0
    candidate: int = 0
    problemi: int = 0
    doppioni: int = 0
    scartate: dict = field(default_factory=lambda: {
        "not_unique": 0,        # another move wins too
        "forced": 0,            # the first move is the only legal one
        "recapture": 0,         # a single recapture where the opponent has just taken
        "not_confirmed": 0,     # the deeper analysis does not see the edge
    })


def chiave(board: chess.Board) -> str:
    """The position without the move counters: the same position twice is one problem."""
    return " ".join(board.fen().split()[:4])


def _cp(info) -> int:
    """Centipawns for the side to move (a mate is MATE_CP)."""
    return info["score"].relative.score(mate_score=MATE_CP)


def _vinta(info) -> float:
    return win_percent(_cp(info))


def _righe(motore, board: chess.Board, nodi: int, quante: int) -> list:
    """The engine's best lines, best first (always a list)."""
    r = motore.analyse(board, chess.engine.Limit(nodes=nodi), multipv=quante)
    return r if isinstance(r, list) else [r]


def _valore(motore, board: chess.Board, nodi: int) -> Optional[float]:
    """Winning chance of the side to move, None when the game is over there."""
    if board.is_checkmate():
        return 0.0
    if board.is_game_over():
        return 50.0
    return _vinta(_righe(motore, board, nodi, 1)[0])


def _matta(board: chess.Board, mossa: chess.Move) -> bool:
    board.push(mossa)
    try:
        return board.is_checkmate()
    finally:
        board.pop()


def soluzione(motore, board: chess.Board, regole: Regole):
    """The solution from a position, or the reason there is none.

    Returns:
        (list of UCI moves, solver first and last; the solver's chance at the
        start; the mate in N if the solution mates, else None) or (None, reason)
    """
    b = board.copy()
    linea: list[str] = []
    fine = 0                # the solution ends after a solver's move
    inizio: Optional[float] = None
    for passo in range(regole.mosse_massime):
        righe = _righe(motore, b, regole.nodi_verifica, 2)
        if not righe or not righe[0].get("pv"):
            break
        migliore = righe[0]
        mossa = migliore["pv"][0]
        if passo == 0:
            if b.legal_moves.count() == 1:
                return None, "forced"
            inizio = _vinta(migliore)
        if not _matta(b, mossa) and len(righe) > 1:
            if _vinta(migliore) - _vinta(righe[1]) < regole.distacco_minimo:
                if passo == 0:
                    return None, "not_unique"
                break
        b.push(mossa)
        linea.append(mossa.uci())
        fine = len(linea)
        if b.is_game_over():
            break
        risposta = _righe(motore, b, regole.nodi_verifica, 1)
        if not risposta or not risposta[0].get("pv"):
            break
        b.push(risposta[0]["pv"][0])
        linea.append(risposta[0]["pv"][0].uci())
        if b.is_game_over():        # the opponent's answer ends it: no solver move after
            break
    linea = linea[:fine]
    # "mate in N" only when the solution kept ends in mate (b is then the final position)
    matto = (len(linea) + 1) // 2 if b.is_checkmate() else None
    return (linea, inizio, matto), None


def _ricattura(errore: chess.Move, prima: chess.Board, linea: list[str]) -> bool:
    """A single recapture on the square where the opponent has just taken."""
    return (len(linea) == 1 and prima.is_capture(errore)
            and chess.Move.from_uci(linea[0]).to_square == errore.to_square)


def problemi_della_partita(partita: chess.pgn.Game, motore, regole: Regole, rapporto: Rapporto,
                           visti: Optional[set] = None, misura=None) -> list[dict]:
    """The problem of one game (main line only): at most one.

    Only the first chance of the game counts, as in the analysis of one's own
    games: after the first mistake the game is decided, and what comes after
    makes little sense. The scan stops there, whether the chance makes a
    problem or not; it goes on only when the deeper analysis does not confirm
    the chance (then it was not a mistake)."""
    visti = set() if visti is None else visti
    board = partita.board()
    storia: list[chess.Move] = []
    valori = [_valore(motore, board, regole.nodi_scorsa)]
    trovati = []
    giocate = [n.move for n in partita.mainline()]
    for i, mossa in enumerate(giocate):
        prima = board.copy(stack=False)
        board.push(mossa)
        storia.append(mossa)
        valori.append(_valore(motore, board, regole.nodi_scorsa))
        rapporto.posizioni += 1
        if board.is_game_over():
            continue
        dopo = valori[-1]
        salto = dopo - (100.0 - valori[-2])
        if dopo < regole.vantaggio_minimo or salto < regole.salto_minimo:
            continue
        rapporto.candidate += 1
        k = chiave(board)
        if k in visti:
            rapporto.doppioni += 1
            break
        esito, perche = soluzione(motore, board, regole)
        if esito is None:
            rapporto.scartate[perche] += 1
            break
        linea, inizio, matto = esito
        if not linea:
            rapporto.scartate["not_unique"] += 1
            break
        if inizio < regole.vantaggio_minimo:
            rapporto.scartate["not_confirmed"] += 1
            continue
        if _ricattura(mossa, prima, linea):
            rapporto.scartate["recapture"] += 1
            break
        visti.add(k)
        h = partita.headers
        p = {
            "fen": board.fen(),
            "ok": linea[0],
            "solution": linea,
            "moves": " ".join(m.uci() for m in storia),
            "mistake": mossa.uci(),
            "taken": i + 1 < len(giocate) and giocate[i + 1].uci() == linea[0],
            "win_before": round(100.0 - valori[-2], 1),
            "win_after": round(inizio, 1),
            "mate": matto,
            "site": h.get("Site", ""),
        }
        for chi in ("WhiteElo", "BlackElo"):
            if (h.get(chi) or "").isdigit():
                p[chi.lower().replace("elo", "_elo")] = int(h[chi])
        if (h.get("ECO") or "").strip() not in ("", "?"):
            p["eco"] = h["ECO"].strip()
        descrivi(p, motore, regole, misura)
        trovati.append(p)
        rapporto.problemi += 1
        break
    rapporto.partite += 1
    return trovati


def descrivi(p: dict, motore, regole: Regole, misura=None) -> dict:
    """The types of the problem (tipi.py, with the threats of its quiet moves) and,
    with `misura` (difficolta.motore_per_misurare), its estimated rating and level."""
    board = chess.Board(p["fen"])
    minacce = tipi_.minacce(motore, board, p["solution"], nodi=max(1, regole.nodi_verifica // 4))
    p["types"] = tipi_.tipi(board, p["solution"], minacce)
    if misura is not None:
        p["rating"] = difficolta.punteggio(difficolta.caratteristiche(misura, board, p["solution"]))
        p["level"] = difficolta.livello(p["rating"])
    return p


def genera(percorso_pgn: str, motore, regole: Optional[Regole] = None, massimo_partite: Optional[int] = None,
           avanzamento: Optional[Callable[[Rapporto], None]] = None, misura=None,
           ciascuno: Optional[Callable[[dict], None]] = None):
    """The problems of every game of a PGN file (`misura`: the engine for the difficulty;
    `ciascuno` is called with every problem as soon as it is found).

    Returns:
        (the problems, the Rapporto)
    """
    regole = regole or Regole()
    rapporto = Rapporto()
    visti: set = set()
    problemi: list[dict] = []
    with open(percorso_pgn, encoding="utf-8", errors="replace") as f:
        while massimo_partite is None or rapporto.partite < massimo_partite:
            partita = chess.pgn.read_game(f)
            if partita is None:
                break
            if partita.errors:      # a game python-chess could not read whole
                continue
            nuovi = problemi_della_partita(partita, motore, regole, rapporto, visti, misura)
            for p in nuovi:
                if ciascuno:
                    ciascuno(p)
            problemi += nuovi
            if avanzamento:
                avanzamento(rapporto)
    return problemi, rapporto


def _motore_di_config():
    """The engine of config.json (folder engines), with its options."""
    from config import config
    cartella = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engines")
    return os.path.join(cartella, config.engine or ""), dict(getattr(config, "engine_options", {}) or {})


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="Tactics problems from real games (both players, chances taken or missed)")
    a.add_argument("pgn", help="the games")
    a.add_argument("-o", "--output", required=True, help="the JSON file of the problems")
    a.add_argument("--games", type=int, default=None, help="at most this many games")
    a.add_argument("--engine", default=None, help="the engine (default: the one of config.json)")
    a.add_argument("--scan-nodes", type=int, default=Regole.nodi_scorsa)
    a.add_argument("--check-nodes", type=int, default=Regole.nodi_verifica)
    x = a.parse_args(argv)
    percorso, opzioni = _motore_di_config()
    if x.engine:
        percorso, opzioni = x.engine, {}
    if not os.path.isfile(percorso):
        print(f"Engine not found: {percorso}", file=sys.stderr)
        return 2
    regole = Regole(nodi_scorsa=x.scan_nodes, nodi_verifica=x.check_nodes)
    partenza = time.time()

    def avanzamento(r: Rapporto):
        print(f"\r{r.partite} games, {r.problemi} problems, {time.time() - partenza:.0f} s",
              end="", file=sys.stderr, flush=True)

    # every problem is also written at once, one per line: an interruption loses nothing
    parziale = open(x.output + ".parziale.jsonl", "w", encoding="utf-8")

    def ciascuno(p: dict):
        parziale.write(json.dumps(p, ensure_ascii=False) + "\n")
        parziale.flush()

    motore = chess.engine.SimpleEngine.popen_uci(percorso)
    misura = difficolta.motore_per_misurare(percorso)
    try:
        motore.configure({k: v for k, v in opzioni.items() if k in motore.options})
        problemi, rapporto = genera(x.pgn, motore, regole, x.games, avanzamento, misura, ciascuno)
    finally:
        motore.quit()
        misura.quit()
        parziale.close()
    print(file=sys.stderr)
    with open(x.output, "w", encoding="utf-8") as f:
        json.dump({"generator": VERSIONE, "engine": os.path.basename(percorso), "rules": asdict(regole),
                   "report": asdict(rapporto), "problems": problemi}, f, ensure_ascii=False, indent=1)
    print(f"{rapporto.problemi} problems from {rapporto.partite} games -> {x.output}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
