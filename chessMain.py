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
    make_file_selector, setPlayColor, addChooseCourse, addChooseBaseFile, addChooseOpening,
    addChoosePGNFile, addChoosePGNFromFolder, add_menu_intro, typing_in,
    add_heading, add_choice, value_slider,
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
        title='Play against computer',
        width=width
    )
    add_menu_intro(playComputerMenu,
        "Play a full game against the engine. Choose your colour and the "
        "engine's strength (ELO), then press Play. Optionally pick an Opening "
        "book: the engine then follows that repertoire (a random booked reply, "
        "with an occasional deviation) until it runs out, then plays normally -- "
        "so you train your openings into a real game.")
    playColorSelector = playComputerMenu.add.selector('You play', [("White", 0), ("Black", 1), ("Random", 2)], onchange=setPlayColor)
    value_slider(playComputerMenu, 'Engine strength (ELO)', 2000, setPlayElo, range_values=(1350, 2850), increment=50)
    playComputerMenu.add.toggle_switch("Full strength (no ELO limit)", state_text=("Off", "On"), state_values=(False, True),
                                       onchange=make_updater("elomax",bool,playParameters))
    # Optional opening repertoire the engine should follow (None = engine only).
    _opening_files = sorted(f[:-4] for f in os.listdir(OPENINGS_FOLDER) if f.lower().endswith(".pgn"))
    _guide_options = [("None (engine only)", None)] + [(f, f) for f in _opening_files]
    _stored_guide = playParameters.get("guide_opening")
    _guide_default = next((i for i, (_lab, _val) in enumerate(_guide_options) if _val == _stored_guide), 0)
    playComputerMenu.add.selector('Engine follows the repertoire: ', _guide_options, default=_guide_default,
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
        "shown and every miss cleared (or press Q).")
    # NB: no color selector in Solve positions. A base already has its own
    # implicit side-to-move (e.g. a tactical base from analyzePgn has positions
    # with the turn of the analyzed player; an opening repertoire base has
    # positions with the color it was built for). Filtering further
    # here would only exclude useful positions. The opening filter stays to
    # drill a specific subset: it comes after the base, whose openings it lists.
    refresh_opening = None
    refresh_base = addChooseBaseFile(solvePositionsMenu, callback=lambda _name: refresh_opening())
    refresh_opening = addChooseOpening(solvePositionsMenu)
    # Other menus (Improve, Study advisor) choose base and opening too: the
    # buttons say again what is chosen each time the menu opens.
    solvePositionsMenu.set_onbeforeopen(lambda *_: (refresh_base(), refresh_opening()))

    solvePositionsMenu.add.selector('Start: ', [("At the position", 1), ("Replay the moves before it", 0)],
                                    default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
    value_slider(solvePositionsMenu, 'Moves shown after the answer', state.num_moves_to_show,
                 make_updater("num_moves_to_show", int), range_values=(0, 10), increment=1)
    solvePositionsMenu.add.selector('Order: ', [("Worst first", "priority"), ("Random", "random")],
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
    addChoosePGNFromFolder(openingsMenu, folder=OPENINGS_FOLDER, key="openings_filename",
                           title='Choose opening PGN', label="Repertoire: ")
    openingsMenu.add.selector('Start: ', [("At a random point of the line", 1), ("From the first move", 0)],
                              default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
    value_slider(openingsMenu, 'Moves shown after the line', state.num_moves_to_show,
                 make_updater("num_moves_to_show", int), range_values=(0, 10), increment=1)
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
    addChoosePGNFromFolder(endgamesMenu, folder=ENDGAMES_FOLDER, key="endgames_filename",
                           title='Choose endgame PGN', label="Endings: ")
    endgamesMenu.add.button('Play', playEndgames)

    CreateCourseMenu = None
    if config.base_url:
        CreateCourseMenu = pygame_menu.Menu(
            height=height,
            theme=pygame_menu.themes.THEME_BLUE,
            title='Create a BrainMaster course',
            width=width
        )
        add_menu_intro(CreateCourseMenu,
            "Turns a learning base into a BrainMaster course, with the positions "
            "as questions. Choose the base, then press Create.")
        addChooseBaseFile(CreateCourseMenu)
        CreateCourseMenu.add.button('Create', createCourse)

    BrainMasterMenu = None
    if config.base_url:
        BrainMasterMenu = pygame_menu.Menu(
            height=height,
            theme=pygame_menu.themes.THEME_BLUE,
            title='BrainMaster lessons',
            width=width
        )
        add_menu_intro(BrainMasterMenu,
            "Work through an exercise course downloaded from BrainMaster: each "
            "question shows a position and you reply with the best move.")
        addChooseCourse(BrainMasterMenu)
        BrainMasterMenu.add.selector('Start: ', [("At the position", 1), ("Replay the moves before it", 0)],
                                     default=(0 if state.play_position else 1), onchange=make_selector_updater("play_position"))
        value_slider(BrainMasterMenu, 'Moves shown after the answer', state.num_moves_to_show,
                     make_updater("num_moves_to_show", int), range_values=(0, 10), increment=1)
        BrainMasterMenu.add.button('Exercise', playBrainMasterBase)


    updateLearningBaseMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Update learning base',
        width=width
    )  
    labels = []
    add_menu_intro(updateLearningBaseMenu,
        "Adds the games of a PGN file to a base: the engine finds the player's "
        "mistakes and turns them into positions for Solve positions.\n"
        "For your Chess.com or Lichess games use Improve from your games in the "
        "main menu: it downloads them too. This one is for the rest: games over "
        "the board, an imported PGN, an opponent's games.\n"
        "Each run reads only the games played after the last one analysed for "
        "that player.")
    updateLearningBaseMenu.add.text_input('Player: ', default=positionParameters["player"] or "", onchange=make_updater("player",str,positionParameters))
    addChoosePGNFile(updateLearningBaseMenu)
    addChooseBaseFile(updateLearningBaseMenu)
    updateLearningBaseMenu.add.button('Update the base', updateLearningBase)


    createBaseMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Create learning base',
        width=width
    )
    add_menu_intro(createBaseMenu,
        "Creates an empty learning base, with the way its games will be analysed. "
        "Fill it with Update learning base or Positions from a PGN file.")
    createBaseMenu.add.text_input('Base name: ', default=positionParameters["filename"] or "",onchange=make_updater("filename",str,positionParameters))
    createBaseMenu.add.text_input('Moves analysed per game: ', default=positionParameters["movesToAnalyze"] or "",onchange=make_updater("movesToAnalyze",int,positionParameters))
    createBaseMenu.add.text_input('Mistake from (centipawns lost): ', default=positionParameters["blunderValue"] or "", onchange=make_updater("blunderValue",int,positionParameters))
    createBaseMenu.add.text_input('Engine seconds per move: ', default=positionParameters["ponderTime"] or "",onchange=make_updater("ponderTime",float,positionParameters))
    createBaseMenu.add.selector('Opening book moves are never mistakes: ', [("Yes", 1), ("No", 0)], default= reverse_value_map[ positionParameters["useBook"] ], 
                                onchange=make_bool_selector_updater("useBook", positionParameters))
    createBaseMenu.add.button('Create the base', createLearningBase)


    resetLearnedMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Review learned positions again',
        width=width
    )
    add_menu_intro(resetLearnedMenu,
        "A position you have learned no longer comes up in Solve positions. "
        "This brings back every learned position of a base, so you practise "
        "them all again; the history of your attempts stays. Only on this "
        "computer: BrainMaster keeps its own.")
    addChooseBaseFile(resetLearnedMenu)
    resetLearnedMenu.add.button('Bring them back', resetLearned)


    unrollPGNMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Positions from a PGN file',
        width=width
    )
    add_menu_intro(unrollPGNMenu,
        "Puts every position of a PGN file where it is your turn into a base, "
        "with the move the file plays as the answer: a repertoire becomes "
        "positions for Solve positions.")
    addChoosePGNFile(unrollPGNMenu)
    unrollPGNMenu.add.selector('You play: ', [("White", "0"), ("Black", "1")], default=default_color_index if default_color_index<2 else 0, onchange=setColorIndex) 
    addChooseBaseFile(unrollPGNMenu)

    unrollPGNMenu.add.button('Add the positions', unrollPGN)


    unrollPGNMenuAsLesson = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='PGN file as a BrainMaster lesson',
        width=width
    )
    add_menu_intro(unrollPGNMenuAsLesson,
        "Like Positions from a PGN file, and the positions of the file also "
        "become a lesson of the base, named as the file, for a BrainMaster course.")
    addChoosePGNFile(unrollPGNMenuAsLesson)
    unrollPGNMenuAsLesson.add.selector('You play: ', [("White", "0"), ("Black", "1")], default=default_color_index if default_color_index<2 else 0, onchange=setColorIndex) 
    addChooseBaseFile(unrollPGNMenuAsLesson)

    unrollPGNMenuAsLesson.add.button('Add as a lesson', unrollPgnAsLesson)


    chessComMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Download Chess.com games',
        width=width
    )
    add_menu_intro(chessComMenu,
        "Downloads a player's Chess.com games into a PGN file. To train on "
        "your own games, Improve from your games in the main menu does it all.")
    labels = []
    chooseNewPgn = make_file_selector("filename", None , labels, pgngamelist.PGN_FOLDER+"/newfile.pgn", ".pgn", "Select PGN file to create", create=True)
    add_choice(chessComMenu, "Save into: ", positionParameters.get("filename"), chooseNewPgn, labels)
    chessComMenu.add.text_input('Player: ', default=positionParameters["player"] or "", onchange=make_updater("player",str,positionParameters))
    chessComMenu.add.selector('Games with the colour: ', [("White", 0), ("Black", 1), ("Any", 2)], default=default_color_index , onchange=setColorIndex)

    chessComMenu.add.button('Download games', readChessComGames)


    lichessMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Download Lichess games',
        width=width
    )
    add_menu_intro(lichessMenu,
        "Downloads a player's Lichess games into a PGN file (a new one, or "
        "added to one you have). To train on your own games, Improve from your "
        "games in the main menu does it all.")
    labels_l = []
    chooseNewPgn_l = make_file_selector("filename", None, labels_l, pgngamelist.PGN_FOLDER + "/newfile.pgn", ".pgn", "Select PGN file (existing or new)", create=True)
    add_choice(lichessMenu, "Save into: ", positionParameters.get("filename"), chooseNewPgn_l, labels_l)
    lichessMenu.add.text_input('Player: ', default=positionParameters["lichess_player"] or "", onchange=make_updater("lichess_player", str, positionParameters))
    lichessMenu.add.selector('Games with the colour: ', [("White", 0), ("Black", 1), ("Any", 2)], default=default_color_index, onchange=setColorIndex)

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
    add_menu_intro(configureGame,
        "The settings of the program, kept for the next time.")
    add_heading(configureGame, "BrainMaster")
    configureGame.add.text_input('BrainMaster address: ', default=config.base_url or "",
                                 onchange=combine_onchange(make_updater("base_url",str,config), save_config))
    # The student is given by BrainMaster with its key (BrainMaster.ensure_registered)
    # the first time the lessons are opened; a name typed here must be one that
    # BrainMaster already knows, or the key no longer matches it.
    configureGame.add.text_input('BrainMaster student: ', default=config.id_student or "",
                                 onchange=combine_onchange(make_updater("id_student",str,config), save_config))
    configureGame.add.label("(BrainMaster gives it the first time you open BrainMaster lessons: "
                            "change it only for a name BrainMaster already knows)",
                            font_size=14, font_color=(70, 80, 100), wordwrap=True)
    add_heading(configureGame, "Lichess")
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

    add_heading(configureGame, "Engine and opening book")
    labels = []
    chooseEngine = make_file_selector(
         None, None , labels,UCIEngines.ENGINE_FOLDER,".exe", "Choose engine",choose_engine, None)
    add_choice(configureGame, "Engine: ", config.engine, chooseEngine, labels)

    def choose_book(abook):
        config.book = abook.name
        save_config()
        book.close_book()
        book.open_book()
    labels = []
    chooseBook = make_file_selector(
         None, None , labels,book.BOOKS_FOLDER, ".bin", "Choose book",choose_book, None)
    add_choice(configureGame, "Opening book: ", getattr(config, 'book', None), chooseBook, labels)

    # Parameters of the "Solve positions" session (program-wide, saved in config.json).
    # NB: I use target_module=config (setattr on SimpleNamespace) instead of the 3rd positional
    # target_dict, which with a SimpleNamespace would fail silently.
    add_heading(configureGame, "Solve positions")
    value_slider(configureGame, 'Positions under review at once', config.maxErrorsToConsider,
                 combine_onchange(make_updater("maxErrorsToConsider", int, target_module=config), save_config),
                 range_values=(2, 30), increment=1)
    value_slider(configureGame, 'Right answers in a row to clear a mistake', config.correctsToSolve,
                 combine_onchange(make_updater("correctsToSolve", int, target_module=config), save_config),
                 range_values=(1, 10), increment=1)
    value_slider(configureGame, 'Right answers in a row to learn a position', config.correctsToLearn,
                 combine_onchange(make_updater("correctsToLearn", int, target_module=config), save_config),
                 range_values=(1, 10), increment=1)
    add_heading(configureGame, "Voice")
    value_slider(configureGame, 'Speaking speed (words a minute)', config.tts_rate,
                 combine_onchange(make_updater("tts_rate", int, target_module=config),
                                  lambda: (save_config(), voce.refresh_rate())),
                 range_values=(90, 280), increment=10)

    # Opening-plan analysis parameters (Lichess masters explorer). See plan_analysis.py.
    add_heading(configureGame, "Opening plans (from the Lichess masters' games)")
    value_slider(configureGame, 'Keep the downloaded games (days)', config.lichess_cache_days,
                 combine_onchange(make_updater("lichess_cache_days", int, target_module=config), save_config),
                 range_values=(0, 730), increment=30)
    value_slider(configureGame, 'Moves looked ahead (plies)', config.plan_depth,
                 combine_onchange(make_updater("plan_depth", int, target_module=config), save_config),
                 range_values=(4, 16), increment=1)
    value_slider(configureGame, 'Fewest master games for a move', config.plan_min_games,
                 combine_onchange(make_updater("plan_min_games", int, target_module=config), save_config),
                 range_values=(5, 200), increment=5)
    value_slider(configureGame, 'Most replies followed', config.plan_max_branch,
                 combine_onchange(make_updater("plan_max_branch", int, target_module=config), save_config),
                 range_values=(2, 6), increment=1)
    value_slider(configureGame, 'Least share of games for a reply', config.plan_min_share,
                 combine_onchange(make_updater("plan_min_share", float, target_module=config), save_config),
                 range_values=(0.05, 0.40), increment=0.01, value_format=lambda x: f"{x*100:.0f}%")
    value_slider(configureGame, 'Least share of games for a plan', config.plan_min_support,
                 combine_onchange(make_updater("plan_min_support", float, target_module=config), save_config),
                 range_values=(0.05, 0.50), increment=0.05, value_format=lambda x: f"{x*100:.0f}%")
    value_slider(configureGame, 'Plans shown', config.plan_max_shown,
                 combine_onchange(make_updater("plan_max_shown", int, target_module=config), save_config),
                 range_values=(1, 6), increment=1)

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
        for lbl in ref_labels:
            if lbl:
                lbl.set_title(os.path.basename(config.reference_db))
    add_heading(configureGame, "Statistics of a position")
    ref_labels = []
    chooseRefDb = make_file_selector(
        None, None, ref_labels, pgngamelist.PGN_FOLDER, ".pgn",
        "Choose reference DB", choose_reference_db, None,
    )
    add_choice(configureGame, "Games compared (PGN): ",
               os.path.basename(config.reference_db) if config.reference_db else None, chooseRefDb, ref_labels)

    toolsMenu = pygame_menu.Menu(
        height=height,
        theme=pygame_menu.themes.THEME_BLUE,
        title='Tools',
        width=width
    )
    add_menu_intro(toolsMenu,
        "The single steps, for what the main menu does not reach.\n"
        "To train on your own Chess.com or Lichess games, Improve from your "
        "games in the main menu downloads them, finds your mistakes and makes "
        "the positions in one go.")
    add_heading(toolsMenu, "Games from the internet")
    toolsMenu.add.button('Download Chess.com games', chessComMenu)
    toolsMenu.add.button('Download Lichess games', lichessMenu)
    add_heading(toolsMenu, "Learning bases (the positions of Solve positions)")
    toolsMenu.add.button("Create learning base", createBaseMenu)
    toolsMenu.add.button('Update learning base', updateLearningBaseMenu)
    toolsMenu.add.button('Positions from a PGN file', unrollPGNMenu)
    toolsMenu.add.button('Review learned positions again', resetLearnedMenu)
    add_heading(toolsMenu, "Books")
    bookImportMenu = buildBookImportMenu(width, height)
    toolsMenu.add.button('Positions from a book', bookImportMenu)
    # The lessons of a base are for a BrainMaster course: beside it.
    add_heading(toolsMenu, "BrainMaster")
    toolsMenu.add.button('PGN file as a BrainMaster lesson', unrollPGNMenuAsLesson)
    if CreateCourseMenu:
        toolsMenu.add.button('Create a BrainMaster course', CreateCourseMenu)


    app.main_menu = pygame_menu.Menu('Hires Chess Trainer', width, height,
                                 theme=pygame_menu.themes.THEME_BLUE)
    add_menu_intro(app.main_menu,
        "Analysis board: study a game with variations, engine and book, or play "
        "a friend on the same board. At the board, H shows all the commands.")
    # Play / practice
    add_heading(app.main_menu, "Play and train")
    app.main_menu.add.button('Analysis board', humanPlay)
    app.main_menu.add.button('Play against computer', playComputerMenu)
    app.main_menu.add.button('Solve positions', solvePositionsMenu)
    app.main_menu.add.button('Study openings', openingsMenu)
    app.main_menu.add.button('Endgame training', endgamesMenu)
    if BrainMasterMenu:
        app.main_menu.add.button('BrainMaster lessons', BrainMasterMenu)
    # Insights from your own games
    add_heading(app.main_menu, "Your games")
    improveMenu = buildImproveMenu(width, height)
    advisorMenu = buildAdvisorMenu(width, height)
    app.main_menu.add.button('Improve from your games', improveMenu)
    app.main_menu.add.button('What to study next', advisorMenu)
    # Utility
    add_heading(app.main_menu, "Program")
    app.main_menu.add.button('Tools', toolsMenu)
    app.main_menu.add.button('Setup', configureGame)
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
