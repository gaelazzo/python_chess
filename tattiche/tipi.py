"""The type of a tactic, from its position and its solution.

Fixed rules on the moves of the solution (python-chess, no engine, no language
model), so that every answer can be checked by hand and by a test. A problem
can have more than one type. The types are the chapters of "Corso di scacchi"
(Gaetano Lazzo), with their names:

    backrank        L'ultima traversa
    pin_skewer      L'inchiodatura e lo spiedo
    discovered      L'attacco di scoperta
    double_attack   L'attacco doppio (a piece other than the knight)
    knight_fork     La forchetta di cavallo
    deflection      La diversione
    clearance       Lo sgombero
    overloading     Il sovraccarico
    attraction      L'attrazione
    interference    L'interferenza

and two facts: mate (the solution ends in mate) and sacrifice (the solver
gives material that the opponent takes).

The solution is a list of UCI moves: the solver's, the opponent's answer, the
solver's... A rule asks, almost always, that the motif *pays*: the piece
forked, pinned or uncovered is then taken, or the opponent is mated.
"""
from __future__ import annotations

from typing import Optional

import chess
import chess.engine

TIPI = {
    "backrank": ("L'ultima traversa", "Back rank"),
    "pin_skewer": ("L'inchiodatura e lo spiedo", "Pin and skewer"),
    "discovered": ("L'attacco di scoperta", "Discovered attack"),
    "double_attack": ("L'attacco doppio", "Double attack"),
    "knight_fork": ("La forchetta di cavallo", "Knight fork"),
    "deflection": ("La diversione", "Deflection"),
    "clearance": ("Lo sgombero", "Clearance"),
    "overloading": ("Il sovraccarico", "Overloading"),
    "attraction": ("L'attrazione", "Attraction"),
    "interference": ("L'interferenza", "Interference"),
}
FATTI = ("mate", "sacrifice")

VALORE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}
SCORREVOLI = (chess.BISHOP, chess.ROOK, chess.QUEEN)


class Linea:
    """The positions of a solution: before[k] is the board before ply k."""

    def __init__(self, board: chess.Board, soluzione: list[str]):
        self.chi = board.turn                      # the solver
        self.mosse = [chess.Move.from_uci(u) for u in soluzione]
        self.prima: list[chess.Board] = []
        b = board.copy(stack=False)
        for m in self.mosse:
            self.prima.append(b.copy(stack=False))
            b.push(m)
        self.fine = b

    def dopo(self, k: int) -> chess.Board:
        return self.prima[k + 1] if k + 1 < len(self.prima) else self.fine

    def del_solutore(self):
        """The plies of the solver: 0, 2, 4..."""
        return range(0, len(self.mosse), 2)

    def prende_poi(self, k: int, casa: int) -> bool:
        """A later solver move (after ply k) takes on `casa`, or mates there."""
        for j in range(k + 2, len(self.mosse), 2):
            if self.mosse[j].to_square == casa:
                return True
        return False

    def matto(self) -> bool:
        return self.fine.is_checkmate()


def valore(board: chess.Board, casa: int) -> int:
    p = board.piece_at(casa)
    return VALORE[p.piece_type] if p else 0


def indifeso(board: chess.Board, casa: int) -> bool:
    p = board.piece_at(casa)
    return p is not None and not board.attackers(p.color, casa)


def _bersagli_buoni(board: chess.Board, da: int) -> list[int]:
    """What the piece on `da` attacks that is worth attacking: the king, a piece
    worth more than the attacker, a piece of at least a knight left undefended."""
    p = board.piece_at(da)
    v = VALORE[p.piece_type]
    buoni = []
    for t in board.attacks(da):
        q = board.piece_at(t)
        if q is None or q.color == p.color:
            continue
        if q.piece_type == chess.KING or VALORE[q.piece_type] > v or \
                (VALORE[q.piece_type] >= 3 and indifeso(board, t)):
            buoni.append(t)
    return buoni


def materiale(board: chess.Board, colore: bool) -> int:
    """Material of `colore` minus the opponent's (the kings left out)."""
    conta = 0
    for tipo, v in VALORE.items():
        if tipo != chess.KING:
            conta += v * (len(board.pieces(tipo, colore)) - len(board.pieces(tipo, not colore)))
    return conta


def guadagno(linea: Linea) -> int:
    """What the solver wins along the solution, in pawns."""
    return materiale(linea.fine, linea.chi) - materiale(linea.prima[0], linea.chi)


def minaccia_matto(board: chess.Board) -> bool:
    """The side that has just moved threatens mate in one (if the opponent passed)."""
    if board.is_check():
        return False
    b = board.copy(stack=False)
    b.push(chess.Move.null())
    for m in b.legal_moves:
        b.push(m)
        matto = b.is_checkmate()
        b.pop()
        if matto:
            return True
    return False


def _paga(linea: Linea, k: int, bersagli) -> bool:
    """The motif pays: a target is the king in check, a later solver move takes
    one of the targets, the solution ends in mate or wins material (2 pawns)."""
    dopo = linea.dopo(k)
    if any(dopo.piece_type_at(t) == chess.KING for t in bersagli):
        return True
    return any(linea.prende_poi(k, t) for t in bersagli) or linea.matto() or guadagno(linea) >= 2


# --------------------------------------------------------------------------- #
# the rules
# --------------------------------------------------------------------------- #
def attacchi_doppi(linea: Linea) -> set[str]:
    """A solver move after which the moved piece attacks two good targets, and it pays."""
    trovati = set()
    for k in linea.del_solutore():
        m = linea.mosse[k]
        dopo = linea.dopo(k)
        bersagli = _bersagli_buoni(dopo, m.to_square)
        # a threat of mate is a target too (the book: a piece and the mate at the same time)
        minacce = len(bersagli) + (1 if bersagli and minaccia_matto(dopo) else 0)
        if minacce < 2 or not _paga(linea, k, bersagli):
            continue
        # the piece must not just be taken for nothing: unless it gives check, it is defended or safe
        if not dopo.is_check() and dopo.attackers(not linea.chi, m.to_square) \
                and not dopo.attackers(linea.chi, m.to_square):
            continue
        trovati.add("knight_fork" if dopo.piece_type_at(m.to_square) == chess.KNIGHT else "double_attack")
    return trovati


def _dietro(board: chess.Board, da: int, primo: int) -> Optional[int]:
    """The first piece behind `primo`, on the line from `da` through `primo`."""
    df = chess.square_file(primo) - chess.square_file(da)
    dr = chess.square_rank(primo) - chess.square_rank(da)
    if not (df == 0 or dr == 0 or abs(df) == abs(dr)):
        return None
    sf, sr = (df > 0) - (df < 0), (dr > 0) - (dr < 0)
    f, r = chess.square_file(primo) + sf, chess.square_rank(primo) + sr
    while 0 <= f < 8 and 0 <= r < 8:
        t = chess.square(f, r)
        if board.piece_at(t):
            return t
        f, r = f + sf, r + sr
    return None


def inchiodature_e_spiedi(linea: Linea) -> bool:
    for k in linea.del_solutore():
        m = linea.mosse[k]
        dopo = linea.dopo(k)
        pezzo = dopo.piece_at(m.to_square)
        # taking a piece that cannot move away (absolute pin) counts too
        prima = linea.prima[k]
        if prima.is_capture(m) and prima.piece_at(m.to_square) and \
                prima.is_pinned(not linea.chi, m.to_square) and \
                VALORE[prima.piece_type_at(m.to_square)] > 1:
            return True
        if pezzo.piece_type not in SCORREVOLI:
            continue
        for t in dopo.attacks(m.to_square):
            q = dopo.piece_at(t)
            if q is None or q.color == linea.chi:
                continue
            dietro = _dietro(dopo, m.to_square, t)
            if dietro is None or dopo.color_at(dietro) == linea.chi:
                continue
            v1, v2 = VALORE[q.piece_type], valore(dopo, dietro)
            # pin: the piece in front is worth less than the one behind, and it is then taken
            if v1 < v2 and v1 >= 3 and linea.prende_poi(k, t):
                return True
            # skewer: the piece in front (the king, or worth more) moves away, the one behind is taken
            if (v1 > v2 or q.piece_type == chess.KING) and v2 >= 3 and linea.prende_poi(k, dietro):
                return True
    return False


def _scoperta_al(linea: Linea, k: int) -> bool:
    """The solver move of ply k uncovers a long-range piece behind it, which now
    attacks a good target through the square left (or it is a double check)."""
    m = linea.mosse[k]
    prima, dopo = linea.prima[k], linea.dopo(k)
    if len(dopo.checkers()) == 2:
        return True
    for s in dopo.pieces(chess.BISHOP, linea.chi) | dopo.pieces(chess.ROOK, linea.chi) | \
            dopo.pieces(chess.QUEEN, linea.chi):
        if s == m.to_square:
            continue
        # what the piece behind sees now through the square left
        nuovi = [t for t in _bersagli_buoni(dopo, s)
                 if t not in prima.attacks(s) and m.from_square in chess.SquareSet.between(s, t)]
        if nuovi and _paga(linea, k, nuovi):
            return True
    return False


def scoperte(linea: Linea) -> bool:
    return any(_scoperta_al(linea, k) for k in linea.del_solutore())


def ultima_traversa(linea: Linea) -> bool:
    """A mate on the back rank, or (as in the book) a check on the back rank of a
    walled-in king that wins material: the threat of that mate is the tactic."""
    if linea.matto():
        return _traversa(linea.fine)
    if guadagno(linea) < 2:
        return False
    return any(_traversa(linea.dopo(k)) for k in linea.del_solutore())


def _traversa(b: chess.Board) -> bool:
    """The side to move is in check on its back rank, walled in by its own pieces."""
    if not b.is_check():
        return False
    re_ = b.king(b.turn)
    fondo = 0 if b.turn == chess.WHITE else 7
    if chess.square_rank(re_) != fondo:
        return False
    avanti = 1 if b.turn == chess.WHITE else -1
    davanti = [chess.square(f, fondo + avanti) for f in range(8) if abs(f - chess.square_file(re_)) <= 1]
    # the king is walled in by its own pieces: every square in front of it is taken by one of them
    if not all(b.color_at(d) == b.turn for d in davanti):
        return False
    return any(b.piece_type_at(c) in (chess.ROOK, chess.QUEEN) and chess.square_rank(c) == fondo
               for c in b.checkers())


def _difende(board: chess.Board, da: int, casa: int) -> bool:
    return casa in board.attacks(da)


def diversioni(linea: Linea) -> set[str]:
    """The opponent's piece D answers (it takes the bait, or it must) and leaves a
    duty: the solver's next move goes where D was defending.

    attraction: D is drawn to the solver's square and then attacked there;
    overloading: D was defending both the square the solver took on and the next one;
    deflection: the other cases."""
    trovati = set()
    for k in linea.del_solutore():
        if k + 2 >= len(linea.mosse):
            break
        m1, r, m2 = linea.mosse[k], linea.mosse[k + 1], linea.mosse[k + 2]
        prima, mezzo, dopo_r = linea.prima[k], linea.prima[k + 1], linea.prima[k + 2]
        d = r.from_square
        pezzo_d = mezzo.piece_at(d)
        prende_l_esca = r.to_square == m1.to_square
        if not (prende_l_esca or mezzo.is_check()):
            continue
        # attraction: D is drawn onto the solver's square and is then the target there
        if prende_l_esca:
            dopo2 = linea.dopo(k + 2)
            if dopo2.is_check() and pezzo_d.piece_type == chess.KING:
                trovati.add("attraction")
                continue
            if r.to_square in dopo2.attacks(m2.to_square) and pezzo_d.piece_type != chess.PAWN \
                    and linea.prende_poi(k + 2, r.to_square):
                trovati.add("attraction")
                continue
        t = m2.to_square
        if t == r.to_square or not _difende(mezzo, d, t) or _difende(dopo_r, r.to_square, t):
            continue
        utile = dopo_r.is_capture(m2) or linea.dopo(k + 2).is_checkmate() or m2.promotion or \
            (linea.dopo(k + 2).is_check() and linea.matto())
        if not utile:
            continue
        if prima.is_capture(m1) and prende_l_esca and _difende(prima, d, m1.to_square):
            trovati.add("overloading")
        else:
            trovati.add("deflection")
    return trovati


def _difensore_unico(board: chess.Board, casa: int) -> Optional[int]:
    """The only piece that defends the piece on `casa`, if there is one only."""
    p = board.piece_at(casa)
    if p is None:
        return None
    difensori = board.attackers(p.color, casa)
    return next(iter(difensori)) if len(difensori) == 1 else None


def sovraccarichi(linea: Linea) -> bool:
    """Before a solver move, one opponent piece is the only defender of two pieces
    the solver attacks (or of one and of the square of a mate threat), and the
    solver then takes one of them."""
    for k in linea.del_solutore():
        prima = linea.prima[k]
        if prima.turn != linea.chi:
            continue
        doveri: dict[int, set[int]] = {}
        for m in prima.legal_moves:
            s = m.to_square
            difensori = prima.attackers(not linea.chi, s)
            if len(difensori) != 1:
                continue
            q = prima.piece_at(s)
            # a duty: a piece worth at least a knight, or a square where the solver would check
            if (q is not None and VALORE[q.piece_type] >= 3 and q.piece_type != chess.KING) or prima.gives_check(m):
                doveri.setdefault(next(iter(difensori)), set()).add(s)
        for d, ts in doveri.items():
            if prima.piece_type_at(d) == chess.KING:
                continue
            if len(ts) >= 2 and any(linea.prende_poi(k - 2, t) for t in ts):
                return True
    return False


def sgomberi(linea: Linea) -> bool:
    """A solver piece leaves a square with tempo (check, capture, or offered), and the
    next solver move, by another piece, goes to that square or through it."""
    for k in linea.del_solutore():
        if k + 2 >= len(linea.mosse):
            break
        m1, m2 = linea.mosse[k], linea.mosse[k + 2]
        prima, dopo1 = linea.prima[k], linea.dopo(k)
        # the same piece again, a second piece taking on the same square (a battery),
        # or a piece behind that attacks at once (a discovered attack): not clearance
        if m2.from_square == m1.to_square or m2.to_square == m1.to_square or _scoperta_al(linea, k):
            continue
        con_tempo = dopo1.is_check() or prima.is_capture(m1) or \
            bool(dopo1.attackers(not linea.chi, m1.to_square))
        if not con_tempo:
            continue
        f = m1.from_square
        if m2.to_square == f or f in chess.SquareSet.between(m2.from_square, m2.to_square):
            return True
    return False


def interferenze(linea: Linea) -> bool:
    """A solver piece lands between an opponent's long-range piece and what it
    defended; a later solver move goes there."""
    for k in linea.del_solutore():
        m = linea.mosse[k]
        prima, dopo = linea.prima[k], linea.dopo(k)
        q = m.to_square
        for l in prima.pieces(chess.BISHOP, not linea.chi) | prima.pieces(chess.ROOK, not linea.chi) | \
                prima.pieces(chess.QUEEN, not linea.chi):
            for t in prima.attacks(l):
                if q in chess.SquareSet.between(l, t) and t not in dopo.attacks(l) and t != q \
                        and linea.prende_poi(k, t):
                    return True
    return False


def sacrificio(linea: Linea) -> bool:
    """The solver gives material the opponent takes: an answer takes a solver piece
    worth more than what the solver took just before."""
    for k in linea.del_solutore():
        if k + 1 >= len(linea.mosse):
            break
        prima, mezzo = linea.prima[k], linea.prima[k + 1]
        r = linea.mosse[k + 1]
        if not mezzo.is_capture(r):
            continue
        preso = valore(prima, linea.mosse[k].to_square) if prima.is_capture(linea.mosse[k]) else 0
        if valore(mezzo, r.to_square) > preso and valore(mezzo, r.to_square) >= 3:
            return True
    return False


def minacce(motore, board: chess.Board, soluzione: list[str], nodi: int = 500_000,
            semimosse: int = 5) -> dict[int, list[str]]:
    """What each quiet solver move threatens: the engine's line if the opponent
    passed (a quiet move is neither a capture nor a check). The tactic of a
    quiet move is in its threat, which the solution does not show because the
    opponent avoids it.

    Returns:
        {ply of the solver move: the threat, UCI moves from the position after it with the opponent passing}
    """
    linea = Linea(board, soluzione)
    trovate = {}
    for k in linea.del_solutore():
        prima, m = linea.prima[k], linea.mosse[k]
        if prima.is_capture(m) or prima.gives_check(m):
            continue
        b = linea.dopo(k)
        if b.is_check() or b.is_game_over():
            continue
        b = b.copy(stack=False)
        b.push(chess.Move.null())
        b = chess.Board(b.fen())
        if not b.is_valid():
            continue
        r = motore.analyse(b, chess.engine.Limit(nodes=nodi))
        pv = (r[0] if isinstance(r, list) else r).get("pv") or []
        if pv:
            trovate[k] = [x.uci() for x in pv[:semimosse]]
    return trovate


def _posizione_della_minaccia(linea: Linea, k: int) -> chess.Board:
    b = linea.dopo(k).copy(stack=False)
    b.push(chess.Move.null())
    return chess.Board(b.fen())


def _tipi_della_linea(linea: Linea) -> set[str]:
    trovati = set()
    trovati |= attacchi_doppi(linea)
    trovati |= diversioni(linea)
    if inchiodature_e_spiedi(linea):
        trovati.add("pin_skewer")
    if scoperte(linea):
        trovati.add("discovered")
    if ultima_traversa(linea):
        trovati.add("backrank")
    if sgomberi(linea):
        trovati.add("clearance")
    if interferenze(linea):
        trovati.add("interference")
    if sovraccarichi(linea):
        trovati.add("overloading")
    return trovati


def tipi(board: chess.Board, soluzione: list[str], minacce_: Optional[dict] = None) -> list[str]:
    """The types (and the facts) of a problem, in the order of TIPI then FATTI.

    minacce_: the threats of the quiet solver moves (minacce()); their types count too."""
    if not soluzione:
        return []
    linea = Linea(board, soluzione)
    trovati = _tipi_della_linea(linea)
    for k, minaccia in (minacce_ or {}).items():
        try:
            trovati |= _tipi_della_linea(Linea(_posizione_della_minaccia(linea, int(k)), minaccia))
        except (ValueError, AssertionError):
            continue
    if linea.matto():
        trovati.add("mate")
    if sacrificio(linea):
        trovati.add("sacrifice")
    return [t for t in (*TIPI, *FATTI) if t in trovati]
