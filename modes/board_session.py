"""Headless mode controller -- proof of concept (core + per-mode policy).

`BoardSession` is the shared board interaction + presentation state used by every
mode; the mode-specific rules (judging a move, the opponent's reply, hints, extra
commands, extra view fields, orientation) live in a small `ModePolicy`. It's
composition, so there is ONE core and a thin policy per mode -- not a whole
Session class per mode.

Nothing here imports pygame or draws: it is fully driven/queried by tests or a
CLI. The real game loop would only do:

    for ev in pygame.event.get():
        if ev.type == KEYDOWN:   session.do(KEYMAP.get(ev.key))
        elif click:              session.click(*BoardScreen.getRowColFromLocation(ev.pos))
    render(session.view_model())

Only that final `render` stays outside the tested surface. It depends solely on
GameState (logic) -- no class outside modes/ is modified.
"""
from dataclasses import dataclass
from typing import Optional, List, Tuple

import chess

from GameState import GameState, Move
import pgngamelist


@dataclass
class ViewModel:
    white_up: bool                       # orientation (False = White at the bottom)
    turn: str                            # 'w' / 'b'
    selected: Optional[Tuple[int, int]]  # highlighted square (row, col) or None
    move_targets: List[Tuple[int, int]]  # legal destinations of the selected piece
    book: List[str]                      # book moves (SAN) when the book panel is on
    notation: str                        # PGN text (whole game + variations)
    panels: dict                         # {'book':bool, 'pgn':bool, 'cpu':bool}
    message: Optional[str]
    is_end: bool
    game_over: bool
    extra: dict                          # mode-specific fields (from the policy)


# --------------------------------------------------------------------------- #
# Mode policies: the only thing that changes between modes.
# --------------------------------------------------------------------------- #
class ModePolicy:
    """Hooks a mode can override. Base = inert (the core does everything)."""
    name = "base"
    edits_game = False       # may the user change the game (symbols, comments, variations)?

    def on_start(self, s): ...                     # set up the initial position
    def reorient(self, s): ...                     # decide orientation after a move
    def after_user_move(self, s): ...              # judge / log the move just played
    def opponent_reply(self, s): return None       # chess.Move for the opponent, or None
    def handle_command(self, s, cmd): return False  # mode-specific cmd; True if handled
    def extra_view(self, s): return {}


class AnalysisPolicy(ModePolicy):
    """Free analysis / human play: no judging, optional side-to-move flipping."""
    name = "analysis"
    edits_game = True         # in free analysis only: not against the computer (is_analysis)

    def __init__(self):
        self.locked = True            # board orientation locked by default

    def reorient(self, s):
        # Auto-flip to the side to move only in free human play: locked analysis
        # and games against a CPU keep the board fixed.
        if not self.locked and not s.white_cpu and not s.black_cpu:
            s.white_up = (s.gs.board().turn == chess.BLACK)

    def handle_command(self, s, cmd):
        if cmd == "analyze":
            self.locked = not self.locked
            self.reorient(s)
        elif cmd == "flip":
            s.white_up = not s.white_up
        elif cmd == "truncate":
            if not s.gs.truncateAfterCurrent():
                s.message = "Nothing to truncate"
        elif cmd == "delete":
            if s.gs.deleteCurrentVariation():
                s.refresh()
            else:
                s.message = "No move to delete"
        elif cmd == "delete_line":
            if s.gs.deleteCurrentVariationLine():
                s.refresh()
            else:
                s.message = "Not in a variation"
        elif cmd == "promote":
            if s.gs.promoteCurrentVariation():
                s.refresh()
            else:
                s.message = "Already on the main line"
        else:
            return False
        return True

    def extra_view(self, s):
        return {"mode": self.name, "locked": self.locked}


class SolvePolicy(ModePolicy):
    """Find-the-right-move drill over [{'setup': [uci...], 'correct': uci}, ...].

    A wrong move is removed and retried; a correct one advances to the next
    problem. The board is fixed to the user's side (no flipping).
    """
    name = "solve"

    def __init__(self, problems, user_white=True):
        self.problems = list(problems)
        self.idx = 0
        self.attempts = 0
        self.solved = 0
        self.done = False
        self.user_white = user_white

    def _load(self, s):
        s.gs = GameState()
        for u in self.problems[self.idx]["setup"]:
            s.gs.makeChessMove(chess.Move.from_uci(u))
        s.refresh()
        s.white_up = not self.user_white

    def on_start(self, s):
        if self.problems:
            self._load(s)

    def reorient(self, s):
        s.white_up = not self.user_white            # fixed to the user's side

    def after_user_move(self, s):
        if not s.gs.moveLog:
            return
        played = s.gs.moveLog[-1].uci
        if played == self.problems[self.idx]["correct"]:
            self.solved += 1
            if self.idx + 1 < len(self.problems):
                self.idx += 1
                self._load(s)
                s.message = "Correct!"
            else:
                self.done = True
                s.message = "Done!"
        else:
            self.attempts += 1
            s.gs.deleteCurrentVariation()           # remove the wrong move, retry
            s.refresh()
            s.message = "Wrong move, try again"

    def handle_command(self, s, cmd):
        if cmd == "hint":
            board = s.gs.board()
            uci = self.problems[self.idx]["correct"]
            try:
                s.message = "Hint: " + board.san(chess.Move.from_uci(uci))
            except Exception:
                s.message = "Hint: " + uci
            return True
        return False

    def extra_view(self, s):
        return {"mode": self.name, "label": "Solve positions",
                "attempts": self.attempts, "solved": self.solved, "done": self.done}


class TacticsDrillPolicy(ModePolicy):
    """Find-the-move drill over a SINGLE position with a known correct move.

    Judge-only (apply-then-judge): the user's move is played, then judged -- the
    move is left on the board either way. The mode reads the verdict (`solved`,
    `last_wrong`, `attempts`) from `view_model().extra` and decides what to do:
    keep the correct move (show the continuation), or show the mistake then revert
    it when it chooses (so the mode keeps full control of the timing/UX). The
    board is fixed to the user's side; the multi-position scheduling and the
    learning-base stats stay in the mode.
    """
    name = "tactics"

    def __init__(self, correct_uci: Optional[str] = None, judge=None,
                 user_white: Optional[bool] = None):
        # `judge(session) -> bool` decides whether the move just played is correct.
        # Default: compare the played UCI to `correct_uci`. A mode injects its own
        # to keep its authority (e.g. one that also records learning-base stats);
        # it runs while the move is still on the board, before any revert.
        self.correct_uci = correct_uci
        self._judge = judge
        self.attempts = 0
        self.solved = False
        self.last_wrong = False
        self.user_white = user_white      # None -> fix to the side to move at start

    def on_start(self, s):
        if self.user_white is None:
            self.user_white = (s.gs.board().turn == chess.WHITE)

    def reorient(self, s):
        s.white_up = not self.user_white  # board fixed to the user's side

    def _is_correct(self, s) -> bool:
        if self._judge is not None:
            return self._judge(s)
        return s.gs.moveLog[-1].uci == self.correct_uci

    def after_user_move(self, s):
        if not s.gs.moveLog:
            return
        # Judge only -- do NOT revert here. The injected judge (if any) runs while
        # the move is still on the board, so it can record stats; the mode reverts
        # a wrong move when it wants (e.g. after showing it for a moment).
        if self._is_correct(s):
            self.solved = True
            self.last_wrong = False
            s.message = "Right"
        else:
            self.attempts += 1
            self.last_wrong = True
            s.message = "Not the right move"

    def extra_view(self, s):
        return {"mode": self.name, "correct": self.correct_uci, "attempts": self.attempts,
                "solved": self.solved, "wrong": self.last_wrong}


# --------------------------------------------------------------------------- #
# The shared core.
# --------------------------------------------------------------------------- #
class BoardSession:
    def __init__(self, policy: Optional[ModePolicy] = None,
                 gs: Optional[GameState] = None,
                 white_cpu: bool = False, black_cpu: bool = False):
        self.policy = policy or AnalysisPolicy()
        self.gs = gs or GameState()
        self.white_cpu = white_cpu
        self.black_cpu = black_cpu
        self.show_book = False
        self.show_pgn = False
        self.show_cpu = False
        self.show_dbstats = False
        self.white_up = False
        self.selected: Optional[Tuple[int, int]] = None
        self._clicks: List[Tuple[int, int]] = []
        self.validMoves = self.gs.stdValidMoves()
        self.message: Optional[str] = None
        self.guard_transpositions = False   # analysis sets this -> block growing duplicate positions
        self.running = True
        self.policy.on_start(self)
        self.mark_saved()
        self.forget_gaps()

    def refresh(self):
        self.validMoves = self.gs.stdValidMoves()

    def reorient(self):
        """Re-apply the policy's orientation rule (a no-op when the policy keeps
        the board fixed). The renderer reads `white_up` from the session."""
        self.policy.reorient(self)

    def new_game(self) -> GameState:
        """Reset to a fresh game from the initial position, keeping the same
        policy and orientation. Returns the new GameState so a caller that shares
        `gs` can rebind its own reference."""
        self.gs = GameState()
        self.refresh()
        self.reset_selection()
        self.mark_saved()                  # an empty new game has nothing to save
        self.forget_gaps()
        return self.gs

    # ---- the game on disk ----
    def _game_text(self) -> str:
        """The game as PGN text WITHOUT the headers: moves, variations, comments
        and symbols. The headers are left out on purpose: the exercises put in
        them labels that PGN refuses ("Your mistake"), and in analysis they only
        change in the save dialog, which saves at once."""
        import chess.pgn
        return self.gs.pgn.accept(chess.pgn.StringExporter(headers=False, variations=True, comments=True))

    def mark_saved(self):
        """The game as it is now counts as saved (after a save, a load, a new game)."""
        self._saved_pgn = self._game_text()

    def has_unsaved(self) -> bool:
        """True if the game changed since it was last saved, loaded or started."""
        return self._game_text() != self._saved_pgn

    def save(self, filename: str, folder: Optional[str] = None,
             gameid: Optional[int] = None) -> int:
        """Write the game into the PGN file `filename` (in `folder`, default pgn/):
        over game number `gameid`, or at the end when it is None. Returns the
        number the game has in the file; from now on there is nothing unsaved."""
        if gameid is None:
            gameid = pgngamelist.append_game(self.gs, filename, folder=folder)
        else:
            gameid = pgngamelist.replace_game(self.gs, gameid, filename, folder=folder)
        self.mark_saved()
        return gameid

    def load(self, games, index: int) -> bool:
        """Put game number `index` of the opened PGN file `games` (a PgnGameList)
        on the board, at its first move, with nothing unsaved. False if there is
        no such game."""
        if not games.load_game(self.gs, index):
            return False
        self.refresh()
        self.reset_selection()
        self.policy.reorient(self)
        self.mark_saved()
        self.forget_gaps()
        return True

    # ---- following another board (the watch) ----
    def follow(self, moves) -> int:
        """Play, in order, the moves read from another board (chess.Move). Each
        must be legal here: at the first that is not, ValueError, and the moves
        before it stay played. Returns how many were played."""
        played = 0
        try:
            for mv in moves:
                move = Move.fromChessMove(mv, self.gs)
                if move is None or not self.gs.board().is_legal(mv):
                    raise ValueError(f"move {mv} not applicable to the game")
                self.gs.makeMove(move)
                played += 1
        finally:
            if played:
                self.refresh()
                self.reset_selection()
        return played

    def rebuild(self, board: chess.Board) -> GameState:
        """A new game equal to `board`: it starts from the first position of
        `board` (the standard start, or the position where the other board was
        first read), which counts as saved, and replays its moves with follow().
        The moves are checked one by one: replaying them from the wrong start
        would put illegal moves in the game tree and break it later. Returns the
        new GameState (also when follow() stops with ValueError)."""
        root = board.root()
        self.new_game()
        if root.board_fen() != chess.Board().board_fen():
            self.gs.setFen(root.fen())
            self.refresh()
        self.mark_saved()
        self.follow(board.move_stack)
        return self.gs

    # ---- the computer's moves (play against the computer) ----
    @property
    def game_over(self) -> bool:
        return self.gs.checkMate() or self.gs.staleMate()

    def computer_to_move(self) -> bool:
        """True when the side to move is played by the computer and the game is on."""
        white = self.gs.board().turn == chess.WHITE
        return (self.white_cpu if white else self.black_cpu) and not self.game_over

    def computer_move(self, book, engine) -> Optional[chess.Move]:
        """Play the computer's move: the repertoire's first, when `book(board)`
        has one (a uci string, or None off the repertoire), otherwise
        `engine(board)` (a chess.Move, or None when it has none). Called by the
        mode after the user's move is on screen, so the engine thinks while the
        board already shows it. Returns the move played, or None."""
        if not self.computer_to_move():
            return None
        board = self.gs.board()
        uci = book(board)
        move = chess.Move.from_uci(uci) if uci is not None else engine(board)
        if move is None or not board.is_legal(move):
            return None
        self.gs.makeChessMove(move)
        self.refresh()
        self.reset_selection()
        return move

    # ---- repertoire gaps ----
    def forget_gaps(self):
        """Drop the last gap search (another game is on the board)."""
        self._gaps = None                  # None = not searched yet
        self._gap_order = {}
        self.gaps_masters_ok = True

    @property
    def gaps_searched(self) -> bool:
        return self._gaps is not None

    def scan_gaps(self, find) -> int:
        """Look for the repertoire gaps of the game on the board. `find` is the
        port that does the search: given the game tree it returns (gaps, order,
        masters_ok) as repertoire_gaps.find_gaps_in_game. Returns how many."""
        gaps, order, masters_ok = find(self.gs.pgn)
        self._gaps, self._gap_order = list(gaps), order
        self.gaps_masters_ok = masters_ok
        return len(self._gaps)

    def next_gap(self) -> Optional[str]:
        """Go to the first gap after the current position (back to the first at
        the end) and return the line that describes it; None when the search
        found none or was not done."""
        if not self._gaps:
            return None
        order = self._gap_order
        here = order.get(id(self.gs.node), -1)
        gap = next((g for g in self._gaps if order.get(id(g.node), -1) > here), self._gaps[0])
        self.gs.goToNode(gap.node)
        self._jumped()
        self.policy.reorient(self)
        top = gap.report.gaps[0]
        share = f"{int((top.masters_share or 0) * 100)}%"
        path = " ".join(gap.path_san) or "start"
        more = len(gap.report.gaps) - 1
        extra = f" +{more} more" if more else ""
        return (f"GAP {self._gaps.index(gap) + 1}/{len(self._gaps)} @ {path}: {top.san}  "
                f"masters {share} ({top.games_count}x){extra}   -   X next, Esc close")

    def reset_selection(self):
        self.selected = None
        self._clicks = []

    # ---- commands ----
    def _completed_move(self, ask_promotion):
        """Build the Move from the two recorded clicks, resolving a promotion via
        `ask_promotion` (auto-queen when headless). Not checked for legality nor
        applied -- shared by `click()` (which applies) and `pick()` (which doesn't).
        """
        move = Move(self._clicks[0], self._clicks[1], self.gs)
        (sr, sc), (er, ec) = self._clicks[0], self._clicks[1]
        if move.pieceMoved[1] == "P" and (er == 0 or er == 7):
            promotions = [m for m in self.validMoves
                          if m.startRow == sr and m.startCol == sc
                          and m.stopRow == er and m.stopCol == ec]
            if promotions:
                piece = ask_promotion(move.pieceMoved[0]) if ask_promotion else chess.QUEEN
                move = move.promoteToPiece(piece)
        return move

    def click(self, row: int, col: int, ask_promotion=None):
        """Board click: select a piece, complete a move, or deselect.

        Returns the Move that was just made, or None. `ask_promotion(color)` is
        called when a pawn reaches the last rank and must return the promotion
        piece; it defaults to auto-queen so the controller works headless.
        """
        self.message = None
        self.validMoves = self.gs.stdValidMoves()      # validate against the live position
        # same square, or a click outside the board (move-log panel) -> deselect
        if self.selected == (row, col) or col >= 8 or row >= 8:
            self.reset_selection()
            return None
        self.selected = (row, col)
        self._clicks.append((row, col))
        moved = None
        if len(self._clicks) == 2:
            move = self._completed_move(ask_promotion)
            if move in self.validMoves:
                # Analysis: don't grow a DUPLICATE (transposed) position -- its
                # continuations live on the canonical occurrence.
                if getattr(self, "guard_transpositions", False) and self.gs.is_frozen():
                    self.message = "Transposition (press J) - go to the original to continue"
                    self.reset_selection()
                    return None
                self.gs.makeMove(move)
                self.refresh()
                if getattr(self, "guard_transpositions", False) and self.gs.transpositions_of():
                    self.message = ("Transposition (press J) - also after "
                                    + self.gs.node_line_san(self.gs.canonical_node()))
                self.policy.after_user_move(self)
                self.policy.reorient(self)
                reply = self.policy.opponent_reply(self)
                if reply is not None:
                    self.gs.makeChessMove(reply)
                    self.refresh()
                    self.policy.reorient(self)
                moved = move
                self.reset_selection()
            else:
                self.selected = (row, col)             # invalid move: keep the last square selected
                self._clicks = [(row, col)]
        if len(self._clicks) == 1 and self.gs.colorAt(row, col) != self.gs.colorToMove():
            self.reset_selection()                     # empty/opponent square -> reject selection
        return moved

    def pick(self, row: int, col: int, ask_promotion=None):
        """Two-click move selection WITHOUT applying. Returns the legal candidate
        Move once a move is completed (selection then cleared), else None. Mirrors
        `click()`'s selection/promotion handling but never calls makeMove -- for
        modes that judge a move before deciding whether to play it (e.g. endgames:
        a wrong move is shown and discarded, never pushed). The mode does the
        makeMove itself once it accepts the candidate.
        """
        self.message = None
        self.validMoves = self.gs.stdValidMoves()
        if self.selected == (row, col) or col >= 8 or row >= 8:
            self.reset_selection()
            return None
        self.selected = (row, col)
        self._clicks.append((row, col))
        candidate = None
        if len(self._clicks) == 2:
            move = self._completed_move(ask_promotion)
            candidate = next((m for m in self.validMoves if m == move), None)
            if candidate is not None:
                self.reset_selection()                 # move chosen: the mode judges/applies it
            else:
                self.selected = (row, col)             # invalid move: keep the last square selected
                self._clicks = [(row, col)]
        if len(self._clicks) == 1 and self.gs.colorAt(row, col) != self.gs.colorToMove():
            self.reset_selection()                     # empty/opponent square -> reject selection
        return candidate

    # ---- jumps through the game ----
    def _jumped(self):
        """The board moved to another point of the game: fresh legal moves, no
        half-made selection."""
        self.refresh()
        self.reset_selection()

    def first(self):
        """To the start of the game."""
        self.gs.gotoFirstMove()
        self._jumped()

    def last(self):
        """To the end of the main line from here."""
        self.gs.goToLastMove()
        self._jumped()

    def _go_to(self, node, done: str, none: str) -> str:
        if node is None or node is self.gs.node:
            return none
        self.gs.goToNode(node)
        self._jumped()
        self.policy.reorient(self)
        return done

    def go_to_original(self) -> str:
        """To the first occurrence of this position (transpositions). Returns
        what happened, for the status line."""
        return self._go_to(self.gs.canonical_node(),
                           "Jumped to the original occurrence",
                           "No earlier occurrence of this position")

    def next_twin(self) -> str:
        """To the next occurrence of this position (its twins)."""
        return self._go_to(self.gs.next_transposition(),
                           "Moved to a twin (transposition)",
                           "No other occurrence of this position")

    def go_to_fen(self, fen: str) -> str:
        """To the position of `fen` in this game, if it is there."""
        node = self.gs.find_node_by_fen(fen) if fen else None
        if node is None:
            return "FEN not found in this game (copy a FEN first)"
        return self._go_to(node, "Jumped to the position from the FEN",
                           "Jumped to the position from the FEN")

    # ---- changing the game: symbols, comments, variations ----
    @property
    def is_analysis(self) -> bool:
        """Free analysis: nobody's side is played by the computer."""
        return not self.white_cpu and not self.black_cpu

    @property
    def edits_game(self) -> bool:
        return self.policy.edits_game and self.is_analysis

    _TREE_QUESTIONS = {"truncate": "Delete moves after here?",
                       "delete_line": "Delete this variation?",
                       "promote": None}          # only reorders the lines: nothing to confirm

    def can_edit(self, cmd: str) -> bool:
        """Is there something for `cmd` to do here? truncate: moves after this
        position; delete_line and promote: the current move is in a variation."""
        if not self.edits_game or self.gs.node is None or cmd not in self._TREE_QUESTIONS:
            return False
        if cmd == "truncate":
            return bool(self.gs.node.variations)
        return self.gs.isInVariation()

    def edit_tree(self, cmd: str, confirm=None) -> Optional[bool]:
        """Cut the moves after here (truncate), delete the variation of the
        current move (delete_line) or promote it (promote). `confirm(question)`
        is the port that asks before deleting; without it nothing is asked.
        Returns None when there is nothing to do here (nothing asked, the mode
        need not even repaint), False when the user said no, True when done."""
        if not self.can_edit(cmd):
            return None
        question = self._TREE_QUESTIONS[cmd]
        if question and confirm is not None and not confirm(question):
            return False
        self.do(cmd)
        return True

    def _note_target(self) -> bool:
        if not self.edits_game:
            return False
        if not self.gs.moveLog:
            self.message = "No move to annotate yet"
            return False
        return True

    def annotate(self, choose) -> bool:
        """Set the symbol (!, ?, +-, ...) of the move just played. `choose` is the
        port that asks which one: given the symbols already on the move it returns
        a NAG, 0 to remove them all, or None to cancel. True if the move changed."""
        if not self._note_target():
            return False
        nag = choose(set(self.gs.node.nags))
        if nag is None:
            return False
        return self.gs.clearMoveNags() if nag == 0 else self.gs.setMoveNag(nag)

    def comment(self, edit) -> bool:
        """Write the text comment of the move just played. `edit` is the port that
        gets the current text and returns the new one, or None to cancel; an empty
        text removes the comment. True if the move changed."""
        if not self._note_target():
            return False
        text = edit(self.gs.getMoveComment())
        if text is None:
            return False
        return self.gs.setMoveComment(text)

    def do(self, cmd: Optional[str]):
        if cmd == "undo":
            self.gs.undoMove(); self._jumped(); self.policy.reorient(self)
        elif cmd == "next":
            self.next_move()                     # main line (no picker)
        elif cmd == "first":
            self.first()
        elif cmd == "last":
            self.last()
        elif cmd in ("original", "twin"):
            # jumping between the occurrences of a position: free analysis only
            # (against the computer it would leave the game being played)
            if self.is_analysis:
                self.message = self.go_to_original() if cmd == "original" else self.next_twin()
        elif cmd == "book":
            self.show_book = not self.show_book
        elif cmd == "pgn":
            self.show_pgn = not self.show_pgn
        elif cmd == "dbstats":
            self.show_dbstats = not self.show_dbstats
        else:
            self.policy.handle_command(self, cmd)

    def apply(self, command, ask_promotion=None):
        """Execute one Command, whatever its source (a test, the keyboard or the
        mouse -- see modes/commands.py). Returns what the underlying action returns
        (the move for a click, otherwise None). This is the single input entry
        point; the renderer's single output is `view_model()`.
        """
        if command.kind == "click":
            return self.click(command.row, command.col, ask_promotion)
        if command.kind == "do":
            self.message = None          # a key dismisses the last status line
            self.do(command.name)
            return None
        if command.kind == "quit":
            self.running = False
            return None
        return None

    def next_move(self, pick_variation=None):
        """Advance to the next move. With several continuations,
        `pick_variation(moves, board) -> chosen move | None` is called to choose
        (defaults to the main line). Returns the move played, or None.
        """
        moves = self.gs.getNextMoves()
        if not moves:
            return None
        if len(moves) == 1:
            move = moves[0]
        elif pick_variation is None:
            move = moves[0]                      # headless default: main line
        else:
            move = pick_variation(moves, self.gs.node.board())
            if move is None:
                return None                      # cancelled
        self.gs.makeChessMove(move)
        self.refresh()
        self.policy.reorient(self)
        return move

    # ---- queries ----
    def book_view(self) -> List[str]:
        board = self.gs.board()
        try:
            entries = self.gs.getMovesFromBook()
        except Exception:
            return []
        out = []
        for e in entries:
            try:
                out.append(board.san(e.move))
            except Exception:
                out.append(e.move.uci())
        return out

    def move_targets(self) -> List[Tuple[int, int]]:
        """Where the selected piece can go, in the position on the board now
        (also after a move the session did not make, e.g. the computer's)."""
        if self.selected is None:
            return []
        self.refresh()
        sr, sc = self.selected
        return [(m.stopRow, m.stopCol) for m in self.validMoves
                if m.startRow == sr and m.startCol == sc]

    def view_model(self) -> ViewModel:
        board = self.gs.board()
        targets = self.move_targets()
        return ViewModel(
            white_up=self.white_up,
            turn=("w" if board.turn == chess.WHITE else "b"),
            selected=self.selected,
            move_targets=targets,
            book=self.book_view() if self.show_book else [],
            notation=self.gs.to_PgnString(),
            panels={"book": self.show_book, "pgn": self.show_pgn, "cpu": self.show_cpu, "dbstats": self.show_dbstats},
            message=self.message,
            is_end=self.gs.is_end(),
            game_over=self.gs.checkMate() or self.gs.staleMate(),
            extra=self.policy.extra_view(self),
        )
