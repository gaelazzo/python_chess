"""The rules of the types of tactic (tattiche/tipi.py), one position each.

The positions are built for the test (none comes from a book)."""
import chess
import chess.engine

from tattiche import tipi as T


def tipi(fen, mosse, minacce=None):
    b = chess.Board(fen)
    for u in mosse.split():                 # the test positions must be right
        assert chess.Move.from_uci(u) in b.legal_moves, u
        b.push_uci(u)
    return T.tipi(chess.Board(fen), mosse.split(), minacce)


def test_knight_fork():
    # Nc7+ forks the king and the rook
    assert "knight_fork" in tipi("r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1", "b5c7 e8d7 c7a8")


def test_double_attack_with_the_queen():
    # Qa4+ attacks the king and the rook on h4
    t = tipi("4k3/8/8/8/7r/8/8/3QK3 w - - 0 1", "d1a4 e8f7 a4h4")
    assert "double_attack" in t and "knight_fork" not in t


def test_a_piece_that_can_be_taken_for_nothing_does_not_fork():
    # Qd5 "attacks" the rook and the knight, but the pawn takes the queen
    assert not {"double_attack", "knight_fork"} & set(tipi("4k3/8/2p1r3/n7/8/8/8/3Q3K w - - 0 1", "d1d5"))


def test_pin():
    # Bb5 pins the knight to the king, then takes it
    assert "pin_skewer" in tipi("4k3/p2n4/8/8/8/8/8/4KB2 w - - 0 1", "f1b5 a7a6 b5d7")


def test_skewer():
    # Rh4+ through the king to the rook on a4
    assert "pin_skewer" in tipi("7K/8/8/8/r3k3/8/8/7R w - - 0 1", "h1h4 e4d5 h4a4")


def test_discovered_check():
    # the bishop leaves e4: check from the rook, and the bishop takes the rook on a8
    assert "discovered" in tipi("r3k3/8/8/8/4B3/8/8/4R1K1 w - - 0 1", "e4b7 e8d7 b7a8")


def test_back_rank_mate():
    t = tipi("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "d1d8")
    assert "backrank" in t and "mate" in t


def test_a_mate_with_the_king_free_in_front_is_not_back_rank():
    # the rook mates on the back rank, but f7 is free (the bishop guards it): another mate
    t = tipi("6k1/6pp/8/8/2B5/8/8/R5K1 w - - 0 1", "a1a8")
    assert "mate" in t and "backrank" not in t


def test_attraction():
    # Rh8+ Kxh8, then Qh5+ on the king drawn there
    t = tipi("6k1/5p2/8/8/8/8/8/3Q2KR w - - 0 1", "h1h8 g8h8 d1h5")
    assert "attraction" in t and "sacrifice" in t


def test_deflection():
    # Bb5+ makes the queen leave the defence of the rook on h4
    t = tipi("3qk3/8/8/8/7r/8/8/4KB1R w - - 0 1", "f1b5 d8d7 h1h4")
    assert "deflection" in t and "overloading" not in t


def test_overloading():
    # the rook c8 defends both the knight and e8: Bxc5 Rxc5 Re8#
    t = tipi("2r3k1/5ppp/8/2n5/8/8/5BPP/4R1K1 w - - 0 1", "f2c5 c8c5 e1e8")
    assert "overloading" in t and "mate" in t


def test_clearance():
    # the bishop leaves d5 with a capture, the rook goes through it: Rd8#
    t = tipi("6k1/pr3ppp/8/3B4/8/8/5PPP/3R2K1 w - - 0 1", "d5b7 a7a6 d1d8")
    assert "clearance" in t and "discovered" not in t


def test_interference():
    # Nb5 cuts the rook b8 from the knight b2, which is then taken
    assert "interference" in tipi("1r4k1/6pp/8/8/3B4/2N5/1n4PP/6K1 w - - 0 1", "c3b5 h7h6 d4b2")


def test_the_threat_of_a_quiet_move_counts():
    # Rd1 is quiet: the tactic is the threat Rd8#, which h6 avoids
    fen = "6k1/5ppp/8/8/8/8/5PPP/2R3K1 w - - 0 1"
    assert "backrank" not in tipi(fen, "c1d1 h7h6")
    assert "backrank" in tipi(fen, "c1d1 h7h6", {0: ["d1d8"]})


class MotoreFinto:
    def __init__(self, pv):
        self.pv = pv
        self.posizioni = []

    def analyse(self, board, limit):
        self.posizioni.append(board.fen())
        return {"pv": [chess.Move.from_uci(u) for u in self.pv],
                "score": chess.engine.PovScore(chess.engine.Mate(1), board.turn)}


def test_threats_are_asked_for_quiet_moves_only_with_the_opponent_passing():
    motore = MotoreFinto(["d1d8"])
    fen = "6k1/5ppp/8/8/8/8/5PPP/2R3K1 w - - 0 1"
    assert T.minacce(motore, chess.Board(fen), ["c1d1", "h7h6"]) == {0: ["d1d8"]}
    # the engine saw the position after Rd1 with White to move again
    assert [f.split()[:4] for f in motore.posizioni] == [["6k1/5ppp/8/8/8/8/5PPP/3R2K1", "w", "-", "-"]]
    # a check or a capture is not quiet
    assert T.minacce(MotoreFinto(["a1a2"]), chess.Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"), ["d1d8"]) == {}


def test_facts_and_an_empty_solution():
    assert tipi("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "") == []
    assert set(T.FATTI) == {"mate", "sacrifice"}
    assert all(len(v) == 2 for v in T.TIPI.values())
