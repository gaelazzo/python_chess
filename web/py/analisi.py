"""Analysis / Human Play: the desktop analysis board (play_game.py, no computer).

The board, the PGN tree, variations, annotations and transpositions are the
desktop's (GameState + BoardSession + AnalysisPolicy). The side features reuse the
desktop modules as they are: opening book (book.py), Personal Stats
(position_stats), Lichess database and masters plans (lichess_plans,
plan_analysis), opening ideas (opening_ideas), repertoire gaps
(repertoire_gaps), position setup checks (position_setup), save as tactic
(LearningBase), coach (move_review), PGN files (pgngamelist). Only what waits
for the network or the engine is async here.
"""
import asyncio
import hashlib
import io
import os
from collections import defaultdict

import chess
import chess.pgn
import chess.polyglot

import book
import lichess_plans as LP
import move_review
import opening_ideas as OI
import pgngamelist
import plan_analysis
import position_setup
import position_stats
import repertoire_gaps as RG
from config import config
from GameState import GameState, NAG_CHOICES
from LearningBase import LearningBase, learningBases
from modes.board_session import AnalysisPolicy

import archivio
import motore_web
import rete
from tavola import Tavola

t = Tavola(AnalysisPolicy())
t.s.guard_transpositions = True          # as the desktop analysis board

# the game loaded from a file: (folder, name, index) -> Save proposes to replace it,
# and every change is written there (salva_auto). "mia": the fingerprint of the game
# as last written or opened, to know whether it changed; "nel_file": the fingerprint
# of the game in the file, to write only over the game that was opened
caricata = {"cartella": None, "file": None, "indice": None, "mia": None, "nel_file": None}
# repertoire gaps: the scan of the open tree and the pre-order of its nodes
lacune_stato = {"gaps": None, "order": {}}
# arrows of the last masters plans, per plan number
frecce_piani = {}


def stato():
    c = None
    if caricata["file"]:
        c = {k: caricata[k] for k in ("cartella", "file", "indice", "mia", "nel_file")}
        c["modificata"] = _impronta(t.gs.to_PgnString()) != caricata["mia"]
    return t.stato(bloccata=t.s.policy.locked, caricata=c)


def _impronta(testo):
    return hashlib.sha1((testo or "").encode("utf-8")).hexdigest()


def _nel_file(cartella, nome, indice):
    """Game #indice of the file, as python-chess reads it; None when it is not there."""
    if not cartella or not nome or indice is None:
        return None
    p = _percorso(cartella, nome)
    if not os.path.isfile(p):
        return None
    offsets = pgngamelist._game_offsets(p)
    if not 0 <= indice < len(offsets):
        return None
    with open(p, "rb") as raw:
        raw.seek(offsets[indice])
        return chess.pgn.read_game(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"))


def _lega(cartella, nome, indice):
    """The open game is game #indice of the file, as it is there now."""
    g = _nel_file(cartella, nome, indice)
    caricata.update(cartella=cartella, file=nome, indice=indice, mia=_impronta(t.gs.to_PgnString()),
                    nel_file=_impronta(str(g)) if g is not None else None)


def _slega():
    caricata.update(cartella=None, file=None, indice=None, mia=None, nel_file=None)


def salva_auto():
    """Every change of a game linked to a file is written there (the page calls
    this a moment after the change, and before leaving Analysis or the page).
    Nothing is written when game #indice of the file is no longer the one opened
    (the file was replaced or deleted): the game is then unlinked, and says so."""
    if not caricata["file"]:
        return {"ok": False, "salvata": False, "stato": stato()}
    if _impronta(t.gs.to_PgnString()) == caricata["mia"]:
        return {"ok": True, "salvata": False, "stato": stato()}
    cartella, nome, indice = caricata["cartella"], caricata["file"], caricata["indice"]
    g = _nel_file(cartella, nome, indice)
    if g is None or _impronta(str(g)) != caricata["nel_file"]:
        _slega()
        return {"ok": False, "salvata": False, "stato": stato(),
                "messaggio": f"Game #{indice + 1} of {nome}.pgn is no longer the one you opened: nothing written "
                             "there. Save to file keeps your changes"}
    pgngamelist.replace_game(t.gs, indice, nome, folder=os.path.join(archivio.RADICE, cartella))
    _lega(cartella, nome, indice)
    archivio.salva()
    return {"ok": True, "salvata": True, "messaggio": f"Saved in {nome}.pgn (game #{indice + 1})", "stato": stato()}


def ricollega(cartella, nome, indice, mia, nel_file):
    """At reopening the page, the game kept by the browser goes back to its file,
    if game #indice there is still the one it was linked to. "mia" is the
    fingerprint last written: changes not written yet are written by salva_auto."""
    try:
        indice = int(indice)
    except (TypeError, ValueError):
        return {"ok": False, "stato": stato()}
    g = _nel_file(cartella, nome, indice)
    if g is None or _impronta(str(g)) != nel_file:
        return {"ok": False, "stato": stato()}
    caricata.update(cartella=cartella, file=nome, indice=indice, mia=mia, nel_file=nel_file)
    return {"ok": True, "stato": stato()}


def _ok(r=True):
    return {"ok": bool(r) if r is not None else True, "stato": stato()}


# --------------------------------------------------------------------------- #
# board and tree
# --------------------------------------------------------------------------- #
def originale():
    canon = t.gs.canonical_node()
    if canon is not None and canon is not t.gs.node:
        t.gs.goToNode(canon)
        t.dopo_salto()
        t.s.message = "Jumped to the original occurrence"
    else:
        t.s.message = "No earlier occurrence of this position"
    return _ok()


def gemella():
    twin = t.gs.next_transposition()
    if twin is not None:
        t.gs.goToNode(twin)
        t.dopo_salto()
        t.s.message = "Moved to a twin (transposition)"
    else:
        t.s.message = "No other occurrence of this position"
    return _ok()


def trova_fen(fen):
    """Shift+J: go to the position of a FEN, if it is in this game."""
    target = t.gs.find_node_by_fen((fen or "").strip()) if fen else None
    if target is not None:
        t.gs.goToNode(target)
        t.dopo_salto()
        t.s.message = "Jumped to the position from the FEN"
    else:
        t.s.message = "FEN not found in this game"
    return _ok()


def _nuovo_albero(gs):
    t.nuova(gs)
    lacune_stato["gaps"] = None


def carica_pgn(testo):
    partita = chess.pgn.read_game(io.StringIO(testo or ""))
    # python-chess reads any text as a game: one without moves and without a
    # starting position is not a game, and must not replace the open one
    if partita is None or (not partita.variations and "FEN" not in partita.headers):
        t.s.message = "No moves found in the PGN"
        return _ok(False)
    gs = GameState()
    gs.setPgn(partita)
    _nuovo_albero(gs)
    _slega()
    return _ok()


def nuova():
    _nuovo_albero(None)
    _slega()
    return _ok()


def blocca():
    """L: lock / unlock the board orientation (unlocked = it turns to the side to move)."""
    t.s.do("analyze")
    t.s.message = "Board fixed: it stays as it is" if t.s.policy.locked else "Board turns to the side to move"
    return _ok()


# --------------------------------------------------------------------------- #
# engine panel: the page's engine lines as text
# --------------------------------------------------------------------------- #
UNICA_PROFONDITA_MIN = 10
UNICA_SCARTO_WIN = 5.0


def _cp_relativo(linea):
    if "mate" in linea:
        m = linea["mate"]
        return move_review.MATE_CP - m if m > 0 else -move_review.MATE_CP - m
    return linea["cp"]


def _valutazione(linea, segno):
    if "mate" in linea:
        m = linea["mate"] * segno
        return f"{'+' if m >= 0 else '-'}M{abs(m)}"
    return f"{linea['cp'] * segno / 100:+.2f}"


def variante(board, pv):
    """The pv in SAN with move numbers ('12...Nf6 13.Bg5'); stops at the first
    move that is not legal."""
    b = board.copy(stack=False)
    out = []
    for k, uci in enumerate(pv):
        try:
            m = chess.Move.from_uci(uci) if isinstance(uci, str) else uci
        except ValueError:
            break
        if m not in b.legal_moves:
            break
        san = b.san(m)
        if b.turn == chess.WHITE:
            out.append(f"{b.fullmove_number}.{san}")
        else:
            out.append(f"{b.fullmove_number}...{san}" if k == 0 else san)
        b.push(m)
    return " ".join(out)


def linee_motore(fen, linee):
    """The engine lines for `fen` ([{multipv, depth, cp | mate, pv}], from the side
    to move): eval from White's point of view, best move, lines in SAN, and the
    blue 'only move' arrow with the desktop thresholds."""
    board = chess.Board(fen)
    segno = 1 if board.turn == chess.WHITE else -1
    linee = sorted((l for l in linee if l.get("pv")), key=lambda l: l["multipv"])
    righe = [{"eval": _valutazione(l, segno), "depth": l.get("depth", 0), "san": variante(board, l["pv"])}
             for l in linee]
    migliore, unica = "", None
    if linee:
        try:
            m = chess.Move.from_uci(linee[0]["pv"][0])
            if m in board.legal_moves:
                migliore = board.san(m)
                if (len(linee) >= 2 and linee[0].get("depth", 0) >= UNICA_PROFONDITA_MIN
                        and move_review.win_percent(_cp_relativo(linee[0]))
                        - move_review.win_percent(_cp_relativo(linee[1])) >= UNICA_SCARTO_WIN):
                    unica = [chess.square_name(m.from_square), chess.square_name(m.to_square)]
        except ValueError:
            pass
    return {"eval": righe[0]["eval"] if righe else "", "migliore": migliore, "righe": righe, "unica": unica}


# --------------------------------------------------------------------------- #
# opening book (B)
# --------------------------------------------------------------------------- #
def libro(fen=None):
    """Book moves of the position (SAN, weight) from the Polyglot book chosen in Setup."""
    if book.book is None:
        # the books already uploaded, so that the page can offer to use one
        libri = [f["nome"] for f in archivio.file("books") if f["nome"].lower().endswith(".bin")]
        return {"libro": config.book or "", "mosse": None, "libri": libri}
    board = chess.Board(fen) if fen else t.gs.board()
    try:
        voci = book.getMovesFromBook(board)
    except Exception:
        voci = []
    totale = sum(v.weight for v in voci) or 1
    return {"libro": config.book, "mosse": [{"san": board.san(v.move), "uci": v.move.uci(), "peso": v.weight,
                                             "quota": round(100 * v.weight / totale)} for v in voci]}


# --------------------------------------------------------------------------- #
# Personal Stats (Y): the position in your own games
# --------------------------------------------------------------------------- #
NIENTE_PARTITE = "Your games are not here yet: download them from Chess.com or Lichess."


def _db():
    p = (config.reference_db or "").strip()
    return p if p and os.path.isfile(p) else None


async def indicizza():
    """Index the reference DB as position_stats does, from its disk cache when it is
    still good; otherwise game by game, giving the page a breath every 50 games."""
    db = _db()
    if db is None:
        return {"ok": False, "manca": "partite", "messaggio": NIENTE_PARTITE}
    if position_stats.get_index(db, rebuild=False):
        return {"ok": True, "messaggio": "Indexed"}
    index = defaultdict(list)
    n = 0
    with open(db, "rb") as raw:
        fh = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
        while True:
            game = chess.pgn.read_game(fh)
            if game is None:
                break
            n += 1
            result = position_stats._result_value(game.headers.get("Result", "*"))
            board = game.board()
            node = game
            while True:
                z = chess.polyglot.zobrist_hash(board)
                nxt = node.next()
                if nxt is None:
                    index[z].append((result, None))
                    break
                index[z].append((result, nxt.move.uci()))
                board.push(nxt.move)
                node = nxt
            if n % 50 == 0:
                rete.progresso(f"Indexing your games: {n}")
                await asyncio.sleep(0)
    size = os.path.getsize(db)
    index = dict(index)
    position_stats._cache[db] = (size, position_stats._tail_digest(db, size), index)
    position_stats._save_disk_cache(db, size, index)
    archivio.salva()
    return {"ok": True, "messaggio": f"{n} games indexed"}


def statistiche():
    db = _db()
    if db is None:
        return {"pronte": False, "manca": "partite", "righe": [NIENTE_PARTITE]}
    if db not in position_stats._cache:
        return {"pronte": False, "righe": ["Your games are not indexed yet"]}
    board = t.gs.board()
    st = position_stats.lookup_position(db, board, rebuild=False)
    mosse = []
    for uci, info in sorted(st["moves"].items(), key=lambda kv: kv[1]["count"], reverse=True)[:10]:
        try:
            san = board.san(chess.Move.from_uci(uci))
        except Exception:
            san = uci
        r = info["results"]
        mosse.append({"san": san, "n": info["count"], "w": r.get(1, 0), "d": r.get(0, 0), "l": r.get(-1, 0)})
    r = st["results"]
    return {"pronte": True, "db": os.path.basename(db), "totale": st["total"],
            "w": r.get(1, 0), "d": r.get(0, 0), "l": r.get(-1, 0), "mosse": mosse}


# --------------------------------------------------------------------------- #
# Lichess: database (D), masters plans (G), opening ideas (I), gaps (X)
# --------------------------------------------------------------------------- #
async def db_lichess():
    try:
        raw = await rete.explorer("lichess", t.gs.board().fen(), moves=15)
    except rete.SenzaAccesso as e:
        return {"ok": False, "testo": str(e), "accedi": True}
    except Exception as e:
        return {"ok": False, "testo": f"Query failed: {e}"}
    return {"ok": True, "testo": LP.format_db_stats(raw)}


def _frecce(board, sans, colore):
    out = []
    b = board.copy()
    if colore != b.turn:
        b.push(chess.Move.null())
    for san in sans:
        try:
            m = b.parse_san(san)
            out.append([chess.square_name(m.from_square), chess.square_name(m.to_square), colore])
        except Exception:
            pass
    return out


async def piani():
    """G: typical plans from the Lichess masters, as plan_analysis does on the
    desktop: the masters' continuation tree (lichess_plans.explore) mined for the
    groups of moves played together. Without a token too: the masters explorer
    answers without one today; if Lichess refuses, the page offers to sign in."""
    board = t.gs.board()
    depth = int(config.plan_depth or plan_analysis._DEPTH)
    try:
        albero = await rete.esplora(board.fen(), depth=depth,
                                    min_share=float(config.plan_min_share or plan_analysis._MIN_SHARE),
                                    min_games=int(config.plan_min_games or plan_analysis._MIN_GAMES),
                                    max_branch=int(config.plan_max_branch or plan_analysis._MAX_BRANCH))
    except rete.SenzaAccesso as e:
        return {"ok": False, "testo": str(e), "accedi": True, "piani": 0}
    except Exception as e:
        return {"ok": False, "testo": f"Plan analysis failed: {e}", "piani": 0}
    # The desktop's own post-processing: summary, dossier, numbered variants.
    plan_analysis._state.update(board=board, result=("done", albero))
    tipo, testo = plan_analysis.poll()
    frecce_piani.clear()
    mover = board.turn
    for i, v in enumerate(plan_analysis.variants(), 1):
        frecce_piani[i] = _frecce(board, v["mover"], mover) + _frecce(board, v["resp"], not mover)
    archivio.salva()
    return {"ok": tipo == "done", "testo": testo, "piani": len(frecce_piani),
            "salvato": plan_analysis.dossier_saved(), "da_aggiornare": plan_analysis.dossier_pending()}


def frecce_piano(n):
    """Arrows of plan n: [[from, to, white?], ...] (0 clears)."""
    return frecce_piani.get(int(n), [])


def aggiorna_idee_da_maestri():
    plan_analysis.apply_dossier_update()
    archivio.salva()
    return idee()


def idee():
    board = t.gs.board()
    d = OI.get_dossier(board)
    return {"struttura": OI.structure_label(board),
            "maestri": _suggerimento(OI.get_mined(board)),
            "plans_white": " / ".join(d.get("plans_white", [])),
            "plans_black": " / ".join(d.get("plans_black", [])),
            "notes": d.get("notes", ""),
            "righe": OI.dossier_lines(board)}


def _suggerimento(mined):
    if not mined:
        return ""

    def top(side):
        side = side or {}
        b = side.get("bundles") or []
        if b:
            return b[0]["moves"]
        return ", ".join(s["move"] for s in (side.get("spots") or [])[:3])
    w, b = top(mined.get("white")), top(mined.get("black"))
    parti = [x for x in (("W: " + w) if w else "", ("B: " + b) if b else "") if x]
    return "Masters - " + "  |  ".join(parti) if parti else "Masters: (no data)"


def salva_idee(plans_white, plans_black):
    board = t.gs.board()
    d = OI.get_dossier(board)
    tieni = {k: v for k, v in d.items() if k not in ("plans_white", "plans_black")}
    dividi = lambda s: [x.strip() for x in (s or "").split("/") if x.strip()]
    tieni.update(plans_white=dividi(plans_white), plans_black=dividi(plans_black))
    OI.set_dossier(board, tieni)
    archivio.salva()
    return idee()


async def lacune(ricalcola=False):
    """X: next repertoire gap -- a strong opponent reply from your own games
    (reference DB) that this repertoire has no answer to (repertoire_gaps)."""
    db = _db()
    if db is None:
        return {"ok": False, "manca": "partite", "stato": stato(),
                "messaggio": "Repertoire gaps compare this repertoire with your games. " + NIENTE_PARTITE}
    if db not in position_stats._cache:
        r = await indicizza()
        if not r["ok"]:
            return {"ok": False, "messaggio": r["messaggio"], "manca": r.get("manca"), "stato": stato()}
    if lacune_stato["gaps"] is None or ricalcola:
        ucol = RG.detect_user_color(t.gs.pgn)
        if ucol is None:
            ucol = True
        lookup = lambda db_, b: position_stats.lookup_position(db_, b, rebuild=False)
        # First pass: which positions need the masters; then fetch them; then the
        # real pass, answered from the cache.
        mancanti = []

        def maestri_prima(fen, **kw):
            if not rete.in_cache("masters", fen):
                mancanti.append(fen)
                return {}
            return RG.masters_strong_ucis(fen, fetch=LP.http_fetch, **kw)
        RG.find_gaps_in_game(t.gs.pgn, db, user_color=ucol, lookup=lookup, masters=maestri_prima)
        senza_accesso = False
        for k, fen in enumerate(mancanti):
            rete.progresso(f"Asking the masters: {k + 1}/{len(mancanti)}")
            try:
                await rete.explorer("masters", fen)
            except rete.SenzaAccesso:
                senza_accesso = True
                break
            except Exception:
                pass

        def maestri(fen, **kw):
            if not rete.in_cache("masters", fen):
                return None
            return RG.masters_strong_ucis(fen, fetch=LP.http_fetch, **kw)
        gaps, order, mok = RG.find_gaps_in_game(t.gs.pgn, db, user_color=ucol, lookup=lookup, masters=maestri)
        lacune_stato.update(gaps=gaps, order=order)
        if not gaps:
            t.messaggio = None
            if senza_accesso:
                return {"ok": False, "stato": stato(), "messaggio": rete.ACCEDI, "accedi": True}
            return {"ok": False, "stato": stato(),
                    "messaggio": "No strong gaps found in this repertoire." if mok
                    else "Masters lookup unavailable (no answer from Lichess)."}
    gaps, order = lacune_stato["gaps"], lacune_stato["order"]
    cur = order.get(id(t.gs.node), -1)
    nxt = next((g for g in gaps if order.get(id(g.node), -1) > cur), gaps[0])
    t.gs.goToNode(nxt.node)
    t.dopo_salto()
    top = nxt.report.gaps[0]
    altre = f" +{len(nxt.report.gaps) - 1} more" if len(nxt.report.gaps) > 1 else ""
    return {"ok": True, "stato": stato(),
            "messaggio": (f"Gap {gaps.index(nxt) + 1}/{len(gaps)} at {' '.join(nxt.path_san) or 'start'}: "
                          f"{top.san}  masters {int((top.masters_share or 0) * 100)}% "
                          f"({top.games_count}x in your games){altre}")}


# --------------------------------------------------------------------------- #
# the repertoire as a tree
# --------------------------------------------------------------------------- #
def albero():
    """The open game as a repertoire tree: the moves in a row until a branch,
    then one branch per move (the opponent's answers, or other moves of yours,
    which Study openings never asks). Each branch says its lines and, for a
    line, where it ends; the gaps found by X that still have no answer are on
    the move after which they are missing. The moves carry the ids of the move
    tokens, to go there with a click."""
    t.token()                                       # the ids of the moves, as in the move list
    ids = {id(n): k for k, n in enumerate(t.nodi)}
    colore = RG.detect_user_color(t.gs.pgn)
    tuo = chess.WHITE if colore is None else colore
    lacune_qui = {}
    for g in lacune_stato["gaps"] or []:
        if g.node is not None:
            presenti = {v.move.uci() for v in g.node.variations}
            mancanti = [{"san": r.san, "maestri": int(round((r.masters_share or 0) * 100)), "partite": r.games_count}
                        for r in g.report.gaps if r.uci not in presenti]
            if mancanti:
                lacune_qui[id(g.node)] = mancanti
    corrente = t.gs.node
    conti = {"linee": 0, "lacune": 0, "alternative": 0}

    def foglie(nodo):
        return 1 if not nodo.variations else sum(foglie(v) for v in nodo.variations)

    def ramo(nodo, numero, principale, percorso):
        """From `nodo` (a move) along the only continuation, until a branch or the end."""
        board = nodo.parent.board()
        mosse = []
        primo_tuo = board.turn == tuo
        while True:
            san = board.san(nodo.move)
            num = (f"{board.fullmove_number}." if board.turn == chess.WHITE
                   else f"{board.fullmove_number}..." if numero else "")
            voce = {"id": ids.get(id(nodo)), "testo": num + san, "tua": board.turn == tuo, "cur": nodo is corrente}
            percorso = percorso + [san]
            if id(nodo) in lacune_qui:
                voce["lacune"] = lacune_qui[id(nodo)]
                conti["lacune"] += len(voce["lacune"])
            mosse.append(voce)
            ultima = (f"{board.fullmove_number}." if board.turn == chess.WHITE
                      else f"{board.fullmove_number}...") + san
            board.push(nodo.move)
            numero = False
            if len(nodo.variations) != 1:
                break
            nodo = nodo.variations[0]
        out = {"mosse": mosse, "chiave": " ".join(percorso), "linee": foglie(nodo),
               "alternativa": primo_tuo and not principale}
        if out["alternativa"]:
            conti["alternative"] += 1
        if nodo.variations:
            out["figli"] = [ramo(v, True, k == 0, percorso) for k, v in enumerate(nodo.variations)]
        else:
            conti["linee"] += 1
            out["fine"] = f"ends after {ultima}"
        return out

    radice = t.gs.pgn
    rami = [ramo(v, True, k == 0, []) for k, v in enumerate(radice.variations)]
    return {"colore": None if colore is None else ("w" if colore else "b"), "rami": rami,
            "linee": conti["linee"], "lacune": conti["lacune"], "alternative": conti["alternative"],
            "cercate": lacune_stato["gaps"] is not None}


# --------------------------------------------------------------------------- #
# position setup (U) and save as tactic (K)
# --------------------------------------------------------------------------- #
def posiziona(fen):
    """Apply a position built in the editor, with the desktop's checks."""
    try:
        board = chess.Board(fen)
    except ValueError as e:
        return {"ok": False, "messaggio": f"FEN not valid ({e})"}
    ok, errore = position_setup._validate(board)
    if not ok:
        return {"ok": False, "messaggio": errore}
    g = chess.pgn.Game()
    g.headers["FEN"] = board.fen()
    g.headers["SetUp"] = "1"
    g.headers["Event"] = "Position setup"
    gs = GameState()
    gs.setPgn(g)
    _nuovo_albero(gs)
    _slega()
    return {"ok": True, "stato": stato()}


# The graphic editor (U), as position_setup.run: it starts from the current
# position with castling, en passant and clocks cleared; a palette piece or the
# eraser on a square; side to move, Clear, Initial, Paste FEN; Apply checks the
# position with position_setup._validate. The castling rights, which the
# desktop editor leaves to the FEN, can be set here (only the legal ones stay).
editor = {"board": None, "errore": ""}

PEZZI = {"p": chess.PAWN, "n": chess.KNIGHT, "b": chess.BISHOP, "r": chess.ROOK, "q": chess.QUEEN, "k": chess.KING}


def _editor_stato():
    b = editor["board"]
    return {"fen": b.fen(), "tratto": "w" if b.turn else "b", "errore": editor["errore"],
            "arrocchi": b.castling_xfen() if b.castling_rights else ""}


def editor_apri():
    try:
        b = t.gs.node.board().copy() if t.gs.node is not None else chess.Board()
    except Exception:
        b = chess.Board()
    b.castling_rights = 0
    b.ep_square = None
    b.halfmove_clock = 0
    b.fullmove_number = 1
    editor.update(board=b, errore="")
    return _editor_stato()


def editor_metti(casella, pezzo=None):
    """pezzo: 'wq', 'bk'... or None for the eraser."""
    b = editor["board"]
    sq = chess.parse_square(casella)
    if pezzo:
        b.set_piece_at(sq, chess.Piece(PEZZI[pezzo[1]], pezzo[0] == "w"))
    else:
        b.remove_piece_at(sq)
    b.castling_rights = b.clean_castling_rights()
    editor["errore"] = ""
    return _editor_stato()


def editor_tratto():
    editor["board"].turn = not editor["board"].turn
    return _editor_stato()


def editor_vuota():
    editor["board"].clear()
    return _editor_stato()


def editor_iniziale():
    b = chess.Board()
    b.castling_rights = 0
    editor.update(board=b, errore="")
    return _editor_stato()


def editor_fen(testo):
    try:
        editor["board"] = chess.Board((testo or "").strip())
        editor["errore"] = ""
    except ValueError as e:
        editor["errore"] = f"invalid FEN: {e}"
    return _editor_stato()


def editor_arrocchi(arrocchi):
    """arrocchi: 'KQkq' or a part of it; the ones the position does not allow drop."""
    b = editor["board"]
    b.set_castling_fen("".join(c for c in "KQkq" if c in (arrocchi or "")) or "-")
    b.castling_rights = b.clean_castling_rights()
    return _editor_stato()


def editor_applica():
    b = editor["board"]
    ok, errore = position_setup._validate(b)
    if not ok:
        editor["errore"] = errore
        return {"ok": False, "editor": _editor_stato()}
    return posiziona(b.fen())


def tattica(nome_base):
    """K: the position before the last move + that move, into a learning base
    (as add_to_base.addPositionToBaseMenu)."""
    gs = t.gs
    if gs.node is None or gs.node.parent is None:
        return {"ok": False, "messaggio": "Play the correct move first"}
    nome_base = (nome_base or "").strip()
    if not nome_base:
        return {"ok": False, "messaggio": "Choose or name a learning base"}
    board_before = gs.node.parent.board()
    corretta = gs.node.move.uci()
    lb = learningBases.get(nome_base)
    if lb is None:
        lb = LearningBase(movesToAnalyze=16, blunderValue=80, ponderTime=0.5, useBook=False)
        lb.setFileName(nome_base)
        learningBases[nome_base] = lb
    lb.updatePosition(corretta, corretta, gs.pgn or chess.pgn.Game(), board_before, severity=100)
    lb.save()
    archivio.salva()
    return {"ok": True, "messaggio": f"Saved in {nome_base}: {board_before.san(gs.node.move)}"}


def tattica_anteprima():
    gs = t.gs
    if gs.node is None or gs.node.parent is None:
        return None
    b = gs.node.parent.board()
    return {"fen": b.fen(), "san": b.san(gs.node.move), "uci": gs.node.move.uci()}


# --------------------------------------------------------------------------- #
# coach (C)
# --------------------------------------------------------------------------- #
async def coach(node=None):
    """The template coach on the move of `node` (the current one of the analysis
    board when not given: Play passes its own)."""
    node = t.gs.node if node is None else node
    if node is None or node.parent is None:
        return {"ok": False, "titolo": "Coach",
                "testo": "No move to review yet. Step forward to a move first."}
    board_before = node.parent.board()
    after = board_before.copy(stack=False)
    after.push(node.move)
    eng = motore_web.Registrato()
    await eng.prepara(board_before, multipv=2, time=0.5)
    await eng.prepara(after, multipv=1, time=0.5)
    facts = move_review.analyse_move(board_before, node.move, engine=eng, time=0.5)
    return {"ok": True, "titolo": f"Coach - {board_before.san(node.move)}",
            "testo": move_review.verbalize_template(facts)}


# --------------------------------------------------------------------------- #
# PGN files (O, S)
# --------------------------------------------------------------------------- #
def _percorso(cartella, nome):
    return os.path.join(archivio.RADICE, cartella, os.path.basename(nome) + ".pgn")


def partite(cartella, nome, da=0, quante=20):
    """A page of the games of a PGN file: number, White, Black, moves, result."""
    p = _percorso(cartella, nome)
    if not os.path.isfile(p):
        return {"totale": 0, "partite": []}
    offsets = pgngamelist._game_offsets(p)
    out = []
    with open(p, "rb") as raw:
        for i in range(da, min(da + quante, len(offsets))):
            raw.seek(offsets[i])
            fh = io.TextIOWrapper(io.BytesIO(raw.read((offsets[i + 1] if i + 1 < len(offsets) else os.path.getsize(p)) - offsets[i])),
                                  encoding="utf-8", errors="replace")
            g = chess.pgn.read_game(fh)
            if g is None:
                continue
            h = g.headers
            n = sum(1 for _ in g.mainline_moves())
            out.append({"i": i, "white": h.get("White", "?"), "black": h.get("Black", "?"),
                        "result": h.get("Result", "*"), "date": h.get("Date", ""), "event": h.get("Event", ""),
                        "mosse": (n + 1) // 2, "varianti": _con_varianti(g)})
    return {"totale": len(offsets), "partite": out}


def _con_varianti(g):
    """True when the game has a variation somewhere: it can be studied as an opening."""
    pila = [g]
    while pila:
        nodo = pila.pop()
        if len(nodo.variations) > 1:
            return True
        pila.extend(nodo.variations)
    return False


def apri(cartella, nome, indice):
    g = _nel_file(cartella, nome, indice)
    if g is None:
        return {"ok": False, "stato": stato()}
    gs = GameState()
    gs.setPgn(g)
    _nuovo_albero(gs)
    _lega(cartella, nome, indice)
    return {"ok": True, "stato": stato()}


def intestazioni():
    h = t.gs.getPgn().headers
    vuoto = lambda v: "" if v in ("?", "????.??.??", None) else v
    return {k: vuoto(h.get(k, "")) for k in ("White", "Black", "Event", "Site", "Result", "Date", "Round")}


def salva_pgn(cartella, nome, valori, sostituisci=True):
    """S: write the game into a PGN of the folder; replaces the loaded game when it
    comes from that same file, otherwise appends (pgngamelist fast path)."""
    nome = os.path.basename((nome or "").strip())
    if nome.lower().endswith(".pgn"):
        nome = nome[:-4]
    if not nome:
        return {"ok": False, "messaggio": "Give the file a name"}
    gs = t.gs
    header = []
    for k in ("White", "Black", "Event", "Site", "Result", "Date", "Round"):
        v = (valori or {}).get(k, "")
        if k == "Date" and not v:
            import datetime
            v = datetime.date.today().strftime("%Y.%m.%d")
        if k == "Round" and not v:
            v = "*"
        if v:
            header += [k, v]
            gs.pgn.headers[k] = v
    gs.setHeader(header)
    folder = os.path.join(archivio.RADICE, cartella)
    stesso = caricata["cartella"] == cartella and caricata["file"] == nome and caricata["indice"] is not None
    if stesso and sostituisci:
        indice = pgngamelist.replace_game(gs, caricata["indice"], nome, folder=folder)
        msg = f"Game #{indice + 1} replaced in {nome}.pgn"
    else:
        indice = pgngamelist.append_game(gs, nome, folder=folder)
        msg = f"Saved as game #{indice + 1} of {nome}.pgn"
    _lega(cartella, nome, indice)
    archivio.salva()
    return {"ok": True, "messaggio": msg, "stato": stato()}


def scelte_nag():
    return [{"nag": n, "label": label} for n, label in NAG_CHOICES]


AZIONI = {
    "stato": lambda: _ok(),
    "inizia": t.bersagli,
    "promozione": t.e_promozione,
    "gioca": lambda da, a, pezzo=None: _ok(t.gioca(da, a, pezzo) is not None),
    "vai": lambda i: (t.vai(i), _ok())[1],
    "inizio": lambda: (t.inizio(), _ok())[1],
    "fine": lambda: (t.fine(), _ok())[1],
    "indietro": lambda: (t.indietro(), _ok())[1],
    "avanti": lambda: (t.avanti(), _ok())[1],
    "seguente": lambda i: (t.seguente(i), _ok())[1],
    "gira": lambda: (t.gira(), _ok())[1],
    "blocca": blocca,
    "promuovi": lambda: (t.s.do("promote"), _ok())[1],
    "togli_variante": lambda: (t.s.do("delete"), _ok())[1],
    "togli_linea": lambda: (t.s.do("delete_line"), _ok())[1],
    "tronca": lambda: (t.s.do("truncate"), _ok())[1],
    "originale": originale,
    "gemella": gemella,
    "trova_fen": trova_fen,
    "commento": lambda testo: (t.gs.setMoveComment(testo), _ok())[1],
    "nag": lambda n: ((t.gs.setMoveNag(int(n)) if int(n) else t.gs.clearMoveNags()), _ok())[1],
    "carica_pgn": carica_pgn,
    "nuova": nuova,
    "linee_motore": linee_motore,
    "libro": libro,
    "indicizza": indicizza,
    "statistiche": statistiche,
    "db_lichess": db_lichess,
    "piani": piani,
    "frecce_piano": frecce_piano,
    "idee": idee,
    "salva_idee": salva_idee,
    "aggiorna_idee_da_maestri": aggiorna_idee_da_maestri,
    "lacune": lacune,
    "posiziona": posiziona,
    "editor_apri": editor_apri,
    "editor_metti": editor_metti,
    "editor_tratto": editor_tratto,
    "editor_vuota": editor_vuota,
    "editor_iniziale": editor_iniziale,
    "editor_fen": editor_fen,
    "editor_arrocchi": editor_arrocchi,
    "editor_applica": editor_applica,
    "tattica": tattica,
    "tattica_anteprima": tattica_anteprima,
    "coach": coach,
    "partite": partite,
    "apri": apri,
    "intestazioni": intestazioni,
    "salva_pgn": salva_pgn,
    "salva_auto": salva_auto,
    "albero": albero,
    "ricollega": ricollega,
    "scelte_nag": scelte_nag,
}
