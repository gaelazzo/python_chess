"""
Main driver file

"""
# --- Splash screen ----------------------------------------------------------
# We open the pygame window BEFORE the heavy imports (voce ->
# pyttsx3 init, LearningBase -> csv reading, then book.open_book and
# UCIEngines.engine_open in runMain): this way the user sees the logo right away
# during the ~3-4 seconds of startup, instead of a frozen console.
# The window is then resized by p.display.set_mode in runMain.
import os as _os, sys as _sys
import pygame as _splash_p

# Harden pygame's font loading BEFORE the first SysFont call (the splash below
# already uses SysFont). On some Windows machines a corrupted font-registry
# entry makes pygame's initsysfonts_win32 crash on the very first SysFont; this
# makes it fall back gracefully instead. See safe_font.py.
import safe_font
safe_font.install()


def _show_splash():
    try:
        _splash_p.init()
        if getattr(_sys, "frozen", False):
            base = _os.path.dirname(_sys.executable)
        else:
            base = _os.path.dirname(_os.path.abspath(__file__))
        logo_path = _os.path.join(base, "pic-chess.png")
        if not _os.path.exists(logo_path):
            return
        logo = _splash_p.image.load(logo_path)
        lw, lh = logo.get_size()
        win_w = max(lw + 80, 600)
        win_h = max(lh + 120, 400)
        screen = _splash_p.display.set_mode((win_w, win_h))
        _splash_p.display.set_caption("Hires Chess Trainer -- loading...")
        screen.fill(_splash_p.Color(38, 38, 56))
        screen.blit(logo, ((win_w - lw) // 2, (win_h - lh) // 2 - 20))
        try:
            credit_font = _splash_p.font.SysFont("Arial", 16)
            credit = credit_font.render("Hires Chess Trainer  -  by Gaetano Lazzo",
                                        True, _splash_p.Color(180, 180, 200))
            screen.blit(credit, ((win_w - credit.get_width()) // 2, (win_h + lh) // 2 + 6))
            font = _splash_p.font.SysFont("Arial", 22, bold=True)
            txt = font.render("Loading...", True, _splash_p.Color("white"))
            screen.blit(txt, ((win_w - txt.get_width()) // 2, win_h - 50))
        except Exception:
            pass
        _splash_p.display.flip()
        _splash_p.event.pump()
    except Exception:
        print("splash skipped")


_show_splash()


def _splash_progress(text: str) -> None:
    """Update the bottom strip of the splash window with `text`. Used
    by the various startup steps (book, engine, PGN indexing) to give
    feedback during the waiting seconds. Errors are non-blocking."""
    try:
        screen = _splash_p.display.get_surface()
        if screen is None:
            return
        w, h = screen.get_size()
        strip = _splash_p.Rect(0, h - 80, w, 80)
        _splash_p.draw.rect(screen, _splash_p.Color(38, 38, 56), strip)
        font = _splash_p.font.SysFont("Arial", 18, bold=True)
        txt = font.render(text, True, _splash_p.Color("white"))
        screen.blit(txt, ((w - txt.get_width()) // 2, h - 40))
        _splash_p.display.update(strip)
        _splash_p.event.pump()
    except Exception:
        pass


# --- End of splash; now the heavy imports can proceed with the window open.

from ast import Dict
from collections.abc import Callable
from email import headerregistry
import os.path
import random
from typing import Optional
from GameState import Move,GameState
from voce import voce   # starts the TTS worker and connects it to GameState
import pygame as p
import json
import BrainMaster
from LearningBase import LearningBase, LearnPosition, learningBases
import UCIEngines
import BoardScreen as BS
import analyzer
import analyzer as AN
import chess
import pygame_menu
import random
import pyperclip
import pygame_gui
from pygame_gui.windows.ui_file_dialog import UIFileDialog
import pgngamelist
from pygame_gui.elements.ui_button import UIButton
from pygame_menu.locals import ALIGN_CENTER, ORIENTATION_HORIZONTAL
import sys
from dataclasses import dataclass
import traceback
from BrainMaster import AnswerData, QuestionData, give_answers, ask_for_quiz, unlock_new_lesson
from typing import Optional, Union,List,Dict, Tuple, Iterator
from datetime import datetime, date
import os
import Quiz
import chess_com_download
from config import config, load_config, save_config
import pgngamelist
import uuid
import pyttsx3
import book

from app_context import app
import game_loop_common as glc
import state
from state import playParameters, positionParameters, COLOR_MAP, REVERSE_COLOR_MAP, CIRCLE_COLOR, small_font_theme
from learningbase_admin import (
    createLearningBase, updateLearningBase, unrollPgnAsLesson,
    unrollPGN, readChessComGames, readLichessGames, createCourse, resetLearned,
)
from menu_helpers import (
    make_updater, make_selector_updater, make_bool_selector_updater,
    make_file_selector, setPlayColor, addChooseCourse, addChooseBaseFile,
    addChoosePGNFile, addChoosePGNFromFolder, add_menu_intro, typing_in,
)
from save_load import save_menu, load_menu
from modes.play_game import playGame
from modes.replay import solvePositions
from modes.brainmaster import playBrainMasterBase
from modes.openings import playOpening, OPENINGS_FOLDER
from modes.improve import buildImproveMenu
from modes.study_advisor import buildAdvisorMenu
from book_import import buildBookImportMenu
from modes.endgames import playEndgames, ENDGAMES_FOLDER

def get_base_path():
    """Return the path of the folder where the executable or the script is located"""
    if getattr(sys, 'frozen', False):  # If it is a PyInstaller executable
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

BASE_PATH = get_base_path()
DATA_FOLDER = os.path.join(BASE_PATH, "data")

def delay(unit: float) -> None:
    app.delay(unit)

def main_background() -> None:
    """
    Function used by menus, draw on background while menu is active.
    :return: None
    """
    app.main_background()


def setEloMax(value):
    playParameters["elomax"] = value

def setPlayElo(value):
    playParameters["elo"] = int(value)

def humanPlay():
    playParameters["whiteCPU"]=False
    playParameters["blackCPU"] = False
    playGame()


def setPositionEco(current_text, **kwargs):
    global positionParameters
    if current_text == "":
        positionParameters["eco"] = None
    else:
        positionParameters["eco"] = current_text.upper()

def setPlayer(current_text, **kwargs):
    global positionParameters
    if current_text == "":
        positionParameters["player"] = None
    else:
        positionParameters["player"] = current_text


def update_base_display():
    value = positionParameters.get("base", "None selected")
    state.current_base_label.set_title(value)
    state.current_base_label2.set_title(value)
    state.current_base_label3.set_title(value)

def update_filename_display():
    value = positionParameters.get("filename", "None selected")
    state.current_filename_label.set_title(value)
    state.current_filename_label3.set_title(value)
    state.current_filename_label4.set_title(value)
    state.current_ChessComFile_label.set_title(value)

def quit_program():
    print ("quit program called\n")
    app.main_running = False


def mainMenu(width,height, test: bool = False) -> None:

    app.clock = p.time.Clock()

    playParameters["elomax"] = False
    surface = app.screen
    default_color_index = REVERSE_COLOR_MAP.get(positionParameters["color"], 0)
    setColorIndex = lambda val, idx: positionParameters.__setitem__("color", COLOR_MAP[int(val[0][1])])

    value_map = {1: True, 0: False}
    reverse_value_map = {v: k for k, v in value_map.items()}
    setUseBook = lambda val, idx: positionParameters.__setitem__("useBook", COLOR_MAP[val[0][1]])

    playComputerMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Choose play params',
        width=width
    )
    add_menu_intro(playComputerMenu,
        "Play a full game against the engine. Choose your colour and the "
        "engine's strength (ELO), then press Play. Optionally pick an Opening "
        "book: the engine then follows that repertoire (a random booked reply, "
        "with an occasional deviation) until it runs out, then plays normally -- "
        "so you train your openings into a real game.")
    playColorSelector = playComputerMenu.add.selector('You play', [("White", 0), ("Black", 1), ("Random", 2)], onchange=setPlayColor)
    playComputerMenu.add.range_slider('ELO', range_values=(1350, 2850), onchange=setPlayElo, default=2000, increment=50)
    playComputerMenu.add.toggle_switch("ELO MAX", state_text=("Off", "On"), state_values=(False, True),
                                       onchange=make_updater("elomax",bool,playParameters))
    # Optional opening repertoire the engine should follow (None = engine only).
    _opening_files = sorted(f[:-4] for f in os.listdir(OPENINGS_FOLDER) if f.lower().endswith(".pgn"))
    _guide_options = [("None (engine only)", None)] + [(f, f) for f in _opening_files]
    _stored_guide = playParameters.get("guide_opening")
    _guide_default = next((i for i, (_lab, _val) in enumerate(_guide_options) if _val == _stored_guide), 0)
    playComputerMenu.add.selector('Opening book: ', _guide_options, default=_guide_default,
                                  onchange=make_selector_updater("guide_opening", playParameters))
    # playComputerMenu.add.range_slider('Num Moves to Show', range_values=(0, 10), increment = 1,
    #                                   onchange=make_updater("num_moves_to_show",int),
    #             default=state.num_moves_to_show)  # Add this line

    def playComputerGame():
        # The selector's onchange fires only when the value changes: I apply
        # the current color anyway, otherwise with the default (or after "Play
        # between humans") whiteCPU/blackCPU would stay False and the computer
        # would not move.
        setPlayColor(playColorSelector.get_value(), playColorSelector.get_index())
        playGame()

    playComputerMenu.add.button('Play', playComputerGame)


    solvePositionsMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Solve positions',
        width=width
    )
    add_menu_intro(solvePositionsMenu,
        "Drill positions from a learning base (typically your own mistakes): "
        "find the best move. Solve one first try and it's gone; miss it and you "
        "must answer it right a few times to clear it. Unlike Study openings, "
        "this session ENDS by itself once every position in the base has been "
        "shown and every miss cleared (or press Q). 'Practice order': Priority "
        "(worst / most frequent first) or Random.")
    solvePositionsMenu.add.text_input('ECO (optional)', default=positionParameters["eco"] or "", onchange=setPositionEco)
    # NB: no color selector in Solve positions. A base already has its own
    # implicit side-to-move (e.g. a tactical base from analyzePgn has positions
    # with the turn of the analyzed player; an opening repertoire base has
    # positions with the color it was built for). Filtering further
    # here would only exclude useful positions. The ECO filter stays to drill a
    # specific subset.
    addChooseBaseFile(solvePositionsMenu)

    solvePositionsMenu.add.selector('Lead-in moves', [("Skip", 1), ("Replay", 0)], default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
    solvePositionsMenu.add.range_slider('Num Moves to Show', range_values=(0, 10), increment=1, onchange=make_updater("num_moves_to_show",int),
                                     value_format=lambda x: str(round(x, 0)),
                default=state.num_moves_to_show)  # Add this line
    solvePositionsMenu.add.selector('Practice order', [("Priority", "priority"), ("Random", "random")],
                                    default=(0 if state.practice_order == "priority" else 1),
                                    onchange=make_selector_updater("practice_order"))

    solvePositionsMenu.add.button('Play', solvePositions)


    openingsMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Study openings',
        width=width
    )
    add_menu_intro(openingsMenu,
        "Train an opening repertoire: you play your side, the engine answers "
        "with a line stored in the PGN. Lines and positions are picked at "
        "RANDOM from the file, with no memory of what you already know -- so "
        "the session never ends on its own. Press Q to quit when you are done.")

    # NB: no "You play" selector in Study openings: the color of the side
    # being practiced is DETECTED automatically from the PGN content
    # (see detect_user_color_from_pgn in modes/openings.py). Repertoire PGNs
    # have a structure of "a single continuation for one's own side,
    # many variations for the opponent's side": just look at the first variation.
    openingsMenu.add.range_slider('Num Moves to Show', range_values=(0, 10), increment=1,value_format=lambda x: str(round(x, 0)),
                                       onchange=make_updater("num_moves_to_show",int),
                default=state.num_moves_to_show)  # Add this line
    addChoosePGNFromFolder(openingsMenu, folder=OPENINGS_FOLDER, key="openings_filename", title='Choose opening PGN')
    openingsMenu.add.selector('Lead-in moves', [("Skip", 1), ("Replay", 0)], default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
    openingsMenu.add.button('Play', playOpening)

    endgamesMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Endgame training',
        width=width
    )
    add_menu_intro(endgamesMenu,
        "Practise endgames from a PGN of model endings: you play the side to "
        "move and must find the right continuation.")
    addChoosePGNFromFolder(endgamesMenu, folder=ENDGAMES_FOLDER, key="endgames_filename", title='Choose endgame PGN')
    endgamesMenu.add.button('Play', playEndgames)

    CreateCourseMenu = None
    if config.base_url:
        CreateCourseMenu = pygame_menu.Menu(
            height=height,
            theme=pygame_menu.themes.THEME_BLUE,
            title='Create course',
            width=width
        )        
        addChooseBaseFile(CreateCourseMenu)
        CreateCourseMenu.add.button('Create', createCourse)

    BrainMasterMenu = None
    if config.base_url:
        BrainMasterMenu = pygame_menu.Menu(
            height=height,
            theme=pygame_menu.themes.THEME_BLUE,
            title='Exercise with Brainmaster',
            width=width
        )
        add_menu_intro(BrainMasterMenu,
            "Work through an exercise course downloaded from BrainMaster: each "
            "question shows a position and you reply with the best move.")
        addChooseCourse(BrainMasterMenu)
        BrainMasterMenu.add.range_slider('Num Moves to Show', range_values=(0, 10),  onchange=make_updater("num_moves_to_show",int), value_format=lambda x: str(round(x, 0)),
                    default=state.num_moves_to_show, increment=1)  # Add this line
        BrainMasterMenu.add.selector('Lead-in moves', [("Skip", 1), ("Replay", 0)], default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
        BrainMasterMenu.add.button('Exercise', playBrainMasterBase)


    updateLearningBaseMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Update learning base',
        width=width
    )  
    labels = []
    add_menu_intro(updateLearningBaseMenu,
        "Add the games of ANY PGN to an existing base: the engine looks for your "
        "mistakes and turns them into training positions. For your Chess.com or "
        "Lichess games use \"Improve from your games\" instead -- it downloads "
        "them and takes you straight to practice. This one is for what that "
        "cannot reach: over-the-board games, an imported PGN, an opponent's "
        "games, a base with your own parameters. Incremental -- each base "
        "remembers, for every player name, the date of the last game it "
        "analyzed, and only reads the games after it; if there is nothing new "
        "it says so and stops. One run per name.")
    updateLearningBaseMenu.add.text_input('player:', default=positionParameters["player"] or "", onchange=make_updater("player",str,positionParameters))
    addChoosePGNFile(updateLearningBaseMenu)
    addChooseBaseFile(updateLearningBaseMenu)
    updateLearningBaseMenu.add.button('Update Learning Base', updateLearningBase)


    createBaseMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Create empty learning base',
        width=width
    )
    createBaseMenu.add.text_input('movesToAnalyze:', default=positionParameters["movesToAnalyze"] or "",onchange=make_updater("movesToAnalyze",int,positionParameters))
    createBaseMenu.add.text_input('blunderValue:', default=positionParameters["blunderValue"] or "", onchange=make_updater("blunderValue",int,positionParameters))
    createBaseMenu.add.text_input('ponderTime:', default=positionParameters["ponderTime"] or "",onchange=make_updater("ponderTime",float,positionParameters))
    createBaseMenu.add.selector('useBook', [("Yes", 1), ("No", 0)], default= reverse_value_map[ positionParameters["useBook"] ], 
                                onchange=make_bool_selector_updater("useBook", positionParameters))
    createBaseMenu.add.text_input('filename:', default=positionParameters["filename"] or "",onchange=make_updater("filename",str,positionParameters))
    createBaseMenu.add.button('Create learning base', createLearningBase)


    resetLearnedMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Reset learned positions',
        width=width
    )
    add_menu_intro(resetLearnedMenu,
        "Bring every \"Learned\" position in a base back into local review: "
        "clears the learned flag (and resets the streak), keeping all attempt "
        "history. Non-destructive and local only -- BrainMaster keeps its own "
        "scheduling. Choose the base, then press Reset.")
    addChooseBaseFile(resetLearnedMenu)
    resetLearnedMenu.add.button('Reset learned', resetLearned)


    unrollPGNMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Unroll a PGN into a learning base',
        width=width
    )
    addChoosePGNFile(unrollPGNMenu)
    unrollPGNMenu.add.selector('You play', [("White", "0"), ("Black", "1")], default=default_color_index if default_color_index<2 else 0, onchange=setColorIndex) 
    addChooseBaseFile(unrollPGNMenu)

    unrollPGNMenu.add.button('Unroll', unrollPGN)


    unrollPGNMenuAsLesson = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Unroll a PGN into a learning base',
        width=width
    )  
    addChoosePGNFile(unrollPGNMenuAsLesson)
    unrollPGNMenuAsLesson.add.selector('You play', [("White", "0"), ("Black", "1")], default=default_color_index if default_color_index<2 else 0, onchange=setColorIndex) 
    addChooseBaseFile(unrollPGNMenuAsLesson)

    unrollPGNMenuAsLesson.add.button('Unroll as lesson', unrollPgnAsLesson)


    chessComMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='download chess.com games',
        width=width
    )  
    labels = []
    chooseNewPgn = make_file_selector("filename", None , labels, pgngamelist.PGN_FOLDER+"/newfile.pgn", ".pgn", "Select PGN file to create", create=True)
    chessComMenu.add.button('PGN file to create', chooseNewPgn)
    default_value = str(positionParameters.get("filename", "None selected"))
    label = chessComMenu.add.button(default_value,chooseNewPgn,font_size=20, background_color=None,selection_effect=pygame_menu.widgets.NoneSelection())
    labels.append(label)
    chessComMenu.add.text_input('player:', default=positionParameters["player"] or "", onchange=make_updater("player",str,positionParameters))
    chessComMenu.add.selector('Player color', [("White", 0), ("Black", 1), ("Any", 2)], default=default_color_index , onchange=setColorIndex)

    chessComMenu.add.button('Download games', readChessComGames)


    lichessMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='download lichess games',
        width=width
    )
    labels_l = []
    chooseNewPgn_l = make_file_selector("filename", None, labels_l, pgngamelist.PGN_FOLDER + "/newfile.pgn", ".pgn", "Select PGN file (existing or new)", create=True)
    lichessMenu.add.button('PGN file (existing or new)', chooseNewPgn_l)
    default_value_l = str(positionParameters.get("filename", "None selected"))
    label_l = lichessMenu.add.button(default_value_l, chooseNewPgn_l, font_size=20, background_color=None, selection_effect=pygame_menu.widgets.NoneSelection())
    labels_l.append(label_l)
    lichessMenu.add.text_input('player:', default=positionParameters["lichess_player"] or "", onchange=make_updater("lichess_player", str, positionParameters))
    lichessMenu.add.selector('Player color', [("White", 0), ("Black", 1), ("Any", 2)], default=default_color_index, onchange=setColorIndex)

    lichessMenu.add.button('Download games', readLichessGames)


    def combine_onchange(first_fn, second_fn):
        def combined(*args, **kwargs):
            first_fn(*args, **kwargs)
            second_fn()
        return combined

    configureGame = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Setup',
        width=width
    )    
    configureGame.add.text_input('base_url:', default=config.base_url or "", 
                                            onchange=combine_onchange(make_updater("base_url",str,config), save_config))
    configureGame.add.text_input('student id:', default=config.id_student or "",
                                        onchange=combine_onchange(make_updater("id_student",str,config), save_config))
    # the token is never shown: the field starts empty (shown as asterisks while
    # typing) and says whether one is saved; what is typed replaces it, and an
    # empty field keeps the one saved
    _save_token = combine_onchange(make_updater("lichess_token", str, config), save_config)
    configureGame.add.text_input('Lichess token (saved):' if config.lichess_token else 'Lichess token:',
                                 default="", password=True,
                                 onchange=lambda value: _save_token(value) if value else None)

    def choose_engine(engine):
        config.engine = engine.name
        save_config()
        UCIEngines.engine_close()
        UCIEngines.engine_open()


    labels = []
    chooseEngine = make_file_selector(
         None, None , labels,UCIEngines.ENGINE_FOLDER,".exe", "Choose engine",choose_engine, None)
    configureGame.add.button('Choose engine', chooseEngine)
    default_value = config.engine or "No engine selected"

    label = configureGame.add.button(default_value,chooseEngine,font_size=20, background_color=None,selection_effect=pygame_menu.widgets.NoneSelection())    
    labels.append(label)

    def choose_book(abook):
        config.book = abook.name
        save_config()
        book.close_book()
        book.open_book()
    labels = []
    chooseBook = make_file_selector(
         None, None , labels,book.BOOKS_FOLDER, ".bin", "Choose book",choose_book, None)
    configureGame.add.button('Choose book', chooseBook)
    default_value = getattr(config, 'book', None) or "No book selected"
    label = configureGame.add.button(default_value,chooseBook,font_size=20, background_color=None,selection_effect=pygame_menu.widgets.NoneSelection())    
    labels.append(label)

    # configureGame.add.text_input('engine:', default=config.engine or "", onchange=combine_onchange(make_updater("engine",str,config), restart_engine))

    # Parameters of the "Solve positions" session (program-wide, saved in config.json).
    # NB: I use target_module=config (setattr on SimpleNamespace) instead of the 3rd positional
    # target_dict, which with a SimpleNamespace would fail silently.
    configureGame.add.range_slider('Max errors in session', range_values=(2, 30), increment=1,
                                   onchange=combine_onchange(make_updater("maxErrorsToConsider", int, target_module=config), save_config),
                                   value_format=lambda x: str(int(round(x, 0))),
                                   default=config.maxErrorsToConsider)
    configureGame.add.range_slider('Corrects to solve (exit session)', range_values=(1, 10), increment=1,
                                   onchange=combine_onchange(make_updater("correctsToSolve", int, target_module=config), save_config),
                                   value_format=lambda x: str(int(round(x, 0))),
                                   default=config.correctsToSolve)
    configureGame.add.range_slider('Corrects to learn (retire)', range_values=(1, 10), increment=1,
                                   onchange=combine_onchange(make_updater("correctsToLearn", int, target_module=config), save_config),
                                   value_format=lambda x: str(int(round(x, 0))),
                                   default=config.correctsToLearn)
    configureGame.add.range_slider('TTS speed (wpm)', range_values=(90, 280), increment=10,
                                   onchange=combine_onchange(
                                       make_updater("tts_rate", int, target_module=config),
                                       lambda: (save_config(), voce.refresh_rate())),
                                   value_format=lambda x: str(int(round(x, 0))),
                                   default=config.tts_rate)

    # Opening-plan analysis parameters (Lichess masters explorer). See plan_analysis.py.
    _int_fmt = lambda x: str(int(round(x, 0)))
    configureGame.add.range_slider('Plan: Lichess cache (days)', range_values=(0, 730), increment=30,
                                   onchange=combine_onchange(make_updater("lichess_cache_days", int, target_module=config), save_config),
                                   value_format=_int_fmt, default=config.lichess_cache_days)
    configureGame.add.range_slider('Plan: search depth (plies)', range_values=(4, 16), increment=1,
                                   onchange=combine_onchange(make_updater("plan_depth", int, target_module=config), save_config),
                                   value_format=_int_fmt, default=config.plan_depth)
    configureGame.add.range_slider('Plan: min master games', range_values=(5, 200), increment=5,
                                   onchange=combine_onchange(make_updater("plan_min_games", int, target_module=config), save_config),
                                   value_format=_int_fmt, default=config.plan_min_games)
    configureGame.add.range_slider('Plan: max branches', range_values=(2, 6), increment=1,
                                   onchange=combine_onchange(make_updater("plan_max_branch", int, target_module=config), save_config),
                                   value_format=_int_fmt, default=config.plan_max_branch)
    configureGame.add.range_slider('Plan: min move share %', range_values=(0.05, 0.40), increment=0.01,
                                   onchange=combine_onchange(make_updater("plan_min_share", float, target_module=config), save_config),
                                   value_format=lambda x: f"{x*100:.0f}%", default=config.plan_min_share)
    configureGame.add.range_slider('Plan: bundle min support %', range_values=(0.05, 0.50), increment=0.05,
                                   onchange=combine_onchange(make_updater("plan_min_support", float, target_module=config), save_config),
                                   value_format=lambda x: f"{x*100:.0f}%", default=config.plan_min_support)
    configureGame.add.range_slider('Plan: how many plans', range_values=(1, 6), increment=1,
                                   onchange=combine_onchange(make_updater("plan_max_shown", int, target_module=config), save_config),
                                   value_format=_int_fmt, default=config.plan_max_shown)

    # Reference DB for position statistics (see position_stats.py).
    # Selection via file selector (starts from pgn/ but you can browse anywhere);
    # saves the full path so it works even if the file is not in pgn/.
    import position_stats as _pstats
    def choose_reference_db(selected_path):
        # `selected_path` is the FULL path (pathlib.Path) chosen in the dialog.
        # We save the whole path -- the PGN can live outside pgn/.
        config.reference_db = os.fspath(selected_path)
        save_config()
        _pstats.invalidate_cache()  # force re-build on the next query
        # Update label with the file name (without path).
        new_label = os.path.basename(config.reference_db) or "No reference DB"
        for lbl in ref_labels:
            if lbl:
                lbl.set_title(new_label)
    ref_labels = []
    chooseRefDb = make_file_selector(
        None, None, ref_labels, pgngamelist.PGN_FOLDER, ".pgn",
        "Choose reference DB", choose_reference_db, None,
    )
    configureGame.add.button('Choose reference DB (my games)', chooseRefDb)
    _ref_default = os.path.basename(config.reference_db) if config.reference_db else "No reference DB"
    ref_label = configureGame.add.button(_ref_default, chooseRefDb, font_size=18,
                                          background_color=None,
                                          selection_effect=pygame_menu.widgets.NoneSelection())
    ref_labels.append(ref_label)

    toolsMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Tools',
        width=width
    )
    add_menu_intro(toolsMenu,
        "Utilities: download your games from Chess.com / Lichess, create and "
        "update learning bases from PGN files, and set up the engine, opening "
        "book and app options.")
    toolsMenu.add.button('Download Chess.com games', chessComMenu)
    toolsMenu.add.button('Download lichess games', lichessMenu)
    toolsMenu.add.button("Create learning base", createBaseMenu)
    toolsMenu.add.button('Update learning base', updateLearningBaseMenu)
    toolsMenu.add.button('Reset learned positions', resetLearnedMenu)
    toolsMenu.add.button('Unroll PGN file', unrollPGNMenu)
    toolsMenu.add.button('Unroll PGN file as lesson', unrollPGNMenuAsLesson)
    bookImportMenu = buildBookImportMenu(width, height)
    toolsMenu.add.button('Positions from a book', bookImportMenu)
    if CreateCourseMenu:
        toolsMenu.add.button('Create Course for BrainMaster', CreateCourseMenu)
    toolsMenu.add.button('Setup', configureGame)


    app.main_menu = pygame_menu.Menu('Hires Chess Trainer', width, height,
                                 theme=pygame_menu.themes.THEME_BLUE)
    # Play / practice
    app.main_menu.add.button('Analysis / Human Play', humanPlay)
    app.main_menu.add.button('Play against computer', playComputerMenu)
    app.main_menu.add.button('Solve positions', solvePositionsMenu)
    app.main_menu.add.button('Study openings', openingsMenu)
    app.main_menu.add.button('Endgame training', endgamesMenu)
    if BrainMasterMenu:
        app.main_menu.add.button('BrainMaster lessons', BrainMasterMenu)
    # Insights from your own games
    app.main_menu.add.vertical_margin(10)
    improveMenu = buildImproveMenu(width, height)
    advisorMenu = buildAdvisorMenu(width, height)
    app.main_menu.add.button('Improve from your games', improveMenu)
    app.main_menu.add.button('Suggestion for study', advisorMenu)
    # Utility
    app.main_menu.add.vertical_margin(10)
    app.main_menu.add.button('Tools', toolsMenu)
    app.main_menu.add.button('Quit', quit_program) # pygame_menu.events.EXIT

    # A visible "Back" at the bottom of every submenu (Esc also goes back); the
    # root main_menu keeps "Quit" instead. None entries (BrainMaster menus when
    # base_url is unset) are skipped.
    for _submenu in (playComputerMenu, solvePositionsMenu, openingsMenu, endgamesMenu,
                     CreateCourseMenu, BrainMasterMenu, updateLearningBaseMenu,
                     createBaseMenu, resetLearnedMenu, unrollPGNMenu, unrollPGNMenuAsLesson,
                     chessComMenu, lichessMenu, configureGame, toolsMenu,
                     improveMenu, advisorMenu, bookImportMenu):
        if _submenu is not None:
            _submenu.add.button('Back', pygame_menu.events.BACK)

    app.main_menu.disable()
    app.main_menu.full_reset()
    app.main_menu.enable()


    while app.main_running:
        # Tick
        app.clock.tick(app.FPS)

        # Paint background
        main_background()

        events = p.event.get()
        for event in events:
            if event.type == p.QUIT:
                app.main_running = False          # window close
            elif event.type == p.KEYDOWN and event.key == p.K_q and not typing_in(app.main_menu):
                app.main_running = False          # 'q' quits the program (not a "q" typed in a field)
            elif event.type == p.KEYDOWN and event.key == p.K_ESCAPE:
                # Esc = back one menu level (the top-right close button is fiddly).
                # pygame_menu binds "back" to Backspace and leaves Esc as a no-op
                # (onclose=None), so we route Esc to the current submenu's back.
                # On the root menu Esc is ignored (use 'q' / Quit to exit).
                current = app.main_menu.get_current()
                if current is not app.main_menu:
                    current.reset(1)


        # Main menu
        if app.main_menu.is_enabled():
            app.main_menu.update(events)   # Handles the menu events
            app.main_menu.draw(surface)    # Draws the menu on the window
            #app.main_menu.mainloop(surface, main_background, disable_loop=test, fps_limit=FPS)
        else:
            app.main_running = False  # Closes the program if the menu disappears

        # Flip surface
        p.display.flip()

        # At first loop returns
        if test:
            break


def resource_path(relative_path):
    """Return the absolute path, compatible with PyInstaller."""
    if hasattr(sys, '_MEIPASS'):
        return os.path.join(sys._MEIPASS, relative_path)
    return os.path.join(os.path.abspath("."), relative_path)


def runMain():
    p.init()

    app.myfont = p.font.SysFont('Comic Sans MS', 20)

    book.open_book()
    UCIEngines.engine_open()

    # Preload of the reference DB index (if configured). 3 levels of
    # cache in position_stats: RAM, disk (`<pgn>.idx` next to the PGN, valid
    # as long as the PGN's mtime/size do not change), rebuild. The first run costs
    # ~10-15s for 40k games and then saves the `.idx`; subsequent runs
    # load from disk in ~1-3s. With the Y key the queries are then O(1).
    try:
        import position_stats
        ref_db = (getattr(config, 'reference_db', '') or '').strip()
        if ref_db and os.path.exists(ref_db):
            ref_name = os.path.basename(ref_db)
            cache_exists = os.path.exists(position_stats._index_cache_path(ref_db))
            if cache_exists:
                _splash_progress(f"Loading index of {ref_name} from disk...")
            else:
                _splash_progress(f"Indexing {ref_name} (first time, takes a while)...")
            def _idx_progress(n_games):
                _splash_progress(f"Indexing {ref_name}: {n_games} games...")
            position_stats.get_index(ref_db, progress=_idx_progress)
            _splash_progress(f"Reference DB ready ({ref_name}).")
    except Exception:
        print(f"position_stats preload failed: {traceback.format_exc()}")

    try:
        app.W, app.H = BS.init()

        app.screen = p.display.set_mode((app.W, app.H))
        app.screen.fill(p.Color("white"))

        p.display.set_caption('A Gaetano Lazzo project')
        Icon = p.image.load(resource_path('pic-chess.png'))
        p.display.set_icon(Icon)


        app.manager = pygame_gui.UIManager((app.W, app.H))

        mainMenu(app.W, app.H)

        p.display.quit()
        p.quit()    

    finally:
        UCIEngines.engine_close()
        book.close_book()

    sys.exit()


if __name__ == "__main__":
    runMain()
