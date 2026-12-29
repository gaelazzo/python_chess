"""The games of strong players from the monthly archive of Lichess (public domain).

The archive (https://database.lichess.org/#standard_games) is one PGN a month,
compressed with zstd, tens of gigabytes: it is read while it downloads, and the
download stops as soon as there are enough games.

A game is kept when both players are people (not the bots of Lichess: above
2600 nearly every game is between bots) rated at least ``--min-elo`` (2200:
below, the mistakes are often gross and make no problem worth having), the time control
is rapid or classical (estimated duration base + 40 x increment of at least
``--min-seconds``, 480 as Lichess: in blitz many mistakes come from the clock),
and the game ended normally or on time (not abandoned).

    env\\Scripts\\python -m tattiche.partite_lichess -n 1500 -o forti.pgn [--month 2026-11]

Then: env\\Scripts\\python -m tattiche.generatore forti.pgn -o problemi.json
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import time

ELENCO = "https://database.lichess.org/standard/list.txt"
_INTESTAZIONE = re.compile(r'^\[(\w+) "(.*)"\]\s*$')


def durata(cadenza: str) -> int:
    """Estimated seconds of a game from its TimeControl ("600+5"), as Lichess: base + 40 x increment."""
    try:
        base, incremento = cadenza.split("+")
        return int(base) + 40 * int(incremento)
    except ValueError:
        return 0


def va_bene(h: dict, min_elo: int, min_secondi: int) -> bool:
    if "BOT" in (h.get("WhiteTitle"), h.get("BlackTitle")):
        return False
    try:
        if int(h.get("WhiteElo", 0)) < min_elo or int(h.get("BlackElo", 0)) < min_elo:
            return False
    except ValueError:
        return False
    if durata(h.get("TimeControl", "-")) < min_secondi:
        return False
    return h.get("Termination", "Normal") in ("Normal", "Time forfeit")


def partite(righe, min_elo: int = 2200, min_secondi: int = 480):
    """The text of each game that passes, from the lines of a PGN (Lichess layout:
    the headers, a blank line, the moves, a blank line)."""
    intestazioni: dict = {}
    testo: list[str] = []
    nelle_mosse = False
    for riga in righe:
        m = _INTESTAZIONE.match(riga)
        if m and nelle_mosse:               # a new game begins without the blank line
            nelle_mosse = False
            intestazioni, testo = {}, []
        if m:
            intestazioni[m.group(1)] = m.group(2)
            testo.append(riga.rstrip("\n"))
            continue
        if not riga.strip():
            if nelle_mosse:
                if va_bene(intestazioni, min_elo, min_secondi):
                    yield "\n".join(testo) + "\n"
                intestazioni, testo, nelle_mosse = {}, [], False
            elif testo:
                testo.append("")
            continue
        nelle_mosse = True
        testo.append(riga.rstrip("\n"))
    if nelle_mosse and va_bene(intestazioni, min_elo, min_secondi):
        yield "\n".join(testo) + "\n"


def ultimo_mese() -> str:
    import requests
    r = requests.get(ELENCO, timeout=60, headers={"User-Agent": "hires-chess-tactics"})
    r.raise_for_status()
    return r.text.split()[0]


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="Strong players' games from the Lichess archive")
    a.add_argument("-n", type=int, default=1500, help="how many games")
    a.add_argument("-o", "--output", required=True)
    a.add_argument("--month", default=None, help="YYYY-MM (default: the latest)")
    a.add_argument("--min-elo", type=int, default=2200)
    a.add_argument("--min-seconds", type=int, default=480)
    a.add_argument("--file", default=None, help="a .pgn.zst already downloaded")
    x = a.parse_args(argv)
    import zstandard

    def scrivi(flusso):
        testo = io.TextIOWrapper(zstandard.ZstdDecompressor().stream_reader(flusso), encoding="utf-8",
                                 errors="replace")
        n, partenza = 0, time.time()
        with open(x.output, "w", encoding="utf-8") as f:
            for g in partite(testo, x.min_elo, x.min_seconds):
                f.write(g + "\n")
                n += 1
                if n % 100 == 0:
                    print(f"\r{n} games, {time.time() - partenza:.0f} s", end="", file=sys.stderr, flush=True)
                if n >= x.n:
                    break
        print(f"\n{n} games -> {x.output}", file=sys.stderr)

    if x.file:
        with open(x.file, "rb") as f:
            scrivi(f)
        return 0
    import requests
    url = (f"https://database.lichess.org/standard/lichess_db_standard_rated_{x.month}.pgn.zst"
           if x.month else ultimo_mese())
    print(url, file=sys.stderr)
    with requests.get(url, stream=True, timeout=60, headers={"User-Agent": "hires-chess-tactics"}) as r:
        r.raise_for_status()
        scrivi(r.raw)
    return 0


if __name__ == "__main__":
    sys.exit(main())
