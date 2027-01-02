"""brainmaster_account.py -- the student's BrainMaster account, in Setup.

BrainMaster follows a student through the lessons, so it wants to know who the
student is (BrainMaster task 25478): Register once, free, with email, names,
date and place of birth and a password; BrainMaster sends a mail with a link to
confirm the email; then Log in gives the key of this computer. The password is
never kept: only the key, the student and the email, in config.json.

The checks, the calls and the messages are in BrainMaster.py; here the entries
of Setup and the two forms.
"""
from __future__ import annotations

import pygame_menu

import BrainMaster
import game_loop_common as glc
from config import config
from menu_helpers import add_menu_intro

NOTE_COLOR = (70, 80, 100)


def state_text() -> str:
    """The line under the BrainMaster heading of Setup."""
    if BrainMaster.logged_in():
        return f"Logged in as {config.student_email or config.id_student}"
    return "Not logged in: Register (free, once), then Log in to use the BrainMaster lessons"


def _form(title: str, width, height, intro: str) -> pygame_menu.Menu:
    menu = pygame_menu.Menu(height=height, theme=pygame_menu.themes.THEME_BLUE, title=title, width=width)
    add_menu_intro(menu, intro)
    return menu


def add_account_section(menu: pygame_menu.Menu, width, height) -> dict:
    """The state, and Log in / Register / Log out, under the BrainMaster heading
    of Setup. The buttons shown follow the state. Returns the two forms."""
    state = menu.add.label(state_text(), font_size=15, font_color=NOTE_COLOR, wordwrap=True)

    # ----------------------------------------------------------- log in
    login_menu = _form("Log in to BrainMaster", width, height,
                       "With the email and the password of your BrainMaster registration. "
                       "The password is not kept: this computer keeps only its key.")
    login_email = login_menu.add.text_input("Email: ", default=config.student_email or "", maxchar=254)
    login_password = login_menu.add.text_input("Password: ", default="", password=True, maxchar=128)

    def do_login():
        done, message = BrainMaster.login(login_email.get_value(), login_password.get_value())
        login_password.set_value("")
        glc.show_notice("Logged in" if done else "Not logged in", [message])
        refresh()
        if done:
            login_menu.reset(1)             # back to Setup

    login_menu.add.button("Log in", do_login)

    # ----------------------------------------------------------- register
    register_menu = _form("Register on BrainMaster", width, height,
                          "Free, once. BrainMaster sends a mail to your email: open its link to "
                          "confirm it, then Log in. Date of birth as year-month-day, for example "
                          "2001-04-05. The password needs at least "
                          f"{BrainMaster.MIN_PASSWORD} characters.")
    fields = {
        "email": register_menu.add.text_input("Email: ", default="", maxchar=254),
        "first_name": register_menu.add.text_input("First name: ", default="", maxchar=100),
        "last_name": register_menu.add.text_input("Last name: ", default="", maxchar=100),
        "birth_date": register_menu.add.text_input("Date of birth: ", default="", maxchar=10),
        "birth_place": register_menu.add.text_input("Place of birth: ", default="", maxchar=100),
        "password": register_menu.add.text_input("Password: ", default="", password=True, maxchar=128),
        "repeated": register_menu.add.text_input("Password again: ", default="", password=True, maxchar=128),
    }

    def do_register():
        values = {k: w.get_value() for k, w in fields.items()}
        done, message = BrainMaster.register(**values)
        fields["password"].set_value("")
        fields["repeated"].set_value("")
        glc.show_notice("Registered" if done else "Not registered", [message])
        if done:
            login_email.set_value(values["email"].strip())
            for widget in fields.values():
                widget.set_value("")
            register_menu.reset(1)

    register_menu.add.button("Register", do_register)

    # ----------------------------------------------------------- in Setup
    login_button = menu.add.button("Log in", login_menu)
    register_button = menu.add.button("Register (free)", register_menu)

    def do_logout():
        BrainMaster.logout()
        glc.show_notice("Logged out", ["This computer no longer has the BrainMaster key: Log in again to "
                                       "go on with the lessons."])
        refresh()

    logout_button = menu.add.button("Log out", do_logout)

    def refresh():
        state.set_title(state_text())
        logged = BrainMaster.logged_in()
        for button in (login_button, register_button):
            button.show() if not logged else button.hide()
        logout_button.show() if logged else logout_button.hide()

    refresh()
    return {"login": login_menu, "register": register_menu}
