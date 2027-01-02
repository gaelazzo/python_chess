"""BrainMaster lessons on the desktop when the service has nothing to propose
(BrainMaster.ask_for_quiz, BrainMaster.unlock_new_lesson,
modes/brainmaster.playBrainMaster), with the answers of the real service:

* a student with no data in the course: 400 {"error": "No suggestion available ..."};
* nothing to review: 200 {"action": 0, "description": "No test available at the
  moment.", "questions": []} -- and give_answers refuses action 0;
* a course created elsewhere: no lessons_<course>.json on this machine.
"""
import json

import pytest

import BrainMaster
import modes.brainmaster as MB
from config import config


class Risposta:
    def __init__(self, status_code, corpo):
        self.status_code = status_code
        self.text = corpo if isinstance(corpo, str) else json.dumps(corpo)

    def json(self):
        return json.loads(self.text)


@pytest.fixture
def servizio(monkeypatch):
    """requests.post of BrainMaster.py answered by {path: Risposta}."""
    risposte, chiamate = {}, []

    def post(url, json=None, headers=None, **kw):
        percorso = url.rsplit("/", 1)[-1]
        chiamate.append((percorso, json))
        return risposte[percorso]

    monkeypatch.setattr(BrainMaster.requests, "post", post)
    monkeypatch.setattr(config, "base_url", "http://bm.test/api/")
    monkeypatch.setattr(config, "id_student", "usr_1")
    monkeypatch.setattr(config, "api_key", "chiave")
    return risposte, chiamate


NESSUN_SUGGERIMENTO = {"error": "No suggestion available for the student usr_1 in the course c"}


def test_no_suggestion_is_an_answer_not_a_service_error(servizio):
    risposte, _ = servizio
    risposte["suggest_action"] = Risposta(400, NESSUN_SUGGERIMENTO)
    assert BrainMaster.ask_for_quiz("c", "usr_1") == NESSUN_SUGGERIMENTO
    risposte["suggest_action"] = Risposta(200, NESSUN_SUGGERIMENTO)
    assert BrainMaster.ask_for_quiz("c", "usr_1") == NESSUN_SUGGERIMENTO
    # a real error is still None
    risposte["suggest_action"] = Risposta(400, {"error": "id_course must be a course id"})
    assert BrainMaster.ask_for_quiz("c", "usr_1") is None
    risposte["suggest_action"] = Risposta(500, "Internal Server Error")
    assert BrainMaster.ask_for_quiz("c", "usr_1") is None


def test_unlock_without_the_lessons_of_the_course(servizio, tmp_path, monkeypatch):
    risposte, chiamate = servizio
    monkeypatch.setattr(BrainMaster, "DATA_FOLDER", str(tmp_path))
    risposte["suggest_new_lesson"] = Risposta(200, {"result": True})
    assert BrainMaster.unlock_new_lesson("c") is None
    assert [c for c, _ in chiamate] == ["suggest_new_lesson"]
    assert not (tmp_path / "unlock_c.json").exists()
    # with the lessons, the first one is unlocked as before
    (tmp_path / "lessons_c.json").write_text(json.dumps({"1": "Italian"}), encoding="utf-8")
    risposte["unlock_lesson"] = Risposta(200, {"message": "Ok"})
    assert BrainMaster.unlock_new_lesson("c") == "Italian"
    assert chiamate[-1] == ("unlock_lesson", {"id_lesson": "cItalian", "id_student": "usr_1", "id_course": "c"})


class Schermo:
    """app and BoardScreen of the mode: what it writes on the screen."""

    def __init__(self):
        self.testi = []

    def drawEndGameText(self, screen, gs, testo, **kw):
        self.testi.append(testo)

    def __getattr__(self, nome):
        return lambda *a, **kw: None


@pytest.fixture
def lezione(monkeypatch):
    schermo = Schermo()
    inviate, giocate = [], []
    monkeypatch.setattr(MB, "BS", schermo)
    monkeypatch.setattr(MB, "app", schermo)
    monkeypatch.setattr(MB.UCIEngines, "stop_analysis", lambda: None)
    monkeypatch.setattr(MB.config, "base_url", "http://bm.test/api/")
    monkeypatch.setattr(MB.BrainMaster, "logged_in", lambda: True)
    monkeypatch.setattr(MB, "unlock_new_lesson", lambda corso: None)
    monkeypatch.setattr(MB, "give_answers", lambda *a: inviate.append(a))
    monkeypatch.setattr(MB, "playBrainMasterSet", lambda domande: giocate.append(domande) or {})
    # the notices that wait for a key: their title
    monkeypatch.setattr(MB.glc, "show_notice", lambda titolo, righe: schermo.testi.append(titolo))
    return schermo, inviate, giocate


@pytest.mark.parametrize("risposta", [
    NESSUN_SUGGERIMENTO,
    {"action": 0, "description": "No test available at the moment.", "questions": []},
])
def test_nothing_to_practice_shows_it_and_sends_nothing(lezione, monkeypatch, risposta):
    schermo, inviate, giocate = lezione
    monkeypatch.setattr(MB, "ask_for_quiz", lambda corso, studente: risposta)
    MB.playBrainMaster("c")
    assert schermo.testi[-1] == "No questions to answer now in c"
    assert not giocate and not inviate


def test_a_service_error_is_still_shown_as_such(lezione, monkeypatch):
    schermo, inviate, giocate = lezione
    monkeypatch.setattr(MB, "ask_for_quiz", lambda corso, studente: None)
    MB.playBrainMaster("c")
    assert schermo.testi[-1] == "BrainMaster does not answer"
    assert not giocate and not inviate


def test_a_quiz_is_played_and_its_answers_sent(lezione, monkeypatch):
    schermo, inviate, giocate = lezione
    domanda = {"id_question": "1", "id_test": "c-1", "id_lesson": "cL", "question": "e2e4", "rightAnswer": "e7e5"}
    monkeypatch.setattr(MB, "ask_for_quiz", lambda corso, studente: {"action": 2, "description": "x", "questions": [domanda]})
    MB.playBrainMaster("c")
    assert giocate == [[domanda]] and inviate == [("c", 2, [])]
