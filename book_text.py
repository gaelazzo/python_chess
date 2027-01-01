"""book_text.py -- the moves of a chess book page, read from its text.

The diagrams of a page are read by book_scan.py; this module reads the moves
printed around them, so that a game or an opening line need not be typed in:

- the text of the page is read by a free text reader that runs on the computer
  (RapidOCR, optional: `available()` says whether it is installed). It reads
  words well, but the piece figurines (the small knight, bishop...) it mostly
  drops, or reads as other signs;
- where a move starts, the picture tells what the reader dropped: a gap with
  ink in it before the square is a figurine, no gap is a pawn;
- every word becomes the legal move it can be, in the position reached so far:
  the rules recover the piece the reader lost ("4. b5" can only be the bishop);
  a "+" that follows must be a check; the move numbers say where a variation
  attaches (a number already seen starts an alternative), parentheses where the
  line resumes; a number with a digit cut off by the edge of the photo ("2...",
  for 22...) is tried as the end of a longer one;
- the diagrams of the page check it: among the readings left open, the one
  whose positions are closest to the diagrams is kept; a diagram with a caption
  "Position after 22 f5-f6" is also a position the text can start from (a game
  that began on an earlier page).

Measured on three photographed pages of two books (an opening book with
figurines and coloured diagrams, a game collection with numbers without dots
and long moves in the captions): 77 moves out of 82 found, 2 wrong; the 5
missing were on a line the reader skipped where the page curls.

Public API:
    available() -> bool
    read_page_moves(page, diagrams, headers=None, tick=None, before=(), page_name, lines, carried) -> PageMoves
    read_lines(page, exclude) -> List[TextLine]
    page_numbers(lines, size) -> (first, last) or None
    moves_from_text(text, starts, diagrams, headers, tick, before, page_name) -> PageMoves
    extend(pgn_node, root, note=None)

A game that goes on over the page: the positions of the page before
(`before`, where its last line stopped first) are positions the moves of this
page can go on from; those moves come back in PageMoves.continued, for
extend() to add to the game already saved.
"""
from __future__ import annotations

import itertools
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, FrozenSet, Iterator, List, Optional, Sequence, Tuple

import chess
import chess.pgn
import numpy as np
from PIL import Image

Box = Tuple[float, float, float, float]
# What the shape of a figurine tells: the piece it looks like (or None), and
# the pieces it is not (book_text.looks_like, unlike)
Figurine = Tuple[Optional[str], FrozenSet[str]]

PIECE_HINT = "\u2610"   # a figurine is here (read as another sign, or seen in the picture)
NO_PIECE = "\u00ac"     # the picture says there is no figurine here: a pawn move
# Letters a reader may give for a piece: English, and the Italian D(onna),
# T(orre), A(lfiere), C(avallo). Only a preference: legality decides.
LETTERS = {"K": "K", "Q": "Q", "R": "R", "B": "B", "N": "N", "D": "Q", "T": "R", "A": "B", "C": "N"}
# On a page in Italian R is the king (Re), the rook being T(orre)
ITALIAN = {"R": "K", "D": "Q", "T": "R", "A": "B", "C": "N"}
# Characters after which a square starts a new move (not the inside of one)
_BEFORE_MOVE = "0123456789.!?+#()-,;:'\"\u2019\u201c\u201d"
# A line read with less confidence is read again, enlarged
REREAD_BELOW = 0.7
# A figurine leaves a gap of at least this many line heights, with ink in it
GAP_FIGURINE = 0.35
INK_FIGURINE = 0.08
INK_NONE = 0.03
# The middles of two characters with a figurine between them are about one
# line height apart; closer than this there is none
NEAR_FIGURINE = 0.75
# The shape of a figurine is compared at this many squares a side; it is taken
# for a piece when the FIGURINE_VOTES nearest shapes known give it FIGURINE_SHARE
# of their votes (looks_like)
GLYPH_SIZE = 12
FIGURINE_VOTES = 7
FIGURINE_SHARE = 0.65
# Farther than this from every shape known of a piece (three at least) it is
# not that piece (the nearest of the same piece is nearer nine times in ten)
FIGURINE_UNLIKE = 0.3
# The shapes of each piece a book keeps (the latest)
FIGURINES_KEPT = 40
# Words like "Position after 22 f5-f6" under a diagram
CAPTION = re.compile(r"\b(?:dopo|after|nach|apr[eè]s|despu[eé]s de)\s+(\d{1,3})\s*(\.\s?\.\s?\.|\u2026)?", re.I)
# A line of running text is at least this many times as wide as tall: only
# those say where the columns start (reading_order)
WIDE_LINE = 3
# Moves in bold: strokes this many times as thick as those of the lines around
BOLD = 1.18
BOLD_WORD = 1.25        # a word alone
_ZOOM = 4
# A paragraph of its own: this many times as far from the lines above and below
# as the lines of a paragraph are from each other
HEADING = 1.5
# The reconstruction tries other readings for at most this long
SEARCH_SECONDS = 60.0


def available() -> bool:
    """Whether the text reader is installed (pip install rapidocr onnxruntime)."""
    try:
        import rapidocr  # noqa: F401
        return True
    except Exception:
        return False


# ------------------------------------------------------------------ the text

@dataclass
class TextLine:
    box: Box
    text: str
    score: float
    slope: float = 0.0      # how much the line goes down to the right (a curved page)
    table: bool = False     # a row of a little table of moves: the main line (Keres)
    # the pieces of the text printed in bold, (start, end) in `text`: the main
    # line of an opening book ("5. c3", "8... Cge7")
    main: List[Tuple[int, int]] = field(default_factory=list)
    own: Optional[float] = None       # how thick its strokes are (_thickness)
    thick: Optional[List[Optional[float]]] = None    # and of each word
    # the figurines the reader lost or read as another sign, as the picture
    # shows them: (place in `text` of the sign standing for it, its shape)
    glyphs: List[Tuple[int, np.ndarray]] = field(default_factory=list)


# The pieces of a little table of moves, and the moves in bold, are marked so
# in the text read: the moves between the two marks are the main line
# (characters no reader gives)
TABLE_START, TABLE_END = "\x1e", "\x1f"
BOLD_START, BOLD_END = "\x1c", "\x1d"


def joined(lines: Sequence[TextLine], shapes: Optional[List[np.ndarray]] = None) -> str:
    """The text of the lines, the main line (little tables, bold) marked.
    `shapes`, if given, gets the shapes of the figurines (TextLine.glyphs), each
    marked in the text, before its sign, by a character of its own (see
    glyph_text)."""
    out = []
    for l in lines:
        # what goes in, where: at the same place the end of a bold piece, then
        # the start of the next, then the mark of a figurine
        put = [(a, 1, BOLD_START) for a, _ in l.main] + [(b, 0, BOLD_END) for _, b in l.main]
        if shapes is not None:
            for at, shape in l.glyphs:
                put.append((at, 2, chr(GLYPH_MARK + len(shapes))))
                shapes.append(shape)
        if l.table:
            put = [x for x in put if x[1] == 2]
        t = l.text
        for at, _, mark in sorted(put, reverse=True):
            t = t[:at] + mark + t[at:]
        out.append(TABLE_START + t + TABLE_END if l.table else t)
    return " ".join(out)


# The marks of the figurines' shapes in the text (characters for private use)
GLYPH_MARK = 0xE000
_GLYPH_MARKS = "\ue000-\uf8ff"


def glyph_text(lines: Sequence[TextLine]) -> Tuple[str, Dict[int, np.ndarray]]:
    """The text of the lines as moves are read from it (joined, normalise),
    and the shapes of its figurines by the place of their sign in it."""
    shapes: List[np.ndarray] = []
    s = normalise(joined(lines, shapes))
    out: List[str] = []
    at: Dict[int, np.ndarray] = {}
    for ch in s:
        n = ord(ch) - GLYPH_MARK
        if 0 <= n < len(shapes):
            at[len(out)] = shapes[n]        # the sign that follows
        else:
            out.append(ch)
    return "".join(out), at


_engine = None


def _reader():
    global _engine
    if _engine is None:
        from rapidocr import RapidOCR
        _engine = RapidOCR()
        logging.getLogger("RapidOCR").setLevel(logging.WARNING)
    return _engine


def turn_upright(page: Image.Image) -> int:
    """How much to turn the page (counterclockwise, degrees: 0, 90, 180, 270,
    for Image.rotate) for its text to stand upright: a book photographed
    sideways. The text of the middle of the page is read without the
    reader's own turning of the lines upside down: lines wider than tall
    tell upright or upside down from sideways, and of the two ways left the
    one whose lines read surely."""
    engine = _reader()

    def read(angle: int):
        img = page.rotate(angle, expand=True) if angle else page
        w, h = img.size
        crop = np.asarray(img.crop((w // 4, h // 4, 3 * w // 4, 3 * h // 4)).convert("RGB"))
        r = engine(crop, use_cls=False)
        if r.txts is None or r.boxes is None:
            return 0, 0, 0
        boxes = [_corners(b) for b in r.boxes]
        wide = sum(1 for b in boxes if b[2] - b[0] > b[3] - b[1])
        return len(boxes), wide, sum(1 for s in r.scores if s > 0.9)

    lines, wide, sure = read(0)
    if lines < 3:
        return 0
    if 2 * wide >= lines:
        # upright, or upside down
        if 2 * sure >= lines:
            return 0
        return 180 if read(180)[2] > sure else 0
    # sideways (a tall line is read turned anyway: the count does not say which way)
    return 90 if read(90)[2] >= read(270)[2] else 270


def _corners(points) -> Box:
    xs = [q[0] for q in points]
    ys = [q[1] for q in points]
    return min(xs), min(ys), max(xs), max(ys)


def _glyph(grey: np.ndarray, x0: float, x1: float, y0: float, y1: float, ground: float) -> Optional[np.ndarray]:
    """The shape of a figurine: its ink, cut to its own bounds and brought to
    GLYPH_SIZE squares a side, and how wide it is for its height (the last
    value). None where there is no ink."""
    x0, x1, y0, y1 = max(0, int(x0)), int(x1), max(0, int(y0)), int(y1)
    if x1 - x0 < 2 or y1 - y0 < 2:
        return None
    ink = np.abs(grey[y0:y1, x0:x1] - ground) > 60

    def span(count: np.ndarray) -> Tuple[int, int]:
        """The longest stretch of rows (columns) with ink enough, a row without
        allowed: a speck of dirt, or the edge of the next letter, apart from
        it is not the figurine."""
        full = count >= max(2, 0.15 * count.max())
        best, start, gap = (0, 0), None, 0
        for k, on in enumerate(list(full) + [False, False]):
            if on:
                if start is None:
                    start = k
                end, gap = k + 1, 0
            elif start is not None:
                gap += 1
                if gap > 1:
                    if end - start > best[1] - best[0]:
                        best = (start, end)
                    start = None
        return best

    if not ink.any():
        return None
    r0, r1 = span(ink.sum(axis=1))
    c0, c1 = span(ink[r0:r1].sum(axis=0))
    if r1 - r0 < 3 or c1 - c0 < 2:
        return None
    cut = ink[r0:r1, c0:c1].astype(np.uint8) * 255
    # the mean of the pixels each square takes in: a line a pixel thicker, or
    # a pixel aside, changes little
    small = np.asarray(Image.fromarray(cut).resize((GLYPH_SIZE, GLYPH_SIZE), Image.BOX), dtype=np.float32)
    wide = (c1 - c0) / (r1 - r0)
    return np.append(small.ravel() / 255.0, min(wide, 3.0) / 3.0).astype(np.float32)


def _mark(text: str, chars, grey: np.ndarray, glyphs: Optional[List[Tuple[int, np.ndarray]]] = None) -> str:
    """The line with the figurine signs: before every move (a square, or the x
    of a capture) the gap from the previous character is looked at in the
    picture. `glyphs`, if given, gets the shapes of the figurines: seen in a
    gap, or read as another sign ("Ee1"), with the place of their sign in the
    line returned."""
    if not chars:
        return text
    boxes = []
    for item in chars:
        t, _, points = item
        boxes.append((t,) + _corners(points))
    solid = text.replace(" ", "")
    if len(boxes) != len(solid) or any(len(b[0]) != 1 for b in boxes):
        return text
    out, k = [], 0
    for ch in text:
        if ch == " ":
            out.append(ch)
            continue
        if k > 0:
            nxt = solid[k + 1] if k + 1 < len(solid) else ""
            start = (ch in "abcdefgh" and nxt in "12345678") or (ch in "x\u00d7" and nxt in "abcdefgh")
            prev = solid[k - 1]
            # after a file letter or an x it is the inside of a move; after a
            # figurine read as a sign or a letter the sign is there already;
            # after a dash it is the second square of a long move
            if start and prev in _BEFORE_MOVE and prev not in "-\u2013":
                pb, cb = boxes[k - 1], boxes[k]
                height = cb[4] - cb[2]
                g0, g1 = int(pb[3]) + 1, int(cb[1]) - 1
                top, bottom = int(min(cb[2], pb[2])), int(max(cb[4], pb[4]))
                ink = 0.0
                if g1 - g0 >= 2 and height > 0 and bottom > top:
                    zone = grey[top:bottom, g0:g1]
                    ground = np.median(grey[top:bottom, int(pb[1]):int(cb[3])])
                    ink = float((np.abs(zone - ground) > 60).mean())
                gap = (g1 - g0) / max(height, 1)
                if gap >= GAP_FIGURINE and ink >= INK_FIGURINE:
                    if glyphs is not None:
                        shape = _glyph(grey, g0, g1, top, bottom, ground)
                        if shape is not None:
                            glyphs.append((len(out), shape))
                    out.append(PIECE_HINT)
                elif ch == "\u00d7":
                    # "8. ×c3": no pawn captures so (its file would come
                    # first); a figurine only where the picture shows one
                    pass
                elif ink < INK_NONE or ((cb[1] + cb[3]) - (pb[1] + pb[3])) / 2 < NEAR_FIGURINE * height:
                    # no ink in the gap (the space after the number of a
                    # heading, "6.  d4"), or no room for a figurine between
                    # the two characters (their boxes, as the reader gives
                    # them, may overlap and take in the edges of the letters
                    # as ink): no figurine
                    out.append(NO_PIECE)
            elif (start and glyphs is not None and out and out[-1] != " " and prev not in _BEFORE_MOVE
                  and prev not in "abcdefgh12345678x\u00d7" and not prev.islower()):
                # a figurine read as a letter or a sign, right before the
                # square ("Ee1"): its own shape
                pb, cb = boxes[k - 1], boxes[k]
                top, bottom = int(min(cb[2], pb[2])), int(max(cb[4], pb[4]))
                if bottom > top and cb[3] > pb[1]:
                    ground = float(np.median(grey[top:bottom, int(pb[1]):int(cb[3])]))
                    shape = _glyph(grey, pb[1], pb[3], top, bottom, ground)
                    if shape is not None:
                        glyphs.append((len(out) - 1, shape))
        out.append(ch)
        k += 1
    return "".join(out)


def _otsu(z: np.ndarray) -> float:
    """The grey that parts ink from paper best."""
    h, _ = np.histogram(z, bins=64, range=(0, 256))
    cs, cm = np.cumsum(h), np.cumsum(h * np.arange(64))
    best, t = -1.0, 128.0
    for k in range(1, 63):
        w0, w1 = cs[k], cs[-1] - cs[k]
        if w0 == 0 or w1 == 0:
            continue
        v = w0 * w1 * (cm[k] / w0 - (cm[-1] - cm[k]) / w1) ** 2
        if v > best:
            best, t = v, k * 4.0
    return t


def _trimmed(v: np.ndarray) -> Optional[float]:
    """The mean of the middle three fifths."""
    if len(v) == 0:
        return None
    lo, hi = np.percentile(v, [20, 80])
    v = v[(v >= lo) & (v <= hi)]
    return float(v.mean()) if len(v) else None


def _thickness(grey: np.ndarray, box: Box, text: str, chars) -> Tuple[Optional[float], Optional[List[Optional[float]]]]:
    """How thick the strokes of a line are, and of each of its words: the mean
    width of the runs of ink across the line, the line enlarged four times
    (the upright strokes of a letter are 3 or 4 pixels wide in a photo)."""
    x0, y0, x1, y1 = (int(v) for v in box)
    z = grey[max(0, y0):y1, max(0, x0):x1]
    solid = text.replace(" ", "")
    if z.shape[0] < 8 or z.shape[1] < 8 or not chars or len(chars) != len(solid):
        return None, None
    big = np.asarray(Image.fromarray(z.astype(np.uint8)).resize((z.shape[1] * _ZOOM, z.shape[0] * _ZOOM),
                                                                Image.BICUBIC), dtype=np.float32)
    dark = (big < _otsu(big)).astype(np.int8)
    d = np.diff(np.pad(dark, ((0, 0), (1, 1))), axis=1)
    _, s = np.where(d == 1)
    _, e = np.where(d == -1)
    lengths = (e - s).astype(float)
    centres = (s + e) / 2 / _ZOOM + max(0, x0)
    per: List[Optional[float]] = []
    k = 0
    for w in text.split(" "):
        if not w:
            per.append(None)
            continue
        a, b = _corners(chars[k][2])[0], _corners(chars[k + len(w) - 1][2])[2]
        sel = lengths[(centres >= a) & (centres <= b)]
        per.append(_trimmed(sel) if len(sel) > 20 else None)
        k += len(w)
    return _trimmed(lengths), per


# A word of moves, as read: a move number, a move, a castling
_MOVE_WORD = re.compile(f"[(\\[]?(?:\\d+\\.|[{PIECE_HINT}{NO_PIECE}]?[KQRBNDTAC]?[{PIECE_HINT}{NO_PIECE}]?"
                        f"[a-h]?[1-8]?[x\u00d7:]?[a-h][1-8]|[0O]-[0O])")
_NUMBER_WORD = re.compile(r"[(\[]?\d+\.")


def _bold(lines: Sequence[TextLine]) -> None:
    """The moves printed in bold (the main line of an opening book): a move
    number with the moves after it whose strokes are BOLD times as thick as
    those of the lines around it, in its column (the focus of a photo
    changes across the page). Sets TextLine.main."""
    measured = [l for l in lines if l.own]
    for l in lines:
        l.main = []
        if not l.thick:
            continue
        x0, x1 = l.box[0], l.box[2]
        same = sorted((o for o in measured if min(x1, o.box[2]) - max(x0, o.box[0]) > 0.3 * (x1 - x0)),
                      key=lambda o: abs(o.box[1] - l.box[1]))
        if not same:
            continue
        ref = float(np.median([o.own for o in same[:7]]))
        words = l.text.split(" ")
        if len(words) != len(l.thick):
            continue
        starts, pos = [], 0
        for w in words:
            starts.append(pos)
            pos += len(w) + 1
        k = 0
        while k < len(words):
            if not _MOVE_WORD.match(words[k]):
                k += 1
                continue
            j = k + 1
            while j < len(words) and _MOVE_WORD.match(words[j]) and not _NUMBER_WORD.match(words[j]):
                j += 1
            vals = [v for v in l.thick[k:j] if v]
            # a word alone is measured less surely: it must stand out more
            if vals and float(np.mean(vals)) >= (BOLD if j - k > 1 else BOLD_WORD) * ref:
                l.main.append((starts[k], starts[j - 1] + len(words[j - 1])))
            k = j
    _headings(lines)


_REFERENCE = re.compile(r"\(\d+\)[.,;:]?")


def _headings(lines: Sequence[TextLine]) -> None:
    """A line of moves only, a paragraph of its own ("5... Ad7", "8... Cge7
    (32)" with the number of the diagram): a heading of the main line, in bold
    even where the photo does not show it."""
    def across(a: TextLine, b: TextLine) -> bool:
        return min(a.box[2], b.box[2]) - max(a.box[0], b.box[0]) > 0.3 * min(a.box[2] - a.box[0], b.box[2] - b.box[0])

    def cy(l: TextLine) -> float:
        return (l.box[1] + l.box[3]) / 2

    below: Dict[int, float] = {}
    above: Dict[int, float] = {}
    for l in lines:
        col = [o for o in lines if o is not l and across(o, l)]
        down = [cy(o) - cy(l) for o in col if cy(o) > cy(l)]
        up = [cy(l) - cy(o) for o in col if cy(o) < cy(l)]
        if down:
            below[id(l)] = min(down)
        if up:
            above[id(l)] = min(up)
    if not below:
        return
    spacing = float(np.median(list(below.values())))
    for l in lines:
        words = [w for w in l.text.split(" ") if w]
        if not words or not any(_NUMBER_WORD.match(w) for w in words):
            continue
        if not all(_MOVE_WORD.match(w) or _REFERENCE.fullmatch(w) for w in words):
            continue
        if above.get(id(l), 1e9) >= HEADING * spacing and below.get(id(l), 1e9) >= HEADING * spacing:
            l.main = [(0, len(l.text))]


def _inside(box: Box, boxes: Sequence[Box]) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes)


def read_lines(page: Image.Image, exclude: Sequence[Box] = ()) -> List[TextLine]:
    """The lines of text of the page, outside the boxes given (the diagrams),
    with the figurine signs, in reading order."""
    engine = _reader()
    rgb = np.asarray(page.convert("RGB"))
    grey = np.asarray(page.convert("L"), dtype=np.float32)
    r = engine(rgb, return_word_box=True, return_single_char_box=True)
    lines = []
    if r.txts is None or r.boxes is None:
        return lines
    for points, text, score, chars in zip(r.boxes, r.txts, r.scores, r.word_results or [()] * len(r.txts)):
        box = _corners(points)
        if _inside(box, exclude):
            continue
        own, thick = _thickness(grey, box, text, chars)
        glyphs: List[Tuple[int, np.ndarray]] = []
        text = _mark(text, chars, grey, glyphs)
        if score < REREAD_BELOW:
            read_again = _reread(engine, rgb, box, text, score)
            if read_again != (text, score):
                text, score = read_again
                thick, glyphs = None, []            # other words
        (lx, ly), (rx, ry) = points[0][:2], points[1][:2]
        slope = float(ry - ly) / float(rx - lx) if rx - lx > 1 else 0.0
        lines.append(TextLine(box, text, float(score), slope, own=own, thick=thick, glyphs=glyphs))
    _bold(lines)
    lines = reading_order(lines, page.width)
    _tables_before_bold(lines)
    return lines


def _tables_before_bold(lines: Sequence[TextLine]) -> None:
    """On a page with little tables (Keres) they give the main line: the bold
    of its text picks out a variation worth seeing ("Molto più semplice di
    5. Rd4 g4"), not the main line."""
    if any(l.table for l in lines):
        for l in lines:
            l.main = []


def _reread(engine, rgb: np.ndarray, box: Box, text: str, score: float) -> Tuple[str, float]:
    """A line read with little confidence, read again three times larger; only
    what lies on the line itself is kept, not the lines above and below."""
    x0, y0, x1, y1 = box
    h = y1 - y0
    a, b = int(max(0, y0 - h * 0.3)), int(min(rgb.shape[0], y1 + h * 0.3))
    c, d = int(max(0, x0 - h)), int(min(rgb.shape[1], x1 + h))
    if b <= a or d <= c:
        return text, score
    piece = Image.fromarray(rgb[a:b, c:d]).resize(((d - c) * 3, (b - a) * 3), Image.LANCZOS)
    r = engine(np.asarray(piece), return_word_box=True, return_single_char_box=True)
    g2 = np.asarray(piece.convert("L"), dtype=np.float32)
    lo, hi = (y0 - a) * 3, (y1 - a) * 3
    if r.txts is None or r.boxes is None:
        return text, score
    keep = [k for k in range(len(r.txts))
            if lo <= (_corners(r.boxes[k])[1] + _corners(r.boxes[k])[3]) / 2 <= hi]
    if not keep:
        return text, score
    keep.sort(key=lambda k: _corners(r.boxes[k])[0])
    new_score = float(np.mean([r.scores[k] for k in keep]))
    if new_score <= score:
        return text, score
    return " ".join(_mark(r.txts[k], r.word_results[k], g2) for k in keep), new_score


# The number printed in the margin: "41", "[76]", "84 —", "— 85", "-25"
_PAGE_NUMBER = re.compile(r"[\s\[\]()|\-\u2013\u2014]*(\d{1,4})[\s\[\]()|\-\u2013\u2014]*")
_LONE_NUMBER = re.compile(r"\W*(\d{1,4})\.?\W*")


def page_numbers(lines: Sequence[TextLine], size: Tuple[int, int]) -> Optional[Tuple[int, int]]:
    """The page numbers printed on the photo: (first, last), the same twice for
    one page, two in a row for a double page (84 on the left, 85 on the right).
    None when none is seen. A page number stands alone on its line, at the
    bottom (or top) of its column, without a dot ("340." numbers a diagram); it
    is not one of a series of numbers close to each other (the problems of a
    page: 280, 281... 289), nor cut by the edge of the photo."""
    width, height = size
    lone = [int(m.group(1)) for m in (_LONE_NUMBER.fullmatch(l.text) for l in lines) if m]
    # touching the edge of the photo: cut, or the page of another book on the
    # table beside it ("[161]")
    edge = max(3, width // 100)
    found = []
    for l in lines:
        m = _PAGE_NUMBER.fullmatch(l.text)
        if not m or l.score < 0.8:
            continue
        n = int(m.group(1))
        x0, y0, x1, y1 = l.box
        if n == 0 or x0 <= edge or x1 >= width - edge:
            continue
        if sum(1 for v in lone if v != n and abs(v - n) <= 15) >= 2:
            continue
        # alone on its line: nothing at the same height close beside it (a
        # slanted line above, wider, is not beside)
        tall = y1 - y0
        if any(o is not l and min(o.box[3], y1) - max(o.box[1], y0) > tall / 2
               and (x1 - 3 <= o.box[0] < x1 + 2 * tall or x0 - 2 * tall < o.box[2] <= x0 + 3) for o in lines):
            continue
        band = [o for o in lines if o is not l and o.box[0] < x1 + 200 and o.box[2] > x0 - 200]
        below = sum(1 for o in band if o.box[1] > y1 - 5)
        above = sum(1 for o in band if o.box[3] < y0 + 5)
        middle = (y0 + y1) / 2
        if (middle > height / 2 and below <= 1) or (middle <= height / 2 and above <= 1):
            found.append((n, (x0 + x1) / 2))
    if not found:
        return None
    found.sort(key=lambda f: f[1])
    for (a, xa), (b, xb) in zip(found, found[1:]):
        if b == a + 1:
            return a, b
    n = found[0][0] if len(found) == 1 else max(found, key=lambda f: sum(1 for g in found if g[0] == f[0]))[0]
    return n, n


def reading_order(lines: List[TextLine], width: Optional[int] = None) -> List[TextLine]:
    """Columns (lines starting more than 150 pixels apart), each top to bottom.

    The pieces outside every column of text make a column of their own; with
    the width of the photo, such a column is left out when most of its pieces
    touch the edge: the ends of the lines of the facing page, cut by the photo.

    The columns are found on the lines of running text, at least WIDE_LINE
    times as wide as tall, the border halfway between them: a move printed in
    a little table ("2. Rb7    Rh5", the black move far to the right) is not
    the start of a column, but belongs to the column it stands in, across.
    In a column, the pieces at the same height are one line, read left to
    right: on a page a little slanted the black move sits higher than the
    white one."""
    wide = [l for l in lines if l.box[2] - l.box[0] >= WIDE_LINE * (l.box[3] - l.box[1])] or lines
    xs = sorted(l.box[0] for l in wide)
    cuts = [(a + b) / 2 for a, b in zip(xs, xs[1:]) if b - a > 150]
    extent: Dict[int, Tuple[float, float]] = {}
    for l in wide:
        k = sum(l.box[0] >= c for c in cuts)
        lo, hi = extent.get(k, (l.box[0], l.box[2]))
        extent[k] = (min(lo, l.box[0]), max(hi, l.box[2]))

    wide_ids = {id(l) for l in wide}

    def column(l: TextLine) -> float:
        k = sum(l.box[0] >= c for c in cuts)
        if id(l) in wide_ids:
            return k
        centre = (l.box[0] + l.box[2]) / 2
        inside = [j for j, (lo, hi) in extent.items() if lo <= centre <= hi]
        if inside:
            return inside[0]
        # outside every column of text (the pieces of the facing page, cut by
        # the edge of the photo): a column of its own, beside, not mixed in
        lo, hi = extent.get(k, (centre, centre))
        return k - 0.5 if centre < lo else k + 0.5

    columns: Dict[float, List[TextLine]] = {}
    for l in lines:
        columns.setdefault(column(l), []).append(l)
    out: List[TextLine] = []
    for k in sorted(columns):
        if width and k != int(k):
            edge = max(3, width // 100)
            cut = sum(1 for l in columns[k] if l.box[0] <= edge or l.box[2] >= width - edge)
            if 2 * cut >= len(columns[k]):
                continue
        out.extend(_rows(columns[k], wide_ids))
    return out


_TABLE_MOVE = re.compile(r"[a-h][1-8]|\d+\s?\.")


def _rows(lines: List[TextLine], wide_ids: set) -> List[TextLine]:
    """The lines of one column top to bottom, the pieces of one line left to
    right. A short piece (a move of a little table) joins the piece it
    overlaps most in height, if by more than half: on a slanted page the black
    move "Rh5" overlaps also the line of text above, but less than "2. Rb7".
    Two pieces of one line stand side by side, not one above the other; two
    short pieces join when each is the other's best ("6. ..  Rc4", not the
    "7. Rd7!" just under "6. ..", that overlaps "Rc4" a little less).
    On a page bent near the spine the lines slope: the heights are compared
    along the slope of the lines of text (their own, the middle one of the
    column for a short piece), as if the page were flat."""
    parent = list(range(len(lines)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    wide = [l for l in lines if id(l) in wide_ids]
    middle = float(np.median([(l.box[0] + l.box[2]) / 2 for l in lines])) if lines else 0.0

    def slope(l: TextLine) -> float:
        """A line of text its own; a short piece that of the nearest line of
        text (the page bends: flat at the top, sloping lower down)."""
        if id(l) in wide_ids or not wide:
            return l.slope if id(l) in wide_ids else 0.0
        cy = (l.box[1] + l.box[3]) / 2
        return min(wide, key=lambda w: abs((w.box[1] + w.box[3]) / 2 - cy)).slope

    def band(l: TextLine) -> Tuple[float, float]:
        """Top and bottom of the line where the middle of the column is."""
        x0, y0, x1, y1 = l.box
        s = slope(l)
        tall = max((y1 - y0) - abs(s) * (x1 - x0), 0.3 * (y1 - y0))
        centre = (y0 + y1) / 2 + s * (middle - (x0 + x1) / 2)
        return centre - tall / 2, centre + tall / 2

    bands = [band(l) for l in lines]
    best: Dict[int, int] = {}
    for i, a in enumerate(lines):
        if id(a) in wide_ids:
            continue
        share = 0.5
        for j, b in enumerate(lines):
            if i == j:
                continue
            across = min(a.box[2], b.box[2]) - max(a.box[0], b.box[0])
            if across > 0.3 * min(a.box[2] - a.box[0], b.box[2] - b.box[0]):
                continue
            (a0, a1), (b0, b1) = bands[i], bands[j]
            over = min(a1, b1) - max(a0, b0)
            s = over / max(1.0, min(a1 - a0, b1 - b0))
            if s > share:
                best[i], share = j, s
    for i, j in best.items():
        if id(lines[j]) in wide_ids or best.get(j) == i:
            parent[find(i)] = find(j)
    groups: Dict[int, List[int]] = {}
    for i in range(len(lines)):
        groups.setdefault(find(i), []).append(i)
    order = sorted(groups.values(), key=lambda g: min(bands[i][0] for i in g))
    rows = [[lines[i] for i in g] for g in order]
    # a row of a little table: short pieces only, with a move, set in from the
    # start of the lines of text beside it ("Re2." ending a sentence is not)
    for row in rows:
        for l in row:
            l.table = False
        if not wide or any(id(l) in wide_ids for l in row):
            continue
        if not _TABLE_MOVE.search(" ".join(l.text for l in row)):
            continue
        cy = sum((l.box[1] + l.box[3]) / 2 for l in row) / len(row)
        near = min(wide, key=lambda w: abs((w.box[1] + w.box[3]) / 2 - cy))
        # the height of the letters, not of the box of a sloping line
        tall = min(max((l.box[3] - l.box[1]) - abs(l.slope) * (l.box[2] - l.box[0]), 0.3 * (l.box[3] - l.box[1]))
                   for l in row)
        if min(l.box[0] for l in row) > near.box[0] + tall:
            for l in row:
                l.table = True
    return [l for g in rows for l in sorted(g, key=lambda l: l.box[0])]


def normalise(text: str) -> str:
    out = []
    for ch in text:
        if 0xE000 <= ord(ch) <= 0xF8FF:
            out.append(ch)               # the mark of a figurine's shape (glyph_text)
        elif ch in "\u2654\u2655\u2656\u2657\u2658\u265a\u265b\u265c\u265d\u265e&@\u00a7\u00a9\u00ae$%" or ord(ch) > 0x2E80:
            out.append(PIECE_HINT)       # figurines, or figurines read as ideograms or symbols
        elif ch == "\u00d7":
            out.append("x")
        elif ch in "\u2013\u2014":
            out.append("-")
        elif ch == "\u2026":
            out.append("...")
        else:
            out.append(ch)
    s = "".join(out)
    # a capture written with a colon, "T:b2" (Keres): the sign the picture put
    # after the colon goes, the colon is the x
    s = re.sub(f"(?<=[KQRBNDTACa-h]):[{_GLYPH_MARKS}]?[{PIECE_HINT}{NO_PIECE}]?(?=[a-h][1-8])", "x", s)
    # the 1 of a black move read as a letter: "se l..Tf5"
    s = re.sub(r"(?<![\w.])[lI|](?=\.{2,})", "1", s)
    # the piece of a promotion in Italian: "g1=C+"
    return re.sub(r"=([DTAC])", lambda m: "=" + {"D": "Q", "T": "R", "A": "B", "C": "N"}[m.group(1)], s)


def caption_starts(lines: Sequence[TextLine], diagrams: Sequence[Tuple[Box, chess.Board]]) -> List[Tuple[int, chess.Board]]:
    """Every diagram with "Position after N ..." under it is a position the
    text can start from: the side to move and the move number from the caption.
    Returns (index of the diagram, board)."""
    out = []
    for k, (box, board) in enumerate(diagrams):
        x0, y0, x1, y1 = box
        height = y1 - y0
        # the caption is right under the diagram: its first two lines (the
        # players, "Position after ..."), not the text further down ("Dopo
        # 2.... h5 3. Te8+" in Keres, four lines under); the letters of the
        # files, under the board, are not a line
        under = sorted((l for l in lines if y1 <= l.box[1] <= y1 + 0.5 * height and l.box[0] < x1 and l.box[2] > x0
                        and len(l.text.strip()) > 1),
                       key=lambda l: l.box[1])
        rows: List[TextLine] = []
        count, bottom = 0, None
        for l in under:
            if bottom is None or l.box[1] > bottom - 0.5 * (l.box[3] - l.box[1]):
                count += 1                     # a new row
                if count > 2:
                    break
                bottom = l.box[3]
            else:
                bottom = max(bottom, l.box[3])
            rows.append(l)
        for line in rows:
            m = CAPTION.search(line.text)
            if m:
                n, black_moved = int(m.group(1)), bool(m.group(2))
                b = chess.Board(None)
                b.set_piece_map(board.piece_map())
                b.turn = chess.WHITE if black_moved else chess.BLACK
                b.fullmove_number = n + 1 if black_moved else n
                b.castling_rights = chess.BB_A1 | chess.BB_H1 | chess.BB_A8 | chess.BB_H8
                b.castling_rights = b.clean_castling_rights()
                if b.is_valid():
                    out.append((k, b))
                break
    return out


# ------------------------------------------------------------------ the moves

class Node:
    """A position of the tree read from the text."""
    _count = 0

    def __init__(self, board: chess.Board, parent: Optional["Node"] = None, move: Optional[chess.Move] = None):
        self.board, self.parent, self.move = board, parent, move
        self.children: List[Node] = []
        self.printed = ""                 # the move as read on the page
        self.doubt: Optional[str] = None  # why it should be checked
        self.diagram: Optional[int] = None
        self.diagram_differs = 0          # squares where the diagram is not this position
        self.diagram_page = "the page"    # the page of the diagram, as the comment names it
        self.from_diagram = False         # a root: a diagram without caption the text may start from
        self.closed = False               # a line the text ended with ")"
        self.main = False                 # on the main line (in a table, in bold; the page before's)
        # where the sign of the figurine of its move is in the text, and the
        # piece, when the rules leave only that one (its shape is then learned)
        self.glyph: Optional[int] = None
        self.sure: Optional[str] = None
        # a position of the page before: the one before it in its game (a root
        # here, its moves being there already)
        self.above: Optional[Node] = None
        Node._count += 1
        self.order = Node._count

    @property
    def ply(self) -> int:
        return self.board.ply()

    def child(self, move: chess.Move) -> "Node":
        for c in self.children:
            if c.move == move:
                return c
        b = self.board.copy()
        b.push(move)
        c = Node(b, self, move)
        self.children.append(c)
        return c

    def walk(self) -> Iterator["Node"]:
        yield self
        for c in self.children:
            yield from c.walk()


# "3...", and "3...." as some books print it (Keres): Black's move
NUMBER = re.compile(r"(\d{1,3})(?!\d)\s?(\.\s?\.\s?\.(?:\s?\.)?|\.)?")
_PIECE_ORDER = {"N": 0, "B": 1, "R": 2, "Q": 3, "K": 4, None: 5}


def _number(s: str, i: int):
    """The move number starting at i, or None. Without a dot it counts only
    before a space: "2xf6" or "1Rf3" glued together are figurines read badly."""
    if i > 0 and s[i - 1].isalpha():
        return None
    m = NUMBER.match(s, i)
    if not m:
        return None
    if not m.group(2) and not (m.end(1) < len(s) and s[m.end(1)] == " "):
        return None
    return m


def _black(m) -> bool:
    return bool(m.group(2)) and len(m.group(2).replace(" ", "")) >= 3


def _forms(board: chess.Board, m: chess.Move) -> Tuple[List[str], Optional[str]]:
    """How the move can be printed, without its piece; and the piece."""
    san = board.san(m).rstrip("+#")
    if san.startswith("O-O"):
        return [san, san.replace("O", "0")], None
    frm, to = chess.square_name(m.from_square), chess.square_name(m.to_square)
    long = frm + ("x" if board.is_capture(m) else "-") + to
    if m.promotion:
        long += chess.piece_symbol(m.promotion).upper()
    if san[0] in "KQRBN":
        return [san[1:], long], san[0]
    return [san, san.replace("=", ""), long], None


@dataclass
class _Option:
    end: int
    move: chess.Move
    piece: Optional[str]
    hint: Optional[str]
    key: tuple = ()
    at: Optional[int] = None        # where the sign of its figurine is in the text


_LETTER_MOVE = re.compile(r"(?<![A-Za-z])[KQRBNDTAC]x?[a-h][1-8]")
_ITALIAN_MOVE = re.compile(r"(?<![A-Za-z])[DTAC]x?[a-h][1-8]")
_ENGLISH_MOVE = re.compile(r"(?<![A-Za-z])[QBN]x?[a-h][1-8]")


def _uses_letters(s: str) -> Optional[str]:
    """The page writes the pieces with letters (Nf3, Cf3), not figurines: a
    move without a letter is then a pawn's. "it" when the letters are the
    Italian ones (Tf1, Cf3: R is then the king), "en" otherwise, None for
    figurines."""
    letters = len(_LETTER_MOVE.findall(s))
    if letters <= s.count(PIECE_HINT):
        return None
    return "it" if len(_ITALIAN_MOVE.findall(s)) > len(_ENGLISH_MOVE.findall(s)) else "en"


def _moves_here(board: chess.Board, s: str, i: int, letters: Optional[str] = None,
                figurines: Optional[Dict[int, Figurine]] = None) -> List[_Option]:
    """The legal moves the text from i on can be, best first. `letters`: the
    page writes the pieces with letters (see _uses_letters); `figurines`: the
    piece the shape of a figurine looks like, by the place of its sign."""
    table = ITALIAN if letters == "it" else {}
    j = i
    while j < len(s) and s[j] == " ":
        j += 1
    hint, k = None, j
    while k < len(s) and k - j < 2 and (s[k] in (PIECE_HINT, NO_PIECE) or s[k] in LETTERS):
        hint = s[k]
        k += 1
    starts = [(k, hint, k - 1 if hint else None), (j, None, None)]
    if k == j and j + 1 < len(s) and s[j] not in " abcdefgh" and s[j + 1] in "abcdefghx":
        starts.append((j + 1, PIECE_HINT, j))     # a figurine read as another sign
    found: List[_Option] = []
    for start, h, at in starts:
        for m in board.legal_moves:
            forms, piece = _forms(board, m)
            for f in forms:
                if s.startswith(f, start):
                    found.append(_Option(start + len(f), m, piece, h, at=at))
        if found:
            break
    if not found:
        # a 1 read as a letter ("Rai" for Ra1, "Tel" for Te1): tried only where
        # a move is expected, and only if nothing else fits
        m = _ONE_AS_LETTER.match(s, j)
        if m:
            return _moves_here(board, s[:m.start(1)] + "1" + s[m.end(1):], i, letters, figurines)
        return []
    longest = max(o.end for o in found)
    found = [o for o in found if o.end == longest]
    unique: Dict[chess.Move, _Option] = {}
    for o in found:
        unique.setdefault(o.move, o)
    for o in unique.values():
        written = o.end < len(s) and s[o.end] in "+#"
        check = board.gives_check(o.move)
        # the check written (or not) must agree with the move; a "+" may be lost
        p_check = (0 if check else 2) if written else (1 if check else 0)
        # the piece its shape looks like, and those it is not, learned from
        # the book's figurines
        looks, nots = (figurines.get(o.at, (None, frozenset())) if figurines and o.at is not None and not letters
                       else (None, frozenset()))
        if o.hint and o.hint in LETTERS and not letters:
            # a page with figurines: a letter is a figurine read badly ("Df6"
            # for the knight's), it says a piece, not which
            p_hint = 4 if o.piece is None else (0 if looks in (None, o.piece) else 1)
        elif o.hint and o.hint in LETTERS:
            p_hint = 0 if o.piece == table.get(o.hint, LETTERS[o.hint]) else 9
        elif o.hint == NO_PIECE:
            p_hint = 0 if o.piece is None else 4
        elif o.hint == PIECE_HINT:
            p_hint = 4 if o.piece is None else (0 if looks in (None, o.piece) else 1)
        elif letters:
            p_hint = 0 if o.piece is None else 4    # no letter: a pawn
        else:
            p_hint = 0      # a figurine lost without trace: usually a piece
        # a piece its shape is not comes after, but leaves the doubt (the
        # shape was only unlike the others)
        o.key = (p_check, p_hint, int(o.piece in nots), _PIECE_ORDER[o.piece])
    return sorted(unique.values(), key=lambda o: o.key)


_ONE_AS_LETTER = re.compile(f"[{PIECE_HINT}{NO_PIECE}]?[KQRBNDTAC]?x?[{PIECE_HINT}{NO_PIECE}]?[a-h]([liI|])(?![a-z])")
_LOOKS_LIKE_MOVE = re.compile(f"\\s*[{PIECE_HINT}{NO_PIECE}]?[KQRBNDTAC]?x?[{PIECE_HINT}{NO_PIECE}]?[a-h][1-8]")


def _after_move(s: str, i: int) -> int:
    while i < len(s) and s[i] in "!?+# ":
        i += 1
    if s.startswith("(D)", i):
        i += 3
    return i


def _simulate(node: Node, s: str, i: int, limit: int = 8, letters: Optional[str] = None,
              figurines: Optional[Dict[int, Figurine]] = None) -> float:
    """How many moves are read in a row from node, following the numbers that
    continue it (and skipping the words in between). On a page with letters,
    a move whose piece is not the one printed (the king's "Kg2" for a bare
    "g2") counts half; with figurines a sign lost or misread is common."""
    count = 0.0
    b = node.board.copy()
    while i < len(s) and count < limit:
        m = _number(s, i)
        if m:
            if 2 * (int(m.group(1)) - 1) + _black(m) != b.ply():
                return count
            i = m.end()
            continue
        options = _moves_here(b, s, i, letters, figurines)
        if options:
            b.push(options[0].move)
            count += 0.5 if letters and options[0].key[1] else 1
            i = _after_move(s, options[0].end)
            continue
        if count == 0 and _LOOKS_LIKE_MOVE.match(s, i):
            # the move right after the number cannot be played here: this is
            # not the line the number goes on with ("5. Re5!" where the kings
            # would touch), whatever moves follow further on
            return 0.0
        k = i + 1
        while k < len(s) and not (s[k].isdigit() and _number(s, k)):
            k += 1
        if k >= len(s):
            return count
        i = k
    return count


def _up(x: Node) -> Optional[Node]:
    """The position before, in the game: on this page, or the page before."""
    return x.parent if x.parent is not None else x.above


def _chain(x: Optional[Node]) -> set:
    """The ids of a position and of those before it in the game."""
    out = set()
    while x is not None:
        out.add(id(x))
        x = _up(x)
    return out


def _distance(a: Node, b: Node) -> int:
    up = {}
    x, d = a, 0
    while x is not None:
        up[id(x)] = d
        x, d = _up(x), d + 1
    x, d = b, 0
    while x is not None and id(x) not in up:
        x, d = _up(x), d + 1
    return 1000 if x is None else up[id(x)] + d


@dataclass
class Tree:
    roots: List[Node]
    read: int = 0                  # moves read
    against: float = 0.0           # choices against the picture, or not the first
    choices: List[Tuple[int, List[_Option]]] = field(default_factory=list)

    def nodes(self) -> Iterator[Node]:
        for r in self.roots:
            yield from r.walk()


def parse(s: str, starts: Sequence[chess.Board] = (), choices: Optional[Dict[int, int]] = None,
          open_starts: Sequence[chess.Board] = (), links: Sequence[Tuple[Optional[int], bool, bool]] = (),
          figurines: Optional[Dict[int, Figurine]] = None) -> Tree:
    """The tree of moves of the text. `choices`: for the places where more than
    one move fits the text (by their offset), which one to take. `open_starts`:
    the diagrams without a caption, roots after the `starts`. `figurines`: the
    piece the shape of a figurine looks like, by the place of its sign."""
    choices = choices or {}
    figurines = figurines or {}
    letters = _uses_letters(s)
    opened = [Node(b.copy()) for b in open_starts]
    for x in opened:
        x.from_diagram = True
    tree = Tree([Node(chess.Board())] + [Node(b.copy()) for b in starts] + opened)
    # the first starts: positions of the page before, each with the one before
    # it in its game (its index among the starts), whether it is on the main
    # line and whether moves follow it there (a line not open)
    for k, (before, main, more) in enumerate(links):
        tree.roots[1 + k].main = main
        tree.roots[1 + k].closed = more
        if before is not None:
            tree.roots[1 + k].above = tree.roots[1 + before]
    node, in_moves, i = tree.roots[0], False, 0
    stack: List[Node] = []            # open parentheses: where the line resumes
    # where the text is a little table of moves (between TABLE_START and
    # TABLE_END): its moves are the main line, wherever the text gave others first
    # (or in bold)
    in_table, table = False, []
    for ch in s:
        in_table = (in_table or ch in (TABLE_START, BOLD_START)) and ch not in (TABLE_END, BOLD_END)
        table.append(in_table)
    starts_piece = {k for k, ch in enumerate(s) if ch == TABLE_START}
    for mark in (TABLE_START, TABLE_END, BOLD_START, BOLD_END):
        s = s.replace(mark, " ")        # same places
    last_table: Optional[Node] = None     # after the last move of a little table
    # after the last move of the main line read (in a table, in bold): where
    # the main line the text is about stands; at first, where the page before
    # left its main line
    spine: Optional[Node] = max((r for r in tree.roots if r.main), key=lambda r: r.ply, default=None)
    last_number: Optional[int] = None     # where the last move number read ends
    while i < len(s):
        if i in starts_piece and not in_moves and last_table is not None and not _number(s, i + 1):
            # a move alone in its column, its number lost by the reader
            # ("1. ..." over "g3"): the answer to the last move of the table
            if _moves_here(last_table.board, s, i + 1, letters, figurines):
                node, in_moves = last_table, True
                i += 1
                continue
        if s[i] == "(" and not s.startswith("(D", i):
            stack.append(node)
        elif s[i] == ")" and stack:
            node.closed = True
            node = stack.pop()
        m = _number(s, i)
        if m and not m.group(2) and last_number is not None and not s[last_number:i].strip():
            # a number without its dot right after a move number ("13. 04
            # Cg4"): the move, read badly, not a number
            i, in_moves = m.end(), False
            continue
        if m:
            n, black = int(m.group(1)), _black(m)
            ply = 2 * (n - 1) + black
            cand = [x for x in tree.nodes() if x.ply == ply]
            if not cand or not any(_simulate(x, s, m.end(), letters=letters, figurines=figurines) for x in cand):
                # the photo may have cut the first digit: 2... for 22...
                longer = {2 * (N - 1) + black for N in range(n + 1, 200) if str(N).endswith(str(n))}
                others = [x for x in tree.nodes() if x.ply in longer]
                if others:
                    cand = others
            if cand:
                end = m.end()
                # in parentheses, the line being read first (the moves that
                # led there: "(a volte si gioca anche 5... Cf6 ..., oppure
                # 5... Ad7" are other answers to the same 5th move); then a
                # line still open (a number that comes back after a variation
                # goes on with the line, not with the variation whose move it
                # has already given; a line in parentheses is closed); a
                # number in bold then goes on with the main line as far as it
                # was read ("5... Ad7" after 5. c3, past the variations
                # between: the positions of the page before are all open
                # here); then the nearest; a diagram without caption last (in
                # a game book it shows a position of the game)
                line = _chain(node) if stack else set()
                main = _chain(spine) if table[m.start()] else set()

                def rank(x: Node):
                    return (x.from_diagram, id(x) not in line, bool(x.children) or x.closed,
                            id(x) not in main, _distance(node, x), x.order)

                cand.sort(key=rank)
                # and the positions the moves of this page reached, and its
                # diagrams, even past many open ones of other games (the page
                # before left ninety)
                cand = (cand[:6] + [x for x in cand[6:] if x.parent is not None and not x.from_diagram][:6]
                        + [x for x in cand[6:] if x.from_diagram])
                scores = [_simulate(x, s, end, letters=letters, figurines=figurines) for x in cand]
                best = max(scores)
                if best > 0:
                    # the nearest that reads almost as far as the best
                    k = next(k for k, v in enumerate(scores) if v >= max(min(1, best), best - 1))
                    node, in_moves, i = cand[k], True, end
                    last_number = end
                    continue
            i = last_number = m.end()
            in_moves = False
            continue
        if in_moves:
            options = _moves_here(node.board, s, i, letters, figurines)
            if options:
                pick = options[0]
                doubt = None
                if len(options) > 1:
                    tree.choices.append((i, options))
                    chosen = choices.get(i, 0) % len(options)
                    pick = options[chosen]
                    if (pick.hint == PIECE_HINT and pick.piece is None) or (pick.hint == NO_PIECE and pick.piece):
                        tree.against += 1
                    looks, nots = figurines.get(pick.at, (None, frozenset())) if pick.at is not None \
                        else (None, frozenset())
                    if pick.piece and not letters and ((looks and pick.piece != looks) or pick.piece in nots):
                        tree.against += 0.5         # another piece than its shape
                    if chosen:
                        tree.against += 0.02
                    elif options[0].key[:2] == options[1].key[:2]:
                        # nothing in the text or the picture told them apart
                        doubt = " or ".join(node.board.san(o.move) for o in options[:3])
                node = node.child(pick.move)
                last_number = None
                if pick.at is not None and pick.piece:
                    node.glyph = pick.at
                    # the only piece the move can be here: its shape is that piece's
                    if {o.piece for o in options if o.piece} == {pick.piece}:
                        node.sure = pick.piece
                if table[i]:
                    # the main line: first among the moves of its position
                    # (the first the book gives in bold, if it gives more: "9.
                    # Ae3", then "9. d5!?")
                    brothers = node.parent.children
                    if not any(b.main for b in brothers if b is not node):
                        brothers.insert(0, brothers.pop(brothers.index(node)))
                    node.main = True
                    last_table = spine = node
                node.printed = s[i:pick.end].strip().replace(PIECE_HINT, "?").replace(NO_PIECE, "")
                if doubt and choices.get(i) is None:
                    node.doubt = doubt
                tree.read += 1
                i = _after_move(s, pick.end)
                continue
            in_moves = False
        i += 1
    return tree


def _same_squares(a: chess.Board, b: chess.Board) -> int:
    return sum(a.piece_at(q) == b.piece_at(q) for q in chess.SQUARES)


def _score(tree: Tree, diagrams: Sequence[chess.Board]) -> float:
    """Moves read, minus the choices against the picture, plus, for every
    diagram of the page, the squares in common with the closest position (not
    the diagram itself, put as a root to start from)."""
    nodes = [x for x in tree.nodes() if not x.from_diagram]
    return tree.read - 0.5 * tree.against + sum(max(_same_squares(x.board, d) for x in nodes) for d in diagrams)


def reconstruct(s: str, starts: Sequence[chess.Board] = (), diagrams: Sequence[chess.Board] = (),
                tick: Optional[Callable[[], None]] = None, seconds: float = SEARCH_SECONDS,
                open_starts: Sequence[chess.Board] = (), links: Sequence[Tuple[Optional[int], bool, bool]] = (),
                figurines: Optional[Dict[int, Figurine]] = None) -> Tree:
    """The tree of the text, choosing where it is ambiguous the readings that
    get closest to the diagrams: one choice changed at a time, then two."""
    choices: Dict[int, int] = {}
    tree = parse(s, starts, open_starts=open_starts, links=links, figurines=figurines)
    best = _score(tree, diagrams)
    deadline = time.monotonic() + seconds
    changed = True
    while changed and time.monotonic() < deadline:
        changed = False
        singles = [((k, alt),) for k, opts in tree.choices for alt in range(len(opts)) if alt != choices.get(k, 0)]
        pairs = [(a, b) for (a,), (b,) in itertools.combinations(singles, 2)
                 if a[0] != b[0] and abs(a[0] - b[0]) < 300]
        for group in (singles, pairs):
            better = None
            for change in group:
                if time.monotonic() > deadline:
                    break
                if tick:
                    tick()
                trial = dict(choices)
                trial.update(change)
                t2 = parse(s, starts, trial, open_starts, links, figurines)
                sc = _score(t2, diagrams)
                if sc > best + 1e-9 and (better is None or sc > better[0]):
                    better = (sc, trial, t2)
            if better:
                best, choices, tree = better
                changed = True
                break
    return tree


# ------------------------------------------------------------------ the games

@dataclass
class PageMoves:
    games: List[chess.pgn.Game]           # the games that start on this page
    continued: List[Tuple[int, Node]]     # (index in `before`, the moves that follow it here)
    moves: int
    doubtful: int
    diagrams_found: int        # diagrams of the page matched by a position of the tree
    diagrams: int
    text: str
    last: Optional[chess.Board] = None    # the position after the last move read
    # the diagrams of the page the text neither starts from nor reaches: their
    # moves may be on the next page (Keres: the lower half of diagram 56)
    left: List[int] = field(default_factory=list)
    # the shapes of the figurines of the page whose piece the rules told:
    # (shape, piece), for the book to learn
    figurines: List[Tuple[np.ndarray, str]] = field(default_factory=list)


def looks_like(shape: np.ndarray, known: Sequence[Tuple[np.ndarray, str]]) -> Optional[str]:
    """The piece a figurine's shape is, from the shapes known: the FIGURINE_VOTES
    nearest vote, the nearer the more; a piece is said when it has
    FIGURINE_SHARE of the votes (a shape learned with the wrong piece, where the
    reading went wrong, is outvoted). None when they do not agree."""
    near = sorted((float(np.abs(other - shape).mean()), piece) for other, piece in known
                  if other.shape == shape.shape)[:FIGURINE_VOTES]
    if len(near) < 3:
        return None
    votes: Dict[str, float] = {}
    for d, piece in near:
        votes[piece] = votes.get(piece, 0.0) + 1.0 / (d + 0.05)
    piece, best = max(votes.items(), key=lambda kv: kv[1])
    return piece if best >= FIGURINE_SHARE * sum(votes.values()) else None


def unlike(shape: np.ndarray, known: Sequence[Tuple[np.ndarray, str]]) -> FrozenSet[str]:
    """The pieces a figurine's shape is not: farther than FIGURINE_UNLIKE from
    every shape known of them, three at least (the rook of "8. Te1", when the
    book has shown no rook yet whose piece the rules told)."""
    nearest: Dict[str, float] = {}
    count: Dict[str, int] = {}
    for other, piece in known:
        if other.shape == shape.shape:
            d = float(np.abs(other - shape).mean())
            nearest[piece] = min(d, nearest.get(piece, 1e9))
            count[piece] = count.get(piece, 0) + 1
    return frozenset(p for p, d in nearest.items() if count[p] >= 3 and d > FIGURINE_UNLIKE)


def _graft(tree: Tree, keep: Optional[set] = None) -> List[Node]:
    """A start that is a position already reached from another start (the
    diagram of a game shown earlier) gives its moves to that position. The
    roots in `keep` (ids: the positions of the page before) stay roots."""
    roots = [tree.roots[0]]
    for r in tree.roots[1:]:
        key = r.board.board_fen(), r.board.turn
        twin = None
        if not (keep and id(r) in keep):
            twin = next((x for root in roots for x in root.walk()
                         if (x.board.board_fen(), x.board.turn) == key), None)
        if twin is None:
            roots.append(r)
            continue
        for c in r.children:
            c.parent = twin
            twin.children.append(c)
    return [r for r in roots if r.children]


def _add_moves(pgn_node: chess.pgn.GameNode, node: Node, note: Optional[str] = None) -> None:
    for c in node.children:
        child = pgn_node.variation(c.move) if pgn_node.has_variation(c.move) else pgn_node.add_variation(c.move)
        notes = [note] if note else []
        if c.doubt:
            notes.append(f"check: printed '{c.printed}', could be {c.doubt}")
        if c.diagram is not None:
            notes.append(f"diagram {c.diagram + 1} of {c.diagram_page}" + (
                f": it differs in {c.diagram_differs} square(s), check the moves before"
                if c.diagram_differs else ""))
        if notes:
            child.comment = "; ".join(([child.comment] if child.comment else []) + notes)
        _add_moves(child, c)


def _to_game(root: Node, headers: Dict[str, str]) -> chess.pgn.Game:
    game = chess.pgn.Game()
    for k, v in headers.items():
        game.headers[k] = v
    if root.board.fen() != chess.STARTING_FEN:
        game.setup(root.board)
    _add_moves(game, root)
    return game


def extend(pgn_node: chess.pgn.GameNode, root: Node, note: Optional[str] = None) -> None:
    """Adds to a game already saved the moves that continue it on the next
    page (`root`: from PageMoves.continued); `note` goes on the first of them."""
    _add_moves(pgn_node, root, note)


def _key(board: chess.Board) -> Tuple[str, bool]:
    return board.board_fen(), board.turn


def moves_from_text(text: str, starts: Sequence[Tuple[int, chess.Board]] = (),
                    diagrams: Sequence[chess.Board] = (), headers: Optional[Dict[str, str]] = None,
                    tick: Optional[Callable[[], None]] = None,
                    before: Sequence[chess.Board] = (), page_name: str = "the page",
                    open_starts: Sequence[Tuple[int, chess.Board]] = (),
                    before_links: Sequence[Tuple[Optional[int], bool, bool]] = (),
                    glyphs: Optional[Dict[int, np.ndarray]] = None,
                    known: Sequence[Tuple[np.ndarray, str]] = ()) -> PageMoves:
    """The games of a text. `starts`: (index of the diagram, position) the
    captions start from; `diagrams`: the positions of the page; `before`: the
    positions of the page before, best first (where its last line stopped),
    from which the moves of this page can go on; `page_name`: how the
    comments name the page; `open_starts`: (index, position) of the diagrams
    without a caption, from which the text may start too (a book of endings
    or studies: "1. Ra5!" under the diagram); `before_links`: for each of
    `before`, the index in `before` of the position before it in its game
    (None: not there), whether it is on the main line and whether moves follow
    it there: a variation of an opening book goes back to it ("2) 5. A:c6+" on
    the page after 5. c3). `glyphs`: the shapes of the figurines the reader
    lost, by the place of their sign in the text (glyph_text); `known`: the
    shapes the book's figurines have, with their piece, as learned so far.
    Where the rules leave one piece only, the shape is learned (with those
    of the book) and tells the piece where they leave more ("8. Te1", where
    the knight of f3 could go too)."""
    kept = [(i, b) for i, b in enumerate(before) if _key(b) != _key(chess.Board())]
    start_index = {k for k, _ in starts}
    opened = [(k, b) for k, b in open_starts if k not in start_index]
    # and the same diagrams with the other side to move, after them: a book of
    # endings tells what happens then too ("Se invece muove il Bianco è
    # patta. 1. Rh1!")
    for k, b in list(opened):
        other = b.copy(stack=False)
        other.turn = not b.turn
        other.ep_square = None
        if other.is_valid():
            opened.append((k, other))
    boards = list(diagrams)
    # how the positions of the page before follow one another, the main line
    links: List[Tuple[Optional[int], bool, bool]] = []
    if before_links:
        place = {i: n for n, (i, _) in enumerate(kept)}
        for i, _ in kept:
            up, main, more = before_links[i]
            links.append((place.get(up) if up is not None else None, main, more))
    roots = [b for _, b in kept] + [b for _, b in starts]
    figurines: Dict[int, Figurine] = {}
    learned: List[Tuple[np.ndarray, str]] = []
    shapes = bool(glyphs) and not _uses_letters(text)
    if shapes:
        # the figurines whose piece the rules tell, in a first reading
        first = parse(text, roots, open_starts=[b for _, b in opened], links=links)
        sure = {x.glyph: x.sure for x in first.nodes() if x.sure and x.glyph in glyphs}
        examples = list(known) + [(glyphs[at], piece) for at, piece in sorted(sure.items())]
        for at, shape in glyphs.items():
            piece = sure.get(at) or looks_like(shape, examples)
            nots = frozenset() if piece else unlike(shape, examples)
            if piece or nots:
                figurines[at] = (piece, nots)
    tree = reconstruct(text, roots, boards, tick,
                       open_starts=[b for _, b in opened], links=links, figurines=figurines)
    if shapes:
        # the book learns from the reading chosen, the diagrams seen
        sure = {x.glyph: x.sure for x in tree.nodes() if x.sure and x.glyph in glyphs}
        learned = [(glyphs[at], piece) for at, piece in sorted(sure.items())]
    continuation = {id(tree.roots[1 + n]): i for n, (i, _) in enumerate(kept)}
    first_open = 1 + len(kept) + len(starts)
    # a diagram the moves of the text reach is a diagram of the game, not a
    # start: what was read from it is a number met by chance. Its own moves
    # coming back to it do not count (Keres 62: "3. Re3, back to the
    # position of the diagram with Black to move")
    reached: Dict[str, set] = {}
    for root in tree.roots:
        for x in root.walk():
            if x.parent is not None and not x.from_diagram:
                reached.setdefault(x.board.board_fen(), set()).add(id(root))
    for r in tree.roots[first_open:]:
        if reached.get(r.board.board_fen(), set()) - {id(r)}:
            r.children = []
    # a diagram the text started from is found
    start_index |= {k for (k, _), r in zip(opened, tree.roots[first_open:]) if r.children}
    # which diagram each position shows (those not used as a start)
    found = 0
    left = []
    nodes = [x for x in tree.nodes() if x.parent is not None]
    for k, d in enumerate(boards):
        if k in start_index:
            found += 1
            continue
        if not nodes:
            left.append(k)
            continue
        best = max(nodes, key=lambda x: _same_squares(x.board, d))
        same = _same_squares(best.board, d)
        if same >= 60:
            best.diagram = k
            best.diagram_differs = 64 - same
            best.diagram_page = page_name
            found += 1
        else:
            left.append(k)
        if same == 64:
            # the moves that lead to the diagram are confirmed by it
            x = best
            while x is not None:
                x.doubt = None
                x = x.parent
    games, continued = [], []
    for r in _graft(tree, keep=set(continuation)):
        if id(r) in continuation:
            continued.append((continuation[id(r)], r))
        else:
            games.append(_to_game(r, headers or {}))
    moves = sum(1 for _ in nodes)
    doubtful = sum(1 for x in nodes if x.doubt)
    last = max(nodes, key=lambda x: x.order).board if nodes else None
    return PageMoves(games, continued, moves, doubtful, found, len(diagrams), text, last, left, learned)


def read_page_moves(page: Image.Image, diagrams: Sequence[Tuple[Box, chess.Board]],
                    headers: Optional[Dict[str, str]] = None,
                    tick: Optional[Callable[[], None]] = None,
                    before: Sequence[chess.Board] = (), page_name: str = "the page",
                    lines: Optional[Sequence[TextLine]] = None,
                    carried: Sequence[chess.Board] = (),
                    before_links: Sequence[Tuple[Optional[int], bool, bool]] = (),
                    known: Sequence[Tuple[np.ndarray, str]] = ()) -> PageMoves:
    """The games of a page: its text read, its diagrams (box on the page, and
    the position read from it) to start from and to check against; `before`
    and `page_name` as in moves_from_text; `lines`: the text, when it was
    read already (read_lines); `carried`: the diagrams the page before left
    without moves (PageMoves.left), from which the text may start too;
    `before_links` and `known` (the shapes of the book's figurines) as in
    moves_from_text."""
    if lines is None:
        lines = read_lines(page, [b for b, _ in diagrams])
    text, glyphs = glyph_text(lines)
    starts = caption_starts(lines, diagrams)
    captioned = {k for k, _ in starts}
    open_starts = [(k, b) for k, (_, b) in enumerate(diagrams) if k not in captioned and b.is_valid()]
    open_starts += [(len(diagrams) + i, b) for i, b in enumerate(carried) if b.is_valid()]
    return moves_from_text(text, starts, [b for _, b in diagrams],
                           headers, tick, before, page_name, open_starts, before_links, glyphs, known)
