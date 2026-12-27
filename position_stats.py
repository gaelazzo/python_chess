"""Position statistics against a reference PGN.

Builds in memory an index `zobrist_hash -> List[(white_result, next_move_uci)]`
over the mainline of every game in the PGN configured as the "reference DB"
(`config.reference_db`). On the first query the index is built (~1-5s for
a few thousand games). Subsequent queries on the same cache are O(1).

POV: results are always **from White's point of view** (the classic
convention of chess DBs: W = won by White, D = draw, L = won by
Black). For mid-game positions with Black to move, the
side-to-move-relative statistic is trivially derived by swapping the counters.
"""
from __future__ import annotations

import hashlib
import io
import os
import pickle
from collections import defaultdict
from typing import Optional, Callable

import chess
import chess.pgn
import chess.polyglot


# In-memory cache: db_path -> (indexed_size, prefix_digest, index_dict).
# The size doubles as the offset the indexing stopped at: when the PGN has only
# GROWN since (the usual case -- you saved a game into your own archive) the
# index is extended over the appended bytes instead of being rebuilt. The digest
# is what tells "grown" from "rewritten".
_cache: dict[str, tuple[int, str, dict]] = {}

# Format version of the `.idx` files on disk. Increment it if the
# entries schema changes (e.g. adding variations, different headers).
# v2: mtime dropped in favour of size + prefix fingerprint, so an appended-to
# PGN can be indexed incrementally instead of from scratch.
_DISK_CACHE_VERSION = 2

# How many bytes before the indexed boundary are fingerprinted to tell "the
# file only grew" from "the file was rewritten". Cheap to hash, and a rewrite
# that leaves the last 64 KB byte-identical while changing something earlier is
# not a case a PGN editor produces.
_TAIL_SAMPLE = 64 * 1024


def _tail_digest(pgn_path: str, size: int) -> str:
    """Fingerprint of the bytes just before offset `size`."""
    start = max(0, size - _TAIL_SAMPLE)
    h = hashlib.sha1()
    with open(pgn_path, "rb") as fh:
        fh.seek(start)
        h.update(fh.read(size - start))
    return h.hexdigest()


def _index_cache_path(pgn_path: str) -> str:
    """Path to the on-disk cache file next to the PGN: `<pgn>.idx`."""
    return pgn_path + ".idx"


def _load_disk_cache(pgn_path: str) -> Optional[tuple[int, dict]]:
    """Load the index from disk as `(indexed_size, index)`, or None if absent,
    corrupted, or built over a DIFFERENT prefix (the PGN was rewritten, not
    just appended to). A PGN that only grew is accepted: the caller extends the
    index over the new bytes."""
    cache_path = _index_cache_path(pgn_path)
    if not os.path.exists(cache_path):
        return None
    try:
        with open(cache_path, "rb") as fh:
            data = pickle.load(fh)
        if not isinstance(data, dict):
            return None
        if data.get("version") == 1:
            # v1 identified the file by mtime+size and covered ALL of it. Still
            # perfectly usable when both still match -- reusing it spares the
            # user a full re-index just because the cache format changed.
            if (data.get("pgn_mtime") == os.path.getmtime(pgn_path)
                    and data.get("pgn_size") == os.path.getsize(pgn_path)
                    and isinstance(data.get("index"), dict)):
                return os.path.getsize(pgn_path), data["index"]
            return None
        if data.get("version") != _DISK_CACHE_VERSION:
            return None
        indexed_size = data.get("pgn_size")
        idx = data.get("index")
        if not isinstance(indexed_size, int) or not isinstance(idx, dict):
            return None
        if indexed_size > os.path.getsize(pgn_path):
            return None                      # file shrank -> not our prefix
        if data.get("pgn_tail") != _tail_digest(pgn_path, indexed_size):
            return None                      # prefix rewritten -> stale
        return indexed_size, idx
    except Exception as e:
        print(f"position_stats: cache load failed ({cache_path}): {e}")
        return None


def _save_disk_cache(pgn_path: str, indexed_size: int, index: dict) -> None:
    """Save the index next to the PGN. Errors are non-blocking."""
    cache_path = _index_cache_path(pgn_path)
    try:
        with open(cache_path, "wb") as fh:
            pickle.dump(
                {
                    "version": _DISK_CACHE_VERSION,
                    "pgn_size": indexed_size,
                    "pgn_tail": _tail_digest(pgn_path, indexed_size),
                    "index": index,
                },
                fh,
                protocol=pickle.HIGHEST_PROTOCOL,
            )
    except Exception as e:
        print(f"position_stats: cache save failed ({cache_path}): {e}")


def _result_value(result_str: str) -> Optional[int]:
    """+1 White wins, -1 Black wins, 0 draw, None if unknown/in progress."""
    return {"1-0": 1, "0-1": -1, "1/2-1/2": 0}.get(result_str)


def build_index(pgn_path: str, progress: Optional[Callable[[int], None]] = None) -> dict:
    """Scan the PGN and return the index `zobrist -> List[(result, next_uci)]`.

    `result`: +1/-1/0/None as per _result_value (White POV).
    `next_uci`: the move played immediately after that position in THAT
    game, or None if the game ends in that position.
    `progress(n_games_processed)` optional callback for a progress UI.
    """
    index: dict[int, list] = defaultdict(list)
    if not pgn_path or not os.path.exists(pgn_path):
        return dict(index)
    _index_from(pgn_path, 0, index, progress=progress)
    return dict(index)


def _index_from(pgn_path: str, offset: int, index: dict,
                progress: Optional[Callable[[int], None]] = None) -> None:
    """Index the games starting at byte `offset` INTO `index` (in place).

    `offset` must sit on a game boundary: it comes from the size the file had
    when the index was last built, i.e. right after the last game indexed.
    """
    n_games = 0
    try:
        # Opened as bytes and seeked, then wrapped for text: a text file cannot
        # be seeked to an arbitrary byte offset.
        with open(pgn_path, "rb") as raw:
            raw.seek(offset)
            fh = io.TextIOWrapper(raw, encoding="utf-8", errors="replace")
            while True:
                game = chess.pgn.read_game(fh)
                if game is None:
                    break
                n_games += 1
                if progress and (n_games % 50 == 0):
                    progress(n_games)
                result = _result_value(game.headers.get("Result", "*"))
                board = game.board()
                node = game
                # Walk mainline; for each node we add (result, next move or None)
                while True:
                    z = chess.polyglot.zobrist_hash(board)
                    nxt = node.next()
                    if nxt is None:
                        index.setdefault(z, []).append((result, None))
                        break
                    index.setdefault(z, []).append((result, nxt.move.uci()))
                    board.push(nxt.move)
                    node = nxt
    except OSError as e:
        print(f"position_stats: cannot read {pgn_path}: {e}")
    if progress:
        progress(n_games)


def get_index(pgn_path: str, progress: Optional[Callable[[int], None]] = None,
              rebuild: bool = True) -> dict:
    """Return the index. Cache levels, cheapest first:
    1. RAM (`_cache`) -- O(1) if this session already indexed the file.
    2. RAM/disk index EXTENDED over the games appended since -- the case that
       matters after saving a game into your own archive: only the new bytes
       are parsed, so it costs milliseconds instead of a full rebuild.
    3. Disk (`<pgn>.idx`) -- ~1-3s for a 40k-game PGN.
    4. Rebuild from the PGN -- a minute or more for a 70 MB archive.

    `rebuild=False` forbids level 4: the caller gets the index it already has
    (even if it does not cover the very last games) or `{}`. Use it from the
    rendering path -- a redraw must never block for a minute.
    """
    if not pgn_path or not os.path.exists(pgn_path):
        return {}
    size = os.path.getsize(pgn_path)

    cached = _cache.get(pgn_path)
    if cached is not None:
        indexed_size, digest, index = cached
        if indexed_size == size:
            return index
        # Grew, with the already indexed prefix untouched -> index the tail only.
        # The `.idx` is deliberately NOT rewritten here: it is 60 MB, i.e. ~3.5s,
        # and this runs while the board is being drawn. It stays valid anyway --
        # it describes a prefix of the file, and the next startup extends it over
        # the games appended since, which is cheap.
        if size > indexed_size and _tail_digest(pgn_path, indexed_size) == digest:
            _index_from(pgn_path, indexed_size, index)
            _cache[pgn_path] = (size, _tail_digest(pgn_path, size), index)
            return index

    disk = _load_disk_cache(pgn_path)
    if disk is not None:
        indexed_size, index = disk
        if indexed_size < size:            # appended to since the .idx was written
            _index_from(pgn_path, indexed_size, index)
        _cache[pgn_path] = (size, _tail_digest(pgn_path, size), index)
        return index

    if not rebuild:
        # Stale but usable beats freezing the UI: what is missing are the last
        # games saved, and the next startup indexes them.
        return cached[2] if cached is not None else {}

    index = build_index(pgn_path, progress=progress)
    _cache[pgn_path] = (size, _tail_digest(pgn_path, size), index)
    _save_disk_cache(pgn_path, size, index)
    return index


def invalidate_cache(pgn_path: Optional[str] = None) -> None:
    """Clear the RAM cache (for a single PGN or all of it). Does NOT touch the
    `.idx` file on disk: it is protected by the mtime/size check."""
    global _cache
    if pgn_path is None:
        _cache.clear()
    else:
        _cache.pop(pgn_path, None)


def lookup_position(pgn_path: str, board: chess.Board,
                    progress: Optional[Callable[[int], None]] = None,
                    rebuild: bool = True) -> dict:
    """Return the statistics for the position. `rebuild=False` never triggers a
    full re-index (see get_index) -- pass it from the drawing code.

    Structure of the returned dict:
    {
      'total':   int,                                 # total occurrences
      'results': {1: int, 0: int, -1: int, None: int},  # White POV
      'moves':   {
          uci_str: {
              'count': int,
              'results': {1: int, 0: int, -1: int, None: int},
          },
          ...
      }
    }
    'moves' includes only the continuation moves (the `None` key -> game
    ended in that position -- not included).
    """
    idx = get_index(pgn_path, progress=progress, rebuild=rebuild)
    z = chess.polyglot.zobrist_hash(board)
    entries = idx.get(z, [])

    results = {1: 0, 0: 0, -1: 0, None: 0}
    moves: dict[str, dict] = defaultdict(lambda: {
        "count": 0,
        "results": {1: 0, 0: 0, -1: 0, None: 0},
    })
    for result, next_uci in entries:
        results[result] += 1
        if next_uci is not None:
            moves[next_uci]["count"] += 1
            moves[next_uci]["results"][result] += 1
    return {
        "total": len(entries),
        "results": results,
        "moves": dict(moves),
    }
