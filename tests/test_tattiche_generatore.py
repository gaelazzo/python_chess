"""The generator of tactics problems (tattiche/generatore.py).

The engine is a fake that knows only the positions of the test: an unknown
position is even (0) and has no clear best move, so the scan finds a chance
only where the test says so. One test uses the real engine, when there is one.
"""
import io
import os

import chess
import chess.engine
import chess.pgn
import pytest

from tattiche import generatore as G


class MotoreFinto:
    """analyse() from a table: chiave -> [(uci, score)], best first.

    score is centipawns for the side to move, or "#n" for mate in n.
    `profonde` is the same, used only with the verification nodes."""

    def __init__(self, tabella, profonde=None, regole=None):
        self.tabella = tabella
        self.profonde = profonde or {}
        self.nodi_verifica = (regole or G.Regole()).nodi_verifica

    def _punti(self, board, s):
        if isinstance(s, str) and s.startswith("#"):
            return chess.engine.PovScore(chess.engine.Mate(int(s[1:])), board.turn)
        return chess.engine.PovScore(chess.engine.Cp(s), board.turn)

    def analyse(self, board, limit, multipv=1):
        k = G.chiave(board)
        righe = self.tabella.get(k)
        if limit.nodes >= self.nodi_verifica and k in self.profonde:
            righe = self.profonde[k]
        if righe is None:
            righe = [(m.uci(), 0) for m in list(board.legal_moves)[:multipv]]
        return [{"score": self._punti(board, s), "pv": [chess.Move.from_uci(u)]} for u, s in righe[:multipv]]


def partita(mosse, fen=None, **intestazioni):
    """A game from SAN moves (from fen if given)."""
    g = chess.pgn.Game()
    if fen:
        g.setup(fen)
    for k, v in intestazioni.items():
        g.headers[k] = v
    nodo, b = g, g.board()
    for san in mosse.split():
        m = b.parse_san(san)
        nodo = nodo.add_variation(m)
        b.push(m)
    return g


def dopo(mosse, fen=None):
    """The chiave of the position after the moves."""
    b = chess.Board(fen) if fen else chess.Board()
    for san in mosse.split():
        b.push_san(san)
    return G.chiave(b)


def problemi(g, tabella, profonde=None):
    rapporto = G.Rapporto()
    trovati = G.problemi_della_partita(g, MotoreFinto(tabella, profonde), G.Regole(), rapporto)
    return trovati, rapporto


def test_the_opponent_mistake_with_one_winning_move_is_a_problem():
    # 2...Qh4?? hangs the queen: only Nxh4 wins it
    g = partita("e4 e5 Nf3 Qh4 Nxh4", Site="https://lichess.org/abc", WhiteElo="1500", BlackElo="1480", ECO="C40")
    trovati, r = problemi(g, {dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)]})
    assert len(trovati) == 1
    p = trovati[0]
    assert p["fen"] == dopo("e4 e5 Nf3 Qh4") + " 2 3"
    assert p["ok"] == "f3h4" and p["solution"] == ["f3h4"]
    assert p["moves"] == "e2e4 e7e5 g1f3 d8h4"
    assert p["mistake"] == "d8h4"
    assert p["taken"] is True
    assert p["win_before"] == 50.0 and p["win_after"] > 80
    assert p["mate"] is None
    assert p["site"] == "https://lichess.org/abc"
    assert p["white_elo"] == 1500 and p["black_elo"] == 1480 and p["eco"] == "C40"
    assert r.candidate == 1 and r.problemi == 1 and r.partite == 1


def test_a_missed_chance_is_a_problem_too_and_only_the_first_chance_of_the_game_counts():
    # White misses Nxh4 (3.Nc3), then Black has Qxe4+: the game was already decided
    g = partita("e4 e5 Nf3 Qh4 Nc3 Qxe4+")
    trovati, r = problemi(g, {
        dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)],
        dopo("e4 e5 Nf3 Qh4 Nc3"): [("h4e4", 500), ("a7a6", 0)],
    })
    assert [(p["ok"], p["taken"]) for p in trovati] == [("f3h4", False)]
    assert r.candidate == 1 and r.posizioni == 4     # the scan stops at the first chance


def test_the_first_chance_stops_the_game_even_when_it_is_not_a_problem():
    g = partita("e4 e5 Nf3 Qh4 Nc3 Qxe4+")
    trovati, r = problemi(g, {
        dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 450)],
        dopo("e4 e5 Nf3 Qh4 Nc3"): [("h4e4", 500), ("a7a6", 0)],
    })
    assert trovati == [] and r.scartate["not_unique"] == 1


def test_the_first_chance_can_be_black_s():
    g = partita("e4 e5 Qh5 Nc6 Bc4 Nf6 Qxf7#")
    trovati, _ = problemi(g, {dopo("e4 e5 Qh5 Nc6 Bc4 Nf6"): [("h5f7", "#1"), ("d2d3", 0)]})
    assert len(trovati) == 1 and trovati[0]["mate"] == 1 and trovati[0]["taken"] is True
    g = partita("e4 e5 Bc4 Bc5 Nc3 Qh4 Nf3 Qxf2#")
    trovati, _ = problemi(g, {dopo("e4 e5 Bc4 Bc5 Nc3 Qh4 Nf3"): [("h4f2", "#1"), ("a7a6", 0)]})
    assert [(p["ok"], p["fen"].split()[1]) for p in trovati] == [("h4f2", "b")]


def test_a_chance_the_deeper_analysis_does_not_confirm_was_not_a_mistake():
    # the scan sees 2...Qh4 as a mistake, the deeper analysis does not: 3...Qxe4+ is the first chance
    g = partita("e4 e5 Nf3 Qh4 Nc3 Qxe4+")
    k = dopo("e4 e5 Nf3 Qh4")
    trovati, r = problemi(g, {k: [("f3h4", 500), ("d2d3", 0)],
                              dopo("e4 e5 Nf3 Qh4 Nc3"): [("h4e4", 500), ("a7a6", 0)]},
                          profonde={k: [("f3h4", 100), ("d2d3", -300)]})
    assert [p["ok"] for p in trovati] == ["h4e4"] and r.scartate["not_confirmed"] == 1


def test_the_solution_goes_on_while_the_solver_move_is_again_the_only_one():
    g = partita("e4 e5 Nf3 Qh4 Nxh4")
    trovati, _ = problemi(g, {
        dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)],
        dopo("e4 e5 Nf3 Qh4 Nxh4"): [("b8c6", -500)],
        dopo("e4 e5 Nf3 Qh4 Nxh4 Nc6"): [("f1c4", 520), ("a2a3", 0)],
    })
    # the answer after Bc4 is not kept: no only move follows it
    assert trovati[0]["solution"] == ["f3h4", "b8c6", "f1c4"]


def test_two_winning_moves_are_not_a_problem():
    g = partita("e4 e5 Nf3 Qh4")
    trovati, r = problemi(g, {dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 450)]})
    assert trovati == []
    assert r.candidate == 1 and r.scartate["not_unique"] == 1


def test_the_only_legal_move_is_not_a_problem():
    fen = "r5k1/8/8/8/8/8/6PP/6K1 b - - 0 1"
    g = partita("Ra1+", fen=fen)
    trovati, r = problemi(g, {dopo("Ra1+", fen): [("g1f2", 500)]})
    assert trovati == [] and r.scartate["forced"] == 1


def test_a_single_recapture_is_not_a_problem():
    g = partita("e4 d5 exd5")
    trovati, r = problemi(g, {dopo("e4 d5 exd5"): [("d8d5", 500), ("a7a6", 0)]})
    assert trovati == [] and r.scartate["recapture"] == 1


def test_a_mate_is_right_even_when_there_are_other_mates():
    fen = "7k/6pp/8/n7/8/8/8/RR4K1 b - - 0 1"
    g = partita("Nc4", fen=fen)
    trovati, _ = problemi(g, {dopo("Nc4", fen): [("a1a8", "#1"), ("b1b8", "#1")]})
    assert len(trovati) == 1
    assert trovati[0]["solution"] == ["a1a8"] and trovati[0]["mate"] == 1


def test_the_deeper_analysis_must_confirm_the_edge():
    g = partita("e4 e5 Nf3 Qh4")
    k = dopo("e4 e5 Nf3 Qh4")
    trovati, r = problemi(g, {k: [("f3h4", 500), ("d2d3", 0)]}, profonde={k: [("f3h4", 100), ("d2d3", -300)]})
    assert trovati == [] and r.scartate["not_confirmed"] == 1


def test_the_same_position_in_two_games_is_one_problem(tmp_path):
    testo = str(partita("e4 e5 Nf3 Qh4 Nxh4")) + "\n\n" + str(partita("e4 e5 Nf3 Qh4 Nc3")) + "\n"
    f = tmp_path / "partite.pgn"
    f.write_text(testo, encoding="utf-8")
    motore = MotoreFinto({dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)]})
    visti = []
    trovati, r = G.genera(str(f), motore, avanzamento=lambda x: visti.append(x.partite))
    assert len(trovati) == 1 and r.doppioni == 1 and r.partite == 2
    assert visti == [1, 2]
    trovati, r = G.genera(str(f), motore, massimo_partite=1)
    assert r.partite == 1


def _stockfish():
    percorso, _ = G._motore_di_config()
    return percorso if os.path.isfile(percorso) else None


@pytest.mark.skipif(_stockfish() is None, reason="no engine in the folder engines")
def test_with_the_real_engine_the_hanging_queen_is_found():
    g = partita("e4 e5 Nf3 Qh4 Nxh4")
    motore = chess.engine.SimpleEngine.popen_uci(_stockfish())
    try:
        motore.configure({"Threads": 1})
        r = G.Rapporto()
        trovati = G.problemi_della_partita(g, motore, G.Regole(nodi_scorsa=50_000, nodi_verifica=200_000), r)
    finally:
        motore.quit()
    assert [p["ok"] for p in trovati] == ["f3h4"]
    assert trovati[0]["taken"] is True


class MisuraFinta:
    """The engine of the difficulty: it always sees the move of the solution at once."""

    def __init__(self, soluzione):
        self.mosse = iter(soluzione[::2])

    def analysis(self, board, limit, game=None):
        m = chess.Move.from_uci(next(self.mosse))

        class Analisi:
            def __enter__(self):
                return iter([{"depth": 1, "nodes": 40, "pv": [m]}])  # as Stockfish at depth 1

            def __exit__(self, *a):
                return False
        return Analisi()


def test_every_problem_has_its_types_and_with_the_measuring_engine_its_rating():
    g = partita("e4 e5 Nf3 Qh4 Nxh4")
    tabella = {dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)]}
    trovati, _ = problemi(g, tabella)
    assert isinstance(trovati[0]["types"], list) and "rating" not in trovati[0]
    r = G.Rapporto()
    trovati = G.problemi_della_partita(g, MotoreFinto(tabella), G.Regole(), r, misura=MisuraFinta(["f3h4"]))
    assert 400 <= trovati[0]["rating"] < 1300 and trovati[0]["level"] == "beginner"


def test_every_problem_is_handed_over_as_soon_as_it_is_found(tmp_path):
    f = tmp_path / "partite.pgn"
    f.write_text(str(partita("e4 e5 Nf3 Qh4 Nxh4")) + "\n", encoding="utf-8")
    dati = []
    trovati, _ = G.genera(str(f), MotoreFinto({dopo("e4 e5 Nf3 Qh4"): [("f3h4", 500), ("d2d3", 0)]}),
                          ciascuno=dati.append)
    assert dati == trovati and len(dati) == 1
