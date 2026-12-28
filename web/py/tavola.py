"""A board as the page sees it: a BoardSession of the desktop plus the JSON state.

Every mode of the page (analysis, play, drills) owns one Tavola. The page sends
squares ("e4"); the Tavola turns them into the (row, col) of BoardSession and
gives back the whole state to redraw: position, last move, check, the move list
as tokens (m = move, c = comment, ( and ) = a variation), annotations, PGN.
"""
import chess

from GameState import GameState, NAG_SYMBOL
from modes.board_session import BoardSession, AnalysisPolicy

PROMOZIONE = {"q": chess.QUEEN, "r": chess.ROOK, "b": chess.BISHOP, "n": chess.KNIGHT}


def rc(casella):
    """'e2' -> (row, col) of BoardSession: row 0 is rank 8."""
    return 8 - int(casella[1]), "abcdefgh".index(casella[0])


def casella(r, c):
    return "abcdefgh"[c] + str(8 - r)


def linea(gs):
    """The moves from the start to the current one, one line: '1.e4 e6 2.d4'."""
    nodi = []
    n = gs.node
    while n is not None and n.parent is not None:
        nodi.append(n)
        n = n.parent
    parti = []
    for n in reversed(nodi):
        b = n.parent.board()
        san = b.san(n.move)
        if b.turn == chess.WHITE:
            parti.append(f"{b.fullmove_number}.{san}")
        elif not parti:
            parti.append(f"{b.fullmove_number}...{san}")
        else:
            parti.append(san)
    return " ".join(parti)


class Tavola:
    def __init__(self, policy=None, gs=None):
        self.s = BoardSession(policy or AnalysisPolicy(), gs=gs)
        self.nodi = []              # node of every move token, by id (rebuilt at each state)
        self.messaggio = None       # a message of the mode, shown under the board

    @property
    def gs(self):
        return self.s.gs

    # ------------------------------------------------------------------ tokens
    def _token_mossa(self, out, nodo, board, numero_forzato):
        out.append({
            "t": "m",
            "id": len(self.nodi),
            "num": (f"{board.fullmove_number}." if board.turn == chess.WHITE
                    else f"{board.fullmove_number}..." if numero_forzato else ""),
            "san": board.san(nodo.move),
            "nag": "".join(NAG_SYMBOL[x] for x in sorted(nodo.nags) if x in NAG_SYMBOL),
            "cur": nodo is self.gs.node,
        })
        self.nodi.append(nodo)
        if nodo.comment:
            out.append({"t": "c", "text": nodo.comment})

    def _linea(self, out, padre, board, numero_forzato):
        """The line from `padre` (its main continuation), with the variations in
        brackets where they branch, as in a PGN. `board` is given back unchanged."""
        spinte = 0
        while padre.variations:
            figli = padre.variations
            principale = figli[0]
            self._token_mossa(out, principale, board, numero_forzato)
            for variante in figli[1:]:
                out.append({"t": "("})
                self._token_mossa(out, variante, board, True)
                board.push(variante.move)
                self._linea(out, variante, board, False)
                board.pop()
                out.append({"t": ")"})
            board.push(principale.move)
            spinte += 1
            numero_forzato = len(figli) > 1 or bool(principale.comment)
            padre = principale
        for _ in range(spinte):
            board.pop()

    def token(self):
        self.nodi = []
        out = []
        radice = self.gs.pgn
        if radice.comment:
            out.append({"t": "c", "text": radice.comment})
        self._linea(out, radice, radice.board(), True)
        return out

    # ------------------------------------------------------------------ state
    def stato(self, **extra):
        gs = self.gs
        board = gs.board()
        nodo = gs.node
        vm = self.s.view_model()
        ultima = None
        if nodo is not None and nodo.parent is not None:
            ultima = [chess.square_name(nodo.move.from_square), chess.square_name(nodo.move.to_square)]
        esito = None
        if board.is_checkmate():
            esito = "Checkmate"
        elif board.is_stalemate():
            esito = "Stalemate"
        elif board.is_insufficient_material():
            esito = "Draw: insufficient material"
        scacco = chess.square_name(board.king(board.turn)) if board.is_check() else None
        headers = gs.getPgn().headers
        out = {
            "fen": board.fen(),
            "nero_sotto": vm.white_up,
            "tratto": vm.turn,
            "ultima": ultima,
            "scacco": scacco,
            "esito": esito,
            "messaggio": self.messaggio or vm.message,
            "token": self.token(),
            "commento": gs.getMoveComment() if nodo is not None and nodo.parent is not None else "",
            "radice": nodo is None or nodo.parent is None,
            "nag": sorted(nodo.nags)[0] if nodo is not None and nodo.nags else 0,
            "seguenti": [{"i": k, "san": board.san(m)} for k, m in enumerate(gs.getNextMoves())],
            "in_variante": gs.isInVariation(),
            "gemelle": len(gs.transpositions_of()),
            "giocatori": {k: headers.get(k, "") for k in ("White", "Black", "Result", "Date", "Event")},
            "pgn": gs.to_PgnString(),
            "prossime": gs.getContinuationLines(),
        }
        out.update(extra)
        return out

    # ------------------------------------------------------------------ moving
    def dopo_salto(self):
        self.s.refresh()
        self.s.reset_selection()
        self.s.reorient()

    def bersagli(self, da):
        """Legal destinations of the piece on `da`, [] if it cannot move."""
        self.s.reset_selection()
        self.s.pick(*rc(da))
        return [casella(r, c) for r, c in self.s.view_model().move_targets]

    def e_promozione(self, da, a):
        f, t = chess.parse_square(da), chess.parse_square(a)
        return any(m.from_square == f and m.to_square == t and m.promotion
                   for m in self.gs.board().legal_moves)

    def gioca(self, da, a, pezzo=None):
        """Play the move on the board (into the PGN tree, as a click on the
        desktop board). Returns the Move made, or None."""
        self.s.reset_selection()
        self.s.click(*rc(da))
        scelta = PROMOZIONE.get(pezzo or "q", chess.QUEEN)
        mossa = self.s.click(*rc(a), ask_promotion=lambda colore: scelta)
        self.s.reset_selection()
        return mossa

    def scegli(self, da, a, pezzo=None):
        """The legal candidate Move from `da` to `a` WITHOUT playing it (the
        drill modes judge it first), or None."""
        self.s.reset_selection()
        self.s.pick(*rc(da))
        scelta = PROMOZIONE.get(pezzo or "q", chess.QUEEN)
        mossa = self.s.pick(*rc(a), ask_promotion=lambda colore: scelta)
        self.s.reset_selection()
        return mossa

    def vai(self, id_):
        if 0 <= id_ < len(self.nodi):
            self.gs.goToNode(self.nodi[id_])
            self.s.message = None
            self.dopo_salto()

    def inizio(self):
        self.gs.goToNode(self.gs.pgn)
        self.s.message = None
        self.dopo_salto()

    def fine(self):
        self.s.message = None
        while self.gs.getNextMoves():
            self.s.next_move()
        self.dopo_salto()

    def indietro(self):
        self.s.message = None
        if self.gs.node is not None and self.gs.node.parent is not None:
            self.gs.goToNode(self.gs.node.parent)
        self.dopo_salto()

    def avanti(self):
        self.s.message = None
        self.s.do("next")

    def seguente(self, i):
        mosse = self.gs.getNextMoves()
        if 0 <= i < len(mosse):
            self.s.message = None
            self.gs.makeChessMove(mosse[i])
            self.dopo_salto()

    def gira(self):
        self.s.white_up = not self.s.white_up

    def nuova(self, gs=None):
        if gs is None:
            self.s.new_game()
        else:
            self.s.gs = gs
            self.dopo_salto()
        self.s.message = None
