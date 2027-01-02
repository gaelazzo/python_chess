# Hires Chess Trainer

> **Train on YOUR real mistakes.** Import your games from Chess.com and
> lichess, find where you go wrong — tactics, openings, endgames — and fix
> those mistakes with **spaced repetition**, until they become automatic.

<p align="center">
  <img src="docs/img/analisishort.gif" alt="Hires Chess Trainer — analysis in action" width="720">
  <br><sub><em>Import your games → find your mistakes → focused spaced-repetition training.</em></sub>
</p>

📦 *Install:* [INSTALL.md](INSTALL.md) · 🔧 *Build the executable:* [BUILD.md](BUILD.md)

> Chess trainer in Python with Stockfish and Syzygy tablebases · learning bases
> with spaced repetition over tactics, opening repertoire and endgames ·
> auto-tracking of mistakes in every mode · position statistics against a
> reference PGN (your own games) · Chess.com and lichess game import ·
> testbed for **reinforcement-learning models of personalised learning** ·
> Windows-first.

🇮🇹 *Versione italiana:* [README.it.md](README.it.md)

**Hires Chess Trainer** is a desktop application for practising and improving at chess.
You can play against the computer or another human, **analyse** games with variations
and annotations, and **study** positions and mistakes through "learning bases" and
lessons (optionally assisted by the *BrainMaster* AI service).

## Screenshots

| Personal Stats — your record in a position | Study advisor — urgency by ECO | Notation panel — variation tree |
|:---:|:---:|:---:|
| [![Personal Stats panel: W/D/L and continuations for the position](docs/img/stats.png)](docs/img/stats.png) | [![Study advisor: opening urgency ranking by ECO](docs/img/advisor.png)](docs/img/advisor.png) | [![Notation panel with the full variation tree](docs/img/notation.png)](docs/img/notation.png) |

---

## Contents
➡️ **New here?** Start with [Getting started: step-by-step recipes](#getting-started-step-by-step-recipes).

1. [Getting started](#1-getting-started)
2. [The main menu](#2-the-main-menu)
3. [The modes](#3-the-modes)
4. [In-game controls](#4-in-game-controls)
5. [Analysing a game: variations, annotations, comments](#5-analysing-a-game)
6. [The Notation panel](#6-the-notation-panel)
7. [Saving and loading games](#7-saving-and-loading-games)
8. [Tools](#8-tools)
9. [Key concepts](#9-key-concepts)
10. [Files and folders](#10-files-and-folders)
11. [Technical appendix](#technical-appendix-learning-base-format)

---

## 1. Getting started

Launch the program with:

```
python chessMain.py
```

Or from **VS Code**: open the folder and press **F5** (the "Run Chess" launch config is included in `.vscode/launch.json` with the correct cwd).

For full functionality you'll want (configurable in **Setup**, in the main menu, see §8):
- a **UCI engine** (e.g. Stockfish) in the `engines/` folder — used for analysis and for playing against the computer;
- (optional) a **Polyglot opening book** (`.bin`) in the `books/` folder;
- (optional) the **BrainMaster** address and your student id, if you want to use the assisted lessons.

On startup the **main menu** appears; navigate with the **mouse** or the arrow keys and confirm with **Enter**.

> **Splash screen.** The first ~3-4 seconds of startup (TTS init, learning-base
> load, Polyglot book and Stockfish open) are covered by a window with
> `pic-chess.png` centred and *"Loading..."* at the bottom — no
> more silent console wait.

---

## Getting started: step-by-step recipes

*If this is your first time, start here: these are the most common tasks, step by step.*

### Recipe 0 — First-time setup (once)
1. **Setup → Engine**: select the UCI engine (e.g. `stockfish.exe`) from the
   `engines/` folder. Without an engine, analysis and playing against the computer won't work.
2. *(Optional)* **Opening book**: select a `.bin` opening book from `books/`.
3. *(Optional, for lessons)* fill in the **BrainMaster address**, then **Register (free)** once: email, first and last name, date and place of birth and a password. BrainMaster mails you a link to confirm the email (it works for 48 hours); then **Log in**. The computer keeps only its key and your email, never the password; **Log out** forgets them. The web page has the same, in Setup.

### Main recipe — *Improve from your games* (wizard)
*The fastest way to train on your own mistakes from your online games:
the wizard automates the steps that Recipes A/B do by hand.*
1. Main menu → **Improve from your games**.
2. Fill in:
   - **Chess.com user** and/or **Lichess user**: your handle on each site (they are usually
     different, hence one field each);
   - **Site**: *Chess.com*, *Lichess* or *Both*. Each account gets its own bases
     (`<user>_tactics`, `<user>_openings`), so the two never mix;
   - **Games**: *White*, *Black* or *Both* (filters the download by colour);
   - **Games (count)**: *Last 500 / 1000 / 2000 / All* (only the monthly archives needed are
     fetched, newest first — useful if you have thousands of games);
   - **Look for**: *Tactical mistakes*, *Opening mistakes* or *Both* (different parameter presets under the hood);
   - **Analysis**: *Quick / Balanced / Thorough* (engine time vs depth).
3. **Start** — a progress screen shows `N/M` while the engine analyses. At the end you get
   **Train tactics / openings** buttons that jump straight into *Solve positions* on the
   newly-created base.
4. Later sessions resume from Main menu → **Solve positions** by picking the base
   `<user>_tactics` or `<user>_openings` (persisted in `data/`).

> The wizard is **idempotent**: re-running it after playing more games adds only the new
> mistakes (deduped by zobrist position).

### Recipe A — Correcting your own mistakes (manual flow, as White or Black)
*Goal: review the positions where you went wrong in your own games.*
1. **Download your games** — Tools → Download Chess.com games:
   - *Save into*: a name, e.g. `my_white`;
   - *Player*: your Chess.com username;
   - *Games with the colour*: **White** for your White mistakes (use **Black** for Black ones);
   - **Download games**.
2. **Create an empty learning base** — Tools → Create learning base:
   - *Base name*: e.g. `white_errors`;
   - *Mistake from (centipawns lost)*: mistake threshold in centipawns (e.g. `80` ≈ 0.8 pawns worse than the best move);
   - *Moves analysed per game*, *Engine seconds per move*: how many moves to analyse and how much time to give the engine;
   - **Create the base**.
3. **Fill the base with your mistakes** — Tools → Update learning base:
   - *Player*: your username; *PGN file*: `my_white`; *Learning base*: `white_errors`;
   - **Update the base** (the engine analyses your moves and records the wrong positions).
4. **Review** — Main menu → Solve positions → *Learning base*: `white_errors` → **Play**.
   Those positions are served back to you: play the right move (**H** reveals the solution).
5. Repeat with **Games with the colour = Black** for your Black mistakes (in a separate base, e.g. `black_errors`).

### Recipe B — Studying an opening / creating "models"
*Goal: train an opening repertoire.*
- **Get the opening PGN**, in two ways:
  - (a) copy an existing `.pgn` file (with the opening lines) into the `pgn/` folder; **or**
  - (b) **build it yourself**: *Play between humans*, play the opening moves, add **variations**
    (play alternative moves with the mouse), optionally annotate (**A**) and comment (**T**),
    then **Save (S)** to a PGN file.
- **Train on the repertoire** — Main menu → Study openings → *Repertoire* (your PGN)
  → **Play**: the computer plays the stored lines and you must find the right move.
  *(The colour you play is auto-detected from the PGN content — see §3.6.)*
- **(Alternatively) turn it into a study base** — Tools → Create learning base (e.g. `opening_x`)
  → Tools → **Positions from a PGN file** (*PGN file* + *You play* your colour + *Learning base*) → then
  review it with **Solve positions**.

### Recipe C — Analysing a game with variations and annotations
1. Main menu → **Play between humans**.
2. Open a game (**O**) or play it; step through with **←/→**.
3. Try alternative moves **with the mouse** → they are added as variations.
4. Annotate the quality (**A**) and add comments (**T**).
5. See it all in the **Notation panel** (**V**); navigate with ←/→ and ↑/↓.
6. **Save (S)** or copy the PGN (**Shift+P**) to resume it later.

### Recipe D — Spaced-repetition lessons (BrainMaster)
*(Requires the BrainMaster address in Setup.)*
1. Create a learning base (Recipe A or B).
2. Tools → **Create a BrainMaster course** → *Learning base* → **Create** (registers the
   base as a course). *(Alternatively: Tools → PGN file as a BrainMaster lesson.)*
3. Main menu → **BrainMaster lessons** → choose the course → **Exercise**: the service decides
   which positions to serve you and when.

---

## 2. The main menu

<p align="center"><img src="docs/img/menu.png" alt="Main menu" width="720"></p>

The items are grouped: the play/practice modes first, then the tools that
analyse your own games, then utilities.

| Item | What it does |
|------|--------------|
| **Analysis board** | Two human players on the same board. Also the **analysis mode** (variations + annotations) and the *HQ* for position setup, save-as-tactic, and position statistics vs your reference DB (see §3.3). |
| **Play against computer** | Play a game against the engine. |
| **Solve positions** | Review the positions (mistakes) stored in a *learning base*. |
| **Study openings** | Practise on "model" games: you must find the best move yourself. |
| **Endgame training** | Solve endgame studies from a PGN (folder `endgames/`); judged by Syzygy TB (≤7 pieces) with Stockfish fallback. Mistakes logged into a dedicated learning base (see §3.8). |
| **BrainMaster lessons** | Lessons driven by the BrainMaster service *(shown only if the BrainMaster address is set in Setup)*. |
| **Improve from your games** | Guided wizard: download your Chess.com and/or Lichess games → find mistakes (tactics/openings) → jump straight into local practice. The fastest way to train on your own mistakes (see §3.1). |
| **What to study next** | Analyses one of your PGN files (Chess.com / lichess download) and proposes a "study urgency" ranking by ECO code. Click a row → focused engine analysis of that single opening + focused practice (see §3.7). |
| **Tools** | The single steps: download games, create and fill learning bases, positions from a book, BrainMaster courses (see §8). |
| **Setup** | Engine, opening book, BrainMaster, Lichess token, session and voice settings (see §8). |
| **Quit** | Exit the program (also with **`Q`** or by closing the window). |

---

## 3. The modes

### 3.1 Improve from your games (wizard)

<p align="center"><img src="docs/img/improve.png" alt="Improve from your games wizard" width="720"></p>

> **Guided path.** From minimal input (your handle + a few selectors) the wizard does
> everything: downloads games, creates/updates learning bases, analyses them with
> auto-chosen presets, and drops you straight into local practice.
> Re-runs are cheap: each base remembers the date of the last game it analysed and
> only reads what you have played since.

Parameters:
- **Chess.com user** / **Lichess user** — your handle on each site.
- **Site** — *Chess.com*, *Lichess* or *Both*. With *Both*, the two accounts are processed
  one after the other into **separate bases** (`hires_openings`, `gaelazzo_openings`, …):
  handles differ per site, and keeping the bases apart lets an account you have already
  analysed carry on from where it was. Leave a handle empty and that site is skipped.
- **Games** — *White* / *Black* / *Both* (filters the download).
- **Games (count)** — *Last 500 / 1000 / 2000 / All*. Only the monthly archives needed are
  fetched, newest first; designed for players with tens of thousands of games (e.g. bullet/blitz)
  who don't want to revisit ancient mistakes.
- **Look for** — *Tactical mistakes*, *Opening mistakes* or *Both*. These are **two distinct analyses** with
  different parameters under the hood: tactics scans the whole game with a high blunder
  threshold (only real blunders); openings looks at the first moves with `useBook=True`,
  so book moves are never flagged and you find the deviations that worsen the evaluation.
  Picking *Both* runs the engine **twice** over the same games (one pass each).
- **Analysis** — *Quick / Balanced / Thorough*: presets for the engine time per move, the
  mistake threshold and the moves analysed, tuned for tactics and for openings.

You see an `N/M` screen while the engine analyses. After an **incremental** download
it analyses **only the new games** (already-analysed ones are skipped, no double
counting), so the counter reflects just the new ones. You can **interrupt with `ESC`**:
it finishes the current game, saves and stops without losing the work already done
(the same applies to *What to study next*, §3.7).

When the analysis ends you get **Train tactics / openings** buttons that drop you into
*Solve positions* on the `<user>_tactics` or `<user>_openings` base (see §3.4). The bases
persist in `data/`; later sessions resume directly from *Solve positions* by picking the base.

### 3.2 Play against computer
Set the parameters and press **Play**:
- **You play**: White / Black / Random (which side you take);
- **Engine strength (ELO)**: 1350–2850, shown next to the slider;
- **Full strength (no ELO limit)**: if on, the engine plays at full strength, ignoring the ELO setting.
- **Engine follows the repertoire** *(optional)*: pick a repertoire from the `openings/` folder
  (or *None = engine only*). On the computer's turn it then follows that book,
  playing one of the prepared replies **at random** (transpositions are
  recognised), with an **occasional deviation** (~1 in 6 it plays the engine, to
  stay unpredictable); once the book runs out it continues **as the engine** at
  the chosen strength. This lets you train your opening inside a real game.

Move with the mouse; the computer replies automatically.

### 3.3 Play between humans (analysis)
Two humans move in turn on the same board. Since **there is no engine replying**,
this is the right mode to **analyse** *and* to **manually build positions**
(see the two sub-modes below): you can take moves back, try alternative moves
(variations), annotate and comment them (see §5 and §6).

> **Unsaved changes.** If you close the window or go back to the menu (`Q` / Menu
> button) while the PGN has unsaved edits, the app asks for confirmation before
> discarding them.

#### Repertoire gaps (key **X**)

While editing a repertoire PGN in analysis, **X** jumps to the **next "gap"**: a
**strong** opponent reply (played by masters above a threshold) that occurs in
**your own games** (the *reference DB*, see §3.3 *Personal Stats*) but for which
the repertoire has **no answer** — transpositions excluded. The board moves onto
the node to fix and a one-line banner describes the gap; press **X** again for the
next one, **Shift+X** to rescan after adding lines, **Esc** to close the banner.
Needs a *reference DB* set (Setup) and the Lichess token (same as key **G**). Only
from move 1 on: the opponent's choice of opening is not a "gap".

#### Watch a live board on screen (key **W**)

Mirror a game shown **elsewhere on your screen** (a browser tab, a video, a
puzzle trainer) onto the analysis board: the program reads the other board with
computer vision and replays every move it sees into the current game, so you get
your engine, book, stats and variations on a position you are only *watching*.

- **W** starts (and stops) the watch. It first tries to recognise the board with
  the saved theme profile (`profiles/watch_last.pkl`) at the **current**
  position — any point in the game, not just the start; if that read is not
  sane it calibrates a new profile from the **start position**.
- **Shift+W** forces a fresh calibration — use it when the board theme changed.
- Stopping the watch saves back what it learned (the highlighted-square look),
  so the next start locks on faster.
- The app's own window is excluded from the screen grab, so the watch can never
  mirror itself. Analysis mode only; needs **numpy + Pillow**
  (`pip install numpy Pillow`).

**Jumps and flipped boards.** Forward tracking (a game progressing move by move)
is the solid path; when the watched board changes discontinuously — you scrub a
review, tune in mid game, or a **puzzle/quiz series moves to the next position** —
the watch re-seeds onto the new position and **re-decides the board orientation**,
since puzzle streams flip the board whenever the side to solve for changes. Only
a legal position with a better read wins, so a misread never seeds the game.

#### Sub-mode: Position setup (key **U** or the ✏️ *Edit position* button)

<p align="center"><img src="docs/img/setup.png" alt="Position setup editor" width="720"></p>

> Modal visual position editor. Build from scratch, edit the current position,
> or paste a FEN from the clipboard. Handy for adding endgame studies to your
> practice PGNs, or reproducing a position seen in a book / online diagram.

- **Piece palette** under the board: 6 white + 6 black + *Erase*. Click a cell
  to "arm" it (highlighted in yellow); click a board square to place the piece.
  **Right click** on a board square = clear.
- **Buttons**: *STM* (toggle White/Black to move), *Clear* (empty board),
  *Initial* (standard starting position), *Paste FEN* (reads the clipboard and
  applies), *Apply*, *Cancel*. **Enter** = Apply, **Esc** = Cancel.
- **Validation on Apply**: exactly 1 king per side, no pawns on rank 1/8, FEN
  must parse, opponent's king NOT in check while it's your turn (otherwise
  illegal position). Errors shown in red, you stay in the editor.
- **Castling rights**, **en passant** and **halfmove clock** are reset by
  default (study positions usually start "clean"). For manual tuning, edit the
  FEN in the saved PGN.
- Once applied, the new position is the starting state of `gs`. Save with the
  usual **S** key — see §7 for the dialog and target folder.

#### Sub-mode: Save as tactic to learning base (key **K** or the 🧩 *Save as tactic* button)
> Workflow for manually building tactical problems with the correct move
> recorded. You are the "judge": no engine, no Update learning base — handy
> when you have a book / diagram in hand.

Flow:
1. (Optional) use **U** to build or paste the problem position.
2. **Play the correct move** on the board (source-square click + destination
   click, like any move).
3. Press **K**: a menu opens showing the FEN of the position and the correct
   move in SAN (e.g. *"Nxf3 (g1f3)"*).
4. Pick the target base:
   - **Choose base file** → file selector over the existing `base_*.json`, or
   - **Or new base** → text input to create one on the fly (defaults tuned
     for tactics: `movesToAnalyze=16`, `blunderValue=80`, `useBook=False`).
5. *Save* → position + move stored as a `LearnPosition` (zobrist, FEN, `ok` =
   the move you played in UCI, `severity=100`). Immediately drillable from
   *Solve positions* by picking that base.

If you press **K** without having played a move yet, you'll see *"Play the
correct move first"* and nothing is saved.

#### Sub-mode: Personal Stats — position statistics vs your reference DB (key **Y** or the 📊 *Statistics* button)

<p align="center"><img src="docs/img/stats.png" alt="Personal Stats panel" width="720"></p>
> **"How did I play this position the times I had it?"** — the most powerful
> feature of analysis mode. Counts how many times the current position
> occurs in a reference PGN (your Chess.com/lichess games, or any PGN book),
> with the final result and statistics for each continuation played.

Setup: **Setup → "Games compared (PGN)"** opens a file
selector for the PGN (can live in `pgn/`, `endgames/`, anywhere). The full
path is stored in `config.reference_db`.

Toggle the **Personal Stats** panel with **Y** (or the 📊 *Statistics* button): like the
book / engine / PGN panels it stays on and **updates live for the current
position** as you navigate. The board stays visible. The panel shows, in aligned
monospace columns:
- **Found N times** — how many times the same position (zobrist hash) occurs
  in the DB.
- **W X% D X% L X%** — from White's POV (classic DB convention).
- a **move / count / W-D-L** table of the continuations played from here,
  sorted by descending frequency.

Real example on a 12k-game DB: from the starting position the program tells
you you've played 1.e4 in 9714 games and won 4365 vs lost 4970 —
*information that changes how you study your openings*. Works on any position:
a middlegame with an unusual piece placement, an endgame after a specific
continuation, etc.

**Indexing and disk cache.** For constant-time queries the program builds an
index `zobrist → [(result, next_uci)]` over the mainline of every game in
the DB. The index is serialised to disk next to the PGN as `<pgn>.idx`
(binary pickle, ~20 MB for 12k games) and automatically reloaded on startup
during the splash screen:
- **First start after picking the DB**: build from PGN, ~10-15s for 40k
  games. Writes the `.idx`. Splash shows "Indexing N games..." updated
  every 50 games.
- **Subsequent starts**: load the `.idx` from disk, ~1-3s.
- **PGN changes** (incremental download, manual edit): `mtime`/`size` no
  longer match → automatic rebuild on next start.

The `.idx` files are already in `.gitignore` — they stay local, never reach
the repo.

### 3.4 Solve positions

<p align="center"><img src="docs/img/solve.png" alt="Solve positions" width="720"></p>

> **One position, one move.** You're given a position and must play the right move.
> Good for reviewing *anything* (mistakes, tactics, endgames…).

Review the positions stored in a *learning base* (typically your own mistakes).
Parameters:
- **Learning base**: pick the learning base;
- **Opening**: *all*, or one of the openings of the base, by family with how many positions each has
  (e.g. *Caro-Kann Defense · B10-B18 (86)*); a family of more codes opens its codes, to take them all
  or one of them;
- **Start**:
  - *At the position* (default) — skips the lead-in move sequence and drops you straight onto the
    mistake-position to solve;
  - *Replay the moves before it* — the program **replays the original game's move sequence** up to the
    position, so you "step into" the context before answering (especially useful for
    openings).
- **Moves shown after the answer**: number of **continuation** moves the program plays *after* you
  answer correctly, to show how the game should proceed with correct play. `0` = no
  continuation.
- **Order**:
  - *Random* (default) — plain `random.shuffle`, positions come up in random order. Default
    because on real bases (especially openings) priority tends to saturate the session on a
    few positions with very high `wrong` (e.g. the first moves of an opening repeated dozens
    of times across your games).
  - *Priority* — sorts by priority `(times you got the position wrong, severity)`: the most
    recurring and most severe come first. "Drill" mode — useful when you want to force the
    closure of the worst positions, accepting that the session focuses on them.

A position is shown: **play the move you think is correct**. The program tells you
whether it's right; press **H** to reveal the solution.

> **Review session.** *Solve positions* keeps a "live" session with at most
> `maxErrorsToConsider` active positions (default 10, configurable in **Setup**). A position
> enters when proposed; it leaves **immediately** if you solve it on the first try, otherwise
> after `correctsToSolve` consecutive correct answers (default 3, configurable in Setup) once
> you've missed it. Fully learned positions (`serie ≥ correctsToLearn` over the whole history,
> not just the current session; default 5, configurable in Setup) are **retired from the base**
> and no longer proposed — until you get one wrong again (e.g. replaying it in *Study openings*),
> which **revives** it for local review. The two thresholds are **distinct and independent**:
> `correctsToSolve` governs only the current session, `correctsToLearn` governs retirement from
> the base.
>
> **When does the session end?** Think of it as a rolling batch: each round the program either
> draws a **fresh** position from the base or re-asks one of your **outstanding mistakes**, the
> mix controlled by `maxErrorsToConsider`. The base is drawn down position by position, and
> positions you keep missing stay in the batch until cleared. The session **ends by itself**
> once **every** (non-excluded, ECO-filtered) position in the base has been drawn **and** every
> missed one has been cleared — or as soon as you press **Q**. So, unlike *Study openings*
> (which loops forever on a random pick), *Solve positions* has a **definite end**: finish it
> and you've reviewed the whole base.

### 3.5 BrainMaster lessons
Same idea, but the positions and review order are suggested by the **BrainMaster**
service (spaced repetition). Choose the **course** and press **Exercise**.
*(Visible only if the BrainMaster address is set in Setup.)*

### 3.6 Study openings

<p align="center"><img src="docs/img/openings.png" alt="Study openings" width="720"></p>

> **A whole line.** You play the entire sequence from your side (your moves are fixed),
> while the computer may reply with **different variations** among the stored ones.
> Typical for **drilling openings** / a repertoire.

You load a PGN file of "model" lines. The computer plays one of the stored lines and
**you must find the best move** at each turn.
- **Repertoire**: the file with the model lines;
- (The colour you play is **auto-detected from the PGN content**: the program
  counts ALL variations in the file and picks by **majority** — `(N... ...)`
  variations = Black alternatives (you play White), `(N. ...)` variations =
  White alternatives (you play Black). Exact tie or no variations → default
  White. A single anomalous variation no longer flips the verdict like the old
  first-match heuristic did.)
- **Start**: *At a random point of the line* (default) skips the moves before it, *From the
  first move* makes you play the whole line.
- **Moves shown after the line**: the number of continuation moves shown after a correct answer.
- **Hint** (key **H** or the 💡 *Hint* button): shows the next expected move from the
  mainline in SAN (e.g. *"Hint: Nf3"*) for 2 seconds. Available only on your turn.

> **Uniform depth-of-start** (with *Start = At a random point of the line*): each round the program
> pre-scans the mainline counting the user's turns `N`, picks a uniform index
> `k` in `[1, N]`, and drops you at the `k`-th user move. Over time you drill
> every move of the repertoire in equal proportions (previously, with a 1/3
> break-probability per user turn, the distribution was geometric: ~33% on the
> 1st move, ~0.2% on the 16th).

> **Random selection, endless session.** Each round the line is picked **at
> random** (uniformly) from the games in the PGN, and the starting position is
> picked at random within it (see above). The mode keeps **no memory** of what
> you already know: positions you've mastered can come up again, and the session
> **never ends on its own** — press **Q** (or the 🏠 *Back to menu* button) when you're
> done. This is by design: it's free practice, not a finite drill. (If you want a
> finite, mistake-driven drill that *does* track progress and stops, use *Solve
> positions* on the `openings_<filename>` base instead — see *Mistake
> persistence* below.)

**Mistake persistence.** Just like *Endgame training*, every mistake during a
Study openings session is logged into a dedicated learning base
`openings_<filename>` in `data/`. Drillable from *Solve positions* (the base
appears in the dropdown). Correct moves on already-tracked positions update
the stats (for spaced repetition: `correctsToSolve` consecutive corrects →
session exit; `serie ≥ correctsToLearn` → retired from the base, revived if you fail it again). Concrete
example: you drill C42 Russian on `C42Russian.pgn`, mess up on 7 positions →
the base `openings_C42Russian` keeps proposing them in Solve positions until
you've closed them all.

### 3.7 What should I study next? (Study advisor)

<p align="center"><img src="docs/img/advisor.png" alt="Study advisor ranking by ECO" width="720"></p>
> **Which opening should I study next?** The advisor reads only the headers of
> one of your PGN files (Chess.com/lichess download) and produces an urgency
> ranking by ECO code. No engine involved — instant even on files with
> thousands of games.

Parameters:
- **User(s)** — your username (as it appears in `[White]`/`[Black]` of the PGN).
  You can enter **several nicks separated by `,` or `;`** (e.g. your lichess and
  Chess.com handles, with a single merged PGN); games under any of them are
  aggregated. The match is **case-insensitive** — like the usernames on those sites.
- **Colour** — *Both* / *White* / *Black*: filter games by the colour you played.
- **Games** — the file to reason on (typically the Chess.com or lichess
  download; the same file can hold games from both sources — see §8).
- **Analyze** → tabular ranking screen.

For each ECO the table shows `Games | W | D | L | Win% | Deficit`, sorted by
**Deficit** descending. The *deficit* is
`max(0, 0.5×N − (W + 0.5×D))` = "points lost below the 50% break-even". Openings
with win-rate ≥ 50% have zero deficit (whatever the volume): they are not
problems to study, even if you have played them thousands of times.

Row colour code:
- **Red/salmon** — win-rate < 45% (under-performing, needs attention);
- **Green** — win-rate > 55% (doing well);
- **White** — neutral zone (45–55%).

A **yellow bar** on row #1 marks the top-priority opening.

**Click a row** → the advisor runs the engine on the games with that ECO only,
builds/updates a focused base `<user>_<ECO>` (or `<nick1-nick2>_<ECO>` for several
nicks; preset openings/Balanced,
`useBook=True`), and drops you straight into *Solve positions* on that base.
The focused bases persist, so later sessions resume directly from *Solve
positions*.

### 3.8 Endgame training

<p align="center"><img src="docs/img/endgame.png" alt="Endgame training" width="720"></p>

> **Solve endgames under tablebase judgment.** You load a PGN of endgame
> studies (folder `endgames/`); the program picks a random game from it and
> uses the game's starting position as the endgame to solve. The PGN's
> mainline is ignored: the judge is the **Syzygy TB** (for positions ≤7 pieces)
> with **Stockfish** as fallback.

**TB setup.** Set the Syzygy tablebase path once in `config.json` under
`engine_options.SyzygyPath` (semicolon-separated paths on Windows,
e.g. `"D:/.../345;D:/.../6"`). Verify integrity with `python verify_syzygy.py`
and that Stockfish actually sees the tables with
`python verify_stockfish_tb.py`.

Parameters:
- **Endings** — a `.pgn` file from the `endgames/` folder (each
  game with a `[FEN "..."]` header is one endgame study).

Gameplay loop:
- You start as the side to move at the starting position. Draw without
  replacement within the session; when you've seen all positions, the cycle
  restarts.
- **Strict judging** of your moves, in order:
  1. Stalemate / insufficient material forced by you while you were winning → mistake.
  2. Checkmate delivered by you → OK (best outcome).
  3. Clean WDL drop (sacrifice, wrong promotion, etc.) → mistake.
  4. **DTZ optimality**: with `clean WDL = +2`, the post-move DTZ (our POV)
     must equal the **minimum achievable** among legal moves preserving
     `WDL ≥ +2` — i.e. you must play *one of* the TB-optimal moves, not just
     any "+2-preserving move that progresses". Correctly tolerates *near-zeroing*
     cases where the optimal has `dtz_a == dtz_b` (e.g. KQ vs KP at the last
     ply, forced mate via the black pawn's compulsory promotion); error
     message: *"not optimal: DTZ X→Y (optimal reachable = Z)"*.
  5. Out of TB range: Stockfish eval comparison; drop > 100 cp → mistake.
- **Mistake** → the move is NOT applied, "Wrong move: \<reason\>" flashes for
  2.5s, you retry from the same position.
- The opponent plays **TB-optimal** when in range (maximizes DTZ when losing,
  minimizes when winning), otherwise Stockfish.
- Key **H** (or the 💡 *Hint* button) → shows the TB-optimal move in SAN.

**Mistake persistence.** Every mistake is logged to a dedicated learning
base `endgames_<filename>` in `data/`. You can review it from *Solve positions*
(the base appears in the dropdown). Correct moves on already-tracked positions
still update stats (for spaced repetition).

---

## 4. In-game controls

During a game (Play against computer / between humans) the following controls apply.
Press **H** (or the ❓ button), or **hold the right mouse button**, to see the help: it
covers the window and lists every command in groups (moving through the game, game and
files, editing the game, panels, study), each with its icon, its key and what it does —
the commands that are off right now (analysis only, while playing the computer) in grey.
**H**, **Esc** or a click take you back to the board as it was. Under the engine a hint
line says what the icon under the pointer does, at once, or how to open the help.

**Icon toolbars.** Everything below is also one click away. The **top bar** has the
tools on the left — open/save, copy FEN/PGN, analysis & engine toggles, the side
panels (opening book, PGN moves, Personal Stats), the **plans** / **ideas** / Lichess
**database** lookups (analysis), flip and help — and on the right
the **position-editing group** (edit position, save-as-tactic, truncate, delete
variation) plus 🏠 **Back to menu**. The **bottom bar, under the board**, has move
navigation — **⏮ first / ◀ previous / ▶ next / ⏭ last** — the 🔀 **Twins** button
(jump between transpositions) and the move actions (annotate / comment / promote). Buttons that don't apply right now are greyed out;
hover any button for a tooltip with its name and shortcut (and the hint line under the engine says it at once). Each button simply fires
its keyboard shortcut, so the keys below keep working in parallel.

| Key | Action |
|-----|--------|
| **mouse click** | Click the source square then the destination square to move |
| **right mouse button** (held) | Show the help (all the commands and keys) |
| **←** / **→** | Previous / next move (if several variations exist, pick from a menu) |
| **Home** / **End** | First / last move (last follows the main line) |
| **Shift+F** | Copy the current position (FEN) to the clipboard |
| **Shift+P** | Copy the whole game (PGN, with variations and annotations) to the clipboard |
| **S** | Save the game |
| **L** | Lock side / board orientation (stops the auto-flip to the side to move) |
| **F** | Flip the board |
| **R** | Reset (new game) |
| **E** | Analysis engine ON/OFF (shows the evaluation) |
| **B** | Show/hide the opening book |
| **M** | Show/hide the **PGN moves** panel (the continuation of the current line, in SAN) |
| **C** | **Coach**: commentary on the move that reached the current position (needs an engine) |
| **Q** | Back to the main menu (asks for confirmation if the PGN has unsaved edits) |

**Only in "Play between humans" (analysis):**

| Key | Action |
|-----|--------|
| **O** | Open / load a game (starts from the first move; step through with →) |
| **A** | Annotate the last move with a glyph (`!`, `?`, `!!`, `??`, `!?`, `?!`, `±`, …) |
| **T** | Add a **multi-line** text comment to the last move (Enter = new line, Ctrl+Enter = save) |
| **V** | Open the **Notation** panel (whole game + variations) |
| **P** | **Promote** the current variation to the main line at its branch point. If the branch is on the main line, the variation becomes the main line; if you are nested in a sub-variation it is promoted within the enclosing line — press **P** again to promote up another level. Non-destructive (only reorders variations). |
| **U** | **Position setup**: modal visual editor (see §3.3) |
| **K** | **Save as tactic**: current position + last move played → learning base (see §3.3) |
| **Y** | Toggle the **Personal Stats** panel: W/D/L + continuations for the current position, from your own games (see §3.3) |
| **G** | Analyze typical **plans** from the Lichess *masters* database (runs in the background; a popup lists the numbered plans with scores — press **1–9** to draw a variation's moves as arrows on the board, **0** to clear). When masters data is too thin for a clear plan, it still lists the **masters moves with their frequency** (like key **D**) |
| **I** | Edit the **opening ideas** dossier for the current pawn structure (G pre-fills it from the masters report) |
| **D** | **Lichess database** stats for the current position (all players, not masters — a plain W/D/L query) |
| **N** | Go to the **next transposition** ("twin") of the current position; the *Twins* button lights up when the position occurs elsewhere in the game |
| **J** / **Shift+J** | Go to the **original** occurrence of a transposed position / find a position by **FEN** (pasted from the clipboard) |
| **X** / **Shift+X** | Go to the **next repertoire gap** (see §3.3) / rescan after adding lines |
| **W** / **Shift+W** | **Watch** a live board shown elsewhere on screen and replay its moves here (press again to stop) / force a fresh calibration of the board theme (see §3.3) |
| **Del** | **Truncate**: delete the moves after the current position |
| **Backspace** | Delete the whole **variation** you are in (back to its branch point) |

> **Analysis side panels & layout.** In analysis you toggle three info panels
> independently: **B** opening book, **M** *PGN moves* (the continuation of the
> current line in SAN, shown under the move list), **Y** *Personal Stats* (your
> reference-DB record for this position). **In analysis they all start ON**
> (together with the engine, **E**, if one is configured) — analysis is where you
> want the information up front; each still toggles off with its usual key.
> *Play against computer* still starts with everything off. The move list itself
> shows **one move per row** and auto-scrolls so the latest move stays visible.

> **Side panels with keyboard navigation.** When you navigate through the
> moves of a loaded game and there are variations, or when you annotate a
> move with a NAG glyph, a **side panel appears on the right of the board**
> (no more full-screen menu hiding it). Navigate with **↑/↓** (and
> **Home/End**), confirm with **Enter** or **→** (the natural "go forward"
> key), cancel with **Esc** (at a variation branch, **←** cancels too — the
> natural "go back / don't advance" key). Mouse click and hover still work in parallel —
> hover overrides the keyboard selection only when the mouse actually moves,
> so `↓↓↓ Enter` is always reliable.

> In the study modes (Solve positions / BrainMaster / Study openings / Endgame
> training) the controls are similar but solution-oriented: **Q** quit, **C/G**
> copy, **E/B/D** panels, **+** show a few more moves (hint), **H** reveal the
> solution / the correct move (in Study openings = next move from the mainline;
> in Endgame training = TB-optimal move).

> **Interrupting the TTS comment read-aloud.** When the program is reading a
> move's comment aloud, **any key press or mouse click stops the speech** and
> the action is processed immediately. No more "dead time" waiting for the TTS
> to finish.

> **End of game.** On checkmate / stalemate the result message stays on screen and the
> view **does not auto-close**: you can still **save (S)**, **take back the last move (←)**,
> **reset (R)** or quit (**Q**) whenever you want.

> **What am I training?** During a *Solve positions*, *Study openings* or
> *BrainMaster lessons* session, a label in **cyan** at the top of the move log
> shows the current context — `Training: <base_name>`, `Opening: <file> (White/Black)`,
> or `BrainMaster: <id_course>`. The same information appears in the **window
> caption** (`Hires Chess Trainer -- Training: ...`).

---

## 5. Analysing a game

In **Play between humans** you can build and annotate the analysis of a game.

**Adding variations.** Move to a position (with ←/→), then **play a different move with
the mouse** than the one already there: it is automatically added as a **variation** from
that point. Existing moves are followed with **→** (if there are several continuations a
selection menu appears).

**Annotating move quality (key `A`).** Opens a menu of standard glyphs; the chosen one is
shown next to the move in the list (e.g. `2. Nf3!`). A move has a **single** assessment:
choosing another one replaces the previous; *(remove all)* clears it. Available glyphs:

| Glyph | Meaning | Glyph | Meaning |
|-------|---------|-------|---------|
| `!` | good move | `=` | equal position |
| `?` | mistake | `∞` | unclear |
| `!!` | excellent move | `⩲` / `⩱` | White / Black slightly better |
| `??` | blunder | `±` / `∓` | White / Black better |
| `!?` | interesting | `+−` / `−+` | White / Black winning |
| `?!` | dubious | `□` | only move |

**Commenting a move (key `T`).** Opens a **multi-line** editor: type the comment
(**Enter** = new line), then commit with **Ctrl+Enter** (or the **Save** button), cancel
with **Esc**. The comment appears in the move list (in yellow) and in the Notation panel;
the line breaks are preserved in the PGN.

**Persistence.** Glyphs and comments are stored in the PGN: with **S** (save) or **Shift+P**
(copy PGN) they stay in the game and are restored when you reopen it, even in other chess
programs.

**Opening plans from the masters (key `G`).** From any opening position, a background query
to the Lichess *masters* explorer mines the **typical plans** for each side — groups of moves
that recur together — and shows them in a popup: the side-to-move's numbered plans with a
score, and for each one the opponent's typical reply with its W/D/L. Press **1–9** to draw a
plan's moves as **arrows on the board** (white for White's moves, black for Black's), **0** to
clear. The result is also saved to the structure's **ideas** dossier (edit it with **I**).

<p align="center">
  <img src="docs/img/plan_arrows.png" alt="A plan's moves shown as arrows on the board (white = White's moves, black = Black's)" width="700"><br>
  <img src="docs/img/plans.png" alt="Masters-plans popup: numbered plans with scores and the opponent's typical replies" width="700">
</p>

**Lichess database stats (key `D`).** A straight query — no plan analysis — to the full Lichess
games database (all players): the move distribution for the current position with W/D/L. Useful
to see what you'll actually face at amateur level (complements the engine and your books).

<p align="center"><img src="docs/img/database.png" alt="Lichess database stats for the current position" width="700"></p>

**Transposition awareness.** While analysing an opening with variations, the same position is
often reached by different move orders. The app detects this by exact position:
- when a move **transposes** into a position already in the game, a banner warns you and points
  to where it first occurs;
- from a **duplicate** position the board won't let you add new moves (so the analysis isn't
  duplicated) — press **J** to jump to the original and continue there;
- the **Twins** button (bottom bar) lights up whenever the current position occurs elsewhere;
  click it (or press **N**) to cycle through the twins. **Shift+J** finds any position by a FEN
  pasted from the clipboard.

---

## 6. The Notation panel

<p align="center"><img src="docs/img/notation.png" alt="Notation panel with the variation tree" width="720"></p>

Press **`V`** (in Play between humans) to open a panel **alongside the board** showing the
**whole game**: main line and **tree-indented variations**, with glyphs and comments. The
board stays visible on the left and **updates live** to follow the selected move in the
panel (no more corner mini-board — the real board acts as the preview).

| Control | Action |
|---------|--------|
| **←** / **→** | Previous / next move |
| **↑** / **↓** | Previous / next line (move between main line and variations) |
| **wheel**, **PgUp/PgDn**, **Home/End** | Scroll the view |
| **click on a move** | Jump to that position (closes the panel) |
| **V** / **Esc** | Close the panel |

On closing, the main board stays on the selected move. While the panel is open the board
is not clickable for piece moves: you navigate from the panel.

---

## 7. Saving and loading games

- **Save** (key **S**): open the Save menu, choose/create the PGN file and the game
  metadata (White, Black, Event, Site), then **Save**.
  - **Result** is now a selector with the 4 standard PGN values only: `*` (in
    progress / unknown), `1-0` (White wins), `0-1` (Black wins), `1/2-1/2`
    (draw). No more free text that confused downstream PGN parsers.
  - **Target folder**: the PGN selector opens in `pgn/`, but if you navigate to
    another folder (e.g. `endgames/` to save a study you just built via the
    position setup editor) and pick a file there, **the save respects the
    chosen folder** instead of always writing into `pgn/`.
  - **Replace or append?** When the game was *loaded* from a PGN, a **Save as:**
    selector appears with *Replace loaded game #N* (the default — the usual case
    is adding variations to the game you just opened) and *New game (append)*.
    Saving into a **different** file is always an append: the loaded index means
    nothing in the destination.
- **Open / Load** (key **O**, only in Play between humans): pick the PGN file and the game from
  the list. Games are listed **20 per page** as an aligned table (number, White,
  Black, move count, result); the `|<  <<  >>  >|` buttons page through them.
  The game is loaded **from the start**, so you can step through it with **→**
  and explore its variations. **Cancel** leaves the current game untouched.

> **The metadata follows the game.** Loading a game adopts *its* White / Black /
> Event / Site / Result into the Save dialog, so re-saving it does not overwrite
> its headers with those of the previously saved game. Its **Date** and **Round**
> are preserved too: adding comments or variations is still the same game, not
> one played today. Starting a **new** game restores today's date, and setting up
> a position from scratch (**U**) clears the loaded game's players and result as
> well — the new position has nothing to do with the game that was open.

---

## 8. Tools

<p align="center"><img src="docs/img/tools.png" alt="Tools menu" width="720"></p>

The single steps, in groups: games from the internet, learning bases, books, BrainMaster. To train on
your own Chess.com or Lichess games, *Improve from your games* in the main menu does it all in one go.

| Tool | Purpose |
|------|---------|
| **Download Chess.com games** | Download a player's games from Chess.com into a PGN file (give the PGN file to save into, the *Player*, the colour). **Incremental**: if the file already exists, only **new** games are appended (dedup by URL `[Link]` or a composite header signature); monthly archives older than the latest Chess.com game already in the file are skipped. Games from other sources already in the file (e.g. lichess merged by hand) **are left untouched**. |
| **Download Lichess games** | Same logic for lichess games (API `/api/games/user/{user}`, `since` parameter for the incremental). The **same PGN file can hold games from both sources** (Chess.com + lichess): dedup by URL signature, append-only. |
| **Create learning base** | Create a new, empty learning base: its name, the moves analysed per game, the mistake threshold (centipawns lost), the engine seconds per move, and whether opening book moves are never mistakes. |
| **Update learning base** | Analyse a *player*'s games in **any** PGN and **record the mistakes** into the chosen base. For your Chess.com / Lichess games prefer *Improve from your games* (it downloads them and takes you to practice); this one is for what that cannot reach: over-the-board games, an imported PGN, an opponent's games, a base with your own parameters. **Incremental**: the base stores, per player name, the date of the last game analysed, and only the games after it are read — if there is nothing new it says so and stops. **Progress bar** N/M counts the games actually to analyse, not the size of the file. |
| **Review learned positions again** | Bring every "Learned" position in the chosen base back into local review: clears the `skip` flag and resets `serie`, **keeping all attempt history**. Non-destructive and local only (BrainMaster keeps its own scheduling). Reports how many positions were revived. |
| **Positions from a PGN file** | Turn a PGN into a set of **positions** inside a learning base. |
| **PGN file as a BrainMaster lesson** | Same, but as a **lesson** (for review / BrainMaster). |
| **Create a BrainMaster course** | Register a learning base as a BrainMaster **course** *(if the BrainMaster address is set in Setup)*. |
| **Positions from a book** | Study a **chess book you own**. Scan its pages, or photograph them with your phone (turned, in perspective, the page bending toward the spine are fine: the diagrams are straightened), and put the files (JPG, PNG or a scanned PDF) in the book's folder, `book_scans/<book name>` (*Open the book's folder* creates and opens it). On Windows, with a scanner, *Scan pages* scans them straight into that folder, one page after the other, through Windows' own scanning windows. Then *Read the pages* shows one diagram at a time, next to its picture and caption. You check the position (yellow: squares read with little margin; orange: pieces the book has not shown yet) and the side to move, which the engine guesses. The engine proposes the move, or you play the book's. The position goes into the learning base named as the book, for *Solve positions*. You set up the first diagram of a book yourself; from it the trainer learns how that book prints the pieces, and the next ones need few corrections or none. You can add pages later: reading goes on from where it stopped. Everything runs locally. |

### Setup

**Setup** is in the main menu. Its settings are saved in `config.json`, in groups:
- **BrainMaster**: the BrainMaster address and your student id;
- **Lichess**: the Lichess token (never shown: the field says *(saved)*; what you type replaces it, an empty field keeps it);
- **Engine and opening book**: the UCI engine and the Polyglot book;
- **Solve positions**: *Positions under review at once* (default 10), *Right answers in a row to clear a mistake* (to leave the session, default 3), *Right answers in a row to learn a position* (it is retired from the base until you get it wrong again, default 5);
- **Voice**: the speaking speed of the move comments (90–280 words a minute);
- **Opening plans**: the parameters of the plans from the Lichess masters' games;
- **Statistics of a position**: *Games compared (PGN)*, the PGN used for the position statistics (see §3.3).

Each slider shows its value next to its name.

**TTS configuration via `config.json` (advanced)**: in addition to the slider in
Setup, you can force a specific voice with `"tts_voice": "<substring>"` (e.g.
`"zira"`, `"david"`, `"english"` — case-insensitive match against SAPI5
`voice.name` or `voice.id`). Leave empty for auto-detect (looks for `english` /
`en-` / `zira` / `david` / `mark` / `hazel` in the name). On startup the program
prints the available voices to the console — handy for copying the right
substring.

> **Last menu selections persist.** Everything you pick in the menus (the base
> in *Solve positions*, the PGN file, the *Player*, the engine strength, *Start*, *Order*,
> the moves shown after the answer, etc.) is saved in `config.user_prefs` and
> reloaded on restart. Open *Solve positions* again and you'll find the last
> base you used, instead of the hardcoded "openings".

---

## 9. Key concepts

- **Learning base** — a store of positions to study, with the statistics of your attempts.
  See the technical appendix for the format. It typically holds your mistakes (created via
  *Update learning base*) or positions extracted from games (*Positions from a PGN file*).
- **BrainMaster** — an external (AI) service that proposes positions to review with spaced
  repetition; requires the BrainMaster address and a student id (Setup).
- **ECO** — the standard code identifying an opening (e.g. `C42`); used for filtering.
- **ELO** — a measure of playing strength; for the computer it is set in *Play against computer*.
- **FEN / PGN** — standard notations: FEN describes a single position, PGN a whole game
  (with variations, glyphs and comments).
- **Glyphs (NAGs)** — the annotation symbols `! ? !? ± …` (see §5).

---

## 10. Files and folders

| Folder | Contents |
|--------|----------|
| `data/` | Learning bases (`base_<name>.json` + `<name>.csv`) |
| `pgn/` | Saved games and imported PGN files |
| `endgames/` | PGN endgame studies for *Endgame training* (one study per game, with `[FEN]` header) |
| `engines/` | UCI engines (e.g. Stockfish) |
| `books/` | Polyglot opening books (`.bin`) |

---

# Technical appendix: Learning Base format

The *Learning Base* is the data structure that stores the positions to study/train and
tracks the user's progress on each of them. It is implemented in
[LearningBase.py](LearningBase.py).

### On-disk layout

Each learning base consists of **two files** stored in the `data/` folder:

| File | Contents |
|------|----------|
| `base_<name>.json` | Base metadata/parameters (serialises `LearningBaseData`) |
| `<name>.csv` | List of positions, one per row (serialises the `LearnPosition`s) |

At startup the module automatically loads every base present: it looks for `base_*.json`
files in `data/`, loads them and exposes them in the `learningBases` dictionary, keyed by
name (the `base_` prefix is removed by `stripBaseName`). If `data/` does not exist it is
created.

### `LearningBase` (the base)

Container class. Holds the dictionary of positions and the analysis parameters.

| Field | Type | Description |
|-------|------|-------------|
| `positions` | `Dict[int, LearnPosition]` | Positions, keyed by Zobrist hash |
| `movesToAnalyze` | `int` | Number of moves to analyse |
| `blunderValue` | `int` | Threshold (centipawns) to consider a move a mistake |
| `ponderTime` | `float` | Engine analysis/ponder time |
| `useBook` | `bool` | Whether to use the opening book |
| `filename` | `Optional[str]` | Base name of the on-disk files |

The metadata (`movesToAnalyze`, `blunderValue`, `ponderTime`, `useBook`, `filename`) is
wrapped in `LearningBaseData` for the JSON file, while the positions are written separately
to the CSV file.

Main methods:
- `load(filename)` / `save(filename)` — load and save (JSON + CSV).
- `addPosition(game, board, goodMove)` — add a new position (if not already present).
- `updatePosition(moveMade, goodMove, game, board)` — analyse the move played by the user
  and update the position's statistics.
- `updatePositionStats(position, moveMade, date)` — statistics update logic; returns `True`
  if the played move is the correct one.

### `LearnPosition` (a single position)

A dataclass representing a study position. Each CSV row corresponds to one `LearnPosition`.

| Field | Type | Description |
|-------|------|-------------|
| `zobrist` | `int` | Zobrist hash of the position (unique key) |
| `fen` | `str` | Position in FEN notation |
| `ok` | `str` | Correct move (UCI) expected in this position |
| `move` | `str` | Move actually played |
| `moves` | `str` | Sequence of UCI moves leading to the position |
| `successful` | `int` | Number of successful attempts |
| `ntry` | `int` | Total number of attempts |
| `white` | `str` | White player (from the source game) |
| `black` | `str` | Black player (from the source game) |
| `eco` | `Optional[str]` | ECO code of the opening |
| `gamedate` | `Optional[date]` | Date of the source game |
| `lastTry` | `Optional[date]` | Date of the last attempt |
| `firstTry` | `Optional[date]` | Date of the first attempt |
| `serie` | `int` | Current streak counter (positive = consecutive successes, negative = mistakes) |
| `skip` | `bool` | Position "learned", to be skipped during review |
| `idquiz` | `Optional[int]` | Associated quiz id (optional) |
| `severity` | `int` | Worst eval drop (cp) observed for this mistake — used to prioritise in *Solve positions*. Populated by analysis (`analyzeGame`) as `prevScore - evaluation`; on repeated encounters the max wins. Defaults to `0` for bases loaded from a CSV without the column (backward-compatible). |

`LearnPosition` also offers PGN conversion methods (`to_Pgn`, `to_PgnString`) and a
`from_dict` constructor (used to read CSV rows).

### Learning logic

When the user plays a move, `updatePositionStats` updates the position:
- increments `ntry` and updates `firstTry`/`lastTry`;
- if the move matches `ok`, increments `successful` and the success `serie`; after
  `config.correctsToLearn` **consecutive successes** (`serie >= correctsToLearn`, default 5,
  configurable in Setup) the position is marked as learned (`skip = True`) and retired from the
  base (`getPositions` stops proposing it);
- if the move is wrong, `serie` becomes negative (resetting any positive streak); and if the
  position was already learned (`skip = True`), it is **revived** (`skip = False`) so it
  re-enters local review. Since `serie` is now negative, it must earn a fresh
  `correctsToLearn` streak before being retired again. NB: a learned position is never shown in
  *Solve positions* (filtered out), so this only fires when it is re-encountered in the
  PGN-driven modes (*Study openings* / *Endgame training*) or re-analysed by *Update learning
  base*. Local heuristic only — BrainMaster owns the real long-term scheduling.

Separately, within a **session of *Solve positions*** there is a second countdown: a
mistake-position leaves **the current session** only after `config.correctsToSolve`
consecutive correct answers (default 3, configurable in Setup). The session holds at most
`config.maxErrorsToConsider` active positions (default 10). The two thresholds are
independent: `correctsToSolve` rules leaving the **session**, `correctsToLearn` (`serie >=
correctsToLearn`) rules retirement from the base (a wrong answer revives the position — see
the `updatePositionStats` bullets above). (Legacy note: `correctsToLearn`
once meant the session-exit count; on first launch it is auto-migrated to `correctsToSolve`,
so existing configs keep their behaviour — see `config.load_config`.)

### Priority in *Solve positions*

`analyzer.getPositions(learningBase, filter, order)` returns the not-yet-learned positions
ordered by `order`:
- `"priority"` — `random.shuffle` (tiebreak) + stable `sort` by
  `(ntry - successful, severity)`. The highest priority ends up at the tail of the list and
  the consumer in `solvePositionsFromBase` serves it first via `pop()`. Effective only if
  `ntry` / `successful` / `severity` differ across positions (see §3.4).
- `"random"` — plain `random.shuffle`, no sorting.

The mode is picked in the *Solve positions* menu (*Practice order* selector).

---

## Code architecture (for developers)

The code is organised into single-responsibility modules (a refactoring of `chessMain.py`):

| Module | Role |
|--------|------|
| `chessMain.py` | Orchestrator: builds the menu (`mainMenu`) and runs the loop (`runMain`) |
| `app_context.py` | pygame infrastructure state (screen, manager, fonts, clock…) as the `app` object |
| `state.py` | Shared session state (parameters, constants) |
| `game_loop_common.py` | Helpers shared by the game loops (help overlay, panel toggles, clipboard) |
| `menu_helpers.py` | Menu builders (file selectors, callbacks, etc.) |
| `save_load.py` | Game saving/loading and related menus |
| `learningbase_admin.py` | Learning-base creation/update, PGN/Chess.com import |
| `chess_com_download.py` | Incremental Chess.com game download (dedup by URL `[Link]`) |
| `lichess_download.py` | Incremental lichess game download (API `since`, dedup by URL `[Site]`) |
| `notation.py` | Notation panel (tree view next to the board) |
| `move_speech.py` | Expands SAN moves in TTS-read comments (`Qe4` → "Queen to e4") |
| `toolbar.py` | `IconToolbar`: custom-drawn colour-icon button rows (hover/active/disabled + tooltips), shared by all modes. Icons in `images/icons/` are baked from emoji by `tools/generate_icons.py` |
| `syzygy_helper.py` | Opens the Syzygy TB from `config.engine_options.SyzygyPath`; exposes `probe_wdl/dtz/best_tb_move` |
| `verify_syzygy.py`, `verify_stockfish_tb.py` | Diagnostic scripts: TB file integrity + check that Stockfish actually sees them (`tbhits`) |
| `position_setup.py` | Visual position editor (piece palette + Paste FEN), modal sub-mode invoked from Analysis board (see §3.3) |
| `add_to_base.py` | Base-picker menu + saves "current position + last move played" as a `LearnPosition` (manual tactic workflow, see §3.3) |
| `position_stats.py` | Indexes a reference PGN for constant-time queries `zobrist → [(result, next_uci)]`; 3-level cache (RAM / disk `<pgn>.idx` / rebuild); used by key Y in Analisi (see §3.3) |
| `modes/` | The game modes: `play_game`, `brainmaster`, `replay`, `openings` (+ `common`), `endgames`, `improve` (wizard), `study_advisor`. The board-play modes drive the board through the shared `BoardSession` controller |
| `modes/board_session.py` | Shared **headless controller** (`BoardSession` + a per-mode `ModePolicy`): every mode's board interaction goes through it (`click` / `pick` / `do` / `next_move`) and is queried via `view_model()`. No pygame — so the game logic is driven and asserted in tests without a display |
| `modes/commands.py`, `modes/pygame_input.py` | **Input port**: a `Command` stream consumed by `BoardSession.apply()`, fed by a `ScriptedInput` (tests) or `PygameInput` (mouse/keyboard) — same path for both |
| `panels/` | Side-panel **view layer** (book / engine / pgn): each renders from a plain data slice (a list of strings), decoupled from `GameState` |
| `GameState.py` | Game state, PGN tree, moves, annotations. No speech: notifies `GameState.comment_listener` when a commented move is replayed |
| `voce.py` | Desktop only: the `Voce` class (persistent TTS worker thread; voice/rate set directly on the SAPI5 COM object), connected to `GameState` on import |
| `BoardScreen.py` | Board and panel rendering |
| `UCIEngines.py`, `book.py` | UCI engine (single-thread polling: `start_analysis` + `poll()` per frame, no dedicated analysis worker) and opening book |

Tests are in `tests/` (run with `python -m pytest`).

---

## Author

**Gaetano Lazzo** — AI Researcher and software developer at
**Tempo S.r.l.** (Bari, Italy).

Since January 2024 he has been designing a **reinforcement-learning system
for the optimisation of human learning**: global + local networks, bootstrap
and imitation learning, a parametric model of memorisation stages
tuned per student via gradient descent. The Hires Chess Trainer project
is a natural testbed for that line of research — spaced repetition on
mistake-positions and opening classification by performance deficit are
applied here as heuristics; in the AI research they become learned by the model.

Many years of experience in design and refactoring of management and
data-intensive software, with focus on:

- **AI / ML**: reinforcement learning, bootstrap, imitation learning,
  parametric models of memorisation, gradient descent.
- **Languages**: Python, JavaScript / Node.js, C#, SQL.
- **Databases**: Microsoft SQL Server, MySQL — interoperability, query
  generation, performance.
- **Software areas**: design patterns and object-oriented architecture,
  refactoring of legacy codebases, security and cryptography.

Public open-source projects include
[`edge-sql`](https://github.com/gaelazzo/edge-sql),
[`jsDataSet`](https://github.com/gaelazzo/jsDataSet) and
[`jsDataAccess`](https://github.com/gaelazzo/jsDataAccess) (high-level DB
access from Node.js).

Technical deep-dives on the blog
[*Appunti di informatica*](https://advancedprogrammingnotes.blogspot.com/) —
refactoring, design patterns, cryptography, number theory.

- GitHub: [@gaelazzo](https://github.com/gaelazzo)

---

