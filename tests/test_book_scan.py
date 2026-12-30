"""Reading the diagrams of a printed book, on pages made here (no real book in the repo).

The pages imitate the print of chess books: white paper, a thick frame, dark
squares hatched with thin diagonal lines, pieces printed on a white halo when
they stand on a dark square.
"""
import os

import chess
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


def render_board(board: chess.Board) -> Image.Image:
    """A diagram as a book prints it, frame included."""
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
    return img


def render_page(boards) -> Image.Image:
    """A page with the diagrams side by side, two per row, with some text around."""
    side = 8 * TILE + 2 * FRAME
    rows = (len(boards) + 1) // 2
    page = Image.new("L", (2 * side + 300, rows * (side + 160) + 100), 255)
    d = ImageDraw.Draw(page)
    for i, b in enumerate(boards):
        x = 100 + (i % 2) * (side + 100)
        y = 100 + (i // 2) * (side + 160)
        d.text((x, y - 40), f"{i + 1}. A PLAYER - ANOTHER PLAYER", fill=0)
        page.paste(render_board(b), (x, y))
        d.text((x, y + side + 10), "1. ?", fill=0)
    return page.convert("RGB")


START = chess.Board()
MIDDLE = chess.Board("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1PN2/PP2BPPP/R2QKB1R w KQ - 0 1")
ENDING = chess.Board("8/5pk1/6p1/3R4/8/2b3P1/5PKP/8 w - - 0 1")


def test_finds_the_diagrams_in_reading_order():
    page = render_page([START, MIDDLE, ENDING])
    boxes = bs.find_diagrams(page)
    assert len(boxes) == 3
    side = 8 * TILE
    for (x0, y0, x1, y1) in boxes:
        assert abs((x1 - x0) - side) <= 3 and abs((y1 - y0) - side) <= 3
    assert boxes[0][0] < boxes[1][0] and boxes[0][1] == boxes[1][1]     # first row, left to right
    assert boxes[2][1] > boxes[0][1]                                      # then the second row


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
    img = bs.board_image(todo[0].page, todo[0].box)
    s.learn(img, START)
    s.mark(todo[0].key, "saved")
    again = bi.BookSession("Test book", folder=str(tmp_path))
    left = list(again.pending())
    assert [d.index for d in left] == [1]
    assert again.profile.read(bs.board_image(left[0].page, left[0].box)).board().board_fen() == MIDDLE.board_fen()


def test_book_names_become_folder_names():
    import book_import as bi
    assert bi.clean_name('  Anthology: of "chess"  combinations. ') == "Anthology of chess combinations"
    with pytest.raises(ValueError):
        bi.BookSession("  ?? ", folder=None)
