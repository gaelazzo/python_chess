"""book_scan.py -- read the diagrams of a printed chess book from scanned pages.

The user scans (or photographs) the pages of a book he owns; this module finds
the diagrams on each page and reads their positions, so that he can study the
book in the trainer instead of setting every position up by hand. Everything
runs locally (numpy + Pillow), no service is involved.

How it reads a diagram:

- the diagram is a square with a dark frame; inside it, 8x8 squares, the dark
  ones hatched (the usual print of chess books) -- `find_diagrams`;
- a square is empty or not from how much "thick" ink it holds: on a light
  square any dark ink is a piece; on a dark square the hatching is made of thin
  lines, while a piece brings a white halo and black or white areas that are
  thick (they survive an erosion) -- `occupancy`;
- which piece it is, by the nearest template, the templates being the squares of
  the diagrams the user has already confirmed for THIS book (`BookProfile`):
  every book prints its pieces in its own font, but always the same way, so a
  few confirmed diagrams are enough. The first diagram of a book has no
  templates: the occupied squares are only marked, and the user places the
  pieces; from then on the profile learns.

Measured on a page of a 1995 book (9 diagrams): with the templates of the other
8 diagrams, 576 squares out of 576 right.

Public API:
    load_pages(path) -> list[Image]               # an image file, or a PDF of scans
    find_diagrams(page) -> list[(x0, y0, x1, y1)]  # the boards inside their frame
    BookProfile.load(path) / .save(path)
    BookProfile.read(board_image) -> Reading       # placement + doubtful squares
    BookProfile.learn(board_image, board)          # after the user confirmed it
    guess_turn(board, evaluate) -> chess.Color     # who is to move
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import chess
import numpy as np
from PIL import Image

# Every square is reduced to TILE x TILE by averaging: at this size the hatching
# of the dark squares becomes an even grey, while the shape of a piece stays.
TILE = 8
# Only the centre of each square is compared: the borders carry the grid lines
# and a few pixels of misalignment.
INSET = 0.10
# Templates kept for every (piece, square colour): enough for the small
# differences of print and scan, few enough to stay fast.
MAX_TEMPLATES = 8
# A piece on the other square colour costs this much more (sum of squares over
# the 64 values of the tile, 0..1 each): used only when the book has not shown
# that piece on that colour yet.
OTHER_COLOUR_PENALTY = 0.5
# Doubtful when the second-best different piece is this close to the best,
DOUBT_RATIO = 1.15
# or when even the best is this far: a piece the book has not shown yet (on the
# first book, right readings stayed under 0.42 in 95 cases out of 100, wrong
# ones were all above 0.8).
DOUBT_DISTANCE = 0.7
# Before a book has taught anything: the occupancy thresholds measured on the
# first book (light: empty 0.0, occupied >= 0.14; dark: empty <= 0.035,
# occupied >= 0.09).
DEFAULT_THRESHOLDS = {"l": 0.07, "d": 0.06}

PAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp", ".pdf")

Box = Tuple[int, int, int, int]


# --------------------------------------------------------------------------- pages

def _pdf_images(data: bytes) -> List[Image.Image]:
    """The JPEG images of a PDF (scanners and scanning apps store each page so).

    Only JPEG streams (DCTDecode) are read: no PDF library is needed. A PDF
    made otherwise (vector text, other compressions) gives no image."""
    import io
    out = []
    for m in re.finditer(rb"/DCTDecode.*?stream\r?\n", data, re.S):
        start = m.end()
        end = data.find(b"endstream", start)
        if end < 0:
            continue
        try:
            img = Image.open(io.BytesIO(data[start:end].rstrip(b"\r\n")))
            img.load()
        except Exception:
            continue
        if min(img.size) >= 400:        # skip thumbnails and logos
            out.append(img)
    return out


def load_pages(path: str) -> List[Image.Image]:
    """The pages of an image file (all the frames of a TIFF) or of a scanned PDF."""
    if path.lower().endswith(".pdf"):
        with open(path, "rb") as f:
            pages = _pdf_images(f.read())
        if not pages:
            raise ValueError("no scanned page found in the PDF (only JPEG scans are read)")
        return pages
    img = Image.open(path)
    pages = []
    try:
        while True:
            pages.append(img.copy())
            img.seek(img.tell() + 1)
    except EOFError:
        pass
    return pages


def page_files(folder: str) -> List[str]:
    """The page files of a book folder, in name order (natural: 2 before 10)."""
    def key(name):
        return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]
    return sorted((f for f in os.listdir(folder) if f.lower().endswith(PAGE_EXTENSIONS)), key=key)


# ------------------------------------------------------------------------ diagrams

def _grey(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L"), dtype=np.uint8)


def _ink_threshold(grey: np.ndarray) -> int:
    """Otsu's threshold between ink and paper."""
    hist = np.bincount(grey.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    levels = np.arange(256)
    w0 = np.cumsum(hist)
    m0 = np.cumsum(hist * levels)
    w1 = total - w0
    mean_all = m0[-1] / total
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mean_all * w0 - m0) ** 2 / (w0 * w1)
    between[~np.isfinite(between)] = 0
    return int(np.argmax(between))


def _runs(line: np.ndarray, minimum: int, maximum: int):
    d = np.diff(np.concatenate(([0], line.astype(np.int8), [0])))
    starts = np.where(d == 1)[0]
    ends = np.where(d == -1)[0]
    return [(int(a), int(b)) for a, b in zip(starts, ends) if minimum <= b - a <= maximum]


def _inner(dark: np.ndarray, box: Box) -> Box:
    """Inside the frame: steps in while rows / columns are almost all ink."""
    x0, y0, x1, y1 = box
    sub = dark[y0:y1, x0:x1]

    # A line of the frame is mostly ink; a line just inside crosses hatched and
    # white squares, well under half ink. The scan blurs the frame's inner edge,
    # so the bar is 0.6, not "all ink".
    # The cut goes past the LAST frame line within the outer tenth: the box may
    # start a pixel or two before the frame (a slightly skewed scan).
    def cut(profile):
        frame = np.where(profile[:len(profile) // 10] > 0.6)[0]
        return int(frame[-1]) + 1 if len(frame) else 0
    rows, cols = sub.mean(axis=1), sub.mean(axis=0)
    left, top, right, bottom = cut(cols), cut(rows), cut(cols[::-1]), cut(rows[::-1])
    x0, y0, x1, y1 = x0 + left, y0 + top, x1 - right, y1 - bottom
    # the squares make a square: if one side is longer, the extra is frame on
    # the side whose outermost line holds more ink
    extra = (x1 - x0) - (y1 - y0)
    for _ in range(abs(extra)):
        if extra > 0:
            if dark[y0:y1, x0].mean() >= dark[y0:y1, x1 - 1].mean():
                x0 += 1
            else:
                x1 -= 1
        else:
            if dark[y0, x0:x1].mean() >= dark[y1 - 1, x0:x1].mean():
                y0 += 1
            else:
                y1 -= 1
    return x0, y0, x1, y1


def find_diagrams(page: Image.Image) -> List[Box]:
    """The diagrams of a page, top to bottom and left to right, as the box of the
    8x8 squares (frame excluded), in page pixels.

    A diagram is a square with dark sides: two horizontal lines of the same
    length and position, as far apart as they are long, and dark columns at
    both ends between them."""
    grey = _grey(page)
    dark = grey < _ink_threshold(grey)
    h, w = dark.shape
    shortest, longest = int(w * 0.12), int(w * 0.75)
    groups: List[dict] = []
    for y in range(h):
        for a, b in _runs(dark[y], shortest, longest):
            for g in groups:
                if y - g["y1"] <= 3 and abs(a - g["a"]) < 10 and abs(b - g["b"]) < 10:
                    g["y1"] = y
                    break
            else:
                groups.append({"y0": y, "y1": y, "a": a, "b": b})
    boxes: List[Box] = []
    for top in groups:
        for bottom in groups:
            if bottom["y0"] <= top["y1"]:
                continue
            side = bottom["y1"] - top["y0"]
            width = top["b"] - top["a"]
            if abs(top["a"] - bottom["a"]) >= 10 or abs(top["b"] - bottom["b"]) >= 10:
                continue
            if abs(side - width) > 0.06 * width:
                continue
            x0, y0, x1, y1 = top["a"], top["y0"], top["b"], bottom["y1"]
            # both vertical sides dark too
            if dark[y0:y1, x0:x0 + 4].any(axis=1).mean() < 0.9 or dark[y0:y1, x1 - 4:x1].any(axis=1).mean() < 0.9:
                continue
            boxes.append((x0, y0, x1, y1))
    # keep the boxes that are not inside another one
    boxes.sort(key=lambda b: -(b[2] - b[0]))
    kept: List[Box] = []
    for b in boxes:
        if not any(k[0] - 5 <= b[0] and k[2] + 5 >= b[2] and k[1] - 5 <= b[1] and k[3] + 5 >= b[3] for k in kept):
            kept.append(b)
    inner = []
    for b in kept:
        x0, y0, x1, y1 = _inner(dark, b)
        if x1 - x0 > 0 and abs((x1 - x0) - (y1 - y0)) <= 0.05 * (x1 - x0):
            inner.append((x0, y0, x1, y1))
    # reading order: rows of diagrams (tops within a fifth of a side), then left to right
    inner.sort(key=lambda b: (b[1], b[0]))
    rows: List[List[Box]] = []
    for b in inner:
        if rows and abs(rows[-1][0][1] - b[1]) < (b[2] - b[0]) / 5:
            rows[-1].append(b)
        else:
            rows.append([b])
    return [b for row in rows for b in sorted(row, key=lambda b: b[0])]


def board_image(page: Image.Image, box: Box, size: int = 512) -> Image.Image:
    """The diagram cut out of the page, as a square grey image."""
    return page.convert("L").crop(box).resize((size, size), Image.LANCZOS)


# ------------------------------------------------------------------------- squares

def square_colour(row: int, col: int) -> str:
    """'l' or 'd' for the square at screen row/col (row 0 = 8th rank, White at the bottom)."""
    return "l" if (row + col) % 2 == 0 else "d"


def _cores(board_img: Image.Image) -> List[np.ndarray]:
    """The 64 square centres, values 0..1, row 0 = 8th rank, a-file first."""
    g = np.asarray(board_img.convert("L"), dtype=np.float32) / 255.0
    n = g.shape[0] / 8.0
    m = int(n * INSET)
    out = []
    for r in range(8):
        for c in range(8):
            y0, x0 = int(round(r * n)), int(round(c * n))
            y1, x1 = int(round((r + 1) * n)), int(round((c + 1) * n))
            out.append(g[y0 + m:y1 - m, x0 + m:x1 - m])
    return out


def _thick(mask: np.ndarray) -> np.ndarray:
    """Erosion by a 3x3 square: what survives is not a thin line."""
    h, w = mask.shape
    p = np.pad(mask, 1, constant_values=False)
    out = np.ones_like(mask)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            out &= p[1 + dy:1 + dy + h, 1 + dx:1 + dx + w]
    return out


def _shift_all(mask: np.ndarray, k: int, combine) -> np.ndarray:
    h, w = mask.shape
    pad = np.pad(mask, k, constant_values=(combine is np.logical_and))
    out = mask.copy()
    for dy in range(-k, k + 1):
        for dx in range(-k, k + 1):
            out = combine(out, pad[k + dy:k + dy + h, k + dx:k + dx + w])
    return out


def _dilate(mask: np.ndarray, k: int) -> np.ndarray:
    return _shift_all(mask, k, np.logical_or)


def _erode(mask: np.ndarray, k: int) -> np.ndarray:
    return _shift_all(mask, k, np.logical_and)


def _reachable_from_border(passable: np.ndarray) -> np.ndarray:
    """The pixels of `passable` connected to the border of the square."""
    seen = np.zeros_like(passable)
    seen[0, :], seen[-1, :], seen[:, 0], seen[:, -1] = passable[0, :], passable[-1, :], passable[:, 0], passable[:, -1]
    while True:
        grown = _dilate(seen, 1) & passable
        if (grown == seen).all():
            return seen
        seen = grown


def _on_dark(core: np.ndarray, hatch: np.ndarray) -> np.ndarray:
    """A piece read on a light square, printed as the book prints it on a dark
    one: the hatching all around, a white halo next to the piece."""
    silhouette = ~_reachable_from_border(core >= 0.5)
    hatch = np.asarray(Image.fromarray((hatch * 255).astype(np.uint8)).resize(core.shape[::-1]),
                       dtype=np.float32) / 255.0
    out = hatch.copy()
    out[_dilate(silhouette, 2)] = 1.0
    out[silhouette] = core[silhouette]
    return out


def _on_light(core: np.ndarray) -> np.ndarray:
    """A piece read on a dark square, printed as on a light one: what is not the
    hatching (the halo, the piece, its holes) stays, the rest becomes paper."""
    thick = _dilate(_erode(core > 0.6, 1), 1) | _dilate(_erode(core < 0.4, 1), 1)
    region = ~_reachable_from_border(~_dilate(thick, 1))
    out = np.ones_like(core)
    out[region] = core[region]
    return out


def occupancy(core: np.ndarray, colour: str) -> float:
    """How much of a square is a piece: the share of dark pixels on a light
    square, of thick white and thick black on a dark (hatched) one."""
    if colour == "l":
        return float((core < 0.5).mean())
    return float(_thick(core > 0.6).mean() + _thick(core < 0.4).mean())


def _tile(core: np.ndarray) -> np.ndarray:
    img = Image.fromarray((core * 255).astype(np.uint8)).resize((TILE, TILE), Image.BOX)
    return np.asarray(img, dtype=np.float32) / 255.0


# ------------------------------------------------------------------------- profile

@dataclass
class Reading:
    """What was read on a diagram."""
    placement: Dict[chess.Square, chess.Piece]
    doubtful: List[chess.Square]          # read with little margin, or not read at all
    occupied_unknown: List[chess.Square]  # a piece is there, but the book taught none yet

    def board(self, turn: chess.Color = chess.WHITE) -> chess.Board:
        b = chess.Board(None)
        for sq, piece in self.placement.items():
            b.set_piece_at(sq, piece)
        b.turn = turn
        return b


@dataclass
class BookProfile:
    """What the trainer learned about the print of one book."""
    # (symbol, square colour, tile, built): "built" when the piece was seen only on
    # the other square colour and its look here was made from that one
    templates: List[Tuple[str, str, List[float], bool]] = field(default_factory=list)
    # occupancy seen on confirmed diagrams: the largest of the empty squares and
    # the smallest of the occupied ones, per square colour
    empty_max: Dict[str, float] = field(default_factory=dict)
    occupied_min: Dict[str, float] = field(default_factory=dict)
    diagrams_learned: int = 0

    # ---- persistence
    @classmethod
    def load(cls, path: str) -> "BookProfile":
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return cls(templates=[(t[0], t[1], t[2], bool(t[3]) if len(t) > 3 else False)
                              for t in d.get("templates", [])],
                   empty_max=d.get("empty_max", {}), occupied_min=d.get("occupied_min", {}),
                   diagrams_learned=d.get("diagrams_learned", 0))

    def save(self, path: str) -> None:
        d = {"templates": [[s, c, [round(v, 3) for v in t], built] for s, c, t, built in self.templates],
             "empty_max": self.empty_max, "occupied_min": self.occupied_min,
             "diagrams_learned": self.diagrams_learned}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, path)

    # ---- reading
    def threshold(self, colour: str) -> float:
        lo, hi = self.empty_max.get(colour), self.occupied_min.get(colour)
        if lo is not None and hi is not None and lo < hi:
            return (lo + hi) / 2
        if hi is not None:
            return min(DEFAULT_THRESHOLDS[colour], hi * 0.7)
        if lo is not None:
            return max(DEFAULT_THRESHOLDS[colour], lo * 1.3)
        return DEFAULT_THRESHOLDS[colour]

    def read(self, board_img: Image.Image) -> Reading:
        placement: Dict[chess.Square, chess.Piece] = {}
        doubtful: List[chess.Square] = []
        unknown: List[chess.Square] = []
        tpl = [(s, c, np.asarray(t, dtype=np.float32).reshape(TILE, TILE)) for s, c, t, _ in self.templates]
        for i, core in enumerate(_cores(board_img)):
            r, c = divmod(i, 8)
            colour = square_colour(r, c)
            sq = chess.square(c, 7 - r)
            occ = occupancy(core, colour)
            thr = self.threshold(colour)
            if occ < thr:
                if occ > thr * 0.7:
                    doubtful.append(sq)
                continue
            if not tpl:
                unknown.append(sq)
                continue
            t = _tile(core)
            scored = sorted((float(((t - m) ** 2).sum()) + (0.0 if mc == colour else OTHER_COLOUR_PENALTY), s)
                            for s, mc, m in tpl)
            best_d, best = scored[0]
            placement[sq] = chess.Piece.from_symbol(best)
            second = next((d for d, s in scored if s != best), None)
            if (occ < thr * 1.3 or best_d > DOUBT_DISTANCE
                    or (second is not None and second < best_d * DOUBT_RATIO)):
                doubtful.append(sq)
        return Reading(placement, doubtful, unknown)

    # ---- learning
    def learn(self, board_img: Image.Image, board: chess.Board) -> None:
        """Takes the squares of a diagram the user has confirmed as templates.

        A piece seen only on one square colour gets a template for the other
        colour too, built from this one (the hatching taken away or put
        around): the first diagrams of a book rarely show every piece on both."""
        cores = _cores(board_img)
        hatch = None                                   # an empty dark square, to build from
        seen = []
        for i, core in enumerate(cores):
            r, c = divmod(i, 8)
            colour = square_colour(r, c)
            piece = board.piece_at(chess.square(c, 7 - r))
            occ = occupancy(core, colour)
            if piece is None:
                self.empty_max[colour] = max(self.empty_max.get(colour, 0.0), occ)
                if colour == "d" and hatch is None:
                    hatch = core
                continue
            self.occupied_min[colour] = min(self.occupied_min.get(colour, 1.0), occ)
            self._add(piece.symbol(), colour, core, built=False)
            seen.append((piece.symbol(), colour, core))
        for symbol, colour, core in seen:
            other = "d" if colour == "l" else "l"
            if any(s == symbol and c == other and not b for s, c, _, b in self.templates):
                continue                               # the real look is known
            if other == "l":
                self._add(symbol, other, _on_light(core), built=True)
            elif hatch is not None:
                self._add(symbol, other, _on_dark(core, hatch), built=True)
        self.diagrams_learned += 1

    def _add(self, symbol: str, colour: str, core: np.ndarray, built: bool) -> None:
        if not built:      # a real look replaces the built ones
            self.templates = [t for t in self.templates if not (t[0] == symbol and t[1] == colour and t[3])]
        same = [k for k, t in enumerate(self.templates) if t[0] == symbol and t[1] == colour]
        if len(same) >= MAX_TEMPLATES:
            del self.templates[same[0]]                # the oldest goes
        self.templates.append((symbol, colour, [float(v) for v in _tile(core).ravel()], built))


# --------------------------------------------------------------------- side to move

def guess_turn(board: chess.Board, evaluate: Optional[Callable[[chess.Board], Optional[int]]] = None) -> chess.Color:
    """Who is to move, when the diagram does not say it.

    A side in check is to move (the other one could not be). Otherwise, with an
    `evaluate(board) -> centipawns for the side to move`, the side that stands
    better when it is its turn: a book diagram usually asks for the winning
    move. Without it, White."""
    checked = [c for c in (chess.WHITE, chess.BLACK)
               if board.king(c) is not None and board.is_attacked_by(not c, board.king(c))]
    if len(checked) == 1:
        return checked[0]
    if evaluate is None:
        return chess.WHITE
    values = {}
    for colour in (chess.WHITE, chess.BLACK):
        b = board.copy()
        b.turn = colour
        values[colour] = evaluate(b)
    if values[chess.WHITE] is None or values[chess.BLACK] is None:
        return chess.WHITE
    return chess.WHITE if values[chess.WHITE] >= values[chess.BLACK] else chess.BLACK


def problems(board: chess.Board) -> List[str]:
    """Why a position cannot be a real one (empty list when it can)."""
    out = []
    for colour, name in ((chess.WHITE, "white"), (chess.BLACK, "black")):
        kings = len(board.pieces(chess.KING, colour))
        if kings != 1:
            out.append(f"{kings} {name} kings")
        if len(board.pieces(chess.PAWN, colour)) > 8:
            out.append(f"more than 8 {name} pawns")
    if board.pawns & (chess.BB_RANK_1 | chess.BB_RANK_8):
        out.append("a pawn on the 1st or 8th rank")
    if not out and board.was_into_check():
        out.append("the side not to move is in check")
    return out
