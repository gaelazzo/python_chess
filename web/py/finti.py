"""Empty stand-ins for the desktop-only modules (pygame, pygame_menu, the window).

The desktop modes (modes/openings.py, modes/endgames.py, ...) mix two things: the
game loop, drawn with pygame, and pure logic (which base to use, how to judge a
move, which colour a repertoire trains). The page reuses the pure logic as it is:
these stand-ins only let those modules be imported in the browser, where there is
no pygame. Nothing the page calls ever touches them; if something did, it would
get an inert object instead of a crash.
"""
import importlib.abc
import importlib.machinery
import sys
import types

# Top-level names that exist only on the desktop. Every submodule
# (pygame_gui.windows.ui_file_dialog, PIL.Image, ...) is covered too.
DESKTOP = {
    "pygame", "pygame_menu", "pygame_gui", "pyperclip", "pyttsx3", "PIL", "numpy",
    "requests", "app_context", "BoardScreen", "toolbar", "menu_helpers",
    "game_loop_common", "save_load", "notation", "voce", "help_screen",
    "safe_font", "board_vision", "board_watch", "move_speech", "win32com",
}


class Inert:
    """Any attribute, call, iteration or truth test gives something harmless."""

    def __init__(self, name="inert"):
        self._name = name

    def __getattr__(self, attr):
        if attr.startswith("__") and attr.endswith("__"):
            raise AttributeError(attr)
        return Inert(f"{self._name}.{attr}")

    def __call__(self, *args, **kwargs):
        return Inert(f"{self._name}()")

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return False

    def __or__(self, other):
        return 0

    __ror__ = __and__ = __rand__ = __or__

    def __mro_entries__(self, bases):
        return (object,)

    def __repr__(self):
        return f"<inert {self._name}>"


class InertModule(types.ModuleType):
    def __getattr__(self, attr):
        if attr.startswith("__") and attr.endswith("__"):
            raise AttributeError(attr)
        value = Inert(f"{self.__name__}.{attr}")
        setattr(self, attr, value)
        return value


class _Finder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in DESKTOP:
            return importlib.machinery.ModuleSpec(fullname, self, is_package=True)
        return None

    def create_module(self, spec):
        module = InertModule(spec.name)
        module.__path__ = []
        return module

    def exec_module(self, module):
        pass


def install():
    if not any(isinstance(f, _Finder) for f in sys.meta_path):
        sys.meta_path.insert(0, _Finder())
