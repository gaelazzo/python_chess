"""BrainMaster lessons in the page (web/py/lezioni.py), against a fake service:
the same calls as the desktop's BrainMaster.py, and the rules of
modes/brainmaster.playBrainMasterSet (right at the first try, or 3 times right
after a mistake; at the end the answers given go to give_answers)."""
import json
import os

import pytest

from conftest import RICHIESTE, esegui, scrivi_pgn
from config import config

import archivio
import lezioni

BM = "http://bm.test/api/"

# 1.e4 e5 2.Nf3 ?  (Nc6)   and   1.d4 ?  (d5)
D1 = {"id_question": "111", "id_test": "c-1", "id_lesson": "cL1", "id_type": 1, "explanation": "no",
      "question": "e2e4 e7e5 g1f3", "rightAnswer": "b8c6"}
D2 = {"id_question": "222", "id_test": "c-1", "id_lesson": "cL1", "id_type": 1, "explanation": "no",
      "question": "d2d4", "rightAnswer": "d7d5"}


@pytest.fixture
def servizio(internet, monkeypatch, cartelle):
    for k in ("base_url", "id_student", "api_key", "admin_token", "student_email"):
        monkeypatch.setattr(config, k, "")
    monkeypatch.setitem(lezioni.PREDEFINITO, "url", "")
    lezioni.predefinito(BM.rstrip("/"))       # the site's address without the final slash: still right
    # logged in, as a student who did Register and Log in (BrainMaster task 25478)
    monkeypatch.setattr(config, "id_student", "usr_1")
    monkeypatch.setattr(config, "api_key", "chiave")
    monkeypatch.setattr(config, "student_email", "mario@example.org")
    lezioni.S.update(tavola=None, fase="fine", da_inviare=False, ll=[], risultati={}, risposte=set())
    internet.update({
        BM + "register": (200, {"registered": True, "mail_sent": True}),
        BM + "login": (200, {"id_student": "usr_1", "api_key": "chiave"}),
        BM + "suggest_new_lesson": (200, {"result": False}),
        BM + "suggest_action": (200, {"action": 1, "description": "Tests available still never asked",
                                      "questions": [D1, D2]}),
        BM + "give_answers": (200, {"message": "Operation successful"}),
        BM + "list_courses": (200, ["c", "d"]),
    })
    return internet


def chiamate(percorso):
    return [(u, kw) for u, kw in RICHIESTE if u == BM + percorso]


def corpo(percorso, k=-1):
    return json.loads(chiamate(percorso)[k][1]["body"])


def test_courses_and_a_lesson_after_the_login(servizio, cartelle):
    lezioni.esci_account()
    assert esegui(lezioni.corsi()) == {"ok": True, "corsi": ["c", "d"], "studente": "", "entrato": False}
    # no anonymous registration any more (BrainMaster task 25478): a lesson wants the login
    assert esegui(lezioni.inizia("c")) == {"ok": False, "messaggio": lezioni.NON_ENTRATO}
    assert not chiamate("register") and not chiamate("suggest_action")
    r = esegui(lezioni.entra(" Mario@Example.org ", "password lunga"))
    assert r["ok"] and r["messaggio"] == "Logged in as mario@example.org" and r["account"]["entrato"]
    assert corpo("login") == {"email": "Mario@Example.org", "password": "password lunga"}
    assert esegui(lezioni.corsi())["studente"] == "mario@example.org"
    r = esegui(lezioni.inizia("c"))
    assert r["ok"] and config.id_student == "usr_1" and config.api_key == "chiave"
    salvato = json.loads((cartelle / "data" / "config.json").read_text(encoding="utf-8"))
    assert salvato["id_student"] == "usr_1" and salvato["api_key"] == "chiave"
    assert salvato["student_email"] == "mario@example.org" and "password lunga" not in json.dumps(salvato)
    _, kw = chiamate("suggest_action")[0]
    assert kw["headers"]["X-Student-Id"] == "usr_1" and kw["headers"]["X-Api-Key"] == "chiave"
    assert corpo("suggest_action") == {"id_course": "c", "id_student": "usr_1"}
    # logged in once: the key stays for the next lessons
    esegui(lezioni.inizia("c"))
    assert len(chiamate("login")) == 1


def test_a_lesson_as_the_desktop(servizio):
    r = esegui(lezioni.inizia("c", num_mosse=0))
    s = r["stato"]
    assert s["fase"] == "risolvi" and s["lezione"] == "L1" and s["nero_sotto"] and s["tratto"] == "b"
    assert s["tocca"] == "Black" and s["descrizione"] == "New questions"
    assert (s["domande"], s["totale"], s["giuste"], s["da_ripetere"]) == (1, 2, 0, 0)
    assert not lezioni.soluzione()["ok"]          # no solution on a new question
    assert lezioni.pgn().startswith('[Event "BrainMaster c"]')     # Shift+P: the moves of the question
    # D1 right at the first try
    r = lezioni.mossa("b8", "c6")
    assert r["esito"] == "giusta" and r["stato"]["messaggio"] == "Right" and r["stato"]["fase"] == "continua"
    # D2: wrong, the right move is shown, then asked again at once
    r = esegui(lezioni.prossima())
    assert r["stato"]["nero_sotto"] and r["stato"]["nuova"] and r["stato"]["restanti"] == 0
    r = lezioni.mossa("e7", "e5")
    assert r["esito"] == "sbagliata"
    assert r["stato"]["messaggio"] == "Not the right move: the right one is d5"
    assert lezioni.ritira()["stato"]["fen"].split()[0] == "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR"
    assert lezioni.stato()["da_ripetere"] == 1
    assert lezioni.soluzione()["stato"]["messaggio"] == "Solution: d5"
    assert lezioni.mossa("d7", "d5")["stato"]["messaggio"] == "Right"     # 1 of 3: back in the queue
    r = esegui(lezioni.prossima())
    assert r["stato"]["test"] == "c-1" and r["stato"]["restanti"] == 0 and not r["stato"]["nuova"]
    assert lezioni.mossa("d7", "d5")["stato"]["messaggio"] == "Right"     # 2 of 3
    esegui(lezioni.prossima())
    assert lezioni.mossa("d7", "d5")["stato"]["messaggio"] == "Position solved"
    r = esegui(lezioni.prossima())
    assert r["stato"]["fase"] == "fine"
    assert r["stato"]["messaggio"] == "Lesson over: 1 right at the first try out of 2. Answers saved on BrainMaster"
    inviato = corpo("give_answers")
    assert inviato["id_course"] == "c" and inviato["id_student"] == "usr_1" and inviato["action"] == 1
    risposte = {a["id_question"]: a for a in inviato["answers"]}
    assert risposte["111"]["result"] == 1 and risposte["222"]["result"] == 0
    assert set(risposte["111"]) == {"adate", "id_question", "result", "timeElapsed", "notesTime"}
    assert not r["stato"]["da_inviare"]


def test_end_lesson_sends_only_the_answers_given(servizio):
    esegui(lezioni.inizia("c"))
    lezioni.mossa("a7", "a6")                     # D1 wrong
    lezioni.ritira()
    r = esegui(lezioni.esci())
    assert r["stato"]["fase"] == "fine" and r["stato"]["messaggio"] == "Lesson over: 0 right at the first try out of 1. Answers saved on BrainMaster"
    assert [a["id_question"] for a in corpo("give_answers")["answers"]] == ["111"]


def test_end_lesson_before_any_answer_sends_nothing(servizio):
    esegui(lezioni.inizia("c"))
    r = esegui(lezioni.esci())
    assert not chiamate("give_answers")
    assert r["stato"]["messaggio"] == "Lesson over: no question answered, nothing to save"


def test_answers_not_saved_are_kept_to_send_again(servizio):
    servizio[BM + "give_answers"] = (500, "Internal Server Error")
    esegui(lezioni.inizia("c"))
    lezioni.mossa("b8", "c6")
    r = esegui(lezioni.esci())
    assert r["stato"]["da_inviare"]
    assert r["stato"]["messaggio"].startswith("Lesson over: 1 right at the first try out of 1. BrainMaster could not save the answers (500)")
    assert not esegui(lezioni.inizia("c"))["ok"]  # not a new lesson before the answers are saved
    servizio[BM + "give_answers"] = (200, {"message": "Operation successful"})
    r = esegui(lezioni.invia())
    assert r["ok"] and not r["stato"]["da_inviare"] and r["stato"]["messaggio"] == "Answers saved on BrainMaster (1)"
    assert corpo("give_answers", 0) == corpo("give_answers", 1)


def test_nothing_to_practice_and_service_not_reachable(servizio, monkeypatch):
    servizio[BM + "suggest_action"] = (400, {"error": "No suggestion available for the student usr_1 in the course c"})
    assert esegui(lezioni.inizia("c")) == {"ok": False, "messaggio": "No test to practice right now for this course",
                                           "nuova_lezione": None}
    servizio[BM + "suggest_action"] = (200, {"action": 0, "description": "No test available at the moment.", "questions": []})
    assert esegui(lezioni.inizia("c"))["messaggio"] == "No test to practice right now for this course"
    servizio[BM + "suggest_action"] = (401, {"error": "invalid api key"})
    assert esegui(lezioni.inizia("c"))["messaggio"] == "BrainMaster refused to suggest a test: invalid api key"
    servizio.clear()
    r = esegui(lezioni.inizia("c"))
    assert not r["ok"] and r["messaggio"].startswith("BrainMaster cannot be reached at http://bm.test/api/")
    monkeypatch.setattr(config, "id_student", "")
    assert esegui(lezioni.inizia("c"))["messaggio"] == lezioni.NON_ENTRATO       # no login: nothing is called
    monkeypatch.setitem(lezioni.PREDEFINITO, "url", "")
    assert esegui(lezioni.inizia("c"))["messaggio"] == lezioni.NESSUN_SERVIZIO == "BrainMaster is not available on this site yet"
    assert esegui(lezioni.corsi())["messaggio"] == lezioni.NESSUN_SERVIZIO


def test_only_the_site_brainmaster_is_used(servizio, monkeypatch):
    """The address is the site's (web/sito.json), not a choice of the user
    (Nino, 28/12/2026): one in a config.json from the desktop is not used, and
    Setup has no field for it."""
    assert lezioni.servizio() == {"indirizzo": BM, "admin": False}
    monkeypatch.setattr(config, "base_url", "http://altro.test/api/")
    monkeypatch.setattr(config, "admin_token", "segreto")
    assert lezioni.servizio() == {"indirizzo": BM, "admin": True}
    assert esegui(lezioni.corsi())["corsi"] == ["c", "d"]
    assert "base_url" not in archivio.IMPOSTAZIONI and "base_url" not in archivio.impostazioni()


def test_a_new_lesson_is_unlocked_when_suggested(servizio, cartelle):
    servizio[BM + "suggest_new_lesson"] = (200, {"result": True})
    servizio[BM + "unlock_lesson"] = (200, {"message": "Ok"})
    (cartelle / "data" / "lessons_c.json").write_text(json.dumps({"1": "Italian", "2": "Spanish"}), encoding="utf-8")
    r = esegui(lezioni.inizia("c"))
    assert r["stato"]["nuova_lezione"] == "Italian"
    assert corpo("unlock_lesson") == {"id_lesson": "cItalian", "id_student": "usr_1", "id_course": "c"}
    esegui(lezioni.esci())
    esegui(lezioni.inizia("c"))
    assert corpo("unlock_lesson")["id_lesson"] == "cSpanish"
    sbloccate = json.loads((cartelle / "data" / "unlock_c.json").read_text(encoding="utf-8"))
    assert list(sbloccate) == ["Italian", "Spanish"]
    # a browser without the course's lessons has nothing to unlock
    os.remove(cartelle / "data" / "lessons_c.json")
    esegui(lezioni.esci())
    n = len(chiamate("unlock_lesson"))
    assert esegui(lezioni.inizia("c"))["ok"] and len(chiamate("unlock_lesson")) == n


def test_create_course_as_the_desktop(servizio, cartelle):
    scrivi_pgn(cartelle / "pgn", "Italian.pgn", '[Event "r"]\n\n1. e4 e5 2. Nf3 Nc6 3. Bc4 *\n')
    archivio.crea_base("c")
    assert lezioni.basi_con_lezioni() == []
    assert "unroll a PGN into it as lesson" in esegui(lezioni.crea_corso("c"))["messaggio"]
    archivio.srotola("Italian", "c", True, come_lezione=True)
    assert lezioni.basi_con_lezioni() == ["c"]
    config.admin_token = "segreto"
    servizio[BM + "create_course"] = (200, {"message": "Ok"})
    servizio[BM + "create_lesson"] = (200, {"message": "Ok"})
    servizio[BM + "add_question_OpenAnswer"] = (200, {"msg": "OK"})
    r = esegui(lezioni.crea_corso("c"))
    assert r == {"ok": True, "messaggio": "Base c added to BrainMaster: 1 lessons and 3 questions"}
    assert corpo("create_course") == {"id_course": "c", "description": "Chess course"}
    assert corpo("create_lesson") == {"id_lesson": "cItalian", "id_course": "c", "title": "Italian", "description": "Italian"}
    domanda = corpo("add_question_OpenAnswer", 0)
    assert domanda["id_course"] == "c" and domanda["id_lesson"] == "cItalian" and domanda["id_test"].startswith("c-")
    assert {corpo("add_question_OpenAnswer", k)["rightAnswer"] for k in range(3)} == {"e2e4", "g1f3", "f1c4"}
    assert all(kw["headers"]["X-Admin-Token"] == "segreto" for u, kw in RICHIESTE if u.startswith(BM))
    # again: everything is already there
    servizio[BM + "create_course"] = (400, {"error": "A course with a same id already exists"})
    servizio[BM + "create_lesson"] = (400, {"error": "lesson cItalian already exists"})
    servizio[BM + "add_question_OpenAnswer"] = (400, {"error": "question 1 already exists"})
    assert esegui(lezioni.crea_corso("c"))["messaggio"] == "Base c added to BrainMaster: 0 lessons and 0 questions, 4 already there"
    # without the right admin token
    servizio[BM + "create_course"] = (403, {"error": "admin token required"})
    r = esegui(lezioni.crea_corso("c"))
    assert r == {"ok": False, "messaggio": "BrainMaster refused to create the course: admin token required "
                                          "(0 lessons and 0 questions added)"}


def test_a_lesson_already_in_the_base_is_not_added_again(cartelle):
    """The desktop says so instead of «done» (PGN file as a BrainMaster lesson)."""
    import analyzer
    scrivi_pgn(cartelle / "pgn", "Italian.pgn", '[Event "r"]\n\n1. e4 e5 2. Nf3 *\n')
    archivio.crea_base("c")
    base = archivio.learningBases["c"]
    assert analyzer.unrollPgn_as_lesson("Italian.pgn", base, True) is True
    assert analyzer.unrollPgn_as_lesson("Italian.pgn", base, True) is False


def test_stop_during_create_course(servizio, cartelle, pagina):
    scrivi_pgn(cartelle / "pgn", "Italian.pgn", '[Event "r"]\n\n1. e4 e5 2. Nf3 *\n')
    archivio.crea_base("c")
    archivio.srotola("Italian", "c", True, come_lezione=True)
    for p in ("create_course", "create_lesson", "add_question_OpenAnswer"):
        servizio[BM + p] = (200, {"message": "Ok"})
    pagina.ferma = True
    r = esegui(lezioni.crea_corso("c"))
    assert r["messaggio"] == "Stopped: 1 lessons and 0 questions added; run it again to add the rest"


def test_a_new_site_address_forgets_the_old_registration(servizio, monkeypatch):
    """config.base_url keeps the service this browser is registered with: the
    same address of the site again keeps the registration, a new one forgets it."""
    monkeypatch.setattr(config, "api_key", "chiave")
    config.id_student = "usr_1"
    lezioni.predefinito(BM)
    assert config.id_student == "usr_1" and config.api_key == "chiave" and config.base_url == BM
    lezioni.predefinito("")                          # no address on the site: nothing forgotten
    assert config.id_student == "usr_1"
    lezioni.predefinito("http://altro.test/api")
    assert config.id_student == "" and config.api_key == "" and config.base_url == "http://altro.test/api/"


def test_the_account_register_log_in_and_log_out(servizio, cartelle):
    lezioni.esci_account()
    assert lezioni.account()["testo"].startswith("Not logged in")
    r = esegui(lezioni.iscriviti("mario@example.org", "Mario", "Rossi", "2001-04-05", "Novara",
                                 "password lunga", "password lunga"))
    assert r["ok"] and "sent a mail to mario@example.org" in r["messaggio"]
    assert corpo("register") == {"email": "mario@example.org", "first_name": "Mario", "last_name": "Rossi",
                                 "birth_date": "2001-04-05", "birth_place": "Novara", "password": "password lunga"}
    assert not lezioni.account()["entrato"]                  # registered, not logged in
    # the checks of the desktop, before anything is sent
    n = len(chiamate("register"))
    r = esegui(lezioni.iscriviti("mario@example.org", "Mario", "Rossi", "2001-04-05", "Novara", "corta", "corta"))
    assert r == {"ok": False, "messaggio": "The password needs at least 8 characters"}
    assert len(chiamate("register")) == n
    servizio[BM + "login"] = (403, {"error": "email not confirmed: open the link of the mail"})
    r = esegui(lezioni.entra("mario@example.org", "password lunga"))
    assert not r["ok"] and r["messaggio"].startswith("The email is not confirmed yet")
    servizio[BM + "login"] = (200, {"id_student": "usr_1", "api_key": "chiave"})
    assert esegui(lezioni.entra("mario@example.org", "password lunga"))["ok"]
    assert lezioni.account() == {"indirizzo": BM, "entrato": True, "email": "mario@example.org",
                                 "testo": "Logged in as mario@example.org"}
    r = lezioni.esci_account()
    assert r["ok"] and not r["account"]["entrato"] and config.api_key == ""
    salvato = json.loads((cartelle / "data" / "config.json").read_text(encoding="utf-8"))
    assert salvato["id_student"] == "" and salvato["api_key"] == ""


def test_every_call_of_the_page_to_the_lessons_exists():
    """pagina.js calls the lessons by name (chiama / chiamaSubito): each name is in lezioni.AZIONI."""
    import re
    pagina = os.path.join(os.path.dirname(__file__), "..", "..", "web", "js", "pagina.js")
    with open(pagina, encoding="utf-8") as f:
        nomi = set(re.findall(r'chiama(?:Subito)?\("lezioni",\s*"([^"]+)"', f.read()))
    assert {"account", "iscriviti", "entra", "esci_account"} <= nomi
    assert sorted(nomi - set(lezioni.AZIONI)) == []
