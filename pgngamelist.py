from __future__ import annotations 
from typing import Optional,List
import chess
import os
from chess.pgn import ChildNode, Game,read_game,read_headers,FileExporter
import chess.polyglot
from chess.engine import Cp, Mate, MateGiven
from GameState import GameState, Move
import io
import sys
import random
import shutil
import codecs

def get_base_path():
    if getattr(sys, 'frozen', False):  # If it is a PyInstaller executable
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

BASE_PATH = get_base_path()
PGN_FOLDER = os.path.join(BASE_PATH, "pgn")


# --- Fast save path ---------------------------------------------------------
#
# Saving used to go through PgnGameList: parse EVERY game of the target file
# into memory, then re-export ALL of them. On a personal archive such as
# pgn/all.pgn (70 MB, 35k games) that is ~1 minute just to parse, plus minutes
# to write back -- the window stops repainting and the app looks frozen.
#
# The functions below touch only the bytes of the game being written: the file
# is scanned once for the game boundaries (0.1 s on 70 MB, no PGN parsing) and
# then appended to, or spliced. Nothing else is re-encoded, so the untouched
# games keep their original text byte for byte.

def pgn_path(filename: str, folder: Optional[str] = None) -> str:
    """Full path of a PGN referred to by name (no extension), as used by the
    menus. `folder` defaults to pgn/."""
    if folder is None:
        folder = PGN_FOLDER
    return os.path.join(folder, filename) + ".pgn"


def _game_offsets(path: str) -> List[int]:
    """Byte offset of every game in the file, found by scanning for the [Event
    tag that opens each one (python-chess always writes the seven-tag roster,
    so every game -- ours or downloaded -- starts with it).

    Byte-level and line-buffered: no PGN parsing, no whole file in memory.

    A file saved by a Windows editor may start with a UTF-8 BOM: the first game
    then begins right after it. Missing it would shift every index by one, and
    replace_game would overwrite the NEXT game instead of the one being saved.
    """
    offsets: List[int] = []
    if not os.path.exists(path):
        return offsets
    with open(path, "rb") as f:
        pos = 0
        for line in f:
            start = pos
            if pos == 0 and line.startswith(codecs.BOM_UTF8):
                line = line[len(codecs.BOM_UTF8):]
                start = len(codecs.BOM_UTF8)    # keep the BOM where it is
            if line.startswith(b"[Event "):
                offsets.append(start)
            pos = start + len(line)
    return offsets


def count_games(filename: str, folder: Optional[str] = None) -> int:
    """Number of games in the PGN, without parsing it."""
    return len(_game_offsets(pgn_path(filename, folder)))


def game_at(N: int, filename: str, folder: Optional[str] = None) -> Optional[chess.pgn.Game]:
    """Game #N of the file, read alone (the others are not parsed); None when
    the file has fewer games."""
    path = pgn_path(filename, folder)
    offsets = _game_offsets(path)
    if N is None or N < 0 or N >= len(offsets):
        return None
    with open(path, "rb") as raw:
        raw.seek(offsets[N])
        return chess.pgn.read_game(io.TextIOWrapper(raw, encoding="utf-8", errors="replace"))


def game_text(gs: GameState) -> str:
    """The game as it will be written to the PGN file (headers, variations and
    comments), terminated by the blank line that separates two games."""
    exporter = chess.pgn.StringExporter(headers=True, variations=True, comments=True)
    return gs.getPgn().accept(exporter) + "\n\n"


def append_game(gs: GameState, filename: str, folder: Optional[str] = None) -> int:
    """Append the game at the end of the PGN and return its index.

    Only the new game is written: the existing content is never read back nor
    rewritten, so appending to a 70 MB archive costs the same as appending to
    an empty file.
    """
    path = pgn_path(filename, folder)
    index = len(_game_offsets(path))
    # A game must be separated from the previous one by a blank line; a file cut
    # short by an earlier crash may end mid-line, so top up what is missing
    # (only the last 2 bytes are read, the size of the file does not matter).
    size = os.path.getsize(path) if os.path.exists(path) else 0
    separator = ""
    if size > 0:
        with open(path, "rb") as f:
            f.seek(max(0, size - 2))
            tail = f.read().decode("utf-8", errors="replace")
        newlines = len(tail) - len(tail.rstrip("\n"))
        separator = "\n" * (2 - newlines)
    with open(path, "a", encoding="utf-8", newline="") as f:
        f.write(separator + game_text(gs))
    return index


def replace_game(gs: GameState, N: int, filename: str,
                 folder: Optional[str] = None) -> int:
    """Overwrite game #N in place, keeping every other game untouched.

    The file is copied through once at byte level (fast even for tens of MB)
    with the new text spliced over the old game's bytes. Falls back to appending
    when N is past the end of the file (index gone stale).
    """
    path = pgn_path(filename, folder)
    offsets = _game_offsets(path)
    if N is None or N < 0 or N >= len(offsets):
        return append_game(gs, filename, folder)

    start = offsets[N]
    end = offsets[N + 1] if N + 1 < len(offsets) else None
    # Written to a temp file and swapped in: a crash mid-write leaves the
    # original archive intact instead of a half-rewritten one.
    tmp = path + ".tmp"
    with open(path, "rb") as src, open(tmp, "wb") as dst:
        remaining = start
        while remaining > 0:
            chunk = src.read(min(1 << 20, remaining))
            if not chunk:
                break
            dst.write(chunk)
            remaining -= len(chunk)
        dst.write(game_text(gs).encode("utf-8"))
        if end is not None:
            src.seek(end)
            shutil.copyfileobj(src, dst)
    os.replace(tmp, path)
    return N




class PgnGameList:

    def isEmpty(self):
        return len(self.games) == 0

    def __init__(self, filename, folder: Optional[str] = None):
        """`folder` defaults to `pgn/` (PGN_FOLDER). Pass another folder
        (e.g. endgames/) to read/write outside of pgn/."""
        if folder is None:
            folder = PGN_FOLDER
        self.fName:str = os.path.join(folder, filename) + ".pgn"
        self.games:Optional[List[Game]] = []
        if os.path.exists(self.fName):
            pgn = open(self.fName, encoding='utf-8')
            while True:
                game:chess.pgn.Game = read_game(pgn)
                if game is None:
                    break
                self.games.append(game)

            pgn.close()

        # first char is the color, second char the piece, -- is empty

   

    def load_game(self, gs:GameState, N: int) -> bool:
        """
        Load the game at index N from the list of games
        """
        if N < 0 or N >= len(self.games):
            return False
        game = self.games[N]
        
        gs.setPgn(game)      
        return True

    def chooseRandomGame(self)->Game:
        if self.isEmpty():
            return None
        return random.choice(self.games)


    def save_game(self, gs:GameState,  N: Optional[int] = None)->int:
        new_game  = gs.getPgn()
        
        if N is None:
            self.games.append(new_game)
            N = len(self.games) - 1
        else:
            if N < len(self.games):
                self.games[N] = new_game
            else:
                # Add empty games up to N, then insert the new one
                while len(self.games) < N:
                    self.games.append(chess.pgn.Game())  # empty placeholder
                self.games.append(new_game)

        # Rewrite all games (always, even for a new game)
        with open(self.fName, "w", encoding="utf-8") as f:
            for game in self.games:
                exporter = FileExporter(f)
                game.accept(exporter)

        return N