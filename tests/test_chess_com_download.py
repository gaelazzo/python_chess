"""chess_com_download.load: a month chess.com does not answer for stops the
download and writes nothing. Skipped, the month would stay out of the file for
good: the next run starts from the last month already saved."""
import os

import pytest
import requests

import chess_com_download as CC
import pgngamelist

ARCHIVI = "https://api.chess.com/pub/player/me/games/archives"
OTTOBRE = "https://api.chess.com/pub/player/me/games/2026/10"
NOVEMBRE = "https://api.chess.com/pub/player/me/games/2026/11"

PARTITA = """[Event "Live Chess"]
[Site "Chess.com"]
[Date "2026.11.01"]
[White "me"]
[Black "you"]
[Result "1-0"]
[UTCTime "10:00:00"]
[Link "https://www.chess.com/game/live/{id}"]

1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0
"""


class Risposta:
    def __init__(self, status, dati):
        self.status_code = status
        self._dati = dati

    def json(self):
        if isinstance(self._dati, Exception):
            raise self._dati
        return self._dati


@pytest.fixture
def rete(monkeypatch, tmp_path):
    monkeypatch.setattr(pgngamelist, "PGN_FOLDER", str(tmp_path))
    risposte = {}

    def get(url, headers=None, **kw):
        r = risposte[url]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(CC.requests, "get", get)
    return risposte


def _mese(id_):
    return Risposta(200, {"games": [{"end_time": 1700000000, "pgn": PARTITA.format(id=id_)}]})


def test_every_month_arrives(rete, tmp_path):
    rete[ARCHIVI] = Risposta(200, {"archives": [OTTOBRE, NOVEMBRE]})
    rete[OTTOBRE] = _mese("1")
    rete[NOVEMBRE] = _mese("2")
    assert CC.load("me", "me.pgn", None) == 2
    assert open(tmp_path / "me.pgn", encoding="utf-8").read().count("[Event ") == 2


@pytest.mark.parametrize("ottobre", [Risposta(429, {"message": "slow down"}),
                                     Risposta(502, ValueError("not JSON")),
                                     Risposta(200, ValueError("not JSON")),
                                     Risposta(200, {"message": "no games key"}),
                                     requests.ConnectionError("offline")])
def test_a_month_that_does_not_arrive_stops_without_writing(rete, tmp_path, ottobre):
    rete[ARCHIVI] = Risposta(200, {"archives": [OTTOBRE, NOVEMBRE]})
    rete[NOVEMBRE] = _mese("2")
    rete[OTTOBRE] = ottobre
    with pytest.raises(CC.DownloadError, match="nothing saved"):
        CC.load("me", "me.pgn", None)
    assert not os.path.exists(tmp_path / "me.pgn")


def test_unknown_user_as_before(rete, tmp_path):
    rete[ARCHIVI] = Risposta(404, {"code": 0, "message": "User not found"})
    assert CC.load("me", "me.pgn", None) is None
    assert not os.path.exists(tmp_path / "me.pgn")
