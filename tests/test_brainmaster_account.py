"""The student's BrainMaster account (BrainMaster.py, brainmaster_account.py;
BrainMaster task 25478): the registration checked before it is sent, the
answers of the service told in plain words, the key of the login kept with
the email (never the password), Log out forgetting it, and the entries of
Setup following the state."""
import json

import pygame as p
import pytest

import BrainMaster
import brainmaster_account
from config import config

GOOD = ("mario@example.org", "Mario", "Rossi", "2001-04-05", "Novara", "password lunga", "password lunga")


class Answer:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self.text = json.dumps(body)

    def json(self):
        return json.loads(self.text)


@pytest.fixture
def service(monkeypatch):
    """requests.post of BrainMaster.py: what is sent, and the answer of each address."""
    sent, answers, saved = [], {}, []

    def post(url, json=None, headers=None, timeout=None):
        path = url.rsplit("/", 1)[-1]
        sent.append((path, json))
        status, body = answers[path]
        return Answer(status, body)

    monkeypatch.setattr(BrainMaster.requests, "post", post)
    monkeypatch.setattr(BrainMaster, "save_config", lambda: saved.append(dict(config.__dict__)))
    monkeypatch.setattr(BrainMaster, "_desktop_key", "")
    for key in ("id_student", "api_key", "student_email"):
        monkeypatch.setattr(config, key, "")
    monkeypatch.setattr(config, "base_url", "http://bm.test/api/")
    return sent, answers, saved


@pytest.mark.parametrize("changed, message", [
    (0, "Write the email"),
    (1, "Write the first name"),
    (4, "Write the place of birth"),
])
def test_an_empty_field_is_told_and_nothing_is_sent(service, changed, message):
    values = list(GOOD)
    values[changed] = "  "
    assert BrainMaster.register(*values) == (False, message)
    assert service[0] == []


@pytest.mark.parametrize("changed, value, message", [
    (0, "mario.example.org", "The email is not an email address"),
    (3, "05/04/2001", "Write the date of birth as year-month-day, for example 2001-04-05"),
    (3, "2999-01-01", "The date of birth is not right"),
    (5, "corta", "The password needs at least 8 characters"),
    (6, "un'altra password", "The two passwords are not the same"),
])
def test_a_wrong_field_is_told_and_nothing_is_sent(service, changed, value, message):
    values = list(GOOD)
    values[changed] = value
    assert BrainMaster.register(*values) == (False, message)
    assert service[0] == []


def test_the_registration_sends_the_fields_and_says_to_open_the_mail(service):
    sent, answers, saved = service
    answers["register"] = (200, {"registered": True, "mail_sent": True})
    done, message = BrainMaster.register(" mario@example.org ", *GOOD[1:])
    assert done and "sent a mail to mario@example.org" in message and "then Log in" in message
    assert sent == [("register", {"email": "mario@example.org", "first_name": "Mario", "last_name": "Rossi",
                                  "birth_date": "2001-04-05", "birth_place": "Novara", "password": "password lunga"})]
    assert saved == [] and not BrainMaster.logged_in()      # registered is not logged in


@pytest.mark.parametrize("status, body, done, message", [
    (200, {"registered": True, "mail_sent": False}, True, "This BrainMaster sends no mail yet"),
    (409, {"error": "email already registered"}, False, "This email is already registered: Log in"),
    (429, None, False, "Too many registrations from here: try again later"),
    (503, {"error": "the mail of confirmation cannot be sent now: try again later"}, False,
     "BrainMaster did not register you: the mail of confirmation cannot be sent now: try again later"),
])
def test_the_answers_of_the_registration(service, status, body, done, message):
    service[1]["register"] = (status, body)
    result = BrainMaster.register(*GOOD)
    assert result[0] == done and message in result[1]


def test_login_keeps_the_key_and_the_email_never_the_password(service):
    sent, answers, saved = service
    answers["login"] = (200, {"id_student": "usr_1", "api_key": "chiave"})
    assert BrainMaster.login(" Mario@Example.org ", "password lunga") == (True, "Logged in as mario@example.org")
    assert sent == [("login", {"email": "Mario@Example.org", "password": "password lunga"})]
    assert (config.id_student, config.api_key, config.student_email) == ("usr_1", "chiave", "mario@example.org")
    assert BrainMaster.logged_in() and len(saved) == 1
    assert "password lunga" not in json.dumps(saved[0])
    BrainMaster.logout()
    assert not BrainMaster.logged_in() and (config.id_student, config.api_key, config.student_email) == ("", "", "")
    assert len(saved) == 2


@pytest.mark.parametrize("status, body, message", [
    (401, {"error": "wrong email or password"}, "Wrong email or password"),
    (403, {"error": "email not confirmed: open the link of the mail"},
     "The email is not confirmed yet: open the link of the mail BrainMaster sent"),
    (403, {"error": "account disabled"}, "This account is disabled: ask whoever runs BrainMaster"),
    (429, None, "Too many tries: wait a minute and try again"),
])
def test_a_refused_login_keeps_nothing(service, status, body, message):
    service[1]["login"] = (status, body)
    assert BrainMaster.login("mario@example.org", "password lunga") == (False, message)
    assert not BrainMaster.logged_in() and service[2] == []


def test_without_the_address_or_the_fields_nothing_is_sent(service, monkeypatch):
    assert BrainMaster.login("", "x") == (False, "Write the email and the password")
    monkeypatch.setattr(config, "base_url", "")
    assert BrainMaster.login("a@b.it", "x") == (False, "The BrainMaster address is not set (Setup)")
    assert BrainMaster.register(*GOOD) == (False, "The BrainMaster address is not set (Setup)")
    assert service[0] == []


def test_a_service_that_does_not_answer_is_told(service, monkeypatch):
    def down(*a, **kw):
        raise ConnectionError("down")
    monkeypatch.setattr(BrainMaster.requests, "post", down)
    assert BrainMaster.login("a@b.it", "x")[1].startswith("BrainMaster does not answer")
    assert BrainMaster.register(*GOOD)[1].startswith("BrainMaster does not answer")


# ------------------------------------------------------------------ Setup

def _setup(monkeypatch):
    import pygame_menu
    p.init()
    p.display.set_mode((400, 300))
    menu = pygame_menu.Menu("Setup", 400, 300)
    notices = []
    monkeypatch.setattr(brainmaster_account.glc, "show_notice", lambda title, lines: notices.append((title, lines)))
    forms = brainmaster_account.add_account_section(menu, 400, 300)
    return menu, notices, forms


def _type(widget, text):
    """Write into a field: a password field of pygame_menu takes only keys, as typed."""
    if widget._password:
        for ch in text:
            widget._push_key_input(ch)
    else:
        widget.set_value(text)


def _visible_buttons(menu):
    return [w.get_title() for w in menu.get_widgets() if type(w).__name__ == "Button" and w.is_visible()]


def test_setup_shows_the_entries_of_the_state(service, monkeypatch):
    menu, notices, _ = _setup(monkeypatch)
    assert _visible_buttons(menu) == ["Log in", "Register (free)"]
    assert any("Not logged in" in w.get_title() for w in menu.get_widgets())
    monkeypatch.setattr(config, "id_student", "usr_1")
    monkeypatch.setattr(config, "api_key", "chiave")
    monkeypatch.setattr(config, "student_email", "mario@example.org")
    menu, notices, _ = _setup(monkeypatch)
    assert _visible_buttons(menu) == ["Log out"]
    assert any(w.get_title() == "Logged in as mario@example.org" for w in menu.get_widgets())
    [logout] = [w for w in menu.get_widgets() if type(w).__name__ == "Button" and w.get_title() == "Log out"]
    logout.apply()
    assert not BrainMaster.logged_in() and notices[-1][0] == "Logged out"
    assert _visible_buttons(menu) == ["Log in", "Register (free)"]


def test_the_login_form_logs_in_and_forgets_the_password(service, monkeypatch):
    service[1]["login"] = (200, {"id_student": "usr_1", "api_key": "chiave"})
    menu, notices, forms = _setup(monkeypatch)
    form = forms["login"]
    email, password = [w for w in form.get_widgets() if type(w).__name__ == "TextInput"]
    _type(email, "mario@example.org")
    _type(password, "password lunga")
    assert password.get_value() == "password lunga"
    [go] = [w for w in form.get_widgets() if type(w).__name__ == "Button" and w.get_title() == "Log in"]
    go.apply()
    assert notices == [("Logged in", ["Logged in as mario@example.org"])]
    assert password.get_value() == "" and BrainMaster.logged_in()
    assert _visible_buttons(menu) == ["Log out"]


def test_the_register_form_sends_and_then_fills_the_email_of_the_login(service, monkeypatch):
    sent, answers, _ = service
    answers["register"] = (200, {"registered": True, "mail_sent": True})
    menu, notices, forms = _setup(monkeypatch)
    fields = [w for w in forms["register"].get_widgets() if type(w).__name__ == "TextInput"]
    for widget, value in zip(fields, GOOD):
        _type(widget, value)
    [go] = [w for w in forms["register"].get_widgets() if type(w).__name__ == "Button" and w.get_title() == "Register"]
    go.apply()
    assert notices[-1][0] == "Registered" and sent[-1][0] == "register"
    assert all(w.get_value() == "" for w in fields)
    login_email = [w for w in forms["login"].get_widgets() if type(w).__name__ == "TextInput"][0]
    assert login_email.get_value() == "mario@example.org" and not BrainMaster.logged_in()
