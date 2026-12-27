"""Bridge between the web page and the desktop game logic (BoardSession + GameState).

The page never touches the game: it sends an action name with its arguments to
`esegui(nome, argomenti_json)` and redraws from the JSON state it gets back. The
rules, the PGN tree, the variations and the annotations are those of the desktop
program, imported as they are; this module only translates squares ("e4") to
the (row, col) of BoardSession and the game tree to a flat list of tokens.
"""
import io
import json

import chess
import chess.pgn

from GameState import GameState, NAG_SYMBOL, NAG_CHOICES
from modes.board_session import BoardSession, AnalysisPolicy

PROMOZIONE = {"q": chess.QUEEN, "r": chess.ROOK, "b": chess.BISHOP, "n": chess.KNIGHT}

s = BoardSession(AnalysisPolicy())
s.guard_transpositions = True          # as the desktop analysis board (play_game.py)
_nodi = []                             # node of every move token, by id (rebuilt at each state)


# --------------------------------------------------------------------------- #
# squares
# --------------------------------------------------------------------------- #
def _rc(casella):
    """'e2' -> (row, col) of BoardSession: row 0 is rank 8."""
    return 8 - int(casella[1]), "abcdefgh".index(casella[0])


def _casella(r, c):
    return "abcdefgh"[c] + str(8 - r)


# --------------------------------------------------------------------------- #
# the move list as tokens: m = move, c = comment, ( and ) = a variation
# --------------------------------------------------------------------------- #
def _token_mossa(out, nodo, board, numero_forzato):
    out.append({
        "t": "m",
        "id": len(_nodi),
        "num": (f"{board.fullmove_number}." if board.turn == chess.WHITE
                else f"{board.fullmove_number}..." if numero_forzato else ""),
        "san": board.san(nodo.move),
        "nag": "".join(NAG_SYMBOL[x] for x in sorted(nodo.nags) if x in NAG_SYMBOL),
        "cur": nodo is s.gs.node,
    })
    _nodi.append(nodo)
    if nodo.comment:
        out.append({"t": "c", "text": nodo.comment})


def _linea(out, padre, board, numero_forzato):
    """The line from `padre` (its main continuation), with the variations in
    brackets where they branch, as in a PGN. `board` is the position at `padre`;
    it is given back unchanged."""
    spinte = 0
    while padre.variations:
        figli = padre.variations
        principale = figli[0]
        _token_mossa(out, principale, board, numero_forzato)
        for variante in figli[1:]:
            out.append({"t": "("})
            _token_mossa(out, variante, board, True)
            board.push(variante.move)
            _linea(out, variante, board, False)
            board.pop()
            out.append({"t": ")"})
        board.push(principale.move)
        spinte += 1
        numero_forzato = len(figli) > 1 or bool(principale.comment)
        padre = principale
    for _ in range(spinte):
        board.pop()


def _token():
    _nodi.clear()
    out = []
    radice = s.gs.pgn
    if radice.comment:
        out.append({"t": "c", "text": radice.comment})
    _linea(out, radice, radice.board(), True)
    return out


# --------------------------------------------------------------------------- #
# state for the page
# --------------------------------------------------------------------------- #
def _stato():
    gs = s.gs
    board = gs.board()
    nodo = gs.node
    vm = s.view_model()
    ultima = None
    if nodo is not None and nodo.parent is not None:
        ultima = [chess.square_name(nodo.move.from_square), chess.square_name(nodo.move.to_square)]
    seguenti = []
    for k, m in enumerate(gs.getNextMoves()):
        seguenti.append({"i": k, "san": board.san(m)})
    esito = None
    if gs.checkMate():
        esito = "Checkmate"
    elif gs.staleMate():
        esito = "Stalemate"
    re_sotto_scacco = None
    if board.is_check():
        re_sotto_scacco = chess.square_name(board.king(board.turn))
    headers = gs.getPgn().headers
    return {
        "fen": board.fen(),
        "nero_sotto": vm.white_up,
        "tratto": vm.turn,
        "ultima": ultima,
        "scacco": re_sotto_scacco,
        "esito": esito,
        "messaggio": vm.message,
        "token": _token(),
        "commento": gs.getMoveComment() if nodo is not None and nodo.parent is not None else "",
        "radice": nodo is None or nodo.parent is None,
        "nag": sorted(nodo.nags)[0] if nodo is not None and nodo.nags else 0,
        "seguenti": seguenti,
        "in_variante": gs.isInVariation(),
        "gemelle": len(gs.transpositions_of()),
        "giocatori": {k: headers.get(k, "") for k in ("White", "Black", "Result", "Date", "Event")},
        "pgn": gs.to_PgnString(),
    }


def _dopo_salto():
    s.refresh()
    s.reset_selection()
    s.reorient()


# --------------------------------------------------------------------------- #
# actions
# --------------------------------------------------------------------------- #
def _inizia(casella):
    """Pick up the piece on the square: its legal destinations, [] if it cannot move."""
    s.reset_selection()
    s.click(*_rc(casella))
    return [_casella(r, c) for r, c in s.view_model().move_targets]


def _e_promozione(da, a):
    f, t = chess.parse_square(da), chess.parse_square(a)
    return any(m.from_square == f and m.to_square == t and m.promotion
               for m in s.gs.board().legal_moves)


def _gioca(da, a, pezzo=None):
    s.reset_selection()
    s.click(*_rc(da))
    scelta = PROMOZIONE.get(pezzo or "q", chess.QUEEN)
    mossa = s.click(*_rc(a), ask_promotion=lambda colore: scelta)
    s.reset_selection()
    return mossa is not None


def _vai(id_):
    if 0 <= id_ < len(_nodi):
        s.gs.goToNode(_nodi[id_])
        s.message = None
        _dopo_salto()


def _inizio():
    s.gs.goToNode(s.gs.pgn)
    s.message = None
    _dopo_salto()


def _fine():
    s.message = None
    while s.gs.getNextMoves():
        s.next_move()
    _dopo_salto()


def _seguente(i):
    mosse = s.gs.getNextMoves()
    if 0 <= i < len(mosse):
        s.message = None
        s.gs.makeChessMove(mosse[i])
        _dopo_salto()


def _originale():
    canon = s.gs.canonical_node()
    if canon is not None and canon is not s.gs.node:
        s.gs.goToNode(canon)
        _dopo_salto()
        s.message = "Jumped to the original occurrence"
    else:
        s.message = "No earlier occurrence of this position"


def _gemella():
    twin = s.gs.next_transposition()
    if twin is not None:
        s.gs.goToNode(twin)
        _dopo_salto()
        s.message = "Moved to a twin (transposition)"
    else:
        s.message = "No other occurrence of this position"


def _carica_pgn(testo):
    partita = chess.pgn.read_game(io.StringIO(testo or ""))
    # python-chess reads any text as a game: one without moves and without a
    # starting position is not a game, and must not replace the open one
    if partita is None or (not partita.variations and "FEN" not in partita.headers):
        s.message = "No moves found in the PGN"
        return
    gs = GameState()
    gs.setPgn(partita)
    s.gs = gs
    _dopo_salto()
    s.message = None


def _nuova():
    s.new_game()
    s.message = None


AZIONI = {
    "stato": lambda: None,
    "inizia": _inizia,
    "promozione": _e_promozione,
    "gioca": _gioca,
    "vai": _vai,
    "inizio": _inizio,
    "fine": _fine,
    "indietro": lambda: (s.do("undo"), setattr(s, "message", None)),
    "avanti": lambda: (setattr(s, "message", None), s.do("next")),
    "seguente": _seguente,
    "gira": lambda: s.do("flip"),
    "promuovi": lambda: s.do("promote"),
    "togli_variante": lambda: s.do("delete"),
    "tronca": lambda: s.do("truncate"),
    "originale": _originale,
    "gemella": _gemella,
    "commento": lambda testo: s.gs.setMoveComment(testo),
    "nag": lambda n: s.gs.setMoveNag(int(n)),
    "carica_pgn": _carica_pgn,
    "nuova": _nuova,
}

# actions that answer with a value instead of the whole state
VALORE = {"inizia", "promozione"}


def esegui(nome, argomenti_json="[]"):
    """Run an action; the answer is JSON: the value for the queries in VALORE,
    otherwise {"ok": result, "stato": state}."""
    argomenti = json.loads(argomenti_json)
    risultato = AZIONI[nome](*argomenti)
    if nome in VALORE:
        return json.dumps(risultato)
    return json.dumps({"ok": risultato if isinstance(risultato, bool) else True, "stato": _stato()})


def scelte_nag():
    return json.dumps([{"nag": n, "label": label} for n, label in NAG_CHOICES])
