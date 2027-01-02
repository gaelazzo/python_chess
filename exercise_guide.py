"""What the exercises tell the player: what to do now and where they are.

Every exercise screen (Solve positions, Study openings, Endgames, BrainMaster)
shows two lines under the board: the task ("Your move with White: find the best
move.") and the progress ("Position 4 of 25 · to review: 2"). The texts are
built here, from plain values the mode knows, so they are the same everywhere
and tested without a window; the board screen only draws them (TaskPanel).
"""
from dataclasses import dataclass
from typing import Optional

PLAY, RIGHT, WRONG = "play", "right", "wrong"      # the tone of the task line


@dataclass(frozen=True)
class Guide:
    task: str            # what to do now
    progress: str        # where the player is
    tone: str = PLAY     # PLAY, RIGHT (after a right move), WRONG (after a wrong one)


def side(color: str) -> str:
    """'w' / 'b' (or True / False for White) as the player reads it."""
    return "White" if color in ("w", True) else "Black"


def _times(n: int) -> str:
    return "once more" if n == 1 else f"{n} more times"


def _review_left(to_review: int) -> str:
    return f"to review: {to_review}" if to_review else "nothing to review"


def solve(color: str, outcome: Optional[str], cleared: bool, new_seen: int, total: int,
          review_left: Optional[int], to_review: int) -> Guide:
    """Solve positions. `outcome`: None while the player looks for the move,
    RIGHT or WRONG after it; `cleared`: the right answer took the position out
    of the session; `new_seen`: positions of the base shown so far (this one
    included), of `total`; `review_left`: None for a new position, else the
    right answers still needed to clear this one; `to_review`: positions
    missed and not cleared yet."""
    if review_left is None:
        where = f"Position {new_seen} of {total}"
    else:
        where = f"Review: right {_times(review_left)} to clear it"
    progress = f"{where} · {_review_left(to_review)}"
    if outcome == RIGHT:
        head = "Cleared!" if cleared else "Right!"
        return Guide(f"{head} Click the board or N: next position. +: more moves.", progress, RIGHT)
    if outcome == WRONG:
        return Guide("Not the right move: try again. H shows the solution.", progress, WRONG)
    return Guide(f"Your move with {side(color)}: find the best move.", progress)


def opening(color: str, wrong: bool, line: int, line_mistakes: int, mistakes: int) -> Guide:
    """Study openings: lines of the repertoire one after the other, with no
    end. `wrong`: the last move tried was not the repertoire's; `line`: the
    line being studied (1 = the first of the session)."""
    progress = f"Line {line} · mistakes in this line: {line_mistakes} · in the session: {mistakes}"
    if wrong:
        return Guide("Not the repertoire move: try again. H shows it.", progress, WRONG)
    return Guide(f"Your move with {side(color)}: play your repertoire move.", progress)


# what the player must get from an ending, by the tablebase's verdict for them
_GOALS = {2: "win the ending", 1: "win the ending", 0: "hold the draw",
          -1: "resist as long as you can", -2: "resist as long as you can"}


def ending(color: str, wdl: Optional[int], wrong: bool, number: int, total: int, mistakes: int) -> Guide:
    """Endgames. `wdl`: the tablebase's verdict at the start for the side to
    move (2 won ... -2 lost; None outside the tablebase); `wrong`: the last
    move tried spoiled the result; `number` of `total` endings."""
    progress = f"Ending {number} of {total} · mistakes: {mistakes}"
    if wrong:
        return Guide("That move spoils the result: try again. H shows the right move.", progress, WRONG)
    goal = _GOALS.get(wdl, "find the best moves") if wdl is not None else "find the best moves"
    return Guide(f"Your move with {side(color)}: {goal}.", progress)


def question(color: str, outcome: Optional[str], cleared: bool, seen: int, total: int, to_review: int,
             answer: str = "") -> Guide:
    """BrainMaster lessons: the questions of the course, the missed ones asked
    again until answered right. `seen`: questions shown so far, of `total`;
    `answer`: the right move, said after a wrong one (the player then plays it)."""
    progress = f"Question {min(seen, total)} of {total} · {_review_left(to_review)}"
    if outcome == RIGHT:
        head = "Cleared!" if cleared else "Right!"
        return Guide(f"{head} Click the board or N to go on. +: more moves.", progress, RIGHT)
    if outcome == WRONG:
        return Guide(f"Not the right move: it was {answer}. Play it to go on.", progress, WRONG)
    return Guide(f"Your move with {side(color)}: find the best move.", progress)


# ------------------------------------------------------------------ commands
# The keys of each exercise, shown in a box beside the board so the player
# sees what can be done without holding the right button for the help. Each
# list follows the keys the mode really handles.
_COPY = [("Shift+F", "copy the position (FEN)"), ("Shift+P", "copy the game (PGN)")]
_SPEED = [("< / Shift+<", "slower / faster moves")]
_PANELS = [("E", "engine on / off"), ("B", "opening book on / off"), ("M", "game moves on / off")]
_MENU = [("Q", "back to the menu")]

COMMANDS = {
    "solve": [("H", "show the solution"), ("N", "next position, after a right move"),
              ("+", "more moves, after a right move")] + _PANELS + _COPY + _SPEED + _MENU,
    "opening": [("H", "show the repertoire move"), ("Z or Left", "take back a move"),
                ("F", "flip the board")] + _PANELS + _COPY + _SPEED + _MENU,
    "ending": [("H", "show the right move"), ("N", "next ending"), ("F", "flip the board"),
               ("E", "engine on / off"), ("M", "game moves on / off"), _COPY[0]] + _MENU,
    "question": [("H", "show the solution, after a wrong move"), ("N", "skip to the next question"),
                 ("+", "more moves, after a right move")] + _PANELS + _COPY + _SPEED + _MENU,
}


def is_plus(key: int, shift: bool, keys) -> bool:
    """The "+" of more moves: on the numeric keypad, on the "+" key of the
    Italian keyboard, or Shift+"=" on the English one (`keys`: pygame's
    module, or anything with K_KP_PLUS, K_PLUS and K_EQUALS)."""
    return key in (keys.K_KP_PLUS, keys.K_PLUS) or (key == keys.K_EQUALS and shift)
