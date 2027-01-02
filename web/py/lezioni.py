"""BrainMaster lessons (modes/brainmaster.py) and Create a BrainMaster course
(learningbase_admin.createCourse, BrainMaster.add_to_BrainMaster).

The calls to the BrainMaster service are those of the desktop's BrainMaster.py
(same addresses, same bodies, same X-Student-Id / X-Api-Key / X-Admin-Token
headers), made with the browser's fetch; the service must allow the page
(cors_origins in its data/config.json).

The student registers on the service (free, once: email, names, date and place
of birth, password; BrainMaster task 25478), opens the link of the mail, then
logs in: the key of this browser (id_student and api_key) goes into config.json,
with the email, never the password. The checks and the messages are those of the
desktop's BrainMaster.py. A lesson as on the desktop: a new lesson is unlocked when the
service suggests it; the service proposes a set of questions (a position after
a list of moves, and the right move). Each question is asked until solved: right
at the first try, or right 3 times after a mistake (a mistake shows the right
move and asks again at once, then the question goes back in the queue). At the
end the answers go to the service, which plans the next set.
"""
import json
import os
import time
from datetime import datetime

import chess
import chess.pgn
from pyodide.http import pyfetch

import BrainMaster as BM
import LearningBase as LB
import config as config_mod
import json_helper
from config import config
from GameState import GameState
from modes.board_session import TacticsDrillPolicy

import archivio
import motore_web
import rete
from tavola import Tavola

NESSUN_SERVIZIO = "BrainMaster is not available on this site yet"
NON_ENTRATO = "Log in to BrainMaster first: Setup, BrainMaster (Register once, free, then Log in)"
ERRORI_PER_RISOLVERE = 3     # right answers needed after a mistake (errorsMade = 3 on the desktop)

# The site's BrainMaster (web/sito.json, set by the page at start): the only
# one the page uses, the user does not choose it (Nino, 28/12/2026).
# config.base_url keeps the address this browser is logged in with.
PREDEFINITO = {"url": ""}

# The service's descriptions of its actions (Submitter.get_action_description), in plain words
DESCRIZIONI = {
    "Tests available on last lesson, still never asked": "New questions of the last lesson",
    "Tests available still never asked": "New questions",
    "Questions mistaken one of last 3 times on last lesson": "Review: questions of the last lesson you missed recently",
    "Questions mistaken one of last 3 times on last two lessons": "Review: questions of the last two lessons you missed recently",
    "Questions on last lesson last time mistaken": "Review: questions of the last lesson you missed last time",
    "Questions on last two lessons last time mistaken": "Review: questions of the last two lessons you missed last time",
    "Question last time mistaken": "Review: questions you missed last time",
    "Question mistaken one of last 3 times": "Review: questions you missed recently",
    "Focused test on difficult lesson": "Focus on a difficult lesson",
    "Random test on all questions asked in the past": "Review: past questions, at random",
    "Test on worst error rate questions": "Review: the questions you miss most",
    "Test on oldest last failed questions": "Review: missed questions not seen for a long time",
}

S = {
    "tavola": None, "corso": "", "azione": None, "descrizione": "", "ll": [], "pos": None,
    "risultati": {}, "risposte": set(), "errori": {}, "nuova": True, "fase": "fine",
    "intro": [], "intro_animata": False, "num_mosse": 0, "da_mostrare": 0, "messaggio": None,
    "partenza": 0.0, "da_inviare": False, "nuova_lezione": None, "totale": 0,
}


class Servizio(RuntimeError):
    """BrainMaster cannot be reached or refused the call: the message says why."""


# --------------------------------------------------------------------------- #
# the service
# --------------------------------------------------------------------------- #
def indirizzo():
    """The site's service address, ending with '/' as the desktop expects it."""
    url = PREDEFINITO["url"].strip()
    return url if not url or url.endswith("/") else url + "/"


def predefinito(url):
    """The page tells the site's BrainMaster address (web/sito.json). A new
    address forgets the login on the old service: the student logs in again."""
    PREDEFINITO["url"] = (url or "").strip()
    nuovo = indirizzo()
    if nuovo and (config.base_url or "").strip() != nuovo:
        config.base_url = nuovo
        BM.forget_login()
        archivio.config_mod.save_config()
        archivio.salva()
    return {"ok": True, "indirizzo": nuovo}


def servizio():
    """Where BrainMaster is: the site's address ("" if none), the admin token."""
    return {"indirizzo": indirizzo(), "admin": bool((config.admin_token or "").strip())}


async def _chiama(percorso, corpo=None, intestazioni=None):
    """(status, answer as JSON or None). POST with a body, GET without."""
    url = indirizzo() + percorso
    h = dict(intestazioni or {})
    kw = {"method": "GET"}
    if corpo is not None:
        h["Content-Type"] = "application/json"
        kw = {"method": "POST", "body": json.dumps(corpo)}
    try:
        r = await pyfetch(url, headers=h, **kw)
        testo = await r.string()
    except Exception:
        raise Servizio(f"BrainMaster cannot be reached at {indirizzo()}: is the service running, "
                       "and does it allow this page (cors_origins)?")
    try:
        return r.status, json.loads(testo)
    except ValueError:
        return r.status, None


def _errore(stato, risposta, che_cosa):
    testo = risposta.get("error") if isinstance(risposta, dict) else None
    if stato in (401, 403):
        return Servizio(f"BrainMaster refused to {che_cosa}: {testo or stato}")
    return Servizio(f"BrainMaster could not {che_cosa} ({stato}{': ' + testo if testo else ''})")


def account():
    """The student's account, for Setup: logged in, with which email."""
    if not indirizzo():
        return {"indirizzo": "", "entrato": False, "email": "", "testo": NESSUN_SERVIZIO}
    entrato = BM.logged_in()
    testo = (f"Logged in as {config.student_email or config.id_student}" if entrato
             else "Not logged in: Register (free, once), then Log in to use the BrainMaster lessons")
    return {"indirizzo": indirizzo(), "entrato": entrato, "email": config.student_email or "", "testo": testo}


async def iscriviti(email, nome, cognome, nascita, luogo, password, ripetuta):
    """BrainMaster.register: the registration, checked first as on the desktop."""
    if not indirizzo():
        return {"ok": False, "messaggio": NESSUN_SERVIZIO}
    try:
        corpo = BM.registration_body(email, nome, cognome, nascita, luogo, password, ripetuta)
    except ValueError as e:
        return {"ok": False, "messaggio": str(e)}
    try:
        stato_, r = await _chiama("register", corpo)
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    ok, messaggio = BM.registration_answer(stato_, r, email)
    return {"ok": ok, "messaggio": messaggio}


async def entra(email, password):
    """BrainMaster.login: the key of this browser into config.json."""
    if not indirizzo():
        return {"ok": False, "messaggio": NESSUN_SERVIZIO}
    if not (email or "").strip() or not password:
        return {"ok": False, "messaggio": "Write the email and the password"}
    try:
        stato_, r = await _chiama("login", {"email": email.strip(), "password": password})
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    ok, messaggio = BM.login_answer(stato_, r, email)
    if ok:
        config_mod.save_config()
        archivio.salva()
    return {"ok": ok, "messaggio": messaggio, "account": account()}


def esci_account():
    """BrainMaster.logout: this browser forgets the key."""
    BM.forget_login()
    config_mod.save_config()
    archivio.salva()
    return {"ok": True, "account": account()}


async def corsi():
    """The service's courses (list_courses), for the course chooser."""
    if not indirizzo():
        return {"ok": False, "messaggio": NESSUN_SERVIZIO}
    try:
        stato, r = await _chiama("list_courses")
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    if stato != 200 or not isinstance(r, list):
        return {"ok": False, "messaggio": str(_errore(stato, r, "list the courses"))}
    return {"ok": True, "corsi": r, "studente": config.student_email or "", "entrato": BM.logged_in()}


async def _sblocca_nuova_lezione(corso):
    """BrainMaster.unlock_new_lesson: when the service suggests a new lesson, the
    first lesson of the course not yet unlocked (from the course's
    lessons_<course>.json, as the desktop; unlock_<course>.json keeps the ones
    unlocked). The lesson unlocked, or None."""
    stato, r = await _chiama("suggest_new_lesson", {"id_course": corso, "id_student": config.id_student},
                             BM._student_headers())
    if stato != 200 or not isinstance(r, dict):
        raise _errore(stato, r, "check the lessons to unlock")
    if not r.get("result"):
        return None
    lezioni_file = os.path.join(LB.DATA_FOLDER, f"lessons_{corso}.json")
    if not os.path.exists(lezioni_file):
        # Only the browser that created the course has its lessons: elsewhere
        # there is nothing to unlock from here (the desktop would stop with an error).
        return None
    sblocchi_file = os.path.join(LB.DATA_FOLDER, f"unlock_{corso}.json")
    sblocchi = json_helper.read_struct(sblocchi_file) if os.path.exists(sblocchi_file) else {}
    for _, lezione in json_helper.read_struct(lezioni_file).items():
        if lezione in sblocchi:
            continue
        stato, r = await _chiama("unlock_lesson", {"id_lesson": f"{corso}{lezione}", "id_student": config.id_student,
                                                   "id_course": corso}, BM._student_headers())
        if stato != 200:
            raise _errore(stato, r, f"unlock the lesson {lezione}")
        sblocchi[lezione] = datetime.now()
        json_helper.write_struct(sblocchi_file, sblocchi)
        archivio.salva()
        return lezione
    return None


# --------------------------------------------------------------------------- #
# the lesson
# --------------------------------------------------------------------------- #
def stato():
    t = S["tavola"]
    if t is None:
        return {"attiva": False}
    t.messaggio = S["messaggio"]
    pos = S["pos"] or {}
    lezione = str(pos.get("id_lesson", ""))
    if S["corso"] and lezione.startswith(S["corso"]) and len(lezione) > len(S["corso"]):
        lezione = lezione[len(S["corso"]):]          # the service's id is course + lesson
    return t.stato(
        attiva=True, modo="lezioni", fase=S["fase"], corso=S["corso"],
        descrizione=DESCRIZIONI.get(S["descrizione"].rstrip("."), S["descrizione"]),
        lezione=lezione, test=pos.get("id_test", ""),
        restanti=len(S["ll"]), domande=len(S["risultati"]), totale=S["totale"],
        giuste=sum(1 for k in S["risposte"] if S["risultati"][k].result == 1),
        da_ripetere=sum(1 for v in S["errori"].values() if v > 0),
        risposte=len(S["risposte"]), nuova=S["nuova"], da_inviare=S["da_inviare"],
        nuova_lezione=S["nuova_lezione"], umano=S["fase"] == "risolvi",
        tocca="White" if t.gs.board().turn == chess.WHITE else "Black",
    )


async def inizia(corso, num_mosse=0, introduzione="skip"):
    """playBrainMaster: logged in, unlock a new lesson if suggested, ask the
    service for a set of questions and show the first one."""
    corso = (corso or "").strip()
    if not indirizzo():
        return {"ok": False, "messaggio": NESSUN_SERVIZIO}
    if not corso:
        return {"ok": False, "messaggio": "Choose a course"}
    if S["da_inviare"]:
        return {"ok": False, "messaggio": "The answers of the last lesson are not saved yet: send them first"}
    if not BM.logged_in():
        return {"ok": False, "messaggio": NON_ENTRATO}
    try:
        nuova = await _sblocca_nuova_lezione(corso)
        stato_, r = await _chiama("suggest_action", {"id_course": corso, "id_student": config.id_student},
                                  BM._student_headers())
    except Servizio as e:
        return {"ok": False, "messaggio": str(e)}
    domande = r.get("questions") if isinstance(r, dict) else None
    if stato_ in (200, 400) and isinstance(r, dict) and r.get("action") is None and "error" in r \
            and str(r["error"]).startswith("No suggestion"):
        return {"ok": False, "messaggio": "No test to practice right now for this course",
                "nuova_lezione": nuova}
    if stato_ != 200 or not isinstance(r, dict) or r.get("action") is None:
        return {"ok": False, "messaggio": str(_errore(stato_, r, "suggest a test")), "nuova_lezione": nuova}
    if not domande or not r.get("action"):
        # action 0, "No test available at the moment", comes with no questions
        return {"ok": False, "messaggio": "No test to practice right now for this course", "nuova_lezione": nuova}
    S.update(corso=corso, azione=int(r["action"]), descrizione=r.get("description") or "",
             ll=list(domande), totale=len(domande), risultati={}, risposte=set(), errori={}, num_mosse=int(num_mosse or 0),
             intro_animata=(introduzione == "replay"), da_inviare=False, nuova_lezione=nuova, pos=None)
    return _mostra(S["ll"].pop(0))


def _mostra(pos):
    """A question on the board: the moves of the question from the start, the
    side to move at the bottom."""
    chiave = str(pos["id_question"])
    if chiave in S["risultati"]:
        S["nuova"] = False
    else:
        S["risultati"][chiave] = BM.AnswerData(datetime.now(), chiave, 1, 0, 0)
        S["errori"][chiave] = 0
        S["nuova"] = True
    S["pos"] = pos
    mosse = (pos.get("question") or "").split()
    gs = GameState()
    bianco = len(mosse) % 2 == 0
    t = Tavola(TacticsDrillPolicy(correct_uci=pos.get("rightAnswer"), user_white=bianco), gs=gs)
    S["tavola"] = t
    S["messaggio"] = None
    if S["intro_animata"] and mosse:
        S["intro"] = list(mosse)
        S["fase"] = "introduzione"
    else:
        for u in mosse:
            gs.makeChessMove(chess.Move.from_uci(u))
        t.dopo_salto()
        S["intro"] = []
        S["fase"] = "risolvi"
    t.s.white_up = not bianco
    S["partenza"] = time.time()
    return {"ok": True, "stato": stato()}


def pgn():
    """Shift+P: the moves of the question, as a game (the desktop's pos.to_PgnString)."""
    pos = S["pos"]
    if S["tavola"] is None or not pos:
        return ""
    g = chess.pgn.Game()
    g.headers["Event"] = f"BrainMaster {S['corso']}".strip()
    nodo = g
    for u in (pos.get("question") or "").split():
        try:
            nodo = nodo.add_variation(chess.Move.from_uci(u))
        except ValueError:
            break
    return str(g)


def passo_introduzione():
    """Replay lead-in: one more move of the question."""
    t = S["tavola"]
    if S["fase"] == "introduzione" and S["intro"]:
        t.gs.makeChessMove(chess.Move.from_uci(S["intro"].pop(0)))
        t.s.refresh()
        S["partenza"] = time.time()
        if not S["intro"]:
            S["fase"] = "risolvi"
    return {"ok": True, "stato": stato()}


def _giusta_in_san(pos, board):
    try:
        return board.san(chess.Move.from_uci(pos["rightAnswer"]))
    except Exception:
        return pos.get("rightAnswer", "")


def mossa(da, a, pezzo=None):
    """The user's answer, judged and timed as playBrainMasterSet does."""
    t = S["tavola"]
    if t is None or S["fase"] != "risolvi":
        return {"ok": False, "stato": stato()}
    prima = t.gs.board()
    fatta = t.gioca(da, a, pezzo)
    if fatta is None:
        return {"ok": False, "stato": stato()}
    secondi = round(time.time() - S["partenza"], 1)
    chiave = str(S["pos"]["id_question"])
    dato = S["risultati"][chiave]
    S["risposte"].add(chiave)
    if not t.s.policy.last_wrong:
        msg = "Right"
        if S["nuova"]:
            dato.timeElapsed = secondi
            dato.result = 1
        else:
            dato.notesTime += secondi
            S["errori"][chiave] -= 1
            if S["errori"][chiave] <= 0:
                msg = "Position solved"
            else:
                S["ll"].append(S["pos"])
        S["messaggio"] = msg
        S["da_mostrare"] = S["num_mosse"]
        S["fase"] = "continua"
        return {"ok": True, "esito": "giusta", "stato": stato()}
    S["errori"][chiave] = ERRORI_PER_RISOLVERE
    dato.result -= 1
    if S["nuova"]:
        dato.timeElapsed = secondi
    else:
        dato.notesTime += secondi
    S["nuova"] = False
    S["messaggio"] = f"Not the right move: the right one is {_giusta_in_san(S['pos'], prima)}"
    return {"ok": True, "esito": "sbagliata", "stato": stato()}


def ritira():
    """Take the wrong move back (after it has been shown): the same question again."""
    t = S["tavola"]
    if t is not None and t.s.policy.last_wrong:
        t.gs.undoMove()
        t.s.refresh()
        t.s.policy.last_wrong = False
        S["partenza"] = time.time()
    return {"ok": True, "stato": stato()}


async def continua():
    """One half-move of the continuation after a right answer (engine, 1 s)."""
    t = S["tavola"]
    if S["fase"] == "continua" and S["da_mostrare"] > 0:
        m = await motore_web.mossa(t.gs.board(), time=1.0)
        if m is None:
            S["da_mostrare"] = 0
        else:
            t.gs.makeChessMove(m)
            t.s.refresh()
            S["da_mostrare"] -= 1
    return {"ok": True, "altre": S["da_mostrare"], "stato": stato()}


def altre_mosse():
    """+ : two more half-moves of the continuation."""
    if S["fase"] == "continua":
        S["da_mostrare"] += 2
    return {"ok": True, "altre": S["da_mostrare"], "stato": stato()}


def soluzione():
    """H: the solution, not while the question is still new (as the desktop)."""
    pos = S["pos"]
    if pos is None or S["fase"] != "risolvi" or S["nuova"]:
        return {"ok": False, "stato": stato()}
    S["messaggio"] = f"Solution: {_giusta_in_san(pos, S['tavola'].gs.board())}"
    return {"ok": True, "stato": stato()}


async def prossima():
    """N: the next question; after the last one, the answers go to the service."""
    if S["tavola"] is None or S["fase"] in ("risolvi", "introduzione"):
        return {"ok": False, "stato": stato()}
    if S["ll"]:
        return _mostra(S["ll"].pop(0))
    return await _finisci()


async def _finisci():
    giuste = sum(1 for k in S["risposte"] if S["risultati"][k].result == 1)
    totale = len(S["risposte"])
    S["fase"] = "fine"
    S["da_inviare"] = totale > 0
    esito = await invia()
    testo = f"Lesson over: {giuste} right at the first try out of {totale}"
    if not totale:
        S["messaggio"] = "Lesson over: no question answered, nothing to save"
    elif esito["ok"]:
        S["messaggio"] = f"{testo}. Answers saved on BrainMaster"
    else:
        S["messaggio"] = f"{testo}. {esito['messaggio']}"
    return {"ok": True, "stato": stato()}


async def invia():
    """give_answers: the answers given (only those: a question not answered yet
    is not sent as right). Kept for another try if the service does not take them."""
    if not S["da_inviare"]:
        return {"ok": True, "messaggio": "Nothing to send", "stato": stato()}
    risposte = [S["risultati"][k].to_dict() for k in S["risultati"] if k in S["risposte"]]
    corpo = {"id_course": S["corso"], "id_student": config.id_student, "action": S["azione"], "answers": risposte}
    try:
        stato_, r = await _chiama("give_answers", corpo, BM._student_headers())
        if stato_ != 200:
            raise _errore(stato_, r, "save the answers")
    except Servizio as e:
        S["messaggio"] = f"{e}: press Send the answers to try again"
        return {"ok": False, "messaggio": S["messaggio"], "stato": stato()}
    S["da_inviare"] = False
    if S["fase"] == "fine":
        S["messaggio"] = f"Answers saved on BrainMaster ({len(risposte)})"
    return {"ok": True, "messaggio": "Answers saved on BrainMaster", "stato": stato()}


async def esci():
    """Q: end the lesson; the answers given so far go to the service."""
    if S["tavola"] is not None and S["fase"] != "fine":
        return await _finisci()
    return {"ok": True, "stato": stato()}


# --------------------------------------------------------------------------- #
# Create a BrainMaster course (Tools on the desktop)
# --------------------------------------------------------------------------- #
async def crea_corso(base):
    """BrainMaster.add_to_BrainMaster: the base becomes a course, its lessons
    (lessons_<base>.json, from PGN file as a BrainMaster lesson) the course's lessons, each
    position a question. What is already on the service is left as it is, so
    running it again adds only what is new."""
    if not indirizzo():
        return {"ok": False, "messaggio": NESSUN_SERVIZIO}
    if base not in LB.learningBases:
        return {"ok": False, "messaggio": "Choose a learning base"}
    lezioni_file = os.path.join(LB.DATA_FOLDER, f"lessons_{base}.json")
    if not os.path.exists(lezioni_file):
        return {"ok": False, "messaggio": f"The base {base} has no lessons: unroll a PGN into it as lesson first"}
    nomi = json_helper.read_struct(lezioni_file)
    admin = BM._admin_headers()
    conti = {"lezioni": 0, "domande": 0, "gia": 0}

    def gia_presente(stato_, r):
        return stato_ == 400 and isinstance(r, dict) and "already exist" in str(r.get("error", ""))

    try:
        stato_, r = await _chiama("create_course", {"id_course": base, "description": "Chess course"}, admin)
        if stato_ != 200 and not gia_presente(stato_, r):
            raise _errore(stato_, r, "create the course")
        for lezione in dict.fromkeys(nomi.values()):
            stato_, r = await _chiama("create_lesson", {"id_lesson": f"{base}{lezione}", "id_course": base,
                                                        "title": lezione, "description": lezione}, admin)
            if gia_presente(stato_, r):
                conti["gia"] += 1
            elif stato_ != 200:
                raise _errore(stato_, r, f"create the lesson {lezione}")
            else:
                conti["lezioni"] += 1
        posizioni = list(LB.learningBases[base].positions.values())
        for k, p in enumerate(posizioni):
            if rete.interrotto():
                return {"ok": False, "messaggio": f"Stopped: {conti['lezioni']} lessons and {conti['domande']} "
                                                  "questions added; run it again to add the rest"}
            rete.progresso(f"BrainMaster: question {k + 1}/{len(posizioni)}")
            lezione = nomi.get(str(p.idquiz))
            if lezione is None:
                continue        # a position of no lesson (the desktop stops with an error)
            stato_, r = await _chiama("add_question_OpenAnswer", {
                "id_course": base, "id_test": f"{base}-{p.idquiz}", "id_lesson": f"{base}{lezione}",
                "id_question": str(p.zobrist), "lesson_name": lezione, "lesson_description": lezione,
                "question": p.moves, "explanation": "no", "rightAnswer": p.ok}, admin)
            if gia_presente(stato_, r):
                conti["gia"] += 1
            elif stato_ != 200:
                raise _errore(stato_, r, "add a question")
            else:
                conti["domande"] += 1
    except Servizio as e:
        return {"ok": False, "messaggio": f"{e} ({conti['lezioni']} lessons and {conti['domande']} questions added)"}
    gia = f", {conti['gia']} already there" if conti["gia"] else ""
    return {"ok": True, "messaggio": f"Base {base} added to BrainMaster: {conti['lezioni']} lessons and "
                                     f"{conti['domande']} questions{gia}"}


def basi_con_lezioni():
    """The learning bases with lessons (lessons_<base>.json): those a course can be made of."""
    return [n for n in sorted(LB.learningBases, key=str.lower)
            if os.path.exists(os.path.join(LB.DATA_FOLDER, f"lessons_{n}.json"))]


AZIONI = {
    "stato": lambda: {"ok": True, "stato": stato()},
    "corsi": corsi,
    "predefinito": predefinito,
    "servizio": servizio,
    "account": account,
    "iscriviti": iscriviti,
    "entra": entra,
    "esci_account": esci_account,
    "inizia": inizia,
    "passo_introduzione": passo_introduzione,
    "bersagli": lambda da: S["tavola"].bersagli(da) if S["tavola"] is not None and S["fase"] == "risolvi" else [],
    "promozione": lambda da, a: S["tavola"].e_promozione(da, a),
    "mossa": mossa,
    "ritira": ritira,
    "continua": continua,
    "altre_mosse": altre_mosse,
    "soluzione": soluzione,
    "pgn": pgn,
    "prossima": prossima,
    "invia": invia,
    "esci": esci,
    "gira": lambda: (S["tavola"].gira(), {"ok": True, "stato": stato()})[1],
    "crea_corso": crea_corso,
    "basi_con_lezioni": basi_con_lezioni,
}
