"""Reading the moves of a book page from its text (book_text.py).

The text reader itself is not needed here: the tests give the text as it comes
out of it, with the marks the picture adds (PIECE_HINT where a figurine was
dropped, NO_PIECE where there is none).
"""
import chess
import chess.pgn
import numpy as np

import book_text as bt
from book_text import NO_PIECE, PIECE_HINT as F

D22 = "2rbr2k/p4ppp/3p1P2/1pqNp3/4P3/1PP2R2/P5PP/R3Q2K b - - 0 22"


def _line(node):
    """The main line from a node, in SAN."""
    out = []
    while node.children:
        child = node.children[0]
        out.append(node.board.san(child.move))
        node = child
    return out


def _find(tree, *sans):
    node = tree.roots[0]
    for san in sans:
        move = node.board.parse_san(san)
        node = next(c for c in node.children if c.move == move)
    return node


def test_letters_and_numbers():
    tree = bt.parse("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6")
    assert _line(tree.roots[0]) == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    assert tree.read == 6


def test_numbers_without_dots():
    tree = bt.parse("1 e4 e5 2 Nf3 Nc6")
    assert _line(tree.roots[0]) == ["e4", "e5", "Nf3", "Nc6"]


def test_lost_figurines_come_back_from_the_rules():
    # the knight and bishop figurines dropped: "c6" can be the knight or the
    # pawn, the picture says a figurine was there
    tree = bt.parse(f"1. e4 e5 2. {F}f3 {F}c6 3. {F}b5")
    assert _line(tree.roots[0]) == ["e4", "e5", "Nf3", "Nc6", "Bb5"]


def test_no_figurine_is_a_pawn():
    tree = bt.parse(f"1. e4 e5 2. {NO_PIECE}f3")
    assert _line(tree.roots[0]) == ["e4", "e5", "f3"]


def test_italian_letters():
    tree = bt.parse("1. e4 e5 2. Cf3 Cc6 3. Ac4 Ac5 4. De2")
    assert _line(tree.roots[0]) == ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "Qe2"]


def test_variation_in_parentheses():
    tree = bt.parse("1. e4 e5 2. Nf3 Nc6 (2... d6 3. d4) 3. Bb5")
    after = _find(tree, "e4", "e5", "Nf3")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Nc6", "d6"]
    assert _line(_find(tree, "e4", "e5", "Nf3", "Nc6")) == ["Bb5"]
    assert _line(_find(tree, "e4", "e5", "Nf3", "d6")) == ["d4"]


def test_a_number_seen_again_starts_an_alternative():
    tree = bt.parse("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6. Otherwise 3. Bc4 Bc5")
    after = _find(tree, "e4", "e5", "Nf3", "Nc6")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Bb5", "Bc4"]
    assert _line(_find(tree, "e4", "e5", "Nf3", "Nc6", "Bc4")) == ["Bc5"]


def test_the_check_sign_decides():
    start = chess.Board("4k3/8/R7/8/2N5/8/8/4K3 w - - 0 1")
    with_check = bt.parse(f"1. {F}d6+", [start])
    assert [start.san(c.move) for c in with_check.roots[1].children] == ["Nd6+"]
    without = bt.parse(f"1. {F}d6", [start])
    assert [start.san(c.move) for c in without.roots[1].children] == ["Rd6"]


def test_a_number_cut_by_the_edge_of_the_photo():
    start = chess.Board(D22)
    tree = bt.parse("2... gxf6 23. Qh4 Rg8", [start])
    assert _line(tree.roots[1]) == ["gxf6", "Qh4", "Rg8"]


def test_the_diagram_decides_what_the_text_leaves_open():
    text = "1. e4 e5 2. f3 c6"         # the figurines (if any) lost without trace
    assert _line(bt.reconstruct(text).roots[0])[2:] == ["Nf3", "Nc6"]     # usually a piece
    shown = chess.Board()
    for san in ("e4", "e5", "f3", "Nc6"):
        shown.push_san(san)
    tree = bt.reconstruct(text, diagrams=[shown])
    assert _line(tree.roots[0]) == ["e4", "e5", "f3", "Nc6"]


def test_doubt_is_marked_when_nothing_decides():
    # a book with figurines: "e6" with no sign from the picture can be the
    # bishop or the pawn; the piece is taken (figurines are what the reader
    # drops) and the move is marked to check
    tree = bt.parse(f"1. d4 d5 2. c4 e6 3. {F}c3")
    moved = _find(tree, "d4", "d5", "c4", "Be6")
    assert moved.doubt == "Be6 or e6"
    assert moved.printed == "e6"


def test_on_a_page_with_figurines_a_letter_is_a_figurine_read_badly():
    # the knight's figurine read as "D" (the Italian queen)
    tree = bt.parse(f"1. e4 e5 2. {F}f3 {F}c6 3. c3 Df6 4. {F}c4")
    assert _line(tree.roots[0])[5] == "Nf6"
    # with letters the letter is the piece
    tree = bt.parse("1. e4 e5 2. Cf3 Cc6 3. c3 Df6")
    assert _line(tree.roots[0])[5] == "Qf6"


def test_a_book_with_letters_writes_pawn_moves_bare():
    tree = bt.parse("1. d4 d5 2. c4 e6 3. Nc3 Nf6 4. Bg5 Be7")
    assert _line(tree.roots[0]) == ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "Bg5", "Be7"]
    assert not any(n.doubt for n in tree.nodes())


def test_caption_gives_a_start():
    board = chess.Board(D22)
    box = (100.0, 100.0, 500.0, 500.0)
    after_white = [bt.TextLine((120.0, 510.0, 480.0, 540.0), "Posizione dopo 22 f5-f6", 0.9)]
    (k, b), = bt.caption_starts(after_white, [(box, board)])
    assert k == 0 and b.turn == chess.BLACK and b.fullmove_number == 22
    after_black = [bt.TextLine((120.0, 510.0, 480.0, 540.0), "Position after 22...Qc5", 0.9)]
    (k, b), = bt.caption_starts(after_black, [(box, board)])
    assert b.turn == chess.WHITE and b.fullmove_number == 23
    far = [bt.TextLine((120.0, 900.0, 480.0, 930.0), "Posizione dopo 22 f5-f6", 0.9)]
    assert bt.caption_starts(far, [(box, board)]) == []


def test_a_start_already_reached_joins_its_game():
    shown = chess.Board()
    shown.push_san("e4")
    shown.push_san("e5")
    tree = bt.parse("1. e4 e5 and here 2. Nf3", [shown])
    roots = bt._graft(tree)
    assert len(roots) == 1
    assert _line(roots[0]) == ["e4", "e5", "Nf3"]


# Keres, diagram 56: two endings on one board, a line between them
KERES_UP = chess.Board("K7/R7/5k2/6p1/8/8/8/8 w - - 0 1")
KERES_DOWN = chess.Board("8/8/8/8/3K4/1p4R1/k7/8 w - - 0 1")
KERES_TEXT = ("Nella metà superiore il Bianco vince. 1. Ta5! Il Bianco non ha alternative: 1. Rb7? Re5! "
              "2. Rc6 g4 3. Tg7 oppure 3. Rc5 g3 4. Rc4 Re4! 5. Tg7 Rf3 6. Rd3 g2 7. Rd2 Rf2 8. Tf7+ Rg3! "
              "3.... Rf4 4. Rd5 g3 5. Rd4 Rf3 6. Rd3 oppure 6. Tf7+ Re2! 6. ... g2 e il Nero patta. "
              "Il pedone non può avanzare, perché dopo 1.... g4 2. Rb7 g3 3. Ta3! è perduto.")


def test_four_dots_are_a_black_move():
    tree = bt.parse("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6. Otherwise 3.... Nf6")
    after = _find(tree, "e4", "e5", "Nf3", "Nc6", "Bb5")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Nf6", "a6"]


def test_in_italian_r_is_the_king():
    # Ra7-b7 is legal too: in Italian R is the Re
    tree = bt.parse("1. Rb7 Re5 2. Rc6 g4 3. Tg7", [KERES_UP])
    assert _line(tree.roots[1]) == ["Kb7", "Ke5", "Kc6", "g4", "Rg7"]
    # in English it stays the rook
    tree = bt.parse("1. Rb7 Ke5 2. Kc6 g4 3. Bb5", [KERES_UP])
    assert _line(tree.roots[1])[0] == "Rb7"


def test_the_moves_start_from_a_diagram_without_caption():
    res = bt.moves_from_text(KERES_TEXT, diagrams=[KERES_UP, KERES_DOWN],
                             open_starts=[(0, KERES_UP), (1, KERES_DOWN)])
    assert len(res.games) == 1
    game = res.games[0]
    assert game.headers["FEN"] == KERES_UP.fen()
    assert [game.board().san(v.move) for v in game.variations] == ["Ra5", "Kb7"]
    assert res.diagrams_found == 1          # the lower half has no moves on this page


def test_a_diagram_left_without_moves_goes_on_the_next_page():
    res = bt.moves_from_text(KERES_TEXT, diagrams=[KERES_UP, KERES_DOWN],
                             open_starts=[(0, KERES_UP), (1, KERES_DOWN)])
    assert res.left == [1]
    # the next page: the lower half explained, in Italian; carried as a start
    nxt = bt.moves_from_text("Nella metà inferiore 1. Rc4 b2 2. Tg2 Ra1 3. Rb3 e vince.",
                             open_starts=[(0, KERES_DOWN)])
    game, = nxt.games
    assert game.headers["FEN"] == KERES_DOWN.fen()
    assert _line(_root_of(game)) == ["Kc4", "b2", "Rg2", "Ka1", "Kb3"]


def _root_of(game):
    """A pgn game as a Node tree, to read its main line with _line."""
    root = bt.Node(game.board())
    node, pgn = root, game
    while pgn.variations:
        pgn = pgn.variations[0]
        node = node.child(pgn.move)
    return root


def _tl(x0, y0, x1, y1, text):
    return bt.TextLine((float(x0), float(y0), float(x1), float(y1)), text, 0.9)


def test_a_little_table_of_moves_is_read_in_order():
    # Keres p. 56, slanted: "Rh5" sits higher than "2. Rb7" and overlaps the
    # line above too; it lies far to the right, but in the left column
    lines = [_tl(613, 599, 1004, 669, "questa manovra costa troppi tempi"),
             _tl(615, 674, 805, 723, "re il proprio Re."),
             _tl(837, 695, 903, 735, "Rh5"),
             _tl(691, 703, 789, 745, "2. Rb7"),
             _tl(838, 728, 901, 765, "Rg4"),
             _tl(694, 733, 786, 773, "3. Rc6"),
             _tl(616, 751, 1006, 806, "Il Nero deve perdere altri tempi per"),
             _tl(1028, 639, 1435, 693, "Se il Nero ha due pedoni, tutto"),
             _tl(1031, 673, 1434, 724, "dipende dalla posizione dei pezzi.")]
    assert [l.text for l in bt.reading_order(lines)] == [
        "questa manovra costa troppi tempi", "re il proprio Re.", "2. Rb7", "Rh5", "3. Rc6", "Rg4",
        "Il Nero deve perdere altri tempi per",
        "Se il Nero ha due pedoni, tutto", "dipende dalla posizione dei pezzi."]


def test_a_little_table_on_a_curved_page():
    # Keres p. 57: "7. Rd7!" just under "6. ..", overlapping "Rc4" a little
    # less: "6. .. Rc4" is one line, "7. Rd7!" the next
    lines = [_tl(791, 197, 1356, 304, "Minacciando 7. f7. Se ora 6....Tg6"),
             _tl(792, 237, 1036, 307, "7. Rb5 vince."),
             _tl(913, 285, 1018, 345, "6...."),
             _tl(1131, 304, 1220, 359, "Rc4"),
             _tl(916, 324, 1071, 380, "7. Rd7!"),
             _tl(792, 352, 1370, 450, "Approfittando del fatto che il Nero")]
    assert [l.text for l in bt.reading_order(lines)] == [
        "Minacciando 7. f7. Se ora 6....Tg6", "7. Rb5 vince.", "6....", "Rc4", "7. Rd7!",
        "Approfittando del fatto che il Nero"]


def test_a_little_table_on_a_sloping_page():
    # Keres p. 61, near the spine: the lines go up to the right, "Rh5" sits
    # higher than "1. ..." but on its line, under "deve essere ... per il"
    up = -0.21
    lines = [bt.TextLine((1235.0, 558.0, 1613.0, 675.0), "deve essere giudicata vinta per il", 0.9, up),
             _tl(1444, 636, 1511, 677, "Rh5"),
             bt.TextLine((1241.0, 641.0, 1622.0, 751.0), "Nessuna mossa di pedone è gioca-", 0.9, up),
             _tl(1310, 672, 1370, 700, "1. ..."),
             _tl(1249, 734, 1301, 774, "bile."),
             _tl(1310, 732, 1403, 783, "2. Rf2"),
             _tl(1452, 716, 1521, 759, "Rh4"),
             bt.TextLine((1244.0, 721.0, 1632.0, 829.0), "Se 2...Rh6 3. Re3 rientrando nella", 0.9, up)]
    texts = [l.text for l in bt.reading_order(lines)]
    assert texts.index("1. ...") + 1 == texts.index("Rh5")
    assert texts.index("2. Rf2") + 1 == texts.index("Rh4")
    assert texts.index("deve essere giudicata vinta per il") < texts.index("1. ...") < texts.index("2. Rf2")


def test_the_rows_of_a_little_table_are_marked():
    # Keres p. 61: the table is indented from the text; "bile." ends a word
    up = -0.21
    lines = [bt.TextLine((1233.0, 528.0, 1610.0, 653.0), "perciò la posizione del diagr. n. 62", 0.9, up),
             bt.TextLine((1287.0, 447.0, 1379.0, 502.0), "1. Re2", 0.9, -0.31),
             bt.TextLine((1235.0, 558.0, 1613.0, 675.0), "deve essere giudicata vinta per il", 0.9, up),
             _tl(1444, 636, 1511, 677, "Rh5"),
             bt.TextLine((1241.0, 641.0, 1622.0, 751.0), "Nessuna mossa di pedone è gioca-", 0.9, up),
             _tl(1310, 672, 1370, 700, "1. ..."),
             _tl(1249, 734, 1301, 774, "bile."),
             _tl(1310, 732, 1403, 783, "2. Rf2"),
             _tl(1452, 716, 1521, 759, "Rh4"),
             bt.TextLine((1244.0, 721.0, 1632.0, 829.0), "Se 2...Rh6 3. Re3 rientrando nella", 0.9, up)]
    table = {l.text for l in bt.reading_order(lines) if l.table}
    assert table == {"1. Re2", "1. ...", "Rh5", "2. Rf2", "Rh4"}


def _table(text):
    return bt.TextLine((0.0, 0.0, 10.0, 10.0), text, 0.9, table=True)


def test_the_moves_of_a_little_table_are_the_main_line():
    # Keres 62: the text tries 1. Rf4 first, the table gives the line of the book
    diagram = chess.Board("6R1/8/7k/5p2/6p1/4K2p/8/8 w - - 0 1")
    text = bt.joined([_tl(0, 0, 10, 10, "Non basta 1. Rf4 Rh7 2. Tg5 Rh6. Kopayev dà le seguenti analisi:"),
                      _table("1. Re2"), _table("1. ..."), _table("Rh5"),
                      _tl(0, 0, 10, 10, "Nessuna mossa di pedone è giocabile."),
                      _table("2. Rf2"), _table("Rh4"), _tl(0, 0, 10, 10, "Se 2... Rh6 3. Re3."),
                      _table("3. Tg7"), _table("f4")])
    res = bt.moves_from_text(bt.normalise(text), diagrams=[diagram], open_starts=[(0, diagram)])
    game, = [g for g in res.games if g.board().turn == chess.WHITE]
    assert [n.san() for n in game.mainline()] == ["Ke2", "Kh5", "Kf2", "Kh4", "Rg7", "f4"]
    assert [game.variations[1].san()] + [n.san() for n in game.variations[1].mainline()][:1] == ["Kf4", "Kh7"]


def test_a_lone_move_of_a_little_table_goes_on_from_the_table():
    # Keres 64: "1. ..." was lost, "g3" stands alone after a sentence
    diagram = chess.Board("3R3K/8/8/1pk5/5pp1/8/8/8 w - - 0 1")
    text = bt.joined([_table("1. Tg8!"), _tl(0, 0, 10, 10, "Il Nero non ha niente di meglio."),
                      _table("g3"), _table("2. Tg4"), _table("b4"), _table("3. T:f4")])
    res = bt.moves_from_text(bt.normalise(text), diagrams=[diagram], open_starts=[(0, diagram)])
    game, = [g for g in res.games if g.board().turn == chess.WHITE]
    assert [n.san() for n in game.mainline()] == ["Rg8", "g3", "Rg4", "b4", "Rxf4"]


def test_the_caption_is_right_under_the_diagram():
    board = chess.Board("2rbr2k/p4ppp/3p1P2/1pqNp3/4P3/1PP2R2/P5PP/R3Q2K b - - 0 22")
    box = (48.0, 910.0, 456.0, 1337.0)
    # the letters of the files, the number of the diagram, the caption
    lines = [_tl(358, 1341, 390, 1371, "g"), _tl(140, 1378, 356, 1423, "Diagramma 40"),
             _tl(79, 1418, 421, 1471, "Posizione dopo 22 ¬f5-f6")]
    (k, start), = bt.caption_starts(lines, [(box, board)])
    assert start.turn == chess.BLACK and start.fullmove_number == 22
    # Keres: the players, then the text: "Dopo 2...." four lines under is not a caption
    box = (497.0, 301.0, 839.0, 667.0)
    lines = [_tl(539, 679, 784, 720, "Lehner-Rotschild, 1881"), _tl(487, 736, 719, 775, "con lo stesso risultato."),
             _tl(555, 764, 619, 801, "1. ..."), _tl(687, 761, 743, 794, "Re5"),
             _tl(484, 811, 834, 854, "Dopo 2.... h5 3. Te8+ Rf5 4. Rd4")]
    assert bt.caption_starts(lines, [(box, chess.Board("7R/7p/1K1k4/8/5p2/8/8/8 b - - 0 1"))]) == []


def test_a_diagram_its_own_moves_come_back_to_is_still_a_start():
    # Keres 62: "Se 2... Rh6 3. Re3, back to the position of the diagram"
    diagram = chess.Board("6R1/8/7k/5p2/6p1/4K2p/8/8 w - - 0 1")
    res = bt.moves_from_text(bt.normalise("1. Re2 Rh5 2. Rf2 Rh6 3. Re3 Rh5"), diagrams=[diagram],
                             open_starts=[(0, diagram)])
    assert len(res.games) == 1
    assert [n.san() for n in res.games[0].mainline()] == ["Ke2", "Kh5", "Kf2", "Kh6", "Ke3", "Kh5"]


def test_a_diagram_with_the_other_side_to_move():
    # Keres 63, Black to move; "Se invece muove il Bianco è patta. 1. Rh1!"
    diagram = chess.Board("8/8/8/8/5pk1/6p1/6Kp/5R2 b - - 0 1")
    text = bt.normalise("1. ... f3+! 2. T:f3 h1=D+ 3. R:h1 R:f3 Se invece muove il Bianco è patta. "
                        "1. Rh1! f3 2. T:f3 R:f3 stallo.")
    res = bt.moves_from_text(text, diagrams=[diagram], open_starts=[(0, diagram)])
    lines = {g.board().turn: [n.san() for n in g.mainline()] for g in res.games}
    assert lines[chess.BLACK] == ["f3+", "Rxf3", "h1=Q+", "Kxh1", "Kxf3"]
    assert lines[chess.WHITE] == ["Kh1", "f3", "Rxf3", "Kxf3"]


def test_the_facing_page_cut_by_the_photo_is_left_out():
    text = [_tl(790, 100 + 50 * k, 1370, 140 + 50 * k, f"riga {k} del testo della pagina") for k in range(4)]
    # pieces of lines, slanted: as tall as two lines
    facing = [_tl(0, 100, 156, 211, "lei pezz"), _tl(0, 158, 147, 248, "vanzati"), _tl(42, 200, 152, 290, "e spesso")]
    assert [l.text for l in bt.reading_order(text + facing, 1659)] == [l.text for l in text]
    # without the width of the photo nothing is left out
    assert len(bt.reading_order(text + facing)) == 7


def test_a_one_read_as_a_letter_before_dots():
    assert bt.normalise("perché se l..Tf5 2. Re4") == "perché se 1..Tf5 2. Re4"
    assert bt.normalise("Il... Tf5") == "Il... Tf5"


def test_the_line_being_read_past_many_open_positions():
    # the page before left many positions of another game: the number goes
    # on with the moves of this page, past them
    start = chess.Board()
    start.push_san("e4")
    start.push_san("e5")
    others = []
    for san in ("c4", "Nf3", "Bg5", "Nc3", "e3", "g3", "Bf4"):
        b = chess.Board()
        for m in ("d4", "Nf6", san):
            b.push_san(m)
        others.append(b)                    # black to move, "Nf6" cannot be played
    tree = bt.parse("2. Nf3 Nc6 3. Bb5 a6 Oppure 2... Nf6 3. Nxe5 d6", others + [start])
    after = _find_from(tree.roots[-1], "Nf3")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Nc6", "Nf6"]
    assert _line(_find_from(after, "Nf6")) == ["Nxe5", "d6"]


def test_keres_notation():
    # "T:b2" a capture, "b1=C" the promotion to a knight, "Rai" read for Ra1
    assert bt.normalise(f"3. T:{NO_PIECE}b2 e g1=C+!") == "3. Txb2 e g1=N+!"
    text = bt.normalise("1. Rc3 b2 2. Tg2 Oppure 2. Tg8 b1=C+! patta. 2.... Rai 3. T:b2 stallo.")
    tree = bt.parse(text, [KERES_DOWN])
    assert _line(tree.roots[1]) == ["Kc3", "b2", "Rg2", "Ka1", "Rxb2"]
    after = _find_from(tree.roots[1], "Kc3", "b2")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Rg2", "Rg8"]
    assert _line(_find_from(after, "Rg8")) == ["b1=N+"]


def test_a_move_that_cannot_be_played_rules_the_line_out():
    # "5. Re5!": after 4... Rf4 the kings would touch; the text further on
    # ("5. Rd4 g4 6. Rd3 ...") must not pull the number there
    after4 = chess.Board("8/8/8/R2K2p1/8/5k2/8/8 w - - 0 5")      # 4... Rf3
    other = chess.Board("8/8/8/R2K2p1/5k2/8/8/8 w - - 0 5")       # 4... Rf4
    text = "5. Re5! Molto più semplice di 5. Rd4 g4 6. Rd3 g3 7. Tf5+ Rg4"
    tree = bt.parse(text, [other, after4])
    assert [after4.san(c.move) for c in tree.roots[2].children] == ["Ke5"]


def test_a_number_coming_back_goes_on_with_the_line_left_open():
    # "3. Tg7 oppure 3. Rc5 ... 3.... Rf4": back to 3. Tg7, although 3...Rf4
    # is legal after 3. Rc5 too, which is nearer
    tree = bt.parse(KERES_TEXT, [KERES_UP])
    rook = _find_from(tree.roots[1], "Kb7", "Ke5", "Kc6", "g4", "Rg7")
    assert _line(rook) == ["Kf4", "Kd5", "g3", "Kd4", "Kf3", "Kd3", "g2"]
    king = _find_from(tree.roots[1], "Kb7", "Ke5", "Kc6", "g4", "Kc5")
    assert [king.board.san(c.move) for c in king.children] == ["g3"]
    # "6. ... g2": the pawn, after 6. Rd3, not the king after 6. Tf7+
    check = _find_from(rook, "Kf4", "Kd5", "g3", "Kd4", "Kf3", "Rf7+")
    assert _line(check) == ["Ke2"]


def test_a_line_in_parentheses_is_closed():
    # "2. Bc4 Nf6" fits after 1... c5 too, a line with no moves yet: but the
    # parenthesis closed it
    tree = bt.parse("1. e4 (1... c5) 1... e5 2. Nf3 Nc6 3. Bb5 and 2. Bc4 Nf6")
    after = _find(tree, "e4", "e5")
    assert sorted(after.board.san(c.move) for c in after.children) == ["Bc4", "Nf3"]
    assert not _find(tree, "e4", "c5").children


def test_a_diagram_of_the_game_is_not_a_start():
    shown = chess.Board()
    for san in ("e4", "e5", "Nf3", "Nc6"):
        shown.push_san(san)
    diagram = chess.Board(shown.fen().rsplit(" ", 1)[0] + " 1")    # as confirmed: move 1
    res = bt.moves_from_text("1. e4 e5 2. Nf3 Nc6 Instead 1. d4 d5 2. c4", diagrams=[diagram],
                             open_starts=[(0, diagram)])
    assert len(res.games) == 1
    first = res.games[0].board()
    assert sorted(first.san(v.move) for v in res.games[0].variations) == ["d4", "e4"]
    assert res.diagrams_found == 1


def _find_from(node, *sans):
    for san in sans:
        move = node.board.parse_san(san)
        node = next(c for c in node.children if c.move == move)
    return node


def test_game_from_a_position_keeps_its_setup_and_doubts():
    start = chess.Board(D22)
    root = bt.Node(start)
    child = root.child(start.parse_san("gxf6"))
    child.printed, child.doubt = "gxf6", "gxf6 or Qxf6"
    child.diagram = 1
    game = bt._to_game(root, {"Event": "Book"})
    assert game.headers["FEN"] == D22
    assert game.headers["Event"] == "Book"
    node = game.variations[0]
    assert node.move == start.parse_san("gxf6")
    assert "could be gxf6 or Qxf6" in node.comment and "diagram 2" in node.comment
    assert "differs" not in node.comment
    child.diagram_differs = 3
    game = bt._to_game(root, {})
    assert "differs in 3 square(s)" in game.variations[0].comment


def _positions(game):
    """The positions of a game, those after the last move of the main line first."""
    out, stack = [], [game]
    while stack:
        node = stack.pop()
        out.append(node.board())
        stack.extend(node.variations)
    end = game.end().board()
    return sorted(out, key=lambda b: b.fen() != end.fen())


def test_a_game_goes_on_from_the_page_before():
    first = bt.moves_from_text("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6")
    game = first.games[0]
    assert first.last.fen() == game.end().board().fen()
    before = _positions(game)
    second = bt.moves_from_text("4. Ba4 Nf6 5. O-O Be7", before=before)
    assert second.games == []
    (index, root), = second.continued
    assert before[index].fen() == game.end().board().fen()
    bt.extend(game.end(), root, "continues on page 2")
    assert [n.san() for n in game.mainline()] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4", "Nf6", "O-O", "Be7"]
    assert game.end().parent.parent.parent.comment == "continues on page 2"


def test_a_variation_on_the_next_page_goes_on_from_where_it_belongs():
    first = bt.moves_from_text("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6")
    before = _positions(first.games[0])
    second = bt.moves_from_text("Instead 3... Nf6 4. O-O", before=before)
    (index, root), = second.continued
    assert [before[index].san(c.move) for c in root.children] == ["Nf6"]


def test_a_new_game_on_the_next_page_stays_a_new_game():
    first = bt.moves_from_text("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6")
    second = bt.moves_from_text("1. d4 d5 2. c4 dxc4", before=_positions(first.games[0]))
    assert second.continued == []
    assert [n.san() for n in second.games[0].mainline()] == ["d4", "d5", "c4", "dxc4"]


def _text(text, x0, y0, x1, y1):
    return bt.TextLine((float(x0), float(y0), float(x1), float(y1)), text, 1.0)


def _column(x0, x1, top=200, bottom=1700):
    return [_text("some words of the book, 12. Nf3", x0, y, x1, y + 40) for y in range(top, bottom, 60)]


def test_the_page_number_at_the_foot_of_the_page():
    size = (1600, 2200)
    assert bt.page_numbers(_column(200, 1400) + [_text("41", 1300, 1800, 1340, 1840)], size) == (41, 41)
    assert bt.page_numbers(_column(200, 1400) + [_text("[76]", 700, 1800, 780, 1850)], size) == (76, 76)
    assert bt.page_numbers(_column(200, 1400) + [_text("12", 700, 80, 740, 120)], size) == (12, 12)    # at the top
    assert bt.page_numbers(_column(200, 1400), size) is None


def test_a_double_page_has_two_numbers():
    size = (1600, 2200)
    lines = _column(100, 700) + _column(900, 1500) + [_text("84 \u2014", 120, 1800, 180, 1840),
                                                      _text("\u2014 85", 1400, 1800, 1460, 1840)]
    assert bt.page_numbers(lines, size) == (84, 85)


def test_what_is_not_a_page_number():
    size = (1600, 2200)
    body = _column(200, 1400)
    # the numbers of the problems of a page, a series
    problems = [_text(str(n), 300 + 400 * (k % 3), 1800, 360 + 400 * (k % 3), 1840) for k, n in enumerate((295, 296, 297))]
    assert bt.page_numbers(body + problems, size) is None
    # a numbered diagram, cut by the edge of the photo, a number beside other words
    assert bt.page_numbers(body + [_text("340.", 700, 1800, 760, 1840)], size) is None
    assert bt.page_numbers(body + [_text("349", 1550, 1800, 1598, 1840)], size) is None
    # the page of another book on the table, at the edge of the photo
    assert bt.page_numbers(body + [_text("[161]", 6, 1800, 110, 1850)], size) is None
    assert bt.page_numbers(body + [_text("96", 700, 1800, 740, 1840), _text("2", 680, 1800, 698, 1840)], size) is None
    # a number with text under it is inside the page
    assert bt.page_numbers(body + [_text("8", 700, 1000, 720, 1040)], size) is None


def test_figurines_in_the_text_become_hints():
    assert bt.normalise("2.\u2658f3 \u2013 \u00d7") == f"2.{F}f3 - x"


def _chars(*boxes):
    """The characters of a line as the reader gives them: (text, score, corners)."""
    return [(t, 0.9, [(x0, 0), (x1, 0), (x1, 20), (x0, 20)]) for t, x0, x1 in boxes]


def test_no_room_for_a_figurine_between_two_characters():
    # "6. d4" of a heading: the reader's boxes take in the edges of the letters,
    # so there is ink between the dot and the d, but their middles are too close
    # for a figurine to stand between them
    grey = np.full((20, 80), 255.0, dtype=np.float32)
    grey[:, 15:17] = 0
    assert bt._mark("6. d4", _chars(("6", 0, 10), (".", 10, 14), ("d", 18, 28), ("4", 28, 38)), grey) \
        == f"6. {NO_PIECE}d4"
    # a figurine lost by the reader leaves a wide gap with ink in it
    grey = np.full((20, 80), 255.0, dtype=np.float32)
    grey[4:16, 18:30] = 0
    assert bt._mark("6. d4", _chars(("6", 0, 10), (".", 10, 14), ("d", 34, 44), ("4", 44, 54)), grey) \
        == f"6. {F}d4"


def _bold_line(text, *spans):
    line = _tl(0, 0, 10, 10, text)
    line.main = list(spans)
    return line


def test_the_moves_in_bold_are_marked():
    text = bt.joined([_bold_line("Dopo 5. c3 Ad7 il Bianco", (5, 14)), _table("6. d4")])
    assert text == f"Dopo {bt.BOLD_START}5. c3 Ad7{bt.BOLD_END} il Bianco {bt.TABLE_START}6. d4{bt.TABLE_END}"


def test_the_moves_in_bold_are_the_main_line():
    # an opening book: the text names 3. Ac4 first, the bold gives the line of the book
    text = bt.joined([_bold_line("1. e4 e5 2. Cf3 Cc6", (0, 19)), _tl(0, 0, 10, 10, "Dopo 3. Ac4 Ac5 si ha l'Italiana."),
                      _bold_line("3. Ab5 a6", (0, 9))])
    game, = bt.moves_from_text(bt.normalise(text)).games
    assert [n.san() for n in game.mainline()] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    nc6 = game.end().parent.parent
    assert [v.san() for v in nc6.variations] == ["Bb5", "Bc4"]
    assert [n.san() for n in nc6.variations[1].mainline()] == ["Bc5"]


def test_a_move_in_bold_goes_on_from_the_main_line():
    # "3. Ac4" was read last and is open too: the move in bold goes on from the main line
    text = bt.joined([_bold_line("1. e4 e5 2. Cf3 Cc6 3. Ab5", (0, 26)), _tl(0, 0, 10, 10, "Anche 3. Ac4."),
                      _bold_line("3... a6 4. Aa4", (0, 14))])
    game, = bt.moves_from_text(bt.normalise(text)).games
    assert [n.san() for n in game.mainline()] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6", "Ba4"]
    nc6 = game.next().next().next().next()
    assert [v.san() for v in nc6.variations] == ["Bb5", "Bc4"]
    assert not nc6.variations[1].variations


def test_a_line_of_moves_standing_alone_is_a_heading_of_the_main_line():
    lines = [_text("questa manovra costa troppi tempi", 0, y, 400, y + 30) for y in (0, 40, 80)]
    heading = _text("5... Ad7 (32)", 100, 160, 250, 190)
    inside = _text("6. Te1 b5", 0, 240, 150, 270)
    lines += [heading, inside] + [_text("il Bianco ha un vantaggio", 0, y, 400, y + 30) for y in (280, 320, 360)]
    bt._headings(lines)
    assert heading.main == [(0, len(heading.text))]
    assert inside.main == []


def test_on_a_page_with_little_tables_the_bold_is_a_variation():
    lines = [_bold_line("Molto più semplice di 5. Rd4 g4,", (22, 31)), _table("5. Re5!")]
    bt._tables_before_bold(lines)
    assert lines[0].main == []
    lines = [_bold_line("Molto più semplice di 5. Rd4 g4,", (22, 31))]
    bt._tables_before_bold(lines)
    assert lines[0].main == [(22, 31)]


def test_a_variation_on_the_next_page_goes_back_to_the_main_line():
    # an opening book: the page before ends with the main line (5. c3 Ad7 6. d4)
    # and a side line (5. 0-0 Ag4 6. h3), both with moves after 5. ...; "5... g6"
    # in bold on the next page goes on from the main line
    game = chess.pgn.Game()
    node = game
    for san in "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 d6".split():
        node = node.add_main_variation(node.board().parse_san(san))
    fork = node
    for san in "c3 Bd7 d4".split():
        node = node.add_main_variation(node.board().parse_san(san))
    side = fork
    for san in "O-O Bg4 h3".split():
        side = side.add_variation(side.board().parse_san(san))
    # the page stopped on the side line: its positions first
    refs = [side, fork.variations[1], fork.variations[1].next()] + [n for n in game.mainline()]
    place = {n.board().fen(): k for k, n in enumerate(refs)}
    links = [(place.get(n.parent.board().fen()), n.is_mainline(), bool(n.variations)) for n in refs]
    before = [n.board() for n in refs]
    text = bt.joined([_bold_line("5... g6", (0, 7))])
    res = bt.moves_from_text(bt.normalise(text), before=before, before_links=links)
    (index, root), = res.continued
    assert before[index].fen() == fork.variations[0].board().fen()          # after 5. c3
    assert [before[index].san(c.move) for c in root.children] == ["g6"]
    # without knowing how they follow one another, the side line read last wins
    res = bt.moves_from_text(bt.normalise(text), before=before)
    (index, root), = res.continued
    assert before[index].fen() == fork.variations[1].board().fen()          # after 5. 0-0


def _shape(*cells):
    """A figurine's shape as book_text compares them: the squares given inked."""
    s = np.zeros(bt.GLYPH_SIZE * bt.GLYPH_SIZE + 1, dtype=np.float32)
    for c in cells:
        s[c] = 1.0
    s[-1] = 1 / 3
    return s


KNIGHT = _shape(*range(0, 60))
QUEEN = _shape(*range(60, 120))
BISHOP = _shape(*range(20, 80))
ROOK = _shape(*range(84, 144))


def test_the_shape_of_a_figurine_is_cut_to_its_ink():
    # a figurine lost in the gap, with a speck of dirt under the line: the
    # shape is the figurine's only, whatever the speck
    grey = np.full((40, 80), 255.0, dtype=np.float32)
    grey[5:25, 20:32] = 0
    clean = bt._glyph(grey, 15, 40, 0, 40, 255.0)
    grey[36:38, 38:40] = 0
    assert np.array_equal(bt._glyph(grey, 15, 40, 0, 40, 255.0), clean)
    assert clean[:-1].min() == 1.0                  # all ink: the block fills it
    assert bt._glyph(np.full((40, 80), 255.0, dtype=np.float32), 15, 40, 0, 40, 255.0) is None


def test_the_shapes_of_the_figurines_are_kept_with_their_place():
    grey = np.full((20, 120), 255.0, dtype=np.float32)
    grey[4:16, 18:30] = 0                           # lost in the gap
    grey[4:16, 60:70] = 0                           # read as "E"
    glyphs = []
    text = bt._mark("6. d4 Ee1", _chars(("6", 0, 10), (".", 10, 14), ("d", 34, 44), ("4", 44, 54),
                                        ("E", 60, 70), ("e", 70, 80), ("1", 80, 90)), grey, glyphs)
    assert text == f"6. {F}d4 Ee1"
    assert [at for at, _ in glyphs] == [3, 7]
    # through the text as the moves are read: the mark of the shape goes, its place stays
    line = _tl(0, 0, 10, 10, text)
    line.glyphs = glyphs
    line.main = [(0, 6)]
    s, at = bt.glyph_text([_tl(0, 0, 10, 10, "Dopo\u2026"), line])
    assert s[sorted(at)[0]] == F and s[sorted(at)[1]] == "E"
    assert s == f"Dopo... {bt.BOLD_START}6. {F}d4{bt.BOLD_END} Ee1"


def test_a_shape_is_the_piece_most_of_the_nearest_are():
    known = [(KNIGHT, "N")] * 3 + [(QUEEN, "Q")] * 3 + [(QUEEN, "N")]      # one learned wrong
    assert bt.looks_like(QUEEN, known) == "Q"
    assert bt.looks_like(KNIGHT, known) == "N"
    assert bt.looks_like(KNIGHT, known[:2]) is None                          # too few to tell
    assert bt.unlike(ROOK, known) == frozenset({"N", "Q"})
    assert bt.unlike(KNIGHT, known) == frozenset({"Q"})


def test_the_shape_of_a_figurine_tells_the_piece():
    # after 1. e4 e5 "2. ☐f3" can be the knight or the queen
    text = f"1. e4 e5 2. {F}f3"
    at = {text.index(F): QUEEN}
    known = [(KNIGHT, "N")] * 3 + [(QUEEN, "Q")] * 3
    game, = bt.moves_from_text(text).games
    assert game.end().san() == "Nf3" and "could be" in game.end().comment       # nothing tells them apart
    game, = bt.moves_from_text(text, glyphs=at, known=known).games
    assert game.end().san() == "Qf3" and not game.end().comment
    # a shape like none of the pieces known: the one not known yet, still to check
    at = {text.index(F): ROOK}
    known = [(KNIGHT, "N")] * 3 + [(BISHOP, "B")] * 3
    game, = bt.moves_from_text(text, glyphs=at, known=known).games
    assert game.end().san() == "Qf3" and "could be" in game.end().comment


def test_a_figurine_the_rules_tell_is_learned():
    # "2... ☐c6" can be the knight only: its shape is learned, and then tells
    # "3. ☐f3" (knight or queen) where nothing else does
    text = f"1. e4 e5 2. d4 {F}c6 3. {F}f3"
    at = {text.index(F): KNIGHT, text.rindex(F): KNIGHT}
    res = bt.moves_from_text(text, glyphs=at, known=[(KNIGHT, "N")] * 2 + [(QUEEN, "Q")] * 3)
    game, = res.games
    assert game.end().san() == "Nf3" and not game.end().comment
    assert [p for _, p in res.figurines] == ["N"]
    # a book with letters: its letters are no figurines
    text = "1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. Ba4 " + f"{F}f6"
    res = bt.moves_from_text(text, glyphs={text.index(F): QUEEN}, known=[(QUEEN, "Q")] * 3)
    assert res.figurines == []


def test_a_number_right_after_a_move_number_is_a_move_read_badly():
    # "13. 04 Cg4" (the move of the 13th read "04"): not a 4th move g4
    tree = bt.parse("1. e4 e5 2. Nf3 Nc6 3. Bb5 a6 4. 04 g4")
    assert [x.printed for x in tree.nodes() if x.parent is not None] == ["e4", "e5", "Nf3", "Nc6", "Bb5", "a6"]
    # a number after a move is a number
    tree = bt.parse("1. e4 e5 2 Nf3 Nc6 3 Bb5")
    assert tree.read == 5
