"""What the page asks the network: the Lichess explorer, game downloads, the coach.

The desktop modules ask with urllib/requests and wait; the browser cannot wait,
so the requests are made here with the browser's fetch (async). The answers go
where the desktop code looks for them:

* explorer responses into lichess_plans' own cache (data/cache/lichess_cache.json,
  same keys), so lichess_plans.http_fetch, plan_analysis and repertoire_gaps
  find them there and run unchanged;
* downloaded games appended to the PGN with the same rules as
  chess_com_download.load / lichess_download.load (dedup by signature,
  incremental, games up to yesterday), using their own helpers.
"""
import json
import os
import re
import time
import urllib.parse
from datetime import datetime, timezone

import js
from pyodide.http import pyfetch

import chess_com_download as CC
import coach_llm as CL
import lichess_download as LD
import lichess_plans as LP
import pgngamelist

URL = {"masters": LP.MASTERS_URL, "lichess": LP.LICHESS_DB_URL}

ACCEDI = "Lichess wants you signed in: Sign in with Lichess in Setup (or paste a token there)"


class SenzaAccesso(RuntimeError):
    """The Lichess explorer refused the request: no token, or one not valid any
    more. The page then offers Sign in with Lichess."""


class NonTrovato(RuntimeError):
    """The site has no user with that name (a 404 on the games)."""


def progresso(testo):
    """A line of progress for the page (the long jobs)."""
    try:
        js.pagina.progresso(testo)
    except Exception:
        pass


class Fermato(RuntimeError):
    """The user pressed Stop during a download: nothing was written."""


def interrotto():
    """True when the user pressed Stop on the page."""
    try:
        return bool(js.pagina.fermato())
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Lichess explorer
# --------------------------------------------------------------------------- #
def _chiave(tipo, fen, moves):
    return f"{moves}|{fen}" if tipo == "masters" else f"db|{moves}|{fen}"


def in_cache(tipo, fen, moves=None):
    moves = moves or (12 if tipo == "masters" else 15)
    ent = LP._cache_load().get(_chiave(tipo, fen, moves))
    return bool(ent) and (time.time() - ent.get("ts", 0)) < LP._cache_ttl_seconds()


async def explorer(tipo, fen, moves=None):
    """The explorer's answer for `fen` (tipo 'masters' or 'lichess'), from the
    cache when fresh, otherwise from the network into the cache."""
    moves = moves or (12 if tipo == "masters" else 15)
    chiave = _chiave(tipo, fen, moves)
    cache = LP._cache_load()
    ent = cache.get(chiave)
    if ent and (time.time() - ent.get("ts", 0)) < LP._cache_ttl_seconds():
        return ent["raw"]
    url = URL[tipo] + "?" + urllib.parse.urlencode({"fen": fen, "moves": moves, "topGames": 0, "recentGames": 0})
    headers = {"Accept": "application/json"}
    token = LP.resolve_token()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    r = await pyfetch(url, headers=headers)
    if r.status == 401:
        raise SenzaAccesso(ACCEDI)
    if r.status == 429:
        raise RuntimeError("Lichess asks to slow down: try again in a minute")
    if not r.ok:
        raise RuntimeError(f"Lichess answered {r.status}")
    raw = await r.json()
    cache[chiave] = {"ts": time.time(), "raw": raw}
    LP._cache_dirty = True
    LP.flush_cache()
    return raw


async def esplora(fen, *, depth, min_share, min_games, max_branch, max_nodes=600):
    """lichess_plans.explore with the masters fetched by the browser.

    explore() itself is run unchanged, on the cache only: a position not yet in
    the cache is a leaf for that pass, and is collected; the page fetches them
    all and runs explore() again, until nothing is missing. Each pass is one
    level deeper, so a depth-8 tree needs 9 passes at most."""
    for passo in range(depth + 2):
        mancanti = []

        def da_cache(f):
            if in_cache("masters", f):
                return LP.http_fetch(f)
            mancanti.append(f)
            return {}
        albero = LP.explore(fen, depth=depth, min_share=min_share, min_games=min_games,
                            max_branch=max_branch, fetch=da_cache, cache={}, throttle=0,
                            max_nodes=max_nodes)
        if not mancanti:
            return albero
        for k, f in enumerate(dict.fromkeys(mancanti)):
            if interrotto():
                raise RuntimeError("stopped")
            progresso(f"Masters: level {passo + 1}, position {k + 1}/{len(set(mancanti))}")
            await explorer("masters", f)
    return albero


# --------------------------------------------------------------------------- #
# endgame tablebase (the desktop reads Syzygy files from disk; the page asks
# the public Lichess tablebase service, which answers for up to 7 pieces)
# --------------------------------------------------------------------------- #
async def tablebase(fen):
    """The service's answer for `fen` (category, dtz, and the same for every
    legal move), or None when it cannot be reached."""
    url = "https://tablebase.lichess.ovh/standard?fen=" + urllib.parse.quote(fen)
    try:
        r = await pyfetch(url)
    except Exception:
        return None
    if not r.ok:
        return None
    return json.loads(await r.string())


# --------------------------------------------------------------------------- #
# game downloads
# --------------------------------------------------------------------------- #
async def _testo(url, headers=None):
    r = await pyfetch(url, headers=headers or {})
    return r.status, (await r.string() if r.ok else "")


def _aggiungi(percorso, pgns):
    gia = os.path.exists(percorso) and os.path.getsize(percorso) > 0
    with open(percorso, "a" if gia else "w", encoding="utf-8") as f:
        if gia:
            f.write("\n")
        for pgn in pgns:
            f.write(pgn.strip() + "\n\n")


async def scarica_chesscom(user, output_file, color=None, max_games=None):
    """chess_com_download.load for the browser: same dedup, same monthly cutoff,
    newest first, only games up to yesterday. Returns the number added."""
    if not user:
        raise RuntimeError("Give the Chess.com user")
    percorso = os.path.join(pgngamelist.PGN_FOLDER, output_file)
    firme, cutoff = CC._read_existing_state(percorso)
    stato, testo = await _testo(f"https://api.chess.com/pub/player/{user.lower()}/games/archives")
    if stato == 404:
        raise NonTrovato(f"Chess.com user '{user}' not found")
    if stato != 200:
        raise RuntimeError(f"Chess.com answered {stato}")
    archivi = json.loads(testo).get("archives") or []
    if cutoff is not None:
        archivi = [a for a in archivi if CC._archive_yyyymm(a) is None or CC._archive_yyyymm(a) >= cutoff]
    oggi = int(datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    tenute = []
    for k, archivio in enumerate(reversed(archivi)):
        # Stop writes nothing either: the months saved so far would move the
        # starting month forward, and the older ones would never be asked again.
        if interrotto():
            raise Fermato("Stopped: nothing saved")
        progresso(f"Chess.com: month {k + 1}/{len(archivi)}, {len(tenute)} new games")
        # A month that does not arrive stops everything, writing nothing: skipped,
        # it would stay out of the file for good (the next run starts from the
        # last month saved). As chess_com_download.load.
        try:
            stato, testo = await _testo(archivio)
            mese = json.loads(testo) if stato == 200 else {}
        except Exception:
            stato, mese = "no answer", {}
        if "games" not in mese:
            raise RuntimeError(f"Chess.com did not answer for {CC._month_label(archivio)} ({stato}): nothing saved, try again")
        for game in reversed(mese["games"]):
            if game.get("end_time") is not None and game["end_time"] >= oggi:
                continue
            pgn = game.get("pgn")
            if not pgn:
                continue
            firma = CC._signature_from_pgn_text(pgn)
            if firma in firme:
                continue
            if color is not None and color != CC.get_player_color(pgn, user):
                continue
            tenute.append(pgn)
            firme.add(firma)
            if max_games is not None and len(tenute) >= max_games:
                break
        if max_games is not None and len(tenute) >= max_games:
            break
    if tenute:
        _aggiungi(percorso, tenute)
    return len(tenute)


async def scarica_lichess(user, output_file, color=None, max_games=None):
    """lichess_download.load for the browser: `since` the last lichess game in the
    file, `until` yesterday, dedup by signature. Returns the number added."""
    if not user:
        raise RuntimeError("Give the Lichess user")
    percorso = os.path.join(pgngamelist.PGN_FOLDER, output_file)
    firme, dal = LD._read_existing_state(percorso)
    oggi = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    params = {"sort": "dateDesc", "until": str(int(oggi.timestamp() * 1000) - 1)}
    if dal is not None:
        params["since"] = str(dal + 1)
    if max_games is not None:
        params["max"] = str(max_games)
    if color == "w":
        params["color"] = "white"
    elif color == "b":
        params["color"] = "black"
    progresso(f"Lichess: downloading {user}'s games...")
    stato, testo = await _testo(f"https://lichess.org/api/games/user/{user}?" + urllib.parse.urlencode(params),
                                {"Accept": "application/x-chess-pgn"})
    if stato == 404:
        raise NonTrovato(f"Lichess user '{user}' not found")
    if stato != 200:
        raise RuntimeError(f"Lichess answered {stato}")
    tenute = []
    for pezzo in re.split(r'(?=\[Event\s+")', testo):
        pezzo = pezzo.strip()
        if not pezzo:
            continue
        firma = LD._signature_from_pgn_text(pezzo)
        if firma in firme:
            continue
        tenute.append(pezzo)
        firme.add(firma)
    if tenute:
        _aggiungi(percorso, tenute)
    return len(tenute)


# --------------------------------------------------------------------------- #
# coach with Claude (optional, Setup)
# --------------------------------------------------------------------------- #
async def coach_llm(facts, lang="en"):
    """coach_llm.comment for the browser: the same system prompt and facts, sent
    straight to the Claude API with the key from Setup. None on any problem (the
    page then shows the offline template, as the desktop)."""
    from config import config
    key = (config.anthropic_api_key or "").strip()
    if not key:
        return None
    corpo = {
        "model": CL.MODEL,
        "max_tokens": 400,
        "system": CL._SYSTEM,
        "messages": [{"role": "user", "content": CL._facts_to_prompt(facts, lang)}],
    }
    try:
        r = await pyfetch("https://api.anthropic.com/v1/messages", method="POST", body=json.dumps(corpo),
                          headers={"content-type": "application/json", "x-api-key": key,
                                   "anthropic-version": "2023-06-01",
                                   "anthropic-dangerous-direct-browser-access": "true"})
        if not r.ok:
            return None
        d = await r.json()
        if d.get("stop_reason") == "refusal":
            return None
        return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text").strip() or None
    except Exception:
        return None
