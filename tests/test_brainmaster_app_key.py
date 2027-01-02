"""The BrainMaster key of the desktop (BrainMaster.desktop_key, from the file
that comes with the installed program): every call of BrainMaster.py sends it
as X-App-Key -- register, login and list_courses included, as a server with
require_auth on wants -- and with no key nothing is added."""
import json
from datetime import datetime

import pytest

import BrainMaster
from config import config


class Risposta:
    def __init__(self, status_code, corpo):
        self.status_code = status_code
        self.text = json.dumps(corpo)

    def json(self):
        return json.loads(self.text)


ANSWERS = {
    "register": {"registered": True, "mail_sent": True},
    "login": {"id_student": "usr_9", "api_key": "dispositivo"},
    "create_course": {}, "create_lesson": {}, "add_question_OpenAnswer": {},
    "unlock_lesson": {"message": "Ok"},
    "suggest_action": {"action": 0, "description": "No test available at the moment.", "questions": []},
    "give_answers": {"ok": True},
    "list_courses": ["c"],
    "suggest_new_lesson": {"result": False},
}


@pytest.fixture
def servizio(monkeypatch):
    """requests.post and requests.get of BrainMaster.py: the headers of every call."""
    chiamate = []

    def risposta(url, headers=None, **kw):
        percorso = url.rsplit("/", 1)[-1]
        chiamate.append((percorso, dict(headers or {})))
        return Risposta(200, ANSWERS[percorso])

    monkeypatch.setattr(BrainMaster.requests, "post", risposta)
    monkeypatch.setattr(BrainMaster.requests, "get", risposta)
    monkeypatch.setattr(BrainMaster, "save_config", lambda: None)
    monkeypatch.setattr(config, "base_url", "http://bm.test/api/")
    monkeypatch.setattr(config, "id_student", "")
    monkeypatch.setattr(config, "api_key", "")
    monkeypatch.setattr(config, "student_email", "")
    monkeypatch.setattr(config, "admin_token", "autore")
    return chiamate


def _every_call():
    assert BrainMaster.register("a@b.it", "A", "B", "2001-04-05", "Novara", "password lunga", "password lunga")[0]
    assert BrainMaster.login("a@b.it", "password lunga")[0]
    BrainMaster.create_course("c")
    BrainMaster.create_lesson("cL", "c", "L", "L")
    BrainMaster.add_question("c", "c-1", "cL", "1", "L", "L", "e2e4", "no", "e7e5")
    BrainMaster.unlock_lesson("c", "usr_9", "cL")
    BrainMaster.ask_for_quiz("c", "usr_9")
    BrainMaster.give_answers("c", 2, [BrainMaster.AnswerData(datetime(2026, 12, 31), "1", 1, 5, 0)])
    assert BrainMaster.list_courses() == ["c"]
    BrainMaster.unlock_new_lesson("c")


EVERY_PATH = ["register", "login", "create_course", "create_lesson", "add_question_OpenAnswer", "unlock_lesson",
              "suggest_action", "give_answers", "list_courses", "suggest_new_lesson"]


def test_with_the_key_every_call_sends_it(servizio, monkeypatch):
    monkeypatch.setattr(BrainMaster, "_desktop_key", "chiave-app")
    _every_call()
    assert [p for p, _ in servizio] == EVERY_PATH
    assert all(h.get("X-App-Key") == "chiave-app" for _, h in servizio)
    # the other headers are still there
    sent = dict(servizio)
    assert sent["create_course"]["X-Admin-Token"] == "autore"
    assert sent["suggest_action"]["X-Student-Id"] == "usr_9" and sent["suggest_action"]["X-Api-Key"] == "dispositivo"


def test_without_the_key_nothing_is_added(servizio, monkeypatch):
    monkeypatch.setattr(BrainMaster, "_desktop_key", "")
    _every_call()
    assert [p for p, _ in servizio] == EVERY_PATH
    assert not any("X-App-Key" in h for _, h in servizio)
    sent = dict(servizio)
    assert sent["register"] == {} and sent["login"] == {} and sent["list_courses"] == {}      # as before
    assert sent["create_course"] == {"X-Admin-Token": "autore"}


def test_the_student_headers_the_web_uses_do_not_carry_the_key(monkeypatch):
    monkeypatch.setattr(BrainMaster, "_desktop_key", "chiave-app")
    monkeypatch.setattr(config, "id_student", "usr_1")
    monkeypatch.setattr(config, "api_key", "k")
    assert BrainMaster._student_headers() == {"X-Student-Id": "usr_1", "X-Api-Key": "k"}


def test_the_key_comes_from_the_file_next_to_the_program(tmp_path, monkeypatch):
    monkeypatch.setattr(BrainMaster, "BASE_PATH", str(tmp_path))
    monkeypatch.setattr(BrainMaster, "_desktop_key", None)
    assert BrainMaster.desktop_key() == ""                  # no file: no key
    monkeypatch.setattr(BrainMaster, "_desktop_key", None)
    (tmp_path / BrainMaster.DESKTOP_KEY_FILE).write_text("chiave-del-desktop\n", encoding="utf-8")
    assert BrainMaster.desktop_key() == "chiave-del-desktop"
    assert BrainMaster._app_headers({"X-Admin-Token": "a"}) == {"X-Admin-Token": "a", "X-App-Key": "chiave-del-desktop"}


def test_the_key_is_not_a_setting():
    import config as cfg
    assert "app_key" not in cfg.DEFAULT_CONFIG
