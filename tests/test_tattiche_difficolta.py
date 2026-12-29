"""How hard a problem is (tattiche/difficolta.py)."""
import chess
import chess.engine
import pytest

from tattiche import difficolta as D


class Analisi:
    def __init__(self, infos):
        self.infos = infos

    def __enter__(self):
        return iter(self.infos)

    def __exit__(self, *a):
        return False


class MotoreFinto:
    """analysis() gives, depth after depth, the best move of a table: {fen key: [uci at depth 1, 2, ...]}."""

    def __init__(self, tabella):
        self.tabella = tabella
        self.limiti = []

    def analysis(self, board, limit, game=None):
        self.limiti.append(limit)
        mosse = self.tabella[" ".join(board.fen().split()[:4])]
        infos = [{"string": "a line without a pv"}]
        for d, u in enumerate(mosse, 1):
            infos.append({"depth": d, "nodes": 1000 * d, "pv": [chess.Move.from_uci(u)]})
        return Analisi(infos)


FEN = "r3k3/8/8/1N6/8/8/8/4K3 w - - 0 1"
CHIAVE = " ".join(FEN.split()[:4])


def test_the_depth_from_which_the_engine_keeps_the_move():
    m = chess.Move.from_uci("b5c7")
    motore = MotoreFinto({CHIAVE: ["b5d6", "b5c7", "b5a7", "b5c7", "b5c7"]})
    assert D.profondita(motore, chess.Board(FEN), m) == (4, 4000)
    assert motore.limiti[0].depth == D.PROFONDITA_MASSIMA and motore.limiti[0].nodes == D.NODI_MASSIMI
    # never kept: one more than the deepest
    assert D.profondita(MotoreFinto({CHIAVE: ["b5c7", "b5d6"]}), chess.Board(FEN), m, massima=8) == (9, 2000)


def test_the_features_of_a_problem():
    dopo = chess.Board(FEN)
    for u in ("b5c7", "e8d7"):
        dopo.push_uci(u)
    motore = MotoreFinto({CHIAVE: ["b5c7"], " ".join(dopo.fen().split()[:4]): ["c7e6", "c7a8", "c7a8"]})
    r = D.caratteristiche(motore, chess.Board(FEN), ["b5c7", "e8d7", "c7a8"])
    assert r["depth_first"] == 1 and r["depth"] == 2 and r["moves"] == 2
    assert r["quiet"] == 0 and r["first_quiet"] == 0 and r["mate"] == 0 and r["pieces"] == 4
    assert r["nodes_log"] == pytest.approx(3.301, abs=0.001)


def test_rank_correlation():
    assert D.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1)
    assert D.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1)
    assert D.spearman([1, 1, 1], [1, 2, 3]) == 0.0


def test_the_rating_fitted_from_the_features():
    righe = [{"depth": d, "moves": m} for d, m in ((1, 1), (2, 1), (3, 2), (4, 2), (5, 3))]
    punteggi = [1000 + 100 * r["depth"] + 50 * r["moves"] for r in righe]
    modello = D.tara(righe, punteggi, ("depth", "moves"))
    assert modello["weights"]["depth"] == pytest.approx(100) and modello["intercept"] == pytest.approx(1000)
    assert D.stima(modello, {"depth": 6, "moves": 3}) == pytest.approx(1750)


def test_rating_and_level():
    facile = {"depth": 1, "depth_first": 1, "nodes_log": 3.0, "moves": 1, "quiet": 0, "first_quiet": 0,
              "sacrifice": 0, "mate": 1, "pieces": 10}
    difficile = dict(facile, depth=14, depth_first=14, nodes_log=6.4, moves=3, quiet=2, first_quiet=1, mate=0,
                     pieces=24)
    assert D.punteggio(facile) < D.punteggio(difficile)
    assert 400 <= D.punteggio(facile) and D.punteggio(difficile) <= 3000
    assert D.punteggio(dict(facile, nodes_log=-50)) == 400
    assert [D.livello(x) for x in (400, 1299, 1300, 1799, 1800, 3000)] == \
        ["beginner", "beginner", "intermediate", "intermediate", "advanced", "advanced"]
