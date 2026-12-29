"""The strong players' games of the Lichess archive (tattiche/partite_lichess.py).

The games here are written for the test."""
import io

import zstandard

from tattiche import partite_lichess as P


def gioco(bianco=2300, nero=2250, cadenza="600+0", fine="Normal", mosse="1. e4 e5 2. Nf3 1-0", titolo=None):
    t = f'[BlackTitle "{titolo}"]\n' if titolo else ""
    return (f'[Event "Rated Rapid game"]\n[Site "https://lichess.org/x"]\n[WhiteElo "{bianco}"]\n'
            f'[BlackElo "{nero}"]\n{t}[TimeControl "{cadenza}"]\n[Termination "{fine}"]\n\n{mosse}\n\n')


def test_the_estimated_duration_as_lichess():
    assert P.durata("600+0") == 600 and P.durata("180+2") == 260 and P.durata("-") == 0


def test_only_strong_players_rapid_or_classical_and_not_abandoned():
    testo = (gioco() + gioco(nero=2190) + gioco(cadenza="180+2") + gioco(fine="Abandoned") + gioco(titolo="BOT") +
             gioco(fine="Time forfeit", mosse="1. d4 d5 0-1") + gioco(bianco=2400, nero=2300, cadenza="1800+20"))
    tenute = list(P.partite(io.StringIO(testo)))
    assert len(tenute) == 3
    assert tenute[1].endswith("1. d4 d5 0-1\n") and '[Termination "Time forfeit"]' in tenute[1]
    # the thresholds can change
    assert len(list(P.partite(io.StringIO(testo), min_elo=2100, min_secondi=200))) == 5
    # a titled player is a person: kept
    assert len(list(P.partite(io.StringIO(gioco(titolo="FM"))))) == 1


def test_the_last_game_without_a_blank_line_after_it():
    testo = gioco().rstrip("\n")
    assert len(list(P.partite(io.StringIO(testo)))) == 1


def test_from_a_compressed_archive(tmp_path):
    archivio = tmp_path / "mese.pgn.zst"
    archivio.write_bytes(zstandard.ZstdCompressor().compress((gioco() * 5).encode()))
    uscita = tmp_path / "forti.pgn"
    assert P.main(["-n", "3", "-o", str(uscita), "--file", str(archivio)]) == 0
    assert uscita.read_text(encoding="utf-8").count("[Event ") == 3
