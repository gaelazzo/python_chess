"""The long jobs: analysing games with the engine, downloads, the Improve wizard,
the Study advisor, Tools > Update learning base.

The analysis is the desktop's (analyzer.PgnAnalyzer: which games, the per-nick
watermark, the dedup, how a mistake is recorded); only the two methods that wait
for the engine are async here, with the same body. The wizard and the advisor
use the desktop's presets, base names and counts (modes/improve.py,
modes/study_advisor.py).
"""
import asyncio
import collections
import os
import time

import chess
import chess.pgn
import chess.polyglot
from chess.engine import Cp

import analyzer
import book
import modes.improve as IM
import modes.study_advisor as SA
import pgngamelist
from LearningBase import LearningBase, learningBases

import archivio
import motore_web
import rete


class PgnAnalizzatore(analyzer.PgnAnalyzer):
    """analyzer.PgnAnalyzer with the engine of the page."""

    async def valuta(self, board, colorSide):
        # = PgnAnalyzer.getPositionEvaluation
        if self.learningBase.useBook and book.book is not None:
            bookEntry = book.book.get(board)
            if bookEntry is not None:
                return 0, board.uci(bookEntry.move)
        res = await motore_web.valuta(board, self.ponderTime)
        pvsAfter = res["score"].pov(colorSide)
        if pvsAfter.is_mate():
            if pvsAfter < Cp(0):
                return -1000, None
            return 1000, None
        pv_list = res.get("pv", [])
        best_move = pv_list[0] if pv_list else None
        return pvsAfter.score(), board.uci(best_move) if best_move else None

    async def analizza_partita(self, game, colorToAnalyze):
        # = PgnAnalyzer.analyzeGame
        board = game.board()
        nmoves = 0
        prevScore = 0
        bestMove = None
        for node in game.mainline():
            move = node.move
            nmoves += 1
            if nmoves > self.movesToAnalyze:
                return None
            if board.turn != colorToAnalyze:
                board.push(move)
                prevScore, bestMove = await self.valuta(board, colorToAnalyze)
                continue
            zobrist = chess.polyglot.zobrist_hash(board)
            position_exists = zobrist in self.learningBase.positions
            board.push(move)
            annotation = node.eval()
            if annotation is not None and bestMove is not None:
                if annotation.pov(colorToAnalyze) < (prevScore - self.blunderValue):
                    analyzer.updatePosition(game, board, self.learningBase, bestMove, severity=self.blunderValue)
                    return board
            if len(node.nags) > 0 and bestMove is not None:
                if chess.pgn.NAG_MISTAKE in node.nags or chess.pgn.NAG_BLUNDER in node.nags \
                        or chess.pgn.NAG_DUBIOUS_MOVE in node.nags:
                    analyzer.updatePosition(game, board, self.learningBase, bestMove, severity=self.blunderValue)
                    return board
            evaluation, nextBestMove = await self.valuta(board, colorToAnalyze)
            if evaluation < (prevScore - self.blunderValue) and bestMove is not None:
                analyzer.updatePosition(game, board, self.learningBase, bestMove,
                                        severity=int(prevScore - evaluation))
                return board
            prevScore = evaluation
            bestMove = nextBestMove
            if position_exists:
                analyzer.assume_good_move(game, board, self.learningBase)
                continue

    async def analizza_archivio(self, progress=None):
        # = PgnAnalyzer.analyzeDataBase (start_from / skip_player are not used by the page)
        n_games = 0
        stopped = False
        while True:
            game, colorToAnalyze = self.loadNextGame()
            if game is None:
                break
            n_games += 1
            stop = bool(progress(n_games)) if progress is not None else False
            await self.analizza_partita(game, colorToAnalyze)
            if self.use_analyzed_range and self.player is not None:
                gdate = analyzer._game_date(game.headers)
                if gdate is not None and (self.max_date_seen is None or gdate > self.max_date_seen):
                    self.max_date_seen = gdate
            if stop:
                self.learningBase.save()
                stopped = True
                break
            if n_games % 10 == 0:
                self.learningBase.save()
                archivio.salva()
        self.pgn.close()
        if not stopped and self.use_analyzed_range and self.player is not None \
                and self.max_date_seen is not None:
            self.learningBase.noteAnalyzed(self.player, self.max_date_seen)
        self.learningBase.save()
        archivio.salva()
        return stopped


async def analizza_pgn(pgn, player, lb, etichetta, totale, eco=None, use_analyzed_range=False,
                       min_date=None, base_conteggio=0):
    """analyzer.analyzePgn with the page's engine; True if the user stopped it.
    The progress line says the game and, after two games, the time left."""
    pg = PgnAnalizzatore(player, pgn, lb, eco=eco, use_analyzed_range=use_analyzed_range, min_date=min_date)
    inizio = time.monotonic()

    def progress(n):
        fatte = n - 1                      # games finished in this call
        n += base_conteggio
        if not totale:
            rete.progresso(f"{etichetta}: game {n}")
        else:
            testo = f"{etichetta}: game {n} of {totale}"
            if fatte >= 2:
                resto = (time.monotonic() - inizio) / fatte * (totale - n + 1)
                testo += f" · {durata(resto)} left"
            rete.progresso(testo)
        return rete.interrotto()
    return await pg.analizza_archivio(progress)


def _pronto():
    """The analysis needs the engine of the page, which is always there; it needs a
    book only for bases with useBook (the book is skipped if none is chosen)."""
    return True


# --------------------------------------------------------------------------- #
# Tools > Update learning base
# --------------------------------------------------------------------------- #
async def aggiorna_base(pgn, nome_base, player):
    if not pgn:
        return {"ok": False, "messaggio": "Please select a PGN file"}
    if nome_base not in learningBases:
        return {"ok": False, "messaggio": "Please select a base file"}
    if not (player or "").strip():
        return {"ok": False, "messaggio": "Please enter a player name"}
    lb = learningBases[nome_base]
    last = lb.lastAnalyzed(player)
    total = analyzer.countGamesToAnalyze(pgn, player, lb)
    if total == 0 and not _gioca(analyzer.pgnPath(pgn), player):
        nomi = _giocatori(analyzer.pgnPath(pgn))
        return {"ok": False, "messaggio": f"No games of '{player}' in {pgn}.pgn" + (
            f": the names that play most there are {', '.join(nomi)}" if nomi else "")}
    if total == 0:
        since = f" since {last.isoformat()}" if last else ""
        return {"ok": True, "messaggio": f"'{nome_base}' is already up to date: no new games for {player} in {pgn}{since}."}
    stopped = await analizza_pgn(pgn, player, lb, f"Updating '{nome_base}'", total, use_analyzed_range=True)
    now = lb.lastAnalyzed(player)
    if stopped:
        testo = f"Stopped: '{nome_base}' keeps what was analyzed, will resume from the same games"
    elif now is not None:
        testo = f"Learning base {nome_base} updated with {pgn} (analyzed up to {now.isoformat()})"
    else:
        testo = f"Learning base {nome_base} updated with {pgn}"
    return {"ok": True, "messaggio": testo, "posizioni": len(lb.positions)}


# --------------------------------------------------------------------------- #
# Tools > Download Chess.com / lichess games
# --------------------------------------------------------------------------- #
async def scarica(sito, user, file_pgn, colore=None, quante=None):
    file_pgn = os.path.basename((file_pgn or "").strip())
    if not file_pgn:
        return {"ok": False, "messaggio": "Give the PGN file to create"}
    if not file_pgn.lower().endswith(".pgn"):
        file_pgn += ".pgn"
    try:
        if sito == "lichess":
            n = await rete.scarica_lichess(user, file_pgn, colore, quante)
        else:
            n = await rete.scarica_chesscom(user, file_pgn, colore, quante)
    except rete.Fermato as e:
        return {"ok": False, "messaggio": str(e)}
    except Exception as e:
        return {"ok": False, "messaggio": f"Download error: {e}"}
    archivio.salva()
    testo = f"{n} new games added to {file_pgn}" if n else "No new games to add."
    if archivio.usa_come_partite(file_pgn):
        testo += f"\n{file_pgn} is now Your games, for Your games and Repertoire gaps in Analysis."
    return {"ok": True, "messaggio": testo}


MIE_PARTITE = "my_games.pgn"


async def scarica_mie():
    """Analysis > Your games: the games of the accounts written in Setup, from
    both sites, into one file, which becomes Your games when none is set."""
    from config import config
    account = [(s, (u or "").strip()) for s, u in (("chesscom", config.chesscom_user), ("lichess", config.lichess_user))]
    account = [(s, u) for s, u in account if u]
    if not account:
        return {"ok": False, "account": False,
                "messaggio": "Write your Chess.com or Lichess user in Setup, Your accounts"}
    righe = []
    for sito, user in account:
        nome = "Chess.com" if sito == "chesscom" else "Lichess"
        rete.progresso(f"Downloading {user}'s games from {nome}…")
        try:
            if sito == "lichess":
                n = await rete.scarica_lichess(user, MIE_PARTITE)
            else:
                n = await rete.scarica_chesscom(user, MIE_PARTITE)
        except rete.Fermato as e:
            righe.append(f"{nome}: {e}")
            archivio.salva()
            return {"ok": False, "account": True, "messaggio": "\n".join(righe)}
        except Exception as e:
            righe.append(f"{nome}: {e}")
            continue
        righe.append(f"{nome}: {n} new games of {user}" if n else f"{nome}: no new games of {user}")
    archivio.salva()
    if archivio.usa_come_partite(MIE_PARTITE):
        righe.append(f"{MIE_PARTITE} is now Your games.")
    pronte = os.path.basename(config.reference_db or "") == MIE_PARTITE
    return {"ok": pronte, "account": True, "messaggio": "\n".join(righe)}


# --------------------------------------------------------------------------- #
# Improve from your games (modes/improve.py)
# --------------------------------------------------------------------------- #
def durata(secondi):
    """A time in plain words: "less than a minute", "about 8 minutes", "about 2.5 hours"."""
    if secondi < 60:
        return "less than a minute"
    minuti = round(secondi / 60)
    if minuti < 90:
        return f"about {minuti} minute{'s' if minuti != 1 else ''}"
    ore = round(secondi / 1800) / 2
    return f"about {ore:g} hours"


# Seconds of analysis for a game of the sites, measured in the page on real games
# (about 55 half-moves): the openings analyse every move up to their limit, the
# tactics stop at the first mistake, so about three quarters of the game.
SEMIMOSSE = 55


def _secondi_a_partita(focus, effort):
    s = 0
    for f in (["tactics", "openings"] if focus == "both" else [focus]):
        prm = IM.PRESETS[f][effort]
        if prm.useBook:
            s += prm.movesToAnalyze * prm.ponderTime
        else:
            s += min(prm.movesToAnalyze, SEMIMOSSE) * prm.ponderTime * 0.75
    return s


def stima(limit, focus, effort):
    """How long the first run takes, in plain words; "" for All (it depends on
    how many games there are)."""
    if not limit:
        return ""
    return durata(limit * _secondi_a_partita(focus, effort))


def _conti(lb):
    imparate = sum(1 for p in lb.positions.values() if p.skip)
    return len(lb.positions), len(lb.positions) - imparate


def basi_di(user, lichess_user, site):
    """The Improve bases already made for these names: who comes back practises
    them without analysing again."""
    accounts = IM._accounts(user, lichess_user, site)
    multi = len(accounts) > 1
    out = []
    for site_key, nick in accounts:
        for f in ("tactics", "openings"):
            lb = learningBases.get(f"{nick}_{f}")
            if lb is None:
                continue
            posizioni, da_ripassare = _conti(lb)
            fino = lb.lastAnalyzed(nick)
            out.append({"focus": f, "base": f"{nick}_{f}", "nick": nick, "posizioni": posizioni,
                        "da_ripassare": da_ripassare, "fino": fino.isoformat() if fino else None,
                        "etichetta": f"{IM._FOCUS_LABEL[f]} - {nick}" if multi else IM._FOCUS_LABEL[f]})
    return out


async def migliora(user, color, focus, effort, limit=None, lichess_user=None, site="chesscom"):
    accounts = IM._accounts(user, lichess_user, site)
    if not accounts:
        nomi = {"chesscom": "your Chess.com user", "lichess": "your Lichess user",
                "both": "your Chess.com or Lichess user"}
        return {"ok": False, "messaggio": f"Write {nomi.get(site, nomi['both'])}", "risultati": []}
    focuses = ["tactics", "openings"] if focus == "both" else [focus]
    multi = len(accounts) > 1
    results = []
    avvisi = []
    letture = []
    stopped = False
    for site_key, nick in accounts:
        site_label = IM.SITES[site_key][0]
        pgn = f"{nick}_games.pgn"
        path = os.path.join(pgngamelist.PGN_FOLDER, pgn)
        n_txt = "all" if limit is None else f"last {limit}"
        rete.progresso(f"Downloading {nick}'s games from {site_label} ({n_txt})...")
        try:
            if site_key == "lichess":
                nuove = await rete.scarica_lichess(nick, pgn, color, limit)
            else:
                nuove = await rete.scarica_chesscom(nick, pgn, color, limit)
        except rete.Fermato as e:
            avvisi.append(f"{site_label}: {e}")
            stopped = True
            break
        except rete.NonTrovato:
            avvisi.append(f"{site_label}: there is no user '{nick}'")
            continue
        except Exception as e:
            avvisi.append(f"{site_label}: the games cannot be downloaded ({e})")
            continue
        archivio.salva()
        if not os.path.exists(path) or os.path.getsize(path) == 0:
            avvisi.append(f"{site_label}: '{nick}' has no games")
            continue
        letture.append(f"{site_label}: {nuove} new game{'s' if nuove != 1 else ''} of {nick}" if nuove
                       else f"{site_label}: no new games of {nick}")
        if archivio.usa_come_partite(pgn):       # Your games in Analysis, when none is set yet
            letture.append(f"{pgn} is now Your games in Analysis")
        min_date = IM._limit_cutoff_date(path, nick, limit)
        for f in focuses:
            prm = IM.PRESETS[f][effort]
            nome = f"{nick}_{f}"
            lb = IM._ensure_base(nome, prm)
            prima = len(lb.positions)
            to_do = analyzer.countGamesToAnalyze(path, nick, lb, min_date)
            label = f"{IM._FOCUS_LABEL[f]} - {nick}" if multi else IM._FOCUS_LABEL[f]
            stopped = await analizza_pgn(pgn, nick, lb, label, to_do, use_analyzed_range=True, min_date=min_date)
            lb.save()
            posizioni, da_ripassare = _conti(lb)
            results.append({"focus": f, "base": nome, "posizioni": posizioni, "nick": nick,
                            "etichetta": label, "lette": to_do, "nuovi_errori": posizioni - prima,
                            "da_ripassare": da_ripassare})
            if stopped:
                break
        if stopped:
            break
    archivio.salva()
    if not results:
        titolo = ""                          # the warnings say why
    elif stopped:
        titolo = "Stopped: what was analysed is kept; the next run goes on from there"
    elif not any(x["lette"] for x in results):
        titolo = "No new games since the last time: your bases are as before"
    else:
        titolo = "Analysis complete"
    return {"ok": True, "risultati": results, "avvisi": avvisi, "fermato": stopped, "letture": letture,
            "titolo": titolo}


# --------------------------------------------------------------------------- #
# Study advisor (modes/study_advisor.py)
# --------------------------------------------------------------------------- #
def _base_consiglio(user, eco):
    nicks = SA._parse_nicks(user)
    return f"{'-'.join(nicks)}_{eco}" if len(nicks) > 1 else f"{user}_{eco}"


def _giocatori(path, quanti=3):
    """The names that play most games in the file, for a name that is not there."""
    conta = collections.Counter()
    with open(path, encoding="utf-8", errors="replace") as fh:
        while True:
            h = chess.pgn.read_headers(fh)
            if h is None:
                break
            for k in ("White", "Black"):
                if h.get(k) and h.get(k) != "?":
                    conta[h[k]] += 1
    return [n for n, _ in conta.most_common(quanti)]


def _gioca(path, player):
    """True if `player` plays at least one game of the file (as the analysis matches names)."""
    with open(path, encoding="utf-8", errors="replace") as fh:
        while True:
            h = chess.pgn.read_headers(fh)
            if h is None:
                return False
            if analyzer._same_player(h.get("White"), player) or analyzer._same_player(h.get("Black"), player):
                return True


def consiglio(user, color, pgn):
    if not SA._parse_nicks(user):
        return {"ok": False, "messaggio": "Write your user name"}
    path = os.path.join(pgngamelist.PGN_FOLDER, (pgn or "") + ".pgn")
    if not pgn or not os.path.isfile(path):
        return {"ok": False, "messaggio": "Choose the file of your games"}
    stats = SA.analyze_pgn(path, user, color)
    righe = []
    for s in stats:
        base = _base_consiglio(user, s.eco)
        lb = learningBases.get(base)
        righe.append({"eco": s.eco, "partite": s.num_games, "w": s.wins, "d": s.draws, "l": s.losses,
                      "win": round(s.win_rate * 100), "deficit": round(s.score, 1), "base": base,
                      "da_ripassare": _conti(lb)[1] if lb is not None else None})
    out = {"ok": True, "righe": righe, "partite": sum(s.num_games for s in stats)}
    if not righe:
        nomi = _giocatori(path)
        out["messaggio"] = f"No games of '{user}' in {pgn}.pgn" + (
            f": the names that play most there are {', '.join(nomi)}" if nomi else "")
    return out


async def consiglio_apertura(eco, user, color, pgn):
    """Click on a row: analyse only that ECO into <user>_<ECO> and practise it."""
    path = os.path.join(pgngamelist.PGN_FOLDER, pgn + ".pgn")
    nicks = SA._parse_nicks(user)
    base_name = _base_consiglio(user, eco)
    lb = learningBases.get(base_name)
    if lb is None:
        lb = LearningBase(16, 80, 0.5, True)
        lb.setFileName(base_name)
        learningBases[base_name] = lb
        lb.save()
    else:
        lb.movesToAnalyze, lb.blunderValue, lb.ponderTime, lb.useBook = 16, 80, 0.5, True
    totals = [SA._count_games_with_eco(path, nk, eco, color) for nk in nicks]
    total = sum(totals)
    if total == 0:
        return {"ok": False, "messaggio": f"No {eco} games for '{user}' in the PGN."}
    done = 0
    for nick, nick_total in zip(nicks, totals):
        stopped = await analizza_pgn(pgn, nick, lb, eco, total, eco=eco, use_analyzed_range=True,
                                     base_conteggio=done)
        done += nick_total
        if stopped:
            break
    lb.save()
    archivio.salva()
    if not lb.positions:
        if stopped:
            return {"ok": False, "messaggio": f"Stopped: no mistakes found in the {eco} games analysed so far"}
        return {"ok": False, "a_improve": True, "messaggio":
                f"In the first {lb.movesToAnalyze} moves of your {total} {eco} game{'s' if total != 1 else ''} the "
                f"engine finds no mistake of yours: the points were lost later. Improve looks for the mistakes "
                f"in the whole game."}
    return {"ok": True, "base": base_name, "posizioni": len(lb.positions), "da_ripassare": _conti(lb)[1]}


AZIONI = {
    "aggiorna_base": aggiorna_base,
    "scarica": scarica,
    "scarica_mie": scarica_mie,
    "migliora": migliora,
    "stima": stima,
    "basi_di": basi_di,
    "consiglio": consiglio,
    "consiglio_apertura": consiglio_apertura,
}
