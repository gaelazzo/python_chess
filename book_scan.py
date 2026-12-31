"""book_scan.py -- read the diagrams of a printed chess book from scanned pages.

The user scans (or photographs) the pages of a book he owns; this module finds
the diagrams on each page and reads their positions, so that he can study the
book in the trainer instead of setting every position up by hand. Everything
runs locally (numpy + Pillow), no service is involved.

How it reads a diagram:

- the light of the page is evened out (a photo is darker toward the spine);
- the diagram is a large group of ink -- the dark frame, with the hatched
  squares hanging on it -- whose four corners make a roughly square shape:
  straight on a scan, turned or in perspective on a photo -- `find_diagrams`;
- the four corners are pulled back to a square and the frame is cut away --
  `board_image`;
- a square is empty or not: on a light square any dark ink is a piece; on a
  dark square, averaged over a few lines, the hatching is an even grey while a
  piece brings its white halo and its black parts; on a page that bends the
  grid drifts a little, so the window of each square is also tried moved by a
  few pixels -- `occupancy`;
- which piece it is, by the nearest template, the templates being the squares of
  the diagrams the user has already confirmed for THIS book (`BookProfile`):
  every book prints its pieces in its own font, but always the same way, so a
  few confirmed diagrams are enough. The first diagram of a book has no
  templates: the occupied squares are only marked, and the user places the
  pieces; from then on the profile learns.

Measured on a page of a 1995 book (9 diagrams), with the templates of the other
8 diagrams: scanned, 576 squares out of 576 right; in four simulated phone
photos of it (perspective, turned up to 12 degrees, the page bent toward the
spine, uneven light, blur), 0 squares wrong. On thirteen real phone photos of
five books (84 diagrams, one of them under the shadow of a hand) every diagram
is found and nothing else; a new user corrects, diagram after diagram:
96 squares over the 39 diagrams of the 1995 book (19 on the very first, when no
piece is known yet; 16 not marked as doubtful); 8 over the 9 of an endgame
book; 101 over the 27 of a photocopy with stippled squares (2 not marked); 26
over 3 of a game book; 70 over the 6 of a book printed in colour (5 not marked;
52 on the photo where the page curls).

Public API:
    load_pages(path) -> list[Image]               # an image file, or a PDF of scans
    find_diagrams(page) -> list[Found]             # corners of every frame, reading order
    board_image(page, found) -> Image              # the 8x8 squares, straightened
    BookProfile.load(path) / .save(path)
    BookProfile.read(board_image) -> Reading       # placement + doubtful squares
    BookProfile.learn(board_image, board, squares) # after the user confirmed it
    parts(board_image, board) -> two SquareSets or None   # a diagram with two positions
    only(board, squares) -> chess.Board            # one of them
    guess_turn(board, evaluate) -> chess.Color     # who is to move

Two positions on one board: some books (Keres's endings) draw a line across the
board between two ranks and set a different position on either side. The line
is found on the straightened diagram (`divider`); without a line, two kings of
each side apart say the same (`kings_apart`).
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

import chess
import numpy as np
from PIL import Image, ImageFilter, ImageOps

# Every square is reduced to TILE x TILE by averaging: at this size the hatching
# of the dark squares becomes an even grey, while the shape of a piece stays.
TILE = 8
# Only the centre of each square is compared: the borders carry the grid lines
# and a few pixels of misalignment.
INSET = 0.10
# Templates kept for every (piece, square colour): enough for the small
# differences of print and scan, and for a look the book prints rarely (the
# piece that has just moved, with a thicker outline), which with 8 the common
# pawns pushed out within two diagrams. Measured on five books, with the
# templates of the other diagrams of the same book: with 12 instead of 8, 6
# squares wrong fewer on the 1995 book, 5 on the colour one, 2 on the
# photocopy; 16 no better than 12.
MAX_TEMPLATES = 12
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
# The occupancy thresholds, measured on 44 diagrams of two books: a page
# scanned, four simulated photos of it, three phone photos (one page sharp, one
# with its left column out of focus, one bending toward the spine). With these
# the empty and occupied squares were all told apart except on the two diagrams
# where the page curls, and on six squares along the blurred edge of the photo.
# (Light: empty <= 0.145 in 99 cases out of 100, occupied >= 0.207; dark: empty
# <= 0.30, occupied >= 0.224.) Used until the book's own confirmed diagrams
# say otherwise (BookProfile.threshold).
DEFAULT_THRESHOLDS = {"l": 0.16, "d": 0.21}
# A pixel is part of a piece when it is this far from the ground of its square
# (0..1): the paper, or the grey of the hatching.
OCCUPANCY_DEVIATION = 0.10

# A line drawn across the board between two ranks (or two files) divides one
# diagram into two positions: Keres prints two endings on one board this way.
# Along the border, on the light squares, from edge to edge, the line darkens
# all the width; pieces never reach the edges of their square. Measured on the
# 94 diagrams of the photos and scans of six books: 1.0 on the divided one, at
# most 0.62 on the other 93 (a row of pawns standing on the light squares).
DIVIDER_SHARE = 0.85

# The paper is estimated as the brightest value within this many blocks of 8
# pixels. On the whole page a small window, to follow the sharp edge of a
# hand's shadow (with 9 a diagram under that edge was joined to the rest of the
# photo); on one diagram a larger one, which reads the squares better.
FLATTEN_WINDOW_PAGE = 5
FLATTEN_WINDOW_BOARD = 9
# The occupancy values seen on a book's confirmed squares are kept in this
# many steps between 0 and 1.
HIST_BINS = 50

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
            # a phone photo says how the phone was held: turned as it was seen
            pages.append(ImageOps.exif_transpose(img.copy()))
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


def _inner(dark: np.ndarray, box: Box) -> Box:
    """Inside the frame: steps in while rows / columns are almost all ink."""
    x0, y0, x1, y1 = box
    sub = dark[y0:y1, x0:x1]

    # A line of the frame is (almost) all ink. The cut goes past the LAST such
    # line within the outer twentieth -- the box may start a pixel or two before
    # the frame (a skewed scan) -- and then past at most two more lines still
    # mostly ink: the frame's inner edge, blurred by the scan or the camera. Not
    # further: on a blurred photo the hatching turns into an even grey, and a
    # file of dark squares is half ink.
    def cut(profile):
        outer = profile[:max(3, len(profile) // 20)]
        frame = np.where(outer > 0.8)[0]
        if not len(frame):
            return 0
        i = int(frame[-1]) + 1
        for _ in range(2):
            if i < len(profile) and profile[i] > 0.6:
                i += 1
        return i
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


Point = Tuple[float, float]


@dataclass
class Found:
    """A diagram found on a page: the corners of its frame (top-left, top-right,
    bottom-right, bottom-left, in page pixels) and the box around them. On a
    scan the corners make a rectangle; on a photo any four-sided shape."""
    quad: Tuple[Point, Point, Point, Point]
    box: Box


def _flatten(grey: np.ndarray, window: int = FLATTEN_WINDOW_BOARD) -> np.ndarray:
    """Evens out the light of a photo: every pixel against the paper around it
    (the brightest values within `window` blocks, smoothed). A scan comes out
    almost unchanged; a photo with a shadow toward the spine comes out as an
    even page."""
    h, w = grey.shape
    k = 8
    small = Image.fromarray(grey).resize((max(1, w // k), max(1, h // k)), Image.BOX)
    paper = small.filter(ImageFilter.MaxFilter(window)).filter(ImageFilter.GaussianBlur(window / 3))
    paper = np.asarray(paper.resize((w, h), Image.BILINEAR), dtype=np.float32)
    out = grey.astype(np.float32) / np.maximum(paper, 1.0) * 255.0
    return np.clip(out, 0, 255).astype(np.uint8)


def _components(mask: np.ndarray) -> List[dict]:
    """The connected groups of ink (8 neighbours), each with its box and the
    four points that stick out most along the diagonals: the corners of a
    four-sided shape, even when it is turned or seen in perspective."""
    parent: List[int] = []

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    runs: List[Tuple[int, int, int, int]] = []        # y, start, end (excluded), id
    previous: List[Tuple[int, int, int]] = []          # start, end, id
    for y in range(mask.shape[0]):
        d = np.diff(np.concatenate(([0], mask[y].astype(np.int8), [0])))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        current = []
        j = 0
        for a, b in zip(starts.tolist(), ends.tolist()):
            while j < len(previous) and previous[j][1] < a:      # ends before this one (diagonal: end == a touches)
                j += 1
            me = len(parent)
            parent.append(me)
            k = j
            while k < len(previous) and previous[k][0] <= b:
                ra, rb = find(previous[k][2]), find(me)
                if ra != rb:
                    parent[rb] = ra
                k += 1
            current.append((a, b, me))
            runs.append((y, a, b, me))
        previous = current
    groups: Dict[int, dict] = {}
    for y, a, b, i in runs:
        g = groups.get(find(i))
        last = b - 1
        if g is None:
            groups[find(i)] = g = {"x0": a, "x1": b, "y0": y, "y1": y + 1, "n": 0,
                                   "tl": (a + y, a, y), "br": (last + y, last, y),
                                   "tr": (last - y, last, y), "bl": (a - y, a, y)}
        g["x0"], g["x1"], g["y1"] = min(g["x0"], a), max(g["x1"], b), y + 1
        g["n"] += b - a
        if a + y < g["tl"][0]:
            g["tl"] = (a + y, a, y)
        if last + y > g["br"][0]:
            g["br"] = (last + y, last, y)
        if last - y > g["tr"][0]:
            g["tr"] = (last - y, last, y)
        if a - y < g["bl"][0]:
            g["bl"] = (a - y, a, y)
    return list(groups.values())


def _edge_is_ink(dark: np.ndarray, p0: Point, p1: Point, reach: int) -> float:
    """The share of points along a side that have ink within `reach` pixels."""
    h, w = dark.shape
    hits = 0
    samples = 40
    for t in np.linspace(0.05, 0.95, samples):
        x, y = int(p0[0] + (p1[0] - p0[0]) * t), int(p0[1] + (p1[1] - p0[1]) * t)
        hits += bool(dark[max(0, y - reach):min(h, y + reach + 1), max(0, x - reach):min(w, x + reach + 1)].any())
    return hits / samples


def find_diagrams(page: Image.Image) -> List[Found]:
    """The diagrams of a page, top to bottom and left to right.

    A diagram is a large group of ink (the frame, with the hatched squares
    hanging on it) whose four corners make a roughly square shape with ink all
    along its sides. The search runs on the page reduced to at most 1400
    pixels; the corners are given back in page pixels."""
    grey = _flatten(_grey(page), FLATTEN_WINDOW_PAGE)
    h, w = grey.shape
    scale = min(1.0, 1400 / max(h, w))
    small = grey if scale == 1.0 else np.asarray(
        Image.fromarray(grey).resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.BOX))
    sh, sw = small.shape
    # One threshold for the whole photo is not enough: where the photo is out
    # of focus the frame is only grey and breaks up. The paper is 255 after
    # _flatten, so the frames are also looked for at 85% and 75% of the paper;
    # a diagram found at more than one threshold is kept once (the first).
    otsu = _ink_threshold(small)
    thresholds = [otsu] + [t for t in (int(255 * 0.75), int(255 * 0.85)) if t > otsu + 10]
    kept: List[Found] = []
    for threshold in thresholds:
        dark = small < threshold
        found: List[Found] = []
        for g in _components(dark):
            bw, bh = g["x1"] - g["x0"], g["y1"] - g["y0"]
            if min(bw, bh) < 0.06 * max(sw, sh) or max(bw, bh) > 0.8 * min(sw, sh):
                continue
            if not 0.6 <= bw / bh <= 1.6:
                continue
            quad = tuple((float(g[c][1]), float(g[c][2])) for c in ("tl", "tr", "br", "bl"))
            sides = [float(np.hypot(quad[i][0] - quad[(i + 1) % 4][0], quad[i][1] - quad[(i + 1) % 4][1]))
                     for i in range(4)]
            if min(sides) <= 0 or max(sides) / min(sides) > 1.4:
                continue
            # on a page bending toward the spine the sides of the frame bow:
            # the ink is looked for up to 6% of the side away from the straight line
            reach = max(2, int(min(sides) * 0.06))
            if min(_edge_is_ink(dark, quad[i], quad[(i + 1) % 4], reach) for i in range(4)) < 0.85:
                continue
            full = tuple((x / scale, y / scale) for x, y in quad)
            xs, ys = [p[0] for p in full], [p[1] for p in full]
            found.append(Found(full, (int(min(xs)), int(min(ys)), int(np.ceil(max(xs))), int(np.ceil(max(ys))))))
        # a shape inside another one is part of it; one that overlaps a diagram
        # already kept is the same diagram
        found.sort(key=lambda f: -(f.box[2] - f.box[0]))
        for f in found:
            if not any(_inside(f.box, k.box) or _overlap(f.box, k.box) > 0.5 for k in kept):
                kept.append(f)
    return _reading_order(kept)


def _inside(a: Box, b: Box) -> bool:
    return b[0] <= a[0] and b[2] >= a[2] and b[1] <= a[1] and b[3] >= a[3]


def _overlap(a: Box, b: Box) -> float:
    """The shared area over the smaller of the two boxes."""
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    if w <= 0 or h <= 0:
        return 0.0
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return w * h / smaller


def _reading_order(found: List[Found]) -> List[Found]:
    """Rows of diagrams top to bottom, each left to right, along the page: on a
    photo the page may be turned, so the centres are first turned back by the
    slant of the frames' top sides."""
    if not found:
        return []
    slant = float(np.median([np.arctan2(f.quad[1][1] - f.quad[0][1], f.quad[1][0] - f.quad[0][0]) for f in found]))
    c, s = np.cos(-slant), np.sin(-slant)

    def centre(f):
        x = sum(q[0] for q in f.quad) / 4
        y = sum(q[1] for q in f.quad) / 4
        return x * c - y * s, x * s + y * c

    items = sorted(((centre(f), f) for f in found), key=lambda t: t[0][1])
    side = float(np.median([f.box[2] - f.box[0] for f in found]))
    rows: List[list] = []
    for (x, y), f in items:
        if rows and abs(rows[-1][0][0][1] - y) < side / 2:
            rows[-1].append(((x, y), f))
        else:
            rows.append([((x, y), f)])
    return [f for row in rows for _, f in sorted(row, key=lambda t: t[0][0])]


def _perspective(dst: List[Point], src: List[Point]) -> List[float]:
    """The coefficients of Image.transform(PERSPECTIVE): output point -> page point."""
    a, b = [], []
    for (x, y), (u, v) in zip(dst, src):
        a.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        b.append(u)
        a.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        b.append(v)
    return np.linalg.solve(np.array(a, dtype=float), np.array(b, dtype=float)).tolist()


Curve = Callable[[np.ndarray], np.ndarray]     # t in 0..1 -> points (n, 2)


def _frame_side(grey: np.ndarray, p0: Point, p1: Point, outward: np.ndarray, reach: int):
    """One side of the frame as a curve from p0 to p1. On a page bending toward
    the spine the side bows: along the straight line p0-p1, at 40 places, the
    frame is the first ink met coming from the paper outside (darker than half
    way between the paper and the darkest point there: a blurred frame is only
    grey); a parabola is fitted to those distances, leaving out what does not
    follow it (a label printed against the frame, a piece touching it). None if
    the side cannot be followed (cut by the edge of the photo, too few points)."""
    h, w = grey.shape
    a, b = np.array(p0, dtype=float), np.array(p1, dtype=float)
    steps = np.arange(reach, -reach - 1, -1)
    ts, cands = [], []
    for t in np.linspace(0.08, 0.92, 40):
        p = a + (b - a) * t
        xs = np.round(p[0] + outward[0] * steps).astype(int)
        ys = np.round(p[1] + outward[1] * steps).astype(int)
        inside = (xs >= 0) & (xs < w) & (ys >= 0) & (ys < h)
        if not inside.all():
            continue
        line = grey[ys, xs].astype(float)
        darkest = line.min()
        if darkest > 200:
            continue
        ink = line < (255 + darkest) / 2
        begins = np.where(ink & ~np.concatenate(([False], ink[:-1])))[0]   # where the ink runs begin, from outside
        ts.append(t)
        cands.append(steps[begins].astype(float))
    if len(ts) < 24:
        return None
    t_arr = np.array(ts)
    # from the line through the middle of the side, each round takes on every
    # line the run nearest the curve, and fits the curve again without the
    # points that stay far from it. The start is the run nearest the side found
    # by the corners, which is the frame at least in its middle: the first ink
    # from outside may be a caption printed close under the diagram, or the
    # shadow of the spine.
    middle = [c[np.argmin(np.abs(c))] for t, c in zip(ts, cands) if 0.3 <= t <= 0.7]
    coef = np.array([0.0, 0.0, float(np.median(middle))]) if middle else np.zeros(3)
    for degree in (1, 2, 2, 2):
        guess = np.polyval(coef, t_arr)
        s_arr = np.array([c[np.argmin(np.abs(c - g))] for c, g in zip(cands, guess)])
        res = np.abs(s_arr - guess)
        keep = res <= max(2.0, 2.5 * float(np.median(res)))
        if keep.sum() < 24:
            return None
        coef = np.polyfit(t_arr[keep], s_arr[keep], degree)
        if degree == 1:
            coef = np.concatenate(([0.0], coef))
    if np.abs(np.polyval(coef, np.linspace(0, 1, 11))).max() > reach:
        return None

    def curve(t: np.ndarray) -> np.ndarray:
        t = np.asarray(t, dtype=float)
        return a + np.outer(t, b - a) + np.outer(np.polyval(coef, t), outward)
    return curve


def _frame_edges(grey: np.ndarray, quad: List[Point]):
    """The four sides of the frame (top, right, bottom, left, each from corner to
    corner, the corners where two sides meet), or None when one of them cannot
    be followed: then the four corners are enough."""
    q = [np.array(p, dtype=float) for p in quad]
    centre = sum(q) / 4
    side = min(float(np.hypot(*(q[i] - q[(i + 1) % 4]))) for i in range(4))
    reach = max(3, int(side * 0.08))
    sides = []
    for i in range(4):
        p0, p1 = q[i], q[(i + 1) % 4]
        d = (p1 - p0) / np.hypot(*(p1 - p0))
        normal = np.array([d[1], -d[0]])
        if np.dot(normal, (p0 + p1) / 2 - centre) < 0:
            normal = -normal
        c = _frame_side(grey, tuple(p0), tuple(p1), normal, reach)
        if c is None:
            return None
        sides.append(c)
    # each corner is where the two sides meeting there cross: the corner found
    # first may be a label printed against the frame
    t = np.linspace(-0.25, 1.25, 301)
    ends, starts, corners = [None] * 4, [None] * 4, [None] * 4
    for i in range(4):
        before, after = sides[i - 1](t), sides[i](t)
        dist = np.hypot(before[:, None, 0] - after[None, :, 0], before[:, None, 1] - after[None, :, 1])
        j, k = np.unravel_index(int(np.argmin(dist)), dist.shape)
        if dist[j, k] > 3:
            return None
        ends[i - 1], starts[i] = t[j], t[k]
        corners[i] = (before[j] + after[k]) / 2

    def pinned(c, t0, t1, start, end):
        def curve(u):
            u = np.asarray(u, dtype=float)
            p = c(t0 + (t1 - t0) * u)
            s0, s1 = c(np.array([t0]))[0], c(np.array([t1]))[0]
            return p + np.outer(1 - u, start - s0) + np.outer(u, end - s1)
        return curve
    if any(ends[i] - starts[i] < 0.5 for i in range(4)):
        return None
    return [pinned(sides[i], starts[i], ends[i], corners[i], corners[(i + 1) % 4]) for i in range(4)]


def _unbend(grey: np.ndarray, edges, side: int) -> Image.Image:
    """The diagram stretched between its four curved sides into a square (a
    Coons patch): each point of the square takes the page point that the sides
    around it point to."""
    top, right, bottom, left = edges
    u = (np.arange(side) + 0.5) / side
    T, B = top(u), bottom(1 - u)                 # left to right
    L, R = left(1 - u), right(u)                 # top to bottom
    zero, one = np.array([0.0]), np.array([1.0])
    c00, c10, c11, c01 = top(zero)[0], top(one)[0], bottom(zero)[0], bottom(one)[0]
    uu, vv = np.meshgrid(u, u)                   # vv: rows
    U, V = uu[..., None], vv[..., None]
    P = ((1 - V) * T[None, :, :] + V * B[None, :, :] + (1 - U) * L[:, None, :] + U * R[:, None, :]
         - ((1 - U) * (1 - V) * c00 + U * (1 - V) * c10 + U * V * c11 + (1 - U) * V * c01))
    x, y = P[..., 0], P[..., 1]
    h, w = grey.shape
    x0 = np.clip(np.floor(x).astype(int), 0, w - 2)
    y0 = np.clip(np.floor(y).astype(int), 0, h - 2)
    fx, fy = np.clip(x - x0, 0, 1), np.clip(y - y0, 0, 1)
    g = grey.astype(np.float32)
    out = (g[y0, x0] * (1 - fx) * (1 - fy) + g[y0, x0 + 1] * fx * (1 - fy)
           + g[y0 + 1, x0] * (1 - fx) * fy + g[y0 + 1, x0 + 1] * fx * fy)
    outside = (x < 0) | (y < 0) | (x > w - 1) | (y > h - 1)
    out[outside] = 255
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def _straightness(img: Image.Image) -> float:
    """How straight the frame came out: on each side, among the outer twentieth,
    the band three lines thick that is most full of ink (1.0 = the frame runs
    all along it), the worst side."""
    g = np.asarray(img, dtype=np.uint8)
    dark = g < _ink_threshold(g)
    n = max(3, dark.shape[0] // 20)

    def best(lines):                      # lines: (n, length), from the outside in
        band = lines[:-2] | lines[1:-1] | lines[2:]
        return float(band.mean(axis=1).max())
    return min(best(dark[:n]), best(dark[::-1][:n]), best(dark.T[:n]), best(dark.T[::-1][:n]))


def board_image(page: Image.Image, found, size: int = 512) -> Image.Image:
    """The squares of a diagram (frame cut away), straightened, as a square grey
    image. `found` is a Found or, for a straight scan, a box (x0, y0, x1, y1)."""
    if isinstance(found, Found):
        quad = found.quad
    else:
        x0, y0, x1, y1 = found
        quad = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
    xs, ys = [q[0] for q in quad], [q[1] for q in quad]
    side_px = max(float(np.hypot(quad[i][0] - quad[(i + 1) % 4][0], quad[i][1] - quad[(i + 1) % 4][1]))
                  for i in range(4))
    # the light is evened out on the diagram with a margin of paper around it
    m = side_px * 0.15
    left, top = max(0, int(min(xs) - m)), max(0, int(min(ys) - m))
    right, bottom = min(page.width, int(max(xs) + m)), min(page.height, int(max(ys) + m))
    flat = _flatten(_grey(page.crop((left, top, right, bottom))))
    piece = Image.fromarray(flat)
    side = int(round(side_px))
    src = [(x - left, y - top) for x, y in quad]
    dst = [(0, 0), (side, 0), (side, side), (0, side)]
    straight = piece.transform((side, side), Image.PERSPECTIVE, _perspective(dst, src), Image.BICUBIC,
                               fillcolor=255)
    # on a bending page the four corners leave the sides bowed: the diagram is
    # also stretched between its curved sides, and the one whose frame comes
    # out straighter is kept
    edges = _frame_edges(flat, src)
    if edges is not None:
        unbent = _unbend(flat, edges, side)
        if _straightness(unbent) > _straightness(straight):
            straight = unbent
    g = np.asarray(straight, dtype=np.uint8)
    x0, y0, x1, y1 = _inner(g < _ink_threshold(g), (0, 0, side, side))
    return _regrid(straight.crop((x0, y0, x1, y1)).resize((size, size), Image.LANCZOS))


def _boundaries(profile: np.ndarray, n: int) -> Tuple[List[int], float, float]:
    """The 7 borders between the 8 files (or ranks) that sit on the strongest
    changes of light: each square between 0.6 and 1.4 of an eighth wide. With
    the score of those borders and of the evenly spaced ones."""
    w = n / 8.0
    lo, hi = int(0.6 * w), int(1.4 * w) + 1
    best = np.full((8, n + 1), -np.inf)
    back = np.zeros((8, n + 1), dtype=int)
    best[0, 0] = 0.0
    for i in range(1, 8):
        for p in range(n + 1):
            a, b = max(0, p - hi), p - lo
            if b < a:
                continue
            j = a + int(np.argmax(best[i - 1, a:b + 1]))
            if best[i - 1, j] > -np.inf:
                best[i, p] = best[i - 1, j] + profile[min(p, n - 1)]
                back[i, p] = j
    # the last square, from the 7th border to the end, also within the limits
    ends = [p for p in range(n - hi, n - lo + 1) if 0 <= p <= n and best[7, p] > -np.inf]
    if not ends:
        return [round(w * i) for i in range(1, 8)], 0.0, 0.0
    p = max(ends, key=lambda q: best[7, q])
    found = [p]
    for i in range(7, 1, -1):
        p = back[i, p]
        found.append(p)
    found = found[::-1]
    even = sum(profile[min(round(w * i), n - 1)] for i in range(1, 8))
    return found, float(sum(profile[p] for p in found)), float(even)


def _regrid(img: Image.Image) -> Image.Image:
    """Squares of equal size. Where the page bends into the spine, or curls at
    its edge, the files near it come out narrower than the others even once the
    frame is straight: the borders between the squares are found where light and
    dark squares meet (the hatching averaged away first), and every file and
    rank is stretched to an eighth. Only when those borders explain the picture
    clearly better than the even ones: a straight scan stays as it is."""
    g = np.asarray(img, dtype=np.float32) / 255.0
    n = g.shape[0]
    k = max(3, n // 40)
    s = _box_blur(g, k)
    d = max(1, n // 64)
    gx = np.zeros_like(s)
    gx[:, d:-d] = np.abs(s[:, 2 * d:] - s[:, :-2 * d])
    gy = np.zeros_like(s)
    gy[d:-d, :] = np.abs(s[2 * d:, :] - s[:-2 * d, :])
    cols, ecol, evcol = _boundaries(gx.mean(axis=0), n)
    rows, erow, evrow = _boundaries(gy.mean(axis=1), n)
    if ecol < 1.15 * evcol and erow < 1.15 * evrow:
        return img
    if ecol < 1.15 * evcol:
        cols = [round(n / 8 * i) for i in range(1, 8)]
    if erow < 1.15 * evrow:
        rows = [round(n / 8 * i) for i in range(1, 8)]
    target = np.arange(n) + 0.5
    eighths = np.linspace(0, n, 9)
    src_x = np.interp(target, eighths, [0] + cols + [n])
    src_y = np.interp(target, eighths, [0] + rows + [n])
    xi = np.clip(src_x.astype(int), 0, n - 1)
    yi = np.clip(src_y.astype(int), 0, n - 1)
    out = np.asarray(img)[yi[:, None], xi[None, :]]
    return Image.fromarray(out)


# ------------------------------------------------------------------------- squares

def square_colour(row: int, col: int) -> str:
    """'l' or 'd' for the square at screen row/col (row 0 = 8th rank, White at the bottom)."""
    return "l" if (row + col) % 2 == 0 else "d"


def _cores(board_img: Image.Image, shift: Tuple[int, int] = (0, 0)) -> List[np.ndarray]:
    """The 64 square centres, values 0..1, row 0 = 8th rank, a-file first;
    `shift` moves every window by (dx, dy) pixels, within the margin left out."""
    g = np.asarray(board_img.convert("L"), dtype=np.float32) / 255.0
    n = g.shape[0] / 8.0
    m = int(n * INSET)
    dx, dy = shift
    out = []
    for r in range(8):
        for c in range(8):
            y0, x0 = int(round(r * n)) + dy, int(round(c * n)) + dx
            y1, x1 = int(round((r + 1) * n)) + dy, int(round((c + 1) * n)) + dx
            out.append(g[max(0, y0 + m):y1 - m, max(0, x0 + m):x1 - m])
    return out


def _shifts(board_img: Image.Image) -> List[Tuple[int, int]]:
    """The small moves tried when matching: a straightened photo, or a page that
    bends, leaves a piece a few pixels off the centre of its square."""
    step = max(1, int(board_img.height / 8.0 * INSET / 2))
    return [(dx, dy) for dy in (-step, 0, step) for dx in (-step, 0, step)]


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


def _box_blur(a: np.ndarray, k: int) -> np.ndarray:
    """Mean over a k x k window (edges padded with their own values)."""
    p = np.pad(a, k // 2, mode="edge")
    c = np.cumsum(np.cumsum(np.pad(p, ((1, 0), (1, 0))), axis=0), axis=1)
    h, w = a.shape
    return (c[k:k + h, k:k + w] - c[:h, k:k + w] - c[k:k + h, :w] + c[:h, :w]) / (k * k)


def occupancy(core: np.ndarray, colour: str) -> float:
    """How much of a square is a piece: the share of pixels far from the ground
    of the square, the ground being what its border mostly is.

    On a light square the ground is the paper, and a white piece out of focus
    is only a light grey outline: any pixel clearly darker than the paper
    counts. On a dark (hatched) square the pixels are first averaged over a few
    hatching lines, so the hatching becomes an even grey -- sharp as in a scan
    or already blurred as in a photo -- while the white halo of a piece and its
    black parts stay far from it."""
    k = 3 if colour == "l" else max(3, core.shape[0] // 10)
    smooth = _box_blur(core, k)
    ring = np.ones_like(core, dtype=bool)
    e = max(1, core.shape[0] // 7)
    ring[e:-e, e:-e] = False
    ground = float(np.median(smooth[ring]))
    return float((np.abs(smooth - ground) > OCCUPANCY_DEVIATION).mean())


def _occupancies(board_img: Image.Image) -> List[float]:
    """The occupancy of the 64 squares, each the lowest over the window moved up
    to the margin: on a bent page the grid drifts and a window may take a strip
    of the next square, which makes an empty square look occupied; moved, it
    finds a place all inside, while a piece stays inside the window anyway."""
    step = max(1, int(board_img.height / 8.0 * INSET))
    moved = [_cores(board_img, (dx, dy)) for dy in (-step, 0, step) for dx in (-step, 0, step)]
    return [min(occupancy(cores[i], square_colour(*divmod(i, 8))) for cores in moved) for i in range(64)]


def _tile(core: np.ndarray) -> np.ndarray:
    img = Image.fromarray((core * 255).astype(np.uint8)).resize((TILE, TILE), Image.BOX)
    return np.asarray(img, dtype=np.float32) / 255.0


# ------------------------------------------------------------------- two positions

# Where a diagram is divided: ("rank", k) between the k-th and the k+1-th rank,
# ("file", k) between the k-th and the k+1-th file (k from 1 to 7).
Divider = Tuple[str, int]


def _line_share(g: np.ndarray, border: int) -> float:
    """How much of the light squares a line along screen border `border`
    (1..7, between rows border-1 and border) darkens, the least of them."""
    n = g.shape[0] / 8.0
    reach = int(n * 0.2)
    best = 0.0
    for y in range(int(border * n) - reach, int(border * n) + reach + 1):
        row = int(y // n)
        shares = [float((g[y, int(c * n) + 2:int((c + 1) * n) - 2] < 0.5).mean())
                  for c in range(8) if (row + c) % 2 == 0]
        best = max(best, min(shares))
    return best


def divider(board_img: Image.Image) -> Optional[Divider]:
    """The line that divides the diagram into two positions, if there is one."""
    g = np.asarray(board_img.convert("L"), dtype=np.float32) / 255.0
    found = []
    for kind, a in (("rank", g), ("file", g.T)):
        for border in range(1, 8):
            share = _line_share(a, border)
            if share >= DIVIDER_SHARE:
                # the screen shows the 8th rank on top and the a-file on the left
                found.append((share, (kind, 8 - border if kind == "rank" else border)))
    return max(found)[1] if found else None


def kings_apart(board: chess.Board) -> Optional[Divider]:
    """Without a line, two kings of each side, on two sides of a border: the
    border nearest the middle that leaves one of each on either side."""
    if len(board.pieces(chess.KING, chess.WHITE)) != 2 or len(board.pieces(chess.KING, chess.BLACK)) != 2:
        return None
    kings = [(sq, board.piece_at(sq).color) for sq in board.pieces(chess.KING, chess.WHITE)
             | board.pieces(chess.KING, chess.BLACK)]
    fits = []
    for kind, where in (("rank", chess.square_rank), ("file", chess.square_file)):
        for k in range(1, 8):
            low = [colour for sq, colour in kings if where(sq) < k]
            if sorted(low) == [False, True]:
                fits.append((abs(k - 4), kind != "rank", (kind, k)))
    return min(fits)[2] if fits else None


def halves(div: Divider) -> Tuple[chess.SquareSet, chess.SquareSet]:
    """The squares of the two positions: the upper (or left) one first."""
    kind, k = div
    if kind == "rank":
        low = chess.SquareSet([sq for sq in chess.SQUARES if chess.square_rank(sq) < k])
        return ~low, low
    left = chess.SquareSet([sq for sq in chess.SQUARES if chess.square_file(sq) < k])
    return left, ~left


def only(board: chess.Board, squares) -> chess.Board:
    """The position with only the pieces on `squares`."""
    b = board.copy(stack=False)
    for sq in chess.SQUARES:
        if sq not in squares:
            b.remove_piece_at(sq)
    return b


def parts(board_img: Image.Image, board: chess.Board) -> Optional[Tuple[chess.SquareSet, chess.SquareSet]]:
    """The squares of the two positions of a divided diagram, None for one
    position: the line printed, or else two kings of each side apart."""
    div = divider(board_img) or kings_apart(board)
    return halves(div) if div else None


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
    diagrams_learned: int = 0
    # how many confirmed squares had each occupancy, per square colour, empty
    # and occupied (HIST_BINS steps between 0 and 1)
    empty_hist: Dict[str, List[int]] = field(default_factory=dict)
    occupied_hist: Dict[str, List[int]] = field(default_factory=dict)

    # ---- persistence
    @classmethod
    def load(cls, path: str) -> "BookProfile":
        if not os.path.exists(path):
            return cls()
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return cls(templates=[(t[0], t[1], t[2], bool(t[3]) if len(t) > 3 else False)
                              for t in d.get("templates", [])],
                   diagrams_learned=d.get("diagrams_learned", 0),
                   empty_hist=d.get("empty_hist", {}), occupied_hist=d.get("occupied_hist", {}))

    def save(self, path: str) -> None:
        d = {"templates": [[s, c, [round(v, 3) for v in t], built] for s, c, t, built in self.templates],
             "diagrams_learned": self.diagrams_learned,
             "empty_hist": self.empty_hist, "occupied_hist": self.occupied_hist}
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, path)

    # ---- reading
    def threshold(self, colour: str) -> float:
        """Before the book has taught anything, the measured threshold. Then
        the book's own: the one that gets wrong the fewest of its confirmed
        squares, in the middle of the range of those that do equally well.
        Not the gap between the extremes: one bad diagram (a page that curls, a
        blurred corner) closes it. And not the measured one for every book: on
        a photocopy the grain makes every empty dark square look half full."""
        default = DEFAULT_THRESHOLDS[colour]
        empty, occupied = self.empty_hist.get(colour), self.occupied_hist.get(colour)
        if not empty or not occupied or not sum(occupied):
            return default
        e = np.asarray(empty, dtype=float)
        o = np.asarray(occupied, dtype=float)
        # threshold at the start of step j: empty squares from j up and occupied
        # ones below j are wrong
        wrong = np.array([e[j:].sum() + o[:j].sum() for j in range(HIST_BINS + 1)])
        best = np.where(wrong == wrong.min())[0]
        # the longest run of equally good steps, and its middle
        runs, start = [], best[0]
        for a, b in zip(best, best[1:]):
            if b != a + 1:
                runs.append((start, a))
                start = b
        runs.append((start, best[-1]))
        lo, hi = max(runs, key=lambda r: r[1] - r[0])
        return (lo + hi) / 2 / HIST_BINS

    def read(self, board_img: Image.Image) -> Reading:
        placement: Dict[chess.Square, chess.Piece] = {}
        doubtful: List[chess.Square] = []
        unknown: List[chess.Square] = []
        symbols = [t[0] for t in self.templates]
        matrix = np.asarray([t[2] for t in self.templates], dtype=np.float32).reshape(len(symbols), TILE * TILE)
        colours = np.asarray([t[1] for t in self.templates])
        shifted = [_cores(board_img, s) for s in _shifts(board_img)]
        occupied = _occupancies(board_img)
        for i in range(64):
            r, c = divmod(i, 8)
            colour = square_colour(r, c)
            sq = chess.square(c, 7 - r)
            occ = occupied[i]
            thr = self.threshold(colour)
            if occ < thr:
                if occ > thr * 0.7:
                    doubtful.append(sq)
                continue
            if not symbols:
                unknown.append(sq)
                continue
            # the distance to every template, from the best of the small moves
            tiles = np.stack([_tile(cores[i]).ravel() for cores in shifted])
            dist = ((tiles[:, None, :] - matrix[None, :, :]) ** 2).sum(axis=2).min(axis=0)
            dist = dist + np.where(colours == colour, 0.0, OTHER_COLOUR_PENALTY)
            scored = sorted(zip(dist.tolist(), symbols))
            best_d, best = scored[0]
            placement[sq] = chess.Piece.from_symbol(best)
            second = next((d for d, s in scored if s != best), None)
            if (occ < thr * 1.3 or best_d > DOUBT_DISTANCE
                    or (second is not None and second < best_d * DOUBT_RATIO)):
                doubtful.append(sq)
        return Reading(placement, doubtful, unknown)

    # ---- learning
    def learn(self, board_img: Image.Image, board: chess.Board, squares=None) -> None:
        """Takes the squares of a diagram the user has confirmed as templates;
        `squares`: only those (one of the two positions of a divided diagram).

        A piece seen only on one square colour gets a template for the other
        colour too, built from this one (the hatching taken away or put
        around): the first diagrams of a book rarely show every piece on both."""
        cores = _cores(board_img)
        occupied = _occupancies(board_img)
        hatch = None                                   # an empty dark square, to build from
        seen = []
        for i, core in enumerate(cores):
            r, c = divmod(i, 8)
            if squares is not None and chess.square(c, 7 - r) not in squares:
                continue
            colour = square_colour(r, c)
            piece = board.piece_at(chess.square(c, 7 - r))
            occ = occupied[i]
            hist = self.occupied_hist if piece is not None else self.empty_hist
            counts = hist.setdefault(colour, [0] * HIST_BINS)
            counts[min(HIST_BINS - 1, int(occ * HIST_BINS))] += 1
            if piece is None:
                if colour == "d" and hatch is None:
                    hatch = core
                continue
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
