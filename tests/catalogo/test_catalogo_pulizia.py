"""The cleaning of a proposed set: only positions and moves stay."""
import chess
import chess.pgn
import io
import pytest

from catalogo.pulizia import Rifiuto, chiave, impronta, pulisci, pulisci_pgn, pulisci_posizioni

MASSIMI = {"openings": 3000, "tactics": 500, "endgames": 200}

APERTURA = """[Event "Spanish: main line"]
[Site "Wijk aan Zee"]
[Date "2024.01.20"]
[White "Carlsen, Magnus"]
[Black "Caruana, Fabiano"]
[Annotator "Someone"]
[Result "1/2-1/2"]
[ECO "C65"]

{A famous line.} 1. e4 e5 2. Nf3 Nc6 3. Bb5 {The Spanish.} Nf6 $1 (3... a6 4. Ba4 $5) 4. O-O 1/2-1/2
"""

FINALE = """[Event "Lucena position"]
[White "?"]
[Black "?"]
[Result "1-0"]
[SetUp "1"]
[FEN "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"]

1. Rd1+ {check first} Ke7 1-0
"""


def mosse(pgn):
    g = chess.pgn.read_game(io.StringIO(pgn))
    fuori = []

    def giro(n):
        for v in n.variations:
            fuori.append(v.move.uci())
            giro(v)
    giro(g)
    return g, fuori


def test_an_opening_keeps_moves_and_variations_and_drops_the_rest():
    pulito, r = pulisci_pgn(APERTURA, "openings", 3000)
    g, m = mosse(pulito)
    _, prima = mosse(APERTURA)
    assert m == prima                                  # every move, variations included
    assert "famous" not in pulito and "Spanish." not in pulito
    assert "Carlsen" not in pulito and "Caruana" not in pulito and "Wijk" not in pulito
    assert "Someone" not in pulito and "2024" not in pulito
    assert "$1" not in pulito and "$5" not in pulito
    assert g.headers["Event"] == "Spanish: main line"   # the name of the line stays
    assert g.headers["ECO"] == "C65" and g.headers["Result"] == "1/2-1/2"
    assert r["comments_removed"] == 2 and r["symbols_removed"] == 2
    assert r["headers_removed"] == 5                    # Site, Date, White, Black, Annotator
    assert r["elements"] == len(prima) and r["without_game"] == 0 and r["keys"] == []


def test_an_endgame_keeps_its_position_name_and_solution():
    pulito, r = pulisci_pgn(FINALE, "endgames", 200)
    g, m = mosse(pulito)
    assert g.headers["FEN"] == "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"
    assert g.headers["Event"] == "Lucena position" and g.headers["Result"] == "1-0"
    assert m == ["c1d1", "d8e7"] and "check first" not in pulito
    assert r["elements"] == 1 and r["without_game"] == 1
    assert r["keys"] == [chiave(chess.Board("1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1"))]


def test_a_long_event_is_not_a_name_and_goes():
    pulito, r = pulisci_pgn(f'[Event "{"x" * 81}"]\n\n1. e4 *\n', "openings", 3000)
    assert "xxxx" not in pulito and r["headers_removed"] == 1


@pytest.mark.parametrize("testo, genere, messaggio", [
    ("", "openings", "no games"),
    ("1. e4 e5 2. Ke3 *", "openings", "Game 1"),
    ('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/4K2R w K - 0 1"]\n\n1. Rh8+ *', "openings", "initial position"),
    ('[Event "x"]\n\n*', "openings", "no moves"),
    ("1. e4 *", "endgames", "needs its position"),
    ('[SetUp "1"]\n[FEN "4k3/8/8/8/8/8/8/4K3 w - - 0 1"]\n\n*\n\n[SetUp "1"]\n[FEN "8/8/8/8/8/8/8/K7 w - - 0 1"]\n\n*',
     "endgames", "Game 2: the position is not possible"),
])
def test_what_is_refused(testo, genere, messaggio):
    with pytest.raises(Rifiuto, match=messaggio):
        pulisci_pgn(testo, genere, 3000)


def test_too_many_moves_or_positions():
    with pytest.raises(Rifiuto, match="at most 3 in one set"):
        pulisci_pgn("1. e4 e5 2. Nf3 Nc6 *", "openings", 3)
    with pytest.raises(Rifiuto, match="Too many positions: at most 1"):
        pulisci_pgn(FINALE + "\n" + FINALE, "endgames", 1)


GIOCO = "e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 f3g5"


def _fen(uci):
    b = chess.Board()
    for m in uci.split():
        b.push_uci(m)
    return b.fen()


def test_tactics_keep_position_right_move_and_game_and_drop_the_rest():
    riga = {"fen": _fen(GIOCO), "ok": "d7d5", "moves": GIOCO, "eco": "C57", "white": "Rossi, Mario",
            "black": "Bianchi", "gamedate": "2025.03.01", "move": "f6e4", "successful": 3, "ntry": 4,
            "skip": False, "lastTry": ""}
    puliti, r = pulisci_posizioni([riga], 500)
    assert puliti == [{"fen": _fen(GIOCO), "ok": "d7d5", "moves": GIOCO, "eco": "C57"}]
    assert r["fields_removed"] == 6            # white, black, gamedate, move, successful, ntry
    assert r["elements"] == 1 and r["without_game"] == 0


def test_tactics_without_game_are_counted_and_duplicates_dropped():
    sola = {"fen": "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "ok": "a1a8"}
    stessa = {"fen": "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 12 40", "ok": "a1a8"}   # other counters
    puliti, r = pulisci_posizioni([sola, stessa], 500)
    assert len(puliti) == 1 and puliti[0]["moves"] == ""
    assert r["without_game"] == 1 and r["duplicates_removed"] == 1 and r["elements"] == 1


@pytest.mark.parametrize("riga, messaggio", [
    ({"fen": "not a fen", "ok": "e2e4"}, "FEN is not valid"),
    ({"fen": "8/8/8/8/8/8/8/K7 w - - 0 1", "ok": "a1a2"}, "not possible"),
    ({"fen": chess.STARTING_FEN, "ok": "e2e5"}, "right move is not legal"),
    ({"fen": chess.STARTING_FEN, "ok": "Nf3"}, "right move is not legal"),
    ({"fen": _fen(GIOCO), "ok": "d7d5", "moves": "e2e4 e7e5 e1e3"}, "illegal move"),
    ({"fen": _fen(GIOCO), "ok": "d7d5", "moves": "e2e4 e7e5"}, "does not reach"),
    ("e2e4", "not a position"),
])
def test_tactics_refused(riga, messaggio):
    with pytest.raises(Rifiuto, match=messaggio):
        pulisci_posizioni([riga], 500)


def test_tactics_empty_or_too_many():
    with pytest.raises(Rifiuto, match="no positions"):
        pulisci_posizioni([], 500)
    with pytest.raises(Rifiuto, match="at most 1"):
        pulisci_posizioni([{"fen": chess.STARTING_FEN, "ok": "e2e4"}] * 2, 1)


def test_the_genre_chooses_the_cleaning_and_the_fingerprint_is_stable():
    with pytest.raises(Rifiuto, match="genre"):
        pulisci("music", "", MASSIMI)
    a, _ = pulisci("openings", APERTURA, MASSIMI)
    b, _ = pulisci("openings", APERTURA.replace("{A famous line.} ", ""), MASSIMI)
    assert impronta(a) == impronta(b)                     # comments do not change the set
    t, _ = pulisci("tactics", [{"fen": chess.STARTING_FEN, "ok": "e2e4"}], MASSIMI)
    assert impronta(t) == impronta([{"fen": chess.STARTING_FEN, "ok": "e2e4", "moves": ""}])
