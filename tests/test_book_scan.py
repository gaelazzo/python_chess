"""Reading the diagrams of a printed book, on pages made here (no real book in the repo).

The pages imitate the print of chess books: white paper, a thick frame, dark
squares hatched with thin diagonal lines, pieces printed on a white halo when
they stand on a dark square.
"""
import os

import chess
import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFilter

import book_scan as bs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TILE = 56
FRAME = 5


def _piece_image(piece: chess.Piece) -> Image.Image:
    key = ("w" if piece.color == chess.WHITE else "b") + piece.symbol().upper()
    img = Image.open(os.path.join(HERE, "images", key + ".png")).convert("RGBA")
    return img.resize((int(TILE * 0.86), int(TILE * 0.86)), Image.LANCZOS)


def _hatched_square() -> Image.Image:
    sq = Image.new("L", (TILE, TILE), 255)
    d = ImageDraw.Draw(sq)
    for k in range(-TILE, 2 * TILE, 5):
        d.line([(k, TILE), (k + TILE, 0)], fill=0, width=1)
    return sq


def render_board(board: chess.Board, divider=None) -> Image.Image:
    """A diagram as a book prints it, frame included; `divider` ("rank", k):
    a line across it between the k-th and the k+1-th rank (two positions)."""
    side = 8 * TILE + 2 * FRAME
    img = Image.new("L", (side, side), 0)          # the frame: all ink, then the squares on top
    hatch = _hatched_square()
    for row in range(8):
        for col in range(8):
            x, y = FRAME + col * TILE, FRAME + row * TILE
            dark = (row + col) % 2 == 1
            img.paste(hatch if dark else Image.new("L", (TILE, TILE), 255), (x, y))
            piece = board.piece_at(chess.square(col, 7 - row))
            if piece is None:
                continue
            pic = _piece_image(piece)
            off = (x + (TILE - pic.width) // 2, y + (TILE - pic.height) // 2)
            if dark:   # the white halo around the piece
                halo = pic.getchannel("A").point(lambda a: 255 if a > 20 else 0).filter(ImageFilter.MaxFilter(7))
                img.paste(255, off, halo)
            img.paste(pic.convert("L"), off, pic.getchannel("A"))
    if divider:
        kind, k = divider
        at = FRAME + (8 - k) * TILE if kind == "rank" else FRAME + k * TILE
        d = ImageDraw.Draw(img)
        if kind == "rank":
            d.rectangle([FRAME, at - 1, side - FRAME, at + 1], fill=0)
        else:
            d.rectangle([at - 1, FRAME, at + 1, side - FRAME], fill=0)
    return img


def render_page(boards, divider=None) -> Image.Image:
    """A page with the diagrams side by side, two per row, with some text around."""
    side = 8 * TILE + 2 * FRAME
    rows = (len(boards) + 1) // 2
    page = Image.new("L", (2 * side + 300, rows * (side + 160) + 100), 255)
    d = ImageDraw.Draw(page)
    for i, b in enumerate(boards):
        x = 100 + (i % 2) * (side + 100)
        y = 100 + (i // 2) * (side + 160)
        d.text((x, y - 40), f"{i + 1}. A PLAYER - ANOTHER PLAYER", fill=0)
        page.paste(render_board(b, divider if i == 0 else None), (x, y))
        d.text((x, y + side + 10), "1. ?", fill=0)
    return page.convert("RGB")


START = chess.Board()
MIDDLE = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP2BPPP/R2QKB1R w KQ - 0 1")
ENDING = chess.Board("8/5pk1/6p1/3R4/8/2b3P1/5PKP/8 w - - 0 1")


def photograph(page: Image.Image, turn: float = 6.0) -> Image.Image:
    """The page as a phone sees it: turned, in perspective, darker on one side,
    a little blurred."""
    import numpy as np
    w, h = page.size
    W, H = int(w * 1.2), int(h * 1.2)
    a = np.radians(turn)
    corners = [(0, 0), (w, 0), (w, h), (0, h)]
    moved = [(w * 0.03, h * 0.02), (-w * 0.02, h * 0.04), (-w * 0.05, -h * 0.01), (w * 0.01, -h * 0.03)]
    dst = []
    for (x, y), (mx, my) in zip(corners, moved):
        x, y = x + mx - w / 2, y + my - h / 2
        dst.append((x * np.cos(a) - y * np.sin(a) + W / 2, x * np.sin(a) + y * np.cos(a) + H / 2))
    photo = page.convert("L").transform((W, H), Image.PERSPECTIVE, bs._perspective(dst, corners),
                                        Image.BICUBIC, fillcolor=70)
    light = np.linspace(0.6, 1.0, W)[None, :] * np.ones((H, 1))
    photo = Image.fromarray((np.asarray(photo, dtype=np.float32) * light).astype(np.uint8))
    return photo.filter(ImageFilter.GaussianBlur(0.8)).convert("RGB")


def test_finds_the_diagrams_in_reading_order():
    page = render_page([START, MIDDLE, ENDING])
    found = bs.find_diagrams(page)
    assert len(found) == 3
    side = 8 * TILE + 2 * FRAME                                         # the frame included
    for f in found:
        x0, y0, x1, y1 = f.box
        assert abs((x1 - x0) - side) <= 4 and abs((y1 - y0) - side) <= 4
    assert found[0].box[0] < found[1].box[0] and abs(found[0].box[1] - found[1].box[1]) <= 4  # first row
    assert found[2].box[1] > found[0].box[1]                                                    # then the second


def test_a_photographed_page_is_read():
    straight = render_page([START, MIDDLE, ENDING, START])
    photo = photograph(straight)
    found = bs.find_diagrams(photo)
    assert len(found) == 4
    imgs = [bs.board_image(photo, f) for f in found]
    profile = bs.BookProfile()
    profile.learn(imgs[0], START)
    assert profile.read(imgs[1]).board().board_fen() == MIDDLE.board_fen()
    assert profile.read(imgs[2]).board().board_fen() == ENDING.board_fen()


def test_a_new_book_marks_the_occupied_squares():
    page = render_page([MIDDLE])
    img = bs.board_image(page, bs.find_diagrams(page)[0])
    r = bs.BookProfile().read(img)
    assert r.placement == {}
    assert set(r.occupied_unknown) == set(MIDDLE.piece_map())


def test_after_one_confirmed_diagram_the_next_is_read():
    page = render_page([START, MIDDLE, ENDING])
    imgs = [bs.board_image(page, b) for b in bs.find_diagrams(page)]
    profile = bs.BookProfile()
    profile.learn(imgs[0], START)
    for img, want in ((imgs[1], MIDDLE), (imgs[2], ENDING)):
        got = profile.read(img).board()
        assert got.board_fen() == want.board_fen()


def test_the_profile_is_saved_and_loaded(tmp_path):
    page = render_page([START, MIDDLE])
    imgs = [bs.board_image(page, b) for b in bs.find_diagrams(page)]
    profile = bs.BookProfile()
    profile.learn(imgs[0], START)
    path = str(tmp_path / "profile.json")
    profile.save(path)
    again = bs.BookProfile.load(path)
    assert again.diagrams_learned == 1
    assert again.read(imgs[1]).board().board_fen() == MIDDLE.board_fen()


def test_scanned_pdf_pages_are_read(tmp_path):
    page = render_page([MIDDLE])
    path = str(tmp_path / "scan.pdf")
    page.save(path, "PDF", resolution=150)       # Pillow stores it as a JPEG, like a scanner
    pages = bs.load_pages(path)
    assert len(pages) == 1
    assert len(bs.find_diagrams(pages[0])) == 1


def test_a_phone_photo_is_turned_as_it_was_held(tmp_path):
    page = render_page([MIDDLE])
    sideways = page.rotate(90, expand=True)        # stored sideways, the phone says: turn it back
    exif = Image.Exif()
    exif[0x0112] = 6                               # orientation: turn 90 degrees clockwise to view
    path = str(tmp_path / "photo.jpg")
    sideways.save(path, exif=exif)
    loaded = bs.load_pages(path)[0]
    assert loaded.size == page.size
    assert len(bs.find_diagrams(loaded)) == 1


def test_a_page_photographed_sideways_is_turned_once(tmp_path, monkeypatch):
    import book_import as bi
    import book_text as bt
    page = render_page([START, MIDDLE])
    page.rotate(270, expand=True).save(str(tmp_path / "page1.png"))
    asked = []
    monkeypatch.setattr(bt, "available", lambda: True)
    monkeypatch.setattr(bt, "turn_upright", lambda p: asked.append(p.size) or 90)
    s = bi.BookSession("Test book", folder=str(tmp_path))
    assert [d.index for d in s.pending()] == [0, 1]
    assert s.pages_of("page1.png")[0].size == page.size
    assert len(asked) == 1                          # found once, then remembered
    again = bi.BookSession("Test book", folder=str(tmp_path))
    assert again.turns == {"page1.png|0": 90}
    assert again.pages_of("page1.png")[0].size == page.size
    assert len(asked) == 1


def _game(pgn):
    import io
    import chess.pgn
    return chess.pgn.read_game(io.StringIO(pgn))


def test_where_an_opening_begins():
    import opening_names as on
    spanish = _game("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 d6 5. c3 Bd7")
    assert on.family(on.name(spanish.end().board())) == "Ruy Lopez"
    begins = spanish.next().next().next().next().next()          # 3. Bb5
    assert on.anchor(spanish) == on.key(begins.board())
    sicilian = _game("1. e4 c5 2. Nf3 d6 3. d4 cxd4 4. Nxd4 Nf6 5. Nc3 a6")
    assert on.anchor(sicilian) == on.key(sicilian.next().next().board())     # 1... c5
    assert on.anchor(_game('[FEN "8/8/8/8/8/8/k7/K7 w - - 0 1"]\n\n1. Kb1 *')) is None


def test_the_sections_of_one_opening_make_one_game():
    import book_import as bi
    spanish = _game("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 Nf6 5. O-O")
    # another section of the Ruy Lopez, from 1. e4 again
    deferred = _game("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 d6 { (31) } 5. c3")
    assert bi._joins(spanish, deferred)
    # the Italian leaves before 3. Bb5: another opening
    assert not bi._joins(spanish, _game("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5"))
    # moves the game has already, read again
    assert bi._joins(spanish, _game("1. e4 e5"))
    # an ending is a game of its own
    assert not bi._joins(spanish, _game('[FEN "8/8/8/8/8/8/k7/K7 w - - 0 1"]\n\n1. Kb1 *'))
    bi._merge_game(spanish, deferred, "from page 58")
    ba4 = list(spanish.mainline())[6]
    assert [n.san() for n in spanish.mainline()] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O"]
    assert [v.san() for v in ba4.variations] == ["Nf6", "d6"]
    d6 = ba4.variations[1]
    assert d6.comment == "from page 58; (31)"
    assert [n.san() for n in d6.mainline()] == ["c3"] and not d6.next().comment


def test_what_a_book_is_about_is_kept_with_it(tmp_path, monkeypatch):
    import book_import as bi
    monkeypatch.setattr(bi, "BOOKS_FOLDER", str(tmp_path))
    assert bi.book_kind("Aperture") is None
    s = bi.BookSession("Aperture")
    s.set_kind("openings")
    assert bi.BookSession("Aperture").kind == "openings"
    assert bi.book_kind("Aperture") == "openings"


def test_the_shapes_of_the_figurines_are_kept_with_the_book(tmp_path, monkeypatch):
    import book_import as bi
    import book_text as bt
    monkeypatch.setattr(bt, "FIGURINES_KEPT", 2)
    size = bt.GLYPH_SIZE * bt.GLYPH_SIZE + 1
    shapes = [(np.full(size, k / 10, dtype=np.float32), piece) for k, piece in enumerate("NNNB")]
    s = bi.BookSession("Test book", folder=str(tmp_path))
    s.learn_figurines(shapes[:2])
    s.learn_figurines(shapes[2:])
    again = bi.BookSession("Test book", folder=str(tmp_path))
    # of each piece the latest two, in the order learned
    assert [p for _, p in again.figurines] == ["N", "N", "B"]
    assert [round(float(x[0]), 2) for x, _ in again.figurines] == [0.1, 0.2, 0.3]


def test_page_files_in_natural_order(tmp_path):
    for name in ("p10.jpg", "p2.jpg", "p1.png", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    assert bs.page_files(str(tmp_path)) == ["p1.png", "p2.jpg", "p10.jpg"]


def test_side_to_move():
    in_check = chess.Board("4k3/8/8/8/8/8/4r3/4K3 w - - 0 1")
    in_check.turn = chess.BLACK               # as read from a diagram: the turn is unknown
    assert bs.guess_turn(in_check) == chess.WHITE
    quiet = chess.Board("4k3/8/8/8/8/8/8/R3K3 w - - 0 1")
    values = {chess.WHITE: 900, chess.BLACK: -100}
    assert bs.guess_turn(quiet, lambda b: values[b.turn]) == chess.WHITE
    values = {chess.WHITE: -100, chess.BLACK: 300}
    assert bs.guess_turn(quiet, lambda b: values[b.turn]) == chess.BLACK
    assert bs.guess_turn(quiet) == chess.WHITE


def test_problems_of_a_position():
    assert bs.problems(chess.Board("4k3/8/8/8/8/8/8/4K3 w - - 0 1")) == []
    assert "0 black kings" in bs.problems(chess.Board("8/8/8/8/8/8/8/4K3 w - - 0 1"))
    assert any("pawn" in x for x in bs.problems(chess.Board("P3k3/8/8/8/8/8/8/4K3 w - - 0 1")))
    assert bs.problems(chess.Board("4k3/8/8/8/8/8/4r3/4K3 b - - 0 1")) == ["the side not to move is in check"]


def test_a_book_session_remembers_what_is_done(tmp_path):
    import book_import as bi
    render_page([START, MIDDLE]).save(str(tmp_path / "page1.png"))
    s = bi.BookSession("Test book", folder=str(tmp_path))
    todo = list(s.pending())
    assert [d.index for d in todo] == [0, 1]
    img = bs.board_image(todo[0].page, todo[0].found)
    s.learn(img, START)
    s.mark(todo[0].key, "saved")
    again = bi.BookSession("Test book", folder=str(tmp_path))
    left = list(again.pending())
    assert [d.index for d in left] == [1]
    assert again.profile.read(bs.board_image(left[0].page, left[0].found)).board().board_fen() == MIDDLE.board_fen()


def test_a_confirmed_position_is_kept_for_reading_the_moves(tmp_path):
    import book_import as bi
    render_page([START, MIDDLE]).save(str(tmp_path / "page1.png"))
    s = bi.BookSession("Test book", folder=str(tmp_path))
    first, second = list(s.pending())
    confirmed = MIDDLE.copy()
    confirmed.turn = chess.BLACK
    s.confirmed(second.key, confirmed)
    again = bi.BookSession("Test book", folder=str(tmp_path))
    assert again.board_of(second.key, second.page, second.found).fen() == confirmed.fen()
    # not confirmed: as read from the picture
    assert again.board_of(first.key, first.page, first.found).board_fen() == \
        again.profile.read(bs.board_image(first.page, first.found)).board().board_fen()


# Keres, diagram 56: two endings on one board, a line between the 5th and the 4th rank
KERES = chess.Board("K7/R7/5k2/6p1/3K4/1p4R1/k7/8 w - - 0 1")
KERES_UP = "K7/R7/5k2/6p1/8/8/8/8"
KERES_DOWN = "8/8/8/8/3K4/1p4R1/k7/8"


def test_a_line_divides_a_diagram_into_two_positions():
    page = render_page([KERES, MIDDLE, START, ENDING], divider=("rank", 4))
    for picture in (page, photograph(page)):
        imgs = [bs.board_image(picture, f) for f in bs.find_diagrams(picture)]
        assert bs.divider(imgs[0]) == ("rank", 4)
        # no line: rows of pawns on the light squares are not one
        assert [bs.divider(img) for img in imgs[1:]] == [None, None, None]
    up, down = bs.parts(imgs[0], chess.Board(None))
    assert [bs.only(KERES, up).board_fen(), bs.only(KERES, down).board_fen()] == [KERES_UP, KERES_DOWN]
    # a line between two files
    page = render_page([KERES], divider=("file", 3))
    img = bs.board_image(page, bs.find_diagrams(page)[0])
    left, right = bs.parts(img, chess.Board(None))
    assert bs.divider(img) == ("file", 3) and chess.C1 in left and chess.D1 in right


def test_two_kings_of_each_side_apart_without_a_line():
    assert bs.kings_apart(KERES) == ("rank", 4)
    side_by_side = chess.Board("K1k5/8/8/8/8/8/8/5K1k w - - 0 1")
    assert bs.kings_apart(side_by_side) is not None
    assert bs.kings_apart(ENDING) is None
    page = render_page([KERES])
    img = bs.board_image(page, bs.find_diagrams(page)[0])
    assert bs.divider(img) is None
    assert [bs.only(KERES, h).board_fen() for h in bs.parts(img, KERES)] == [KERES_UP, KERES_DOWN]


def test_one_position_of_a_divided_diagram_is_learned_alone():
    page = render_page([KERES, ENDING], divider=("rank", 4))
    imgs = [bs.board_image(page, f) for f in bs.find_diagrams(page)]
    up, _ = bs.parts(imgs[0], chess.Board(None))
    profile = bs.BookProfile()
    profile.learn(imgs[0], bs.only(KERES, up), up)
    learned = {s for s, _, _, built in profile.templates if not built}
    assert learned == {"K", "R", "k", "p"}
    assert sum(sum(h) for h in profile.empty_hist.values()) + sum(sum(h) for h in profile.occupied_hist.values()) == 32


def test_a_book_session_gives_the_two_positions(tmp_path):
    import book_import as bi
    render_page([KERES], divider=("rank", 4)).save(str(tmp_path / "page1.png"))
    s = bi.BookSession("Test book", folder=str(tmp_path))
    d, = list(s.pending())
    read = s.boards_of(d.key, d.page, d.found)
    assert len(read) == 2                       # nothing learned yet: the squares are empty
    up = chess.Board(KERES_UP + " w - - 0 1")
    down = chess.Board(KERES_DOWN + " b - - 0 1")
    s.confirmed(bi.part_key(d.key, 0), up)
    s.confirmed(bi.part_key(d.key, 1), down)
    again = bi.BookSession("Test book", folder=str(tmp_path))
    assert [b.fen() for b in again.boards_of(d.key, d.page, d.found)] == [up.fen(), down.fen()]
    # the lower half without moves on its page: kept for the next one
    again.page_read("moves|page1.png|0", [], None, [down])
    later = bi.BookSession("Test book", folder=str(tmp_path))
    assert [b.fen() for b in bi._left_before(later, "moves|page1.png|0")] == [down.fen()]
    assert bi._left_before(later, None) == []


def test_the_games_of_the_page_before_are_found_again(tmp_path, monkeypatch):
    import chess.pgn
    import book_import as bi
    import pgngamelist
    monkeypatch.setattr(pgngamelist, "PGN_FOLDER", str(tmp_path))
    s = bi.BookSession("Test book", folder=str(tmp_path / "book"))
    game = chess.pgn.Game()
    game.headers["Event"] = "Test book"
    node = game
    for san in ("e4", "e5", "Nf3"):
        node = node.add_variation(node.board().parse_san(san))
    game.variations[0].variations[0].add_variation(chess.Move.from_uci("b1c3"))
    other = chess.pgn.Game()
    other.headers["Event"] = "Another"
    pgngamelist.append_game(bi._GameText(other), "Test book")
    index = pgngamelist.append_game(bi._GameText(game), "Test book")
    s.page_read("moves|p1.jpg|0", [index], node.board())
    again = bi.BookSession("Test book", folder=str(tmp_path / "book"))
    saved, refs, before, links = bi._page_before(again, "moves|p1.jpg|0")
    assert list(saved) == [index]
    assert before[0].fen() == node.board().fen()        # where the page stopped, first
    assert len(before) == 5                             # start, e4, e5, Nf3, Nc3
    # each with the position before it, whether on the main line, whether followed
    at = {b.peek().uci() if b.move_stack else "start": k for k, b in enumerate(before)}
    assert links[at["g1f3"]] == (at["e7e5"], True, False)
    assert links[at["b1c3"]] == (at["e7e5"], False, False)
    assert links[at["e7e5"]] == (at["e2e4"], True, True)
    assert links[at["start"]] == (None, True, True)
    assert bi._page_before(again, "moves|p0.jpg|0") == ({}, [], [], [])
    # a game changed by hand into another one is not gone on with
    again.pages["moves|p1.jpg|0"]["games"] = [0]
    assert bi._page_before(again, "moves|p1.jpg|0") == ({}, [], [], [])


def _pages(*numbers):
    import book_import as bi
    return [bi.BookPage(f"moves|IMG_{k}.jpg|0", f"IMG_{k}.jpg", 0, 1, n, k) for k, n in enumerate(numbers)]


def test_pages_go_in_the_order_printed_on_them():
    import book_import as bi
    # a page taken again later goes back to its place; a page without a
    # number stays after the page before it in the order of the files
    pages = _pages((41, 41), (43, 43), None, (42, 42))
    sequence, twice, missing = bi.book_order(pages, set())
    assert [p.number for p in sequence] == [(41, 41), (42, 42), (43, 43), None]
    assert twice == [] and missing == {}


def test_a_missing_page_is_seen():
    import book_import as bi
    pages = _pages((84, 85), (86, 86), (90, 90))
    sequence, twice, missing = bi.book_order(pages, set())
    assert missing == {pages[2].key: [87, 88, 89]}       # 84-85 is a double page: nothing missing before 86
    assert bi._ranges([42, 43, 44, 50]) == "42-44, 50"


def test_a_page_photographed_twice_is_read_once():
    import book_import as bi
    pages = _pages((41, 41), (42, 42), (41, 41))
    sequence, twice, missing = bi.book_order(pages, set())
    assert [p.order for p in sequence] == [2, 1]            # the later photo of 41
    assert twice == [(pages[0], pages[2])]
    sequence, twice, _ = bi.book_order(pages, {pages[0].key})
    assert [p.order for p in sequence] == [0, 1]            # the one already read stays
    assert twice == [(pages[2], pages[0])]


def test_the_pages_of_a_game_and_the_labels():
    import book_import as bi
    assert bi._pages_tag(None, (41, 41)) == "41"
    assert bi._pages_tag("41", (42, 42)) == "41-42"
    assert bi._pages_tag("41-42", (43, 44)) == "41-44"
    page, double, plain = _pages((41, 41), (84, 85), None)
    assert page.label() == "page 41" and page.site() == "page 41 (IMG_0.jpg)"
    assert double.label() == "pages 84-85"
    assert plain.label() == plain.site() == "IMG_2.jpg"


def test_book_names_become_folder_names():
    import book_import as bi
    assert bi.clean_name('  Anthology: of "chess"  combinations. ') == "Anthology of chess combinations"
    with pytest.raises(ValueError):
        bi.BookSession("  ?? ", folder=None)
