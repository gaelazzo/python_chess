"""book_import.py -- study a book of your own: its diagrams become training positions.

Tools -> "Positions from a book". The user scans the pages of a chess book he
owns, or photographs them with the phone (turned, in perspective, the page
bending toward the spine: the diagrams are straightened), and puts the files in
book_scans/<book name>/ (the menu opens that folder). Then "Read the pages" goes through every diagram of every page:

1. the position read from the diagram (book_scan.py) is shown on the board, next
   to the picture of the diagram with its caption; squares read with little
   margin are marked in yellow, squares holding a piece the book has not shown
   yet in orange (the first diagram of a book: there the user places the pieces);
   the user corrects it with the piece palette (right click empties a square)
   and checks the side to move (guessed: the side in check, else the side the
   engine likes better);
2. on "Confirm" the trainer learns the print of the book from that diagram, so
   the next ones need fewer corrections, and the engine proposes the move; the
   user can play the book's move instead;
3. on "Save" the position goes into the learning base named as the book, to be
   studied with "Solve positions".

A diagram divided by a line across the board (two endings on one board, as
Keres prints them) gives two positions, done one after the other ("upper half",
"lower half"): each with only the pieces of its side of the line.

What was done is remembered in the book folder (book_state.json, with the
learned print in book_profile.json, and the shapes of the figurines of its text
in book_figurines.json): reading the pages again goes on from the first diagram
not done yet, so pages can be added a few at a time.

"Read the moves" reads instead the text of every page not read yet
(book_text.py): the moves printed there become games, with their variations,
appended to pgn/<book name>.pgn. Moves the reading left in doubt carry a
comment; the user opens the games with Load game and corrects them in the
analysis. The diagrams of the page help to choose where the text is unclear:
those the user confirmed with "Read the pages" (their positions are kept in
book_state.json), the others as read with the learned print. On a new book
they are read badly and help little: better to do the diagrams first. A
diagram without a caption is also a position the text can start from (a book
of endings: "1. Ta5!" under the diagram), and so is, on the next page, a
diagram its own page left without moves (kept in book_state.json, "left").

The pages are read in the order of the book, by the page number printed on
them (book_text.page_numbers; a double page has two), so photos named by the
phone, or a page photographed again later, still go in their place; a page
where no number is seen stays after the page before it in the order of the
file names. Moves that go on from where the page before stopped (or from any
position of its games) are added to the game already saved, rewritten in
place, instead of starting a new one; not across a missing page, which the
summary names. A page photographed twice is read once. The games name their
pages ("Pages" tag, comments "continues on page 42"). What each page wrote and
its number are kept in book_state.json ("pages", "numbers"), so this works
also across sessions.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
from dataclasses import dataclass
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import chess
import chess.engine
import chess.pgn
import pygame as p
import pygame_menu

import book_scan
import BoardScreen as BS
import game_loop_common as glc
from app_context import app
from LearningBase import LearningBase, learningBases


def _base_path() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BOOKS_FOLDER = os.path.join(_base_path(), "book_scans")
STATE_FILE = "book_state.json"
PROFILE_FILE = "book_profile.json"
FIGURINES_FILE = "book_figurines.json"
# What a book can be about, as the menu offers it: (shown, kept)
KINDS = [("Openings", "openings"), ("Endings", "endings"), ("Games", "games")]


def clean_name(name: str) -> str:
    """The book name as a folder and base name: no characters Windows refuses."""
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", name or "")
    return re.sub(r"\s+", " ", name).strip().rstrip(".")


def existing_books() -> List[str]:
    if not os.path.isdir(BOOKS_FOLDER):
        return []
    return sorted(d for d in os.listdir(BOOKS_FOLDER) if os.path.isdir(os.path.join(BOOKS_FOLDER, d)))


# ------------------------------------------------------------------- the book

@dataclass
class Diagram:
    """One diagram to do."""
    key: str            # file|page|diagram: how the state remembers it
    file: str
    page_index: int
    pages: int
    index: int
    count: int
    page: object        # PIL image of the page
    found: book_scan.Found   # where the diagram is on the page


class BookSession:
    """A book being imported: its folder, the learned print, what is done, the base."""

    def __init__(self, name: str, folder: Optional[str] = None):
        self.name = clean_name(name)
        if not self.name:
            raise ValueError("the book needs a name")
        self.folder = folder or os.path.join(BOOKS_FOLDER, self.name)
        os.makedirs(self.folder, exist_ok=True)
        self.profile = book_scan.BookProfile.load(os.path.join(self.folder, PROFILE_FILE))
        self.state: Dict[str, str] = {}
        self.boards: Dict[str, str] = {}     # diagram key -> FEN confirmed by the user
        # page whose moves were read -> {"games": indices in the book's PGN of the
        # games it wrote or went on with, "last": FEN after its last move read}
        self.pages: Dict[str, dict] = {}
        # page -> the page numbers printed on it, [first, last], or None if none seen
        self.numbers: Dict[str, Optional[List[int]]] = {}
        # page -> how much it is turned to stand upright (a book photographed sideways)
        self.turns: Dict[str, int] = {}
        # what the book is about, as the user said (KINDS): in a book of
        # openings the sections of one opening go into one game
        self.kind: Optional[str] = None
        path = os.path.join(self.folder, STATE_FILE)
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                saved = json.load(f)
            self.state = saved.get("diagrams", {})
            self.boards = saved.get("boards", {})
            self.pages = saved.get("pages", {})
            self.numbers = saved.get("numbers", {})
            self.turns = saved.get("turns", {})
            self.kind = saved.get("kind")
        self.saved = 0
        # the shapes of the book's figurines in its text, with their piece
        # (book_text: learned where the rules tell the piece)
        self.figurines: List[Tuple[object, str]] = []
        path = os.path.join(self.folder, FIGURINES_FILE)
        if os.path.exists(path):
            import numpy as np
            with open(path, encoding="utf-8") as f:
                for item in json.load(f).get("shapes", []):
                    shape = np.frombuffer(base64.b64decode(item["shape"]), dtype=np.uint8).astype(np.float32) / 255
                    self.figurines.append((shape, item["piece"]))

    def learn_figurines(self, shapes: Sequence[Tuple[object, str]]) -> None:
        """Adds the shapes of figurines a page told; of each piece the latest
        FIGURINES_KEPT are kept."""
        import numpy as np
        import book_text
        if not shapes:
            return
        kept: List[Tuple[object, str]] = []
        count: Dict[str, int] = {}
        for shape, piece in reversed(self.figurines + list(shapes)):
            count[piece] = count.get(piece, 0) + 1
            if count[piece] <= book_text.FIGURINES_KEPT:
                kept.append((shape, piece))
        self.figurines = kept[::-1]
        data = [{"piece": piece, "shape": base64.b64encode(
            np.round(np.asarray(shape) * 255).astype(np.uint8).tobytes()).decode("ascii")}
            for shape, piece in self.figurines]
        path = os.path.join(self.folder, FIGURINES_FILE)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"shapes": data}, f)
        os.replace(path + ".tmp", path)

    # ---- what to do
    def files(self) -> List[str]:
        return book_scan.page_files(self.folder)

    def pages_of(self, file: str) -> list:
        """The pages of a file, upright: a page photographed sideways is
        turned, as its text says (found once, then remembered)."""
        import book_text
        pages = book_scan.load_pages(os.path.join(self.folder, file))
        out = []
        for pi, page in enumerate(pages):
            key = f"{file}|{pi}"
            if key not in self.turns and book_text.available():
                self.turns[key] = book_text.turn_upright(page)
                self._write()
            angle = self.turns.get(key, 0)
            out.append(page.rotate(angle, expand=True) if angle else page)
        return out

    def pending(self) -> Iterator[Diagram]:
        """The diagrams not done yet, page after page."""
        for file in self.files():
            try:
                pages = self.pages_of(file)
            except Exception as ex:      # a file that is not a page: skip it, say why
                print(f"book_import: {file}: {ex}")
                continue
            for pi, page in enumerate(pages):
                found = book_scan.find_diagrams(page)
                for di, f in enumerate(found):
                    key = f"{file}|{pi}|{di}"
                    if key not in self.state:
                        yield Diagram(key, file, pi, len(pages), di, len(found), page, f)

    def mark(self, key: str, status: str) -> None:
        self.state[key] = status
        self._write()

    def confirmed(self, key: str, board: chess.Board) -> None:
        """The position of a diagram as the user confirmed it: reading the
        moves of its page starts from it and checks against it."""
        self.boards[key] = board.fen()
        self._write()

    def board_of(self, key: str, page, found: book_scan.Found) -> chess.Board:
        """The position of a diagram: the confirmed one, else as read."""
        if key in self.boards:
            return chess.Board(self.boards[key])
        return self.profile.read(book_scan.board_image(page, found)).board()

    def boards_of(self, key: str, page, found: book_scan.Found) -> List[chess.Board]:
        """The positions of a diagram: one, or the two of a divided diagram;
        the confirmed ones, else as read."""
        if key in self.boards:
            return [chess.Board(self.boards[key])]
        keys = [part_key(key, k) for k in (0, 1)]
        if all(k in self.boards for k in keys):
            return [chess.Board(self.boards[k]) for k in keys]
        img = book_scan.board_image(page, found)
        board = self.profile.read(img).board()
        halves = book_scan.parts(img, board)
        if halves is None:
            return [board]
        return [chess.Board(self.boards[k]) if k in self.boards else book_scan.only(board, squares)
                for k, squares in zip(keys, halves)]

    def set_kind(self, kind: Optional[str]) -> None:
        if kind != self.kind:
            self.kind = kind
            self._write()

    def number_found(self, key: str, number: Optional[Tuple[int, int]]) -> None:
        self.numbers[key] = list(number) if number else None
        self._write()

    def number_of(self, key: str) -> Optional[Tuple[int, int]]:
        n = self.numbers.get(key)
        return (n[0], n[1]) if n else None

    def page_read(self, key: str, games: List[int], last: Optional[chess.Board],
                  left: Sequence[chess.Board] = ()) -> None:
        """`left`: the diagrams of the page without moves on it (they may be
        on the next page)."""
        self.pages[key] = {"games": sorted(set(games)), "last": last.fen() if last is not None else None,
                           "left": [b.fen() for b in left]}
        self.mark(key, "read" if games else "no moves")

    def _write(self) -> None:
        path = os.path.join(self.folder, STATE_FILE)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"diagrams": self.state, "boards": self.boards, "pages": self.pages,
                       "numbers": self.numbers, "turns": self.turns, "kind": self.kind}, f, indent=1)
        os.replace(path + ".tmp", path)

    # ---- learning and saving
    def learn(self, board_img, board: chess.Board) -> None:
        self.profile.learn(board_img, board)
        self.profile.save(os.path.join(self.folder, PROFILE_FILE))

    def base(self) -> LearningBase:
        base = learningBases.get(self.name)
        if base is None:
            base = LearningBase(movesToAnalyze=16, blunderValue=80, ponderTime=0.5, useBook=False)
            base.setFileName(self.name)
            learningBases[self.name] = base
        return base

    def save_position(self, d: Diagram, board: chess.Board, move: chess.Move, key: Optional[str] = None) -> bool:
        """Into the book's learning base; False when the position is there already.
        `key`: the position's, when it is one of the two of a divided diagram."""
        game = chess.pgn.Game()
        game.headers["Event"] = self.name
        game.headers["White"] = self.name
        game.headers["Black"] = f"{d.file} #{d.index + 1}" if d.pages == 1 else \
            f"{d.file} p.{d.page_index + 1} #{d.index + 1}"
        if key and key != d.key:
            game.headers["Black"] += "abc"[int(key.rsplit("|", 1)[1]) - 1]
        base = self.base()
        added = base.addPosition(game, board, move.uci()) is not None
        base.save()
        if added:
            self.saved += 1
        return added


# ------------------------------------------------------------------- engine

def _engine():
    import UCIEngines
    UCIEngines.stop_analysis()
    if UCIEngines.engine is None:
        try:
            UCIEngines.engine_open()
        except Exception as ex:
            print("book_import: engine not available:", ex)
    return UCIEngines.engine


def _analyse(board: chess.Board, seconds: float) -> Optional[dict]:
    """The engine's analysis, keeping the window alive while it thinks."""
    engine = _engine()
    if engine is None or book_scan.problems(board):
        return None
    try:
        with engine.analysis(board, chess.engine.Limit(time=seconds)) as analysis:
            for _ in analysis:
                p.event.pump()
            return dict(analysis.info)
    except Exception as ex:
        print("book_import: analysis failed:", ex)
        return None


def _evaluate(board: chess.Board) -> Optional[int]:
    info = _analyse(board, 0.3)
    if not info or "score" not in info:
        return None
    return info["score"].relative.score(mate_score=100000)


def _score_text(info: dict) -> str:
    s = info["score"].white()
    if s.is_mate():
        return f"mate in {abs(s.mate())}"
    return f"{s.score() / 100:+.2f}"


# ------------------------------------------------------------------- the screen

_PALETTE = (chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING)
DOUBT_COLOUR = (255, 215, 0, 120)
UNKNOWN_COLOUR = (255, 120, 0, 150)
SELECT_COLOUR = (60, 160, 255, 120)
ENGINE_ARROW = (40, 110, 240, 215)
CHOSEN_ARROW = (30, 170, 60, 230)


def _image_key(piece: chess.Piece) -> str:
    return ("w" if piece.color == chess.WHITE else "b") + piece.symbol().upper()


def _draw_board(screen, board: chess.Board, marks: Dict[chess.Square, tuple]) -> None:
    sq_size, top = BS.SQ_SIZE, BS.BOARD_Y
    BS.drawBoard(screen)
    for sq, colour in marks.items():
        x = chess.square_file(sq) * sq_size
        y = top + (7 - chess.square_rank(sq)) * sq_size
        BS.draw_rect_alpha(screen, colour, (x, y, sq_size, sq_size))
    for sq, piece in board.piece_map().items():
        img = BS.IMAGES.get(_image_key(piece))
        if img is not None:
            screen.blit(img, p.Rect(chess.square_file(sq) * sq_size, top + (7 - chess.square_rank(sq)) * sq_size,
                                    sq_size, sq_size))


def _square_at(pos) -> Optional[chess.Square]:
    sq_size, top = BS.SQ_SIZE, BS.BOARD_Y
    col, row = int(pos[0] // sq_size), int((pos[1] - top) // sq_size)
    if pos[1] < top or not (0 <= col < 8 and 0 <= row < 8):
        return None
    return chess.square(col, 7 - row)


def _diagram_picture(d: Diagram, width: int, height: int) -> p.Surface:
    """The diagram with a margin above (number, players) and below (the caption)."""
    x0, y0, x1, y1 = d.found.box
    side = x1 - x0
    w, h = d.page.size
    box = (max(0, int(x0 - side * 0.05)), max(0, int(y0 - side * 0.12)),
           min(w, int(x1 + side * 0.05)), min(h, int(y1 + side * 0.14)))
    img = d.page.convert("RGB").crop(box)
    scale = min(width / img.width, height / img.height)
    img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))))
    return p.image.fromstring(img.tobytes(), img.size, "RGB")


class _Screen:
    """Layout and drawing of the import screen."""

    def __init__(self):
        self.font = p.font.SysFont("Arial", 15)
        self.bold = p.font.SysFont("Arial", 15, bold=True)
        self.right_x = int(8 * BS.SQ_SIZE) + 12
        self.right_w = app.screen.get_width() - self.right_x - 12
        self.pic_h = int(BS.CPU_Y - BS.BOARD_Y) - 150
        cell = 44
        y = int(BS.CPU_Y) + 8
        self.cells: List[Tuple[p.Rect, object]] = []
        x = 8
        for colour in (chess.WHITE, chess.BLACK):
            for piece in _PALETTE:
                self.cells.append((p.Rect(x, y, cell, cell), (colour, piece)))
                x += cell + 2
            x += 10
        self.cells.append((p.Rect(x, y, cell + 16, cell), "erase"))
        self.button_y = y + cell + 10

    def buttons(self, labels: List[str]) -> List[Tuple[p.Rect, str]]:
        out, x = [], 8
        for label in labels:
            w = max(80, self.bold.size(label)[0] + 20)
            out.append((p.Rect(x, self.button_y, w, 30), label))
            x += w + 6
        return out

    def draw(self, board, marks, picture, lines, buttons, armed, arrows=(), error=""):
        screen = app.screen
        app.main_background()
        _draw_board(screen, board, marks)
        for frm, to, colour in arrows:
            BS.drawArrow(screen, frm, to, colour)
        screen.blit(picture, (self.right_x + (self.right_w - picture.get_width()) // 2, int(BS.BOARD_Y) + 6))
        y = int(BS.BOARD_Y) + 12 + picture.get_height()
        for text in lines:
            for part in self._wrap(text, self.right_w):
                screen.blit(self.font.render(part, True, p.Color("black")), (self.right_x, y))
                y += 19
        if error:
            for part in self._wrap(error, self.right_w):
                screen.blit(self.bold.render(part, True, p.Color("firebrick")), (self.right_x, y + 4))
                y += 19
        if armed is not False:      # the palette only while editing
            for rect, item in self.cells:
                p.draw.rect(screen, p.Color("gold") if item == armed else p.Color("darkgray"), rect)
                p.draw.rect(screen, p.Color("black"), rect, 1)
                if item == "erase":
                    t = self.bold.render("Erase", True, p.Color("black"))
                    screen.blit(t, t.get_rect(center=rect.center))
                else:
                    img = BS.IMAGES.get(_image_key(chess.Piece(item[1], item[0])))
                    if img is not None:
                        s = p.transform.smoothscale(img, (rect.width - 4, rect.height - 4))
                        screen.blit(s, s.get_rect(center=rect.center))
        for rect, label in buttons:
            p.draw.rect(screen, p.Color("lightsteelblue"), rect, border_radius=4)
            p.draw.rect(screen, p.Color("black"), rect, 1, border_radius=4)
            t = self.bold.render(label, True, p.Color("black"))
            screen.blit(t, t.get_rect(center=rect.center))
        BS.update()

    def _wrap(self, text: str, width: int) -> List[str]:
        out, line = [], ""
        for word in text.split():
            trial = (line + " " + word).strip()
            if self.font.size(trial)[0] > width and line:
                out.append(line)
                line = word
            else:
                line = trial
        if line:
            out.append(line)
        return out


def _message(text: str, seconds: float = 2.0) -> None:
    app.main_background()
    BS.drawEndGameText(app.screen, None, text)
    BS.update()
    p.time.delay(int(seconds * 1000))


def _clicked(buttons, pos) -> Optional[str]:
    for rect, label in buttons:
        if rect.collidepoint(pos):
            return label
    return None


def run(name: str, seconds: float = 5.0) -> None:
    """Goes through the diagrams of the book not done yet (see the module doc)."""
    try:
        session = BookSession(name)
    except ValueError as ex:
        _message(str(ex))
        return
    if not session.files():
        _message("No pages yet: put the scans in the book folder")
        return
    previous_orientation = BS.whiteUp
    BS.setWhiteUp(app.screen, False)
    ui = _Screen()
    stopped = False
    try:
        for d in session.pending():
            outcome = _one_diagram(session, d, ui, seconds)
            if outcome in ("stop", "quit"):
                stopped = True
                if outcome == "quit":
                    p.event.post(p.event.Event(p.QUIT))
                break
    finally:
        BS.setWhiteUp(app.screen, previous_orientation)
    done = f"{session.saved} position(s) saved in the learning base '{session.name}'"
    _message(done if stopped else "All the diagrams are done. " + done, 3)


def _one_diagram(session: BookSession, d: Diagram, ui: _Screen, seconds: float) -> str:
    """Edit, confirm and save one diagram, or the two positions of a divided
    one, one after the other. Returns 'saved', 'skipped', 'stop' or 'quit'."""
    board_img = book_scan.board_image(d.page, d.found)
    reading = session.profile.read(board_img)
    picture = _diagram_picture(d, ui.right_w, ui.pic_h)
    where = (f"{session.name} - {d.file}" + (f", page {d.page_index + 1}/{d.pages}" if d.pages > 1 else "")
             + f", diagram {d.index + 1} of {d.count}")
    halves = book_scan.parts(board_img, reading.board())
    if halves is None:
        return _one_position(session, d, d.key, None, board_img, reading, picture, where, seconds, ui)
    names = _part_names(halves)
    outcome = "skipped"
    for k, squares in enumerate(halves):
        key = part_key(d.key, k)
        if key in session.state:
            continue
        outcome = _one_position(session, d, key, squares, board_img, reading, picture,
                                f"{where}, {names[k]}", seconds, ui)
        if outcome in ("stop", "quit"):
            return outcome
    session.mark(d.key, "parts")
    return outcome


def part_key(key: str, k: int) -> str:
    """How the state remembers the k-th position (0 or 1) of a divided diagram."""
    return f"{key}|{k + 1}"


def _part_names(halves) -> Tuple[str, str]:
    upper, _ = halves
    if chess.A8 in upper and chess.H8 in upper:
        return "upper half", "lower half"
    return "left half", "right half"


def _one_position(session: BookSession, d: Diagram, key: str, squares, board_img, reading,
                  picture, where: str, seconds: float, ui: _Screen) -> str:
    """Edit, confirm and save one position: a whole diagram, or the `squares`
    of a divided one. Returns 'saved', 'skipped', 'stop' or 'quit'."""
    board = reading.board()
    marks: Dict[chess.Square, tuple] = {sq: DOUBT_COLOUR for sq in reading.doubtful}
    marks.update({sq: UNKNOWN_COLOUR for sq in reading.occupied_unknown})
    if squares is not None:
        board = book_scan.only(board, squares)
        marks = {sq: c for sq, c in marks.items() if sq in squares}
    # The side to move is guessed once, on the position as read: when the reading
    # is not a real position yet (the first diagram of a book), the user sets it.
    guessed = False
    if not book_scan.problems(board):
        ui.draw(board, marks, picture, [where, "Reading the diagram..."], [], None)
        board.turn = book_scan.guess_turn(board, _evaluate)
        guessed = True
    armed = None
    error = ""

    while True:                                   # ---------------- the position
        side = "White" if board.turn == chess.WHITE else "Black"
        buttons = ui.buttons([f"To move: {side}", "Clear", "Confirm", "Skip", "Stop"])
        lines = [where,
                 "Check the position against the picture. Yellow: read with little margin. "
                 "Orange: a piece the book has not shown yet. Pick a piece below and click a "
                 "square; right click empties it.",
                 f"Side to move: {side}" + (" (a guess: check the caption)." if guessed else
                                            " (set it from the caption).")]
        ui.draw(board, marks, picture, lines, buttons, armed, error=error)
        app.clock.tick(30)
        for e in p.event.get():
            if e.type == p.QUIT:
                return "quit"
            if e.type == p.KEYDOWN and e.key == p.K_ESCAPE:
                return "stop"
            if e.type != p.MOUSEBUTTONDOWN:
                continue
            label = _clicked(buttons, e.pos)
            if label:
                error = ""
                if label.startswith("To move"):
                    board.turn = not board.turn
                elif label == "Clear":
                    board.clear()
                    marks.clear()
                elif label == "Skip":
                    session.mark(key, "skipped")
                    return "skipped"
                elif label == "Stop":
                    return "stop"
                elif label == "Confirm":
                    trouble = book_scan.problems(board)
                    if trouble:
                        error = "Not a real position: " + "; ".join(trouble)
                        continue
                    session.learn(board_img, board, squares)
                    session.confirmed(key, board)
                    result = _choose_move(session, d, key, ui, board, picture, where, seconds)
                    if result != "edit":
                        return result
                continue
            hit = next((item for rect, item in ui.cells if rect.collidepoint(e.pos)), None)
            if hit is not None:
                armed = hit
                continue
            sq = _square_at(e.pos)
            if sq is None:
                continue
            marks.pop(sq, None)
            if e.button == 3 or armed == "erase":
                board.remove_piece_at(sq)
            elif e.button == 1 and isinstance(armed, tuple):
                board.set_piece_at(sq, chess.Piece(armed[1], armed[0]))


def _choose_move(session, d, key, ui, board, picture, where, seconds) -> str:
    """The engine proposes, the user may play the book's move. Returns
    'saved', 'skipped', 'stop', 'quit' or 'edit' (back to the position)."""
    ui.draw(board, {}, picture, [where, f"The engine is thinking ({seconds:.0f} s)..."], [], False)
    info = _analyse(board, seconds)
    engine_move = info["pv"][0] if info and info.get("pv") else None
    if info and info.get("pv"):
        line = board.variation_san(info["pv"][:8])
        engine_text = f"Engine: {line}  ({_score_text(info)})"
    else:
        engine_text = "The engine gave no move: play the move yourself."
    chosen = engine_move
    selected: Optional[chess.Square] = None
    error = ""
    while True:
        buttons = ui.buttons(["Save", "Edit position", "Skip", "Stop"])
        arrows = []
        if engine_move is not None:
            arrows.append((engine_move.from_square, engine_move.to_square, ENGINE_ARROW))
        if chosen is not None and chosen != engine_move:
            arrows.append((chosen.from_square, chosen.to_square, CHOSEN_ARROW))
        chosen_text = (f"Move to learn: {board.san(chosen)}" + (" (the engine's)" if chosen == engine_move else
                                                                  " (yours)")) if chosen else "Move to learn: none yet"
        lines = [where, engine_text,
                 "To learn the book's move instead, play it on the board (click the piece, then the square).",
                 chosen_text]
        marks = {selected: SELECT_COLOUR} if selected is not None else {}
        ui.draw(board, marks, picture, lines, buttons, False, arrows, error)
        app.clock.tick(30)
        for e in p.event.get():
            if e.type == p.QUIT:
                return "quit"
            if e.type == p.KEYDOWN and e.key == p.K_ESCAPE:
                return "stop"
            if e.type != p.MOUSEBUTTONDOWN:
                continue
            label = _clicked(buttons, e.pos)
            if label:
                error = ""
                if label == "Save":
                    if chosen is None:
                        error = "Play the move to learn first"
                        continue
                    if not session.save_position(d, board, chosen, key):
                        _message("This position is already in the base", 1.5)
                    session.mark(key, "saved")
                    return "saved"
                if label == "Edit position":
                    return "edit"
                if label == "Skip":
                    session.mark(key, "skipped")
                    return "skipped"
                if label == "Stop":
                    return "stop"
                continue
            sq = _square_at(e.pos)
            if sq is None:
                continue
            piece = board.piece_at(sq)
            if selected is None or (piece is not None and piece.color == board.turn):
                selected = sq if piece is not None and piece.color == board.turn else None
                continue
            moves = [m for m in board.legal_moves if m.from_square == selected and m.to_square == sq]
            selected = None
            if not moves:
                error = "Not a legal move"
                continue
            if len(moves) > 1:              # a promotion: which piece
                pick = BS.choosePromotion(app.screen, "w" if board.turn == chess.WHITE else "b")
                if pick is None:
                    continue
                kind = chess.Piece.from_symbol(pick[1]).piece_type
                moves = [m for m in moves if m.promotion == kind] or moves[:1]
            chosen = moves[0]


# ------------------------------------------------------------------- the moves

def moves_key(file: str, page_index: int) -> str:
    """How the state remembers a page whose moves were read."""
    return f"moves|{file}|{page_index}"


class _GameText:
    """What pgngamelist.append_game needs of a game: its PGN."""

    def __init__(self, game: chess.pgn.Game):
        self.game = game

    def getPgn(self) -> chess.pgn.Game:
        return self.game


def _progress(lines: List[str]) -> None:
    app.main_background()
    BS.drawEndGameText(app.screen, None, "  ".join(lines))
    BS.update()
    p.event.pump()


def run_moves(name: str, kind: Optional[str] = None) -> None:
    """Reads the moves printed on the pages not read yet and appends them, as
    games with their variations, to the PGN named as the book (see book_text).
    `kind`: what the book is about (KINDS), kept with it: in a book of openings
    a section from 1. e4 again goes into the game of the opening being read
    (the game the page before stopped in), when it is the same opening
    (_joins); a game from a diagram (an ending) is always a game of its own."""
    import book_text
    import pgngamelist
    if not book_text.available():
        _message("The text reader is not installed (pip install rapidocr onnxruntime)", 4)
        return
    try:
        session = BookSession(name)
    except ValueError as ex:
        _message(str(ex))
        return
    if not session.files():
        _message("No pages yet: put the scans in the book folder")
        return
    if kind:
        session.set_kind(kind)
    games = moves = doubtful = pages = continued = sections = 0
    stopped = False

    def tick():
        for e in p.event.get():
            if e.type == p.QUIT or (e.type == p.KEYDOWN and e.key == p.K_ESCAPE):
                raise _Stopped(e.type == p.QUIT)

    # 1. the page number printed on every page not read yet (its text is kept
    #    for step 2): the pages go in the order of the book
    found: List[BookPage] = []
    lines_of: Dict[str, list] = {}
    try:
        for file in session.files():
            try:
                book_pages = session.pages_of(file)
            except Exception as ex:
                print(f"book_import: {file}: {ex}")
                continue
            for pi, page in enumerate(book_pages):
                key = moves_key(file, pi)
                if key not in session.state and key not in session.numbers:
                    tick()
                    _progress([f"Looking for the page number: {_file_label(file, pi, len(book_pages))}"])
                    lines = book_text.read_lines(page, [f.box for f in book_scan.find_diagrams(page)])
                    lines_of[key] = lines
                    session.number_found(key, book_text.page_numbers(lines, page.size))
                found.append(BookPage(key, file, pi, len(book_pages), session.number_of(key), len(found)))
    except _Stopped as s:
        if s.quit:
            p.event.post(p.event.Event(p.QUIT))
        _message("Stopped.", 2)
        return
    sequence, twice, missing = book_order(found, set(session.state))

    # 2. the moves, page after page
    loaded: Tuple[Optional[str], list] = (None, [])
    previous: Optional[BookPage] = None
    for bp in sequence:
        before_page, previous = previous, bp
        if bp.key in session.state:
            continue
        if loaded[0] != bp.file:
            loaded = (bp.file, session.pages_of(bp.file))
        page = loaded[1][bp.index]
        # a page missing in between: what follows does not go on from before it
        before_key = None if bp.key in missing or before_page is None else before_page.key
        saved, refs, before, links = _page_before(session, before_key)
        carried = _left_before(session, before_key)
        where = bp.label()
        _progress([f"Reading the moves: {where}"])
        # a divided diagram gives two positions, both where the diagram is
        diagrams = [(f.box, board) for di, f in enumerate(book_scan.find_diagrams(page))
                    for board in session.boards_of(f"{bp.file}|{bp.index}|{di}", page, f)]
        headers = {"Event": session.name, "Site": bp.site(), "White": "?", "Black": "?"}
        if bp.number:
            headers["Pages"] = _pages_tag(None, bp.number)
        try:
            result = book_text.read_page_moves(page, diagrams, headers, tick, before, where,
                                               lines_of.get(bp.key), carried, links, session.figurines)
        except _Stopped as s:
            stopped = True
            if s.quit:
                p.event.post(p.event.Event(p.QUIT))
            break
        written: List[int] = []
        # the games of the page before that go on here: rewritten in place
        for index, root in result.continued:
            game_index, node = refs[index]
            book_text.extend(node, root, f"continues on {where}")
            written.append(game_index)
        continued += len(set(written))
        # a book of openings: a section of the opening being read (the game the
        # page before stopped in, or the last one begun here) goes into its game
        openings = session.kind == "openings"
        current = saved.get(refs[0][0]) if openings and refs else None
        index_of = {id(g): i for i, g in saved.items()}
        fresh: List[chess.pgn.Game] = []
        for game in result.games:
            if current is not None and _joins(current, game):
                _merge_game(current, game, f"from {where}")
                sections += 1
                if id(current) in index_of:
                    written.append(index_of[id(current)])
                continue
            fresh.append(game)
            if openings and game.board().fen() == chess.STARTING_FEN:
                current = game
        for game_index in sorted(set(written)):
            game = saved[game_index]
            if bp.number and "Pages" in game.headers:      # begun on a page without a number: unknown
                game.headers["Pages"] = _pages_tag(game.headers["Pages"], bp.number)
            pgngamelist.replace_game(_GameText(game), game_index, session.name)
        for k, game in enumerate(fresh):
            if len(fresh) > 1:
                game.headers["Round"] = str(k + 1)
            written.append(pgngamelist.append_game(_GameText(game), session.name))
        games += len(fresh)
        moves += result.moves
        doubtful += result.doubtful
        pages += 1
        session.learn_figurines(result.figurines)
        session.page_read(bp.key, written, result.last, [diagrams[k][1] for k in result.left])
    done = (f"{pages} page(s) read: {games} game(s)"
            + (f", {continued} going on from the page before" if continued else "")
            + (f", {sections} section(s) added to the game of their opening" if sections else "")
            + f", {moves} move(s), {doubtful} to check (marked in the comments). "
            f"Open them with Load game, file '{session.name}'.")
    gaps = sorted({n for numbers in missing.values() for n in numbers})
    if gaps:
        done += " Missing page(s): " + _ranges(gaps) + "."
    for bp, kept in twice:
        done += f" Page {bp.number[0]} photographed twice: {bp.file} not read ({kept.file} is used)."
    _message(("Stopped. " if stopped else "") + done, 5 + 2 * bool(gaps or twice))


@dataclass
class BookPage:
    """A page of the book as the files give it."""
    key: str
    file: str
    index: int                  # page in the file (a PDF has many)
    count: int                  # pages in the file
    number: Optional[Tuple[int, int]]   # printed on it: (first, last), last > first for a double page
    order: int                  # place in the order of the file names

    def label(self) -> str:
        if self.number:
            a, b = self.number
            return f"page {a}" if a == b else f"pages {a}-{b}"
        return _file_label(self.file, self.index, self.count)

    def site(self) -> str:
        """The page and the photo it is on, to find both."""
        return f"{self.label()} ({self.file})" if self.number else self.label()


def _file_label(file: str, index: int, count: int) -> str:
    return file + (f", page {index + 1}/{count}" if count > 1 else "")


def book_order(pages: List[BookPage], read: set):
    """The pages in the order of the book: by the number printed on them; a
    page without one stays after the page that comes before it in the order of
    the file names. A page photographed twice is read once: the photo already
    read, else the later one (a photo taken again). Returns (the sequence, [(a
    page left out, the one used)], {key: the page numbers missing just before
    it})."""
    by_number: Dict[int, List[BookPage]] = {}
    for bp in pages:
        if bp.number:
            by_number.setdefault(bp.number[0], []).append(bp)
    twice = []
    for same in by_number.values():
        if len(same) > 1:
            kept = next((x for x in same if x.key in read), max(same, key=lambda x: x.order))
            twice += [(x, kept) for x in same if x is not kept]
    left_out = {id(x) for x, _ in twice}
    place, last = {}, 0.0
    for bp in sorted(pages, key=lambda x: x.order):
        if bp.number:
            last = float(bp.number[0])
            place[id(bp)] = last
        else:
            place[id(bp)] = last + 0.5
    sequence = sorted((x for x in pages if id(x) not in left_out), key=lambda x: (place[id(x)], x.order))
    missing: Dict[str, List[int]] = {}
    for a, b in zip(sequence, sequence[1:]):
        if a.number and b.number and b.number[0] > a.number[1] + 1:
            missing[b.key] = list(range(a.number[1] + 1, b.number[0]))
    return sequence, twice, missing


def _pages_tag(old: Optional[str], number: Tuple[int, int]) -> str:
    """The pages a game is on, "41" or "41-43", stretched to the page `number`."""
    first, last = number
    if old:
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", old.strip())
        if m:
            first = min(first, int(m.group(1)))
            last = max(last, int(m.group(2) or m.group(1)))
    return str(first) if first == last else f"{first}-{last}"


def _ranges(numbers: List[int]) -> str:
    """[42, 43, 44, 50] -> "42-44, 50"."""
    out, start = [], None
    for k, n in enumerate(numbers):
        if start is None:
            start = n
        if k + 1 == len(numbers) or numbers[k + 1] != n + 1:
            out.append(str(start) if start == n else f"{start}-{n}")
            start = None
    return ", ".join(out)


def _page_before(session: BookSession, key: Optional[str]):
    """The games the page before wrote or went on with, as saved in the book's
    PGN: (index -> game, the positions of those games as (index, node), the
    same positions as boards, where the page stopped first; for each, the
    index of the position before it in its game, whether it is on the main
    line and whether moves follow it). Nothing when the page before was not read or its games are no
    longer there."""
    import pgngamelist
    info = session.pages.get(key) if key else None
    if not info:
        return {}, [], [], []
    saved: Dict[int, chess.pgn.Game] = {}
    refs: List[Tuple[int, chess.pgn.GameNode]] = []
    seen = set()
    for index in info.get("games", []):
        game = pgngamelist.game_at(index, session.name)
        if game is None or game.headers.get("Event") != session.name:
            continue                    # the file was changed by hand: start afresh
        saved[index] = game
        stack = [game]
        while stack:
            node = stack.pop()
            b = node.board()
            k = (b.board_fen(), b.turn)
            if k not in seen:
                seen.add(k)
                refs.append((index, node))
            stack.extend(reversed(node.variations))
    last = info.get("last")
    if last:
        target = chess.Board(last)
        refs.sort(key=lambda r: (r[1].board().board_fen(), r[1].board().turn) != (target.board_fen(), target.turn))
    place = {_position(node): k for k, (_, node) in enumerate(refs)}
    links = [(place.get(_position(node.parent)) if node.parent is not None else None, node.is_mainline(),
              bool(node.variations)) for _, node in refs]
    return saved, refs, [node.board() for _, node in refs], links


def _joins(opening: chess.pgn.Game, game: chess.pgn.Game) -> bool:
    """A section from 1. e4 again (`game`) is of the opening of `opening` when
    its main line passes where that opening begins (opening_names.anchor: the
    Ruy Lopez at 3. Bb5, whatever comes after), or stays within moves the
    opening's game has already (the same moves read again)."""
    import opening_names
    if game.board().fen() != chess.STARTING_FEN:
        return False
    start = opening_names.anchor(opening)
    if start is None:
        return False
    line = [opening_names.key(n.board()) for n in game.mainline()]
    if start in line:
        return True
    there = set()
    stack: List[chess.pgn.GameNode] = [opening]
    while stack:
        node = stack.pop()
        there.add(opening_names.key(node.board()))
        stack.extend(node.variations)
    return all(k in there for k in line)


def _merge_game(into: chess.pgn.GameNode, other: chess.pgn.GameNode, note: Optional[str] = None) -> None:
    """The moves of `other` added to `into`, as variations where they are new;
    `note` goes on the first new move of each line ("from page 60")."""
    for v in other.variations:
        if into.has_variation(v.move):
            child = into.variation(v.move)
            if v.comment and v.comment not in child.comment:
                child.comment = "; ".join(c for c in (child.comment, v.comment) if c)
            _merge_game(child, v, note)
        else:
            child = into.add_variation(v.move, comment="; ".join(c for c in (note, v.comment) if c),
                                       nags=v.nags)
            _merge_game(child, v)


def _position(node: chess.pgn.GameNode) -> Tuple[str, bool]:
    b = node.board()
    return b.board_fen(), b.turn


def _left_before(session: BookSession, key: Optional[str]) -> List[chess.Board]:
    """The diagrams the page before left without moves: the text of this page
    may start from them (Keres: the lower half of a divided diagram, explained
    on the next page)."""
    info = session.pages.get(key) if key else None
    return [chess.Board(fen) for fen in (info or {}).get("left", [])]


class _Stopped(Exception):
    def __init__(self, quit: bool):
        super().__init__()
        self.quit = quit


# ------------------------------------------------------------------- the menu

def _open_folder(name: str) -> None:
    name = clean_name(name)
    if not name:
        _message("Write the name of the book first")
        return
    folder = os.path.join(BOOKS_FOLDER, name)
    os.makedirs(folder, exist_ok=True)
    try:
        os.startfile(folder)            # Windows: the folder opens in Explorer
    except AttributeError:
        _message(f"Put the scans in {folder}", 3)


def scan_pages(name: str, device=None) -> int:
    """The pages of the book from the scanner, one after the other, into the
    book's folder (scanner.py: Windows' own windows to choose the scanner and
    to scan). After each page it asks whether to scan the next one. Returns how
    many pages were saved."""
    import scanner
    name = clean_name(name)
    if not name:
        _message("Write the name of the book first")
        return 0
    folder = os.path.join(BOOKS_FOLDER, name)
    os.makedirs(folder, exist_ok=True)
    device = device or scanner.Scanner()
    saved = 0
    try:
        if device.choose():
            while True:
                page = scanner.next_page_name(folder)
                if not device.scan(os.path.join(folder, page)):
                    break                       # the user closed the window of the scan
                saved += 1
                if not _ask_next_page(page, saved):
                    break
    except scanner.NoScanner:
        glc.show_notice("No scanner found",
                        ["Windows sees no scanner: check that it is on and connected, "
                         "and that it scans from Windows (Windows Fax and Scan).",
                         "You can also photograph the pages and put them in the book's folder."])
    except Exception as e:                      # the scanner stopped in the middle
        glc.show_notice("The scanner stopped", [str(e) or type(e).__name__,
                                                f"The pages scanned until now are saved ({saved})."])
    p.event.clear()                             # what piled up while Windows' windows were open
    if saved:
        _message(f"{saved} page{'s' if saved != 1 else ''} of {name} scanned: now Read the pages", 3)
    return saved


def _ask_next_page(page: str, saved: int) -> bool:
    """After a page: scan the next one? Y or Enter yes, N or Esc no."""
    app.main_background()
    glc.draw_notice(f"Page saved: {page}",
                    [f"Pages scanned now: {saved}.", "Put the next page on the scanner to go on."],
                    footer="Y or Enter: scan the next page  ·  N or Esc: done")
    BS.update()
    while True:
        for e in p.event.get():
            if e.type == p.QUIT:
                return False
            if e.type == p.KEYDOWN:
                if e.key in (p.K_y, p.K_RETURN, p.K_KP_ENTER):
                    return True
                if e.key in (p.K_n, p.K_ESCAPE):
                    return False
        app.clock.tick(30)


def buildBookImportMenu(width, height) -> pygame_menu.Menu:
    from menu_helpers import add_menu_intro
    menu = pygame_menu.Menu(height=height, width=width, theme=pygame_menu.themes.THEME_BLUE,
                            title="Positions from a book")
    add_menu_intro(menu,
        "Study a chess book you own:\n"
        "1. Scan or photograph its pages and put the files (JPG, PNG or a scanned "
        "PDF) in the book's folder: write the book's name and press Open the "
        "book's folder. With a scanner on Windows, Scan pages puts them there "
        "for you, one page after the other.\n"
        "2. Read the pages: every diagram is shown next to its picture, you check "
        "the position and the engine proposes the move. It goes into the learning "
        "base named as the book, for Solve positions. You set up the first diagram "
        "yourself; the next ones need few corrections.\n"
        "3. Read the moves: the moves printed in the book become games, with their "
        "variations, in the PGN file named as the book. Open them with Load game; "
        "the doubtful moves are marked in the comments.\n"
        "The pages go in the order of their printed numbers. You can add pages "
        "later: reading goes on from where it stopped.")
    books = existing_books()
    values = [v for _, v in KINDS]

    def shown_kind(name: str) -> int:
        """The kind the book was given, else "Games"."""
        kind = book_kind(name)
        return values.index(kind) if kind in values else values.index("games")

    kind_w = None

    def name_changed(value: str) -> None:
        if kind_w is not None:
            kind_w.set_value(shown_kind(value))

    name_w = menu.add.text_input("Book: ", default=books[0] if books else "", maxchar=60, onchange=name_changed)
    if books:
        menu.add.label("Books started: " + ", ".join(books), font_size=16)
    # in a book of openings the sections of one opening make one game
    kind_w = menu.add.selector("The book is about: ", KINDS, default=shown_kind(books[0] if books else ""))
    time_w = menu.add.selector("Engine time per position: ",
                               [("2 s", 2.0), ("5 s", 5.0), ("10 s", 10.0), ("30 s", 30.0)], default=1)
    menu.add.button("Open the book's folder", lambda: _open_folder(name_w.get_value()))
    import scanner
    if scanner.available():                     # Windows with its scanning (WIA)
        menu.add.button("Scan pages", lambda: scan_pages(name_w.get_value()))
    menu.add.button("Read the pages", lambda: run(name_w.get_value(), time_w.get_value()[0][1]))
    menu.add.button("Read the moves", lambda: run_moves(name_w.get_value(), kind_w.get_value()[0][1]))
    return menu


def book_kind(name: str) -> Optional[str]:
    """What a book is about, as kept with it; None if not said or no such book."""
    path = os.path.join(BOOKS_FOLDER, clean_name(name), STATE_FILE)
    if not clean_name(name) or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f).get("kind")
    except (OSError, ValueError):
        return None
