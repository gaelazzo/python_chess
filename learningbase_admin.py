"""Learning-base administration actions (menu-triggered).

Create/update learning bases, unroll PGNs into positions/lessons, import
chess.com games, and register a base as a BrainMaster course. Split out of
chessMain.py; depends only on shared state, app and the domain modules.
"""
import pygame as p
from app_context import app
import BoardScreen as BS
import analyzer
import chess_com_download
import lichess_download
import BrainMaster
from LearningBase import LearningBase, learningBases
from state import positionParameters


def _show(text: str, secs: float = 2) -> None:
    """Draw a full-screen message and hold it for `secs`."""
    app.main_background()
    BS.drawEndGameText(app.screen, None, text)
    BS.update()
    app.delay(secs)


def _make_progress_cb(label: str, total: int):
    """Callback for `analyzer.analyzePgn(progress=...)`: redraws the screen
    with N/M and calls event.pump() to avoid Windows' "not responding"."""
    def cb(n: int) -> bool:
        app.main_background()
        msg = f"{label}: analyzing {n}/{total}" if total else f"{label}: analyzing game {n}"
        BS.drawEndGameText(app.screen, None, msg + "   (ESC to stop)", size=24)
        # stop_requested() also drains events, keeping the window responsive.
        return BS.stop_requested()
    return cb


def createLearningBase():    
    # Verify that filename is not empty
    filename = positionParameters.get("filename", "").strip()
    if not filename:
        raise ValueError("The 'filename' field in positionParameters is empty.")


    learningBase = LearningBase(movesToAnalyze=positionParameters.get("movesToAnalyze",16),
                                                               blunderValue=positionParameters.get("blunderValue", 80),
                               ponderTime=positionParameters.get("ponderTime", 0.5),
                                useBook=positionParameters.get("useBook", False))

    learningBase.setFileName(filename)
    learningBases[filename] = learningBase
    learningBase.save()

    app.main_background()
    BS.drawEndGameText(app.screen, None, f"learning base created")
    BS.update()
    app.delay(2 )
    return

# add the games in the pgn file specified in positionParameters["filename"] to the LearningBase specified in positionParameters["base"],
#  analyzing them with the parameters specified in positionParameters, and save the updated LearningBase
def updateLearningBase():
    pgnFileName = positionParameters.get("filename", None)
    learningBaseName = positionParameters.get("base", None)
    player = positionParameters.get("player", None)
    if pgnFileName is None :
        _show("Please select a PGN file")
        return

    if learningBaseName is None:
        _show("Please select a base file")
        return

    if player is None or player == "":
        _show("Please enter a player name")
        return

    learningBase = learningBases.get(learningBaseName, None)
    if learningBase is None:
        _show(f"Base '{learningBaseName}' not found")
        return

    # Incremental by default, with no date to pick: the base remembers, per nick,
    # the date of the last game it analyzed, so this run covers exactly
    # [that date + 1 .. the newest game in the PGN]. The count below is of those
    # games only -- counting the whole file would show the ~35k games of a merged
    # PGN and hide the fact that almost all of them are about to be skipped.
    last = learningBase.lastAnalyzed(player)
    total = analyzer.countGamesToAnalyze(pgnFileName, player, learningBase)

    if total == 0:
        since = f" since {last.isoformat()}" if last else ""
        _show(f"'{learningBaseName}' is already up to date: "
              f"no new games for {player} in {pgnFileName}{since}.", secs=3)
        return

    # Say what is about to happen BEFORE burning engine time on it.
    scope = f"new games since {last.isoformat()}" if last else "all games (first run)"
    _show(f"Updating '{learningBaseName}' with {total} {scope} of {player}...", secs=2)

    progress = _make_progress_cb(f"Updating '{learningBaseName}'", total)
    stopped = analyzer.analyzePgn(pgnFileName, player, learningBase, progress=progress,
                                  use_analyzed_range=True)

    now = learningBase.lastAnalyzed(player)
    if stopped:
        # The watermark did not move (see analyzer.analyzeDataBase), so the same
        # games come back on the next run: say it instead of leaving the user to
        # guess what was kept.
        text = f"Stopped: '{learningBaseName}' keeps what was analyzed, will resume from the same games"
    elif now is not None:
        text = f"Learning base {learningBaseName} updated with {pgnFileName} (analyzed up to {now.isoformat()})"
    else:
        text = f"Learning base {learningBaseName} updated with {pgnFileName}"
    _show(text, secs=3)

# Bring back every "Learned" (skip=True) position in the chosen base, so it
# re-enters local review. Non-destructive: only flips skip/serie, keeps stats.
def resetLearned():
    learningBaseName = positionParameters.get("base", None)
    if not learningBaseName:
        app.main_background()
        BS.drawEndGameText(app.screen, None, "Please select a base file")
        BS.update()
        app.delay(2)
        return

    learningBase = learningBases.get(learningBaseName, None)
    if learningBase is None:
        app.main_background()
        BS.drawEndGameText(app.screen, None, f"Base '{learningBaseName}' not found")
        BS.update()
        app.delay(2)
        return

    n = learningBase.reviveLearned()
    app.main_background()
    BS.drawEndGameText(app.screen, None,
                       f"{n} learned position(s) of '{learningBaseName}' back in review")
    BS.update()
    app.delay(2)
    return


#transforms a pgn file into a set of positions to use with Brainmaster
def unrollPgnAsLesson():
    pgnFileName = positionParameters.get("filename", None)
    if pgnFileName is None :
        text = "Please select a PGN file"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2 )
        return

    learningBaseName = positionParameters.get("base", None)
    learningBase = learningBases.get(learningBaseName, None)
    added = analyzer.unrollPgn_as_lesson(pgnFileName+".pgn", learningBase, positionParameters.get("color", "w")=="w")

    app.main_background()
    BS.drawEndGameText(app.screen, None,
                       f"{pgnFileName} added to '{learningBaseName}' as a lesson" if added
                       else f"The lesson {pgnFileName} is already in '{learningBaseName}': nothing added")
    BS.update()
    app.delay(2)
    return

def unrollPGN():
    pgnFileName = positionParameters.get("filename", None)
    if pgnFileName is None :
        text = "Please select a PGN file"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2 )
        return

    learningBaseName = positionParameters.get("base", None)
    learningBase = learningBases.get(learningBaseName, None)
    analyzer.unrollPgn(pgnFileName+".pgn", learningBase, positionParameters.get("color", "w")=="w")

    app.main_background()
    BS.drawEndGameText(app.screen, None, f"Positions of {pgnFileName} added to '{learningBaseName}'")
    BS.update()
    app.delay(2)
    return

def readChessComGames(): 
    '''
    Reads a file with Chess.com games and creates a LearningBase from it.
    The file must be in the format of a Chess.com export, with each game separated by a blank line.
    '''
    pgnFileName = positionParameters.get("filename", None)
    if pgnFileName is None :
        text = "Please select a PGN file"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2)
        return
    
    try:
        n = chess_com_download.load(positionParameters.get("player", None), pgnFileName, positionParameters.get("color",None))
        text = _download_result_text(n)
    except chess_com_download.DownloadError as e:
        print(e)
        text = "Chess.com did not answer: nothing saved, try again"

    app.main_background()
    BS.drawEndGameText(app.screen, None, text)
    BS.update()
    app.delay(2)


def _download_result_text(n):
    """Message for the end-of-download screen: real count of games added."""
    if n is None:
        return "Download failed (see console)"
    if n == 0:
        return "No new games: file already up to date"
    return f"{n} new game{'s' if n != 1 else ''} downloaded"


def readLichessGames():
    '''
    Incrementally downloads the user's lichess games into the chosen PGN.
    Same parameters as readChessComGames (filename, player, color) taken from
    positionParameters; automatic dedup in the lichess_download module.
    '''
    pgnFileName = positionParameters.get("filename", None)
    if pgnFileName is None:
        text = "Please select a PGN file"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2)
        return

    n = lichess_download.load(
        positionParameters.get("lichess_player", None),
        pgnFileName,
        positionParameters.get("color", None),
    )

    app.main_background()
    BS.drawEndGameText(app.screen, None, _download_result_text(n))
    BS.update()
    app.delay(2)


def createCourse():
    '''
    Registers a new BrainMaster base, which is a LearningBase with a specific name.
    The name is taken from the positionParameters["base"] variable.
    '''
    learningBaseName = positionParameters.get("base", None)
    if learningBaseName is None or learningBaseName == "":
        text = "Please select a base file"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2)
        return

    if not learningBaseName in learningBases:
        text = f"Base {learningBaseName} does not exist"
        app.main_background()
        BS.drawEndGameText(app.screen, None, text)
        BS.update()
        app.delay(2)
        return

    BrainMaster.add_to_BrainMaster(learningBaseName)
    text = f"Base {learningBaseName} added to Brainmaster"
    app.main_background()
    BS.drawEndGameText(app.screen, None, text)
    BS.update()
