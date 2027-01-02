"""Guided "Improve from your online games" wizard (Chess.com and/or Lichess).

High-level feature that orchestrates the existing primitives (download games ->
build/refresh a learning base -> analyze for mistakes -> practice locally) so
the user doesn't have to run the Tools steps by hand with non-obvious params.
Tools > Update learning base stays the way in for anything this does not cover:
a PGN that comes from nowhere else (over-the-board games, an import), a base
with hand-picked parameters, an opponent's games.

Both tactical and opening mistakes are found by the SAME player-aware
`analyzer.analyzePgn`; they differ only in the learning-base preset:
- tactics : useBook=False, large movesToAnalyze, high blunderValue (only real blunders)
- openings: useBook=True, small movesToAnalyze (opening phase), lower blunderValue;
            book moves are never flagged, deviations are judged by the engine.

Practice is the local `solvePositionsFromBase` (no BrainMaster server).
"""
from __future__ import annotations

import os
import sys
from collections import namedtuple

import chess.pgn
import pygame as p
import pygame_menu

from app_context import app
import BoardScreen as BS
import analyzer
import UCIEngines
import chess_com_download
import lichess_download
import pgngamelist
import state
from LearningBase import LearningBase, learningBases
from state import positionParameters, small_font_theme, REVERSE_COLOR_MAP
from menu_helpers import add_menu_intro
from modes.replay import solvePositionsFromBase


# (ponderTime, blunderValue, movesToAnalyze, useBook)
Preset = namedtuple("Preset", "ponderTime blunderValue movesToAnalyze useBook")

PRESETS = {
    "tactics": {
        "quick":    Preset(0.2, 200, 40, False),
        "balanced": Preset(0.3, 200, 120, False),
        "thorough": Preset(0.6, 150, 200, False),
    },
    "openings": {
        "quick":    Preset(0.3, 100, 12, True),
        "balanced": Preset(0.5, 80, 16, True),
        "thorough": Preset(0.8, 60, 20, True),
    },
}

_FOCUS_LABEL = {"tactics": "Tactics", "openings": "Openings"}

# site -> (label, download module). Both modules expose the same
# load(user, output_file, color, max_games) contract.
SITES = {
    "chesscom": ("Chess.com", chess_com_download),
    "lichess": ("Lichess", lichess_download),
}


def buildImproveMenu(width, height) -> pygame_menu.Menu:
    """Build the wizard menu (added as a top-level button in chessMain)."""
    menu = pygame_menu.Menu(
        height=height, width=width,
        theme=pygame_menu.themes.THEME_BLUE,
        title="Improve from your games",
    )
    add_menu_intro(menu,
        "Build a personalised training set from your own online games: "
        "download them, let the engine find your mistakes, and practise them "
        "locally. Each account keeps its own bases, and every run only reads "
        "the games played since the previous one.\n"
        "Look for: tactical mistakes (a piece lost, a combination missed) or "
        "moves that leave the opening book. Analysis: Quick finds the big "
        "mistakes in little time, Thorough looks longer and finds the smaller "
        "ones too.")
    # First the site, then the user of that site only: the same person usually
    # has a different handle on each, and "Both" shows the two fields.
    # NOTE: we read selector values on Start click (get_value), NOT via
    # onchange: in pygame_menu, onchange only fires when the value changes, and
    # with defaults left untouched nothing would ever be set. The onchange
    # here only shows the right fields and remembers the site.
    site = _default_site(positionParameters.get("improve_site"),
                         positionParameters.get("player"), positionParameters.get("lichess_player"))

    fields = {}                      # site -> its user field, once made

    def show_fields(chosen):
        for key, widget in fields.items():
            widget.show() if key in _sites_of(chosen) else widget.hide()

    def site_changed(value, _index):
        show_fields(value[0][1])
        positionParameters["improve_site"] = value[0][1]
        state.save_user_prefs()

    site_w = menu.add.selector("Site: ", SITE_CHOICES, default=[k for _, k in SITE_CHOICES].index(site),
                               onchange=site_changed)
    user_w = fields["chesscom"] = menu.add.text_input("Chess.com user: ",
                                                      default=positionParameters.get("player") or "")
    lichess_w = fields["lichess"] = menu.add.text_input("Lichess user: ",
                                                        default=positionParameters.get("lichess_player") or "")
    show_fields(site)
    color_w = menu.add.selector("You play: ", [("White", "w"), ("Black", "b"), ("Both", None)],
                                default=REVERSE_COLOR_MAP.get(positionParameters.get("color"), 0))
    limit_w = menu.add.selector("Games: ", [("Last 500", 500), ("Last 1000", 1000), ("Last 2000", 2000), ("All", None)],
                                default=1)
    focus_w = menu.add.selector("Look for: ", [("Tactical mistakes", "tactics"), ("Opening mistakes", "openings"),
                                             ("Both", "both")],
                                default=2)
    effort_w = menu.add.selector("Analysis: ", [("Quick", "quick"), ("Balanced", "balanced"), ("Thorough", "thorough")],
                                 default=1)

    menu.add.button("Start", lambda: runImproveWizard(
        user_w.get_value(),
        color_w.get_value()[0][1],
        focus_w.get_value()[0][1],
        effort_w.get_value()[0][1],
        limit_w.get_value()[0][1],
        lichess_w.get_value(),
        site_w.get_value()[0][1],
    ))
    return menu


SITE_CHOICES = [("Chess.com", "chesscom"), ("Lichess", "lichess"), ("Both", "both")]


def _sites_of(site):
    """The sites whose user field the menu shows for the Site chosen."""
    return list(SITES) if site == "both" else [site]


def _default_site(saved, chesscom_user, lichess_user):
    """The Site the menu opens with: the last one chosen; the first time,
    Lichess if only its user is known, else Chess.com."""
    if saved in [k for _, k in SITE_CHOICES]:
        return saved
    return "lichess" if lichess_user and not chesscom_user else "chesscom"


def _accounts(user, lichess_user, site):
    """(site_key, nick) pairs to work on, in menu order. Empty handles are
    dropped, so "Both" with only one filled in still runs instead of failing."""
    wanted = list(SITES) if site == "both" else [site]
    nicks = {"chesscom": (user or "").strip(), "lichess": (lichess_user or "").strip()}
    return [(s, nicks[s]) for s in wanted if nicks.get(s)]


def _wait_screen(text):
    """Draw a blocking 'please wait' frame (no delay) and pump events."""
    app.main_background()
    BS.drawEndGameText(app.screen, None, text, size=24)  # already calls update()
    p.event.pump()


def _message(text, secs=2):
    app.main_background()
    BS.drawEndGameText(app.screen, None, text, size=24)
    BS.update()
    app.delay(secs)


def _progress_cb(label, total):
    def cb(n):
        app.main_background()
        msg = f"{label}: analyzing {n}/{total}" if total else f"{label}: analyzing game {n}"
        BS.drawEndGameText(app.screen, None, msg + "   (ESC to stop)", size=24)
        # stop_requested() also drains events, keeping the window responsive.
        return BS.stop_requested()
    return cb


def _limit_cutoff_date(path, player, limit):
    """Lower date bound that keeps only the most recent `limit` games of
    `player` in the PGN (which accumulates the full history across runs).
    None when limit is None or there are fewer dated games than the limit."""
    if limit is None:
        return None
    dates = []
    try:
        with open(path, encoding="utf-8") as fh:
            while True:
                h = chess.pgn.read_headers(fh)
                if h is None:
                    break
                if not (analyzer._same_player(h.get("White"), player)
                        or analyzer._same_player(h.get("Black"), player)):
                    continue
                gdate = analyzer._game_date(h)
                if gdate is not None:
                    dates.append(gdate)
    except OSError:
        return None
    if len(dates) <= limit:
        return None
    dates.sort(reverse=True)
    return dates[limit - 1]


def _count_games(path):
    """Cheap game count for the N/M denominator (one [Event] tag per game)."""
    n = 0
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                if line.startswith("[Event "):
                    n += 1
    except OSError:
        return 0
    return n


def _ensure_base(name, prm: Preset) -> LearningBase:
    """Reuse the base if already loaded, otherwise create+register it; refresh
    its analysis params from the chosen preset either way."""
    lb = learningBases.get(name)
    if lb is None:
        lb = LearningBase(prm.movesToAnalyze, prm.blunderValue, prm.ponderTime, prm.useBook)
        lb.setFileName(name)
        learningBases[name] = lb
        lb.save()
    else:
        lb.movesToAnalyze = prm.movesToAnalyze
        lb.blunderValue = prm.blunderValue
        lb.ponderTime = prm.ponderTime
        lb.useBook = prm.useBook
    return lb


def runImproveWizard(user, color, focus, effort, limit=None, lichess_user=None, site="chesscom"):
    """Orchestrate the whole pipeline, then offer to practice locally.
    One account at a time, each into its own `{nick}_{focus}` bases: the handles
    differ per site and keeping the bases apart lets an account already analyzed
    carry on from where it was."""
    accounts = _accounts(user, lichess_user, site)
    if not accounts:
        _message("Enter the user name for the site you chose")
        return

    app.main_menu.disable()
    app.main_menu.full_reset()
    try:
        # Analysis needs an engine: show a message and exit instead of crashing in
        # analyzer (engine.analyse on a None engine) when none is configured.
        if not UCIEngines.is_engine_ready():
            import exercise_guide
            import game_loop_common as glc
            glc.show_notice(*exercise_guide.no_engine())
            return

        focuses = ["tactics", "openings"] if focus == "both" else [focus]
        multi = len(accounts) > 1
        results = []   # (focus, baseName, nPositions, nick)

        for site_key, nick in accounts:
            site_label, downloader = SITES[site_key]
            pgn = f"{nick}_games.pgn"            # canonical name, used everywhere
            path = os.path.join(pgngamelist.PGN_FOLDER, pgn)

            n_txt = "all" if limit is None else f"last {limit}"
            _wait_screen(f"Downloading {nick}'s games from {site_label} ({n_txt})...")
            try:
                downloader.load(nick, pgn, color, max_games=limit)   # writes PGN_FOLDER/{nick}_games.pgn verbatim
            except Exception as e:                          # network/user/parse
                _message(f"{site_label} download error: {e}")
                continue

            if not os.path.exists(path) or os.path.getsize(path) == 0:
                _message(f"No games for '{nick}' on {site_label} "
                         f"(user does not exist or has no games).")
                continue

            # "Games: last N" bounds the ANALYSIS too, not just the download: the
            # PGN keeps the whole history, so without a date cutoff every run would
            # grind through all the old games outside the analyzed window.
            min_date = _limit_cutoff_date(path, nick, limit)

            stopped = False
            for f in focuses:
                prm = PRESETS[f][effort]
                baseName = f"{nick}_{f}"
                lb = _ensure_base(baseName, prm)
                # Per-base count: each focus has its own watermark, so a base
                # already built skips the games it covers and only the new ones count.
                to_do = analyzer.countGamesToAnalyze(path, nick, lb, min_date)
                label = f"{_FOCUS_LABEL[f]} - {nick}" if multi else _FOCUS_LABEL[f]
                stopped = analyzer.analyzePgn(pgn, nick, lb, progress=_progress_cb(label, to_do),
                                              use_analyzed_range=True, min_date=min_date)
                lb.save()
                results.append((f, baseName, len(lb.positions), nick))
                if stopped:    # user interrupted: don't roll on into the next focus
                    break
            if stopped:        # ...nor into the next account
                break

        _show_results_and_practice(results, color, multi)
    finally:
        p.event.clear()
        if app.main_menu is not None and not app.main_menu.is_enabled():
            app.main_menu.enable()


def _show_results_and_practice(results, color, multi=False):
    """Summary + practice buttons; launching practice ends the wizard.
    `multi`: several accounts were analyzed, so labels have to name the nick."""
    nonempty = [r for r in results if r[2] > 0]
    if not nonempty:
        _message("No mistakes found to train on.")
        return

    def caption(f, nick):
        return f"{_FOCUS_LABEL[f]} - {nick}" if multi else _FOCUS_LABEL[f]

    menu = pygame_menu.Menu("Analysis Complete", app.W, app.H, theme=small_font_theme)
    summary = " | ".join(f"{caption(f, nick)}: {c}" for (f, b, c, nick) in results)
    menu.add.label(summary)

    chosen = {"base": None}

    def pick(base):
        chosen["base"] = base
        menu.disable()          # exits the local loop

    for (f, b, c, nick) in nonempty:
        menu.add.button(f"Train {caption(f, nick).lower()} ({c})", pick, b)
    menu.add.button("Back to menu", menu.disable)

    _run_menu_loop(menu)

    if chosen["base"]:
        positionParameters["base"] = chosen["base"]
        positionParameters["eco"] = None
        positionParameters["color"] = color
        solvePositionsFromBase(learningBases[chosen["base"]])  # re-enable the menu at the end


def _run_menu_loop(menu):
    """Modal loop for a transient pygame_menu (closes when menu.disable() runs)."""
    surface = app.screen
    clock = p.time.Clock()
    menu.enable()
    while menu.is_enabled():
        events = p.event.get()
        for ev in events:
            if ev.type == p.QUIT:
                p.quit()
                sys.exit()
        menu.update(events)
        if not menu.is_enabled():
            break
        surface.fill((0, 0, 0))
        menu.draw(surface)
        p.display.flip()
        clock.tick(app.FPS)
