"""The pages of a book from the scanner (scanner.py, book_import.scan_pages),
with a fake WIA: no real scanner and no Windows window."""
import os

import pygame as p
import pytest

import book_import
import scanner


class FakeImage:
    def __init__(self, fmt=scanner.FORMAT_PNG, data=b"png"):
        self.FormatID = fmt
        self.data = data

    def SaveFile(self, path):
        if os.path.exists(path):
            raise OSError("exists")             # WIA does not overwrite
        with open(path, "wb") as f:
            f.write(self.data)


class FakeItems:
    def __init__(self, n=1):
        self.Count = n

    def Item(self, i):
        return "item"


class FakeDialog:
    """WIA.CommonDialog: the user's answers, page after page."""
    def __init__(self, device="scanner", pages=(), no_device=False):
        self.device, self.pages, self.no_device = device, list(pages), no_device
        self.calls = []

    def ShowSelectDevice(self, kind, always, cancel_error):
        self.calls.append(("device", kind, always, cancel_error))
        if self.no_device:
            raise Exception("WIA_S_NO_DEVICE_AVAILABLE")
        return self.device

    def ShowSelectItems(self, device, intent, bias, single, common_ui, cancel_error):
        self.calls.append(("items", device, single, common_ui, cancel_error))
        return FakeItems() if self.pages else None

    def ShowTransfer(self, item, fmt, cancel_error):
        self.calls.append(("transfer", fmt))
        page = self.pages.pop(0)
        if isinstance(page, Exception):
            raise page
        return page


def _factory(dialog, converted=None):
    def create(name):
        if name == "WIA.CommonDialog":
            return dialog
        if name == "WIA.ImageProcess":
            return converted
        return object()
    return create


def test_the_pages_are_numbered_after_those_already_there(tmp_path):
    assert scanner.next_page_name(str(tmp_path)) == "scan_001.png"
    for f in ("scan_001.png", "scan_007.PNG", "page 12.jpg", "scan_x.png"):
        (tmp_path / f).write_bytes(b"")
    assert scanner.next_page_name(str(tmp_path)) == "scan_008.png"
    assert scanner.next_page_name(str(tmp_path / "missing")) == "scan_001.png"


def test_a_page_is_saved_as_png_in_the_given_file(tmp_path):
    dialog = FakeDialog(pages=[FakeImage(data=b"page one")])
    s = scanner.Scanner(_factory(dialog))
    assert s.choose()
    assert s.scan(str(tmp_path / "scan_001.png"))
    assert (tmp_path / "scan_001.png").read_bytes() == b"page one"
    assert dialog.calls[0] == ("device", scanner.SCANNER, False, False)   # no error on cancel
    assert dialog.calls[1][2:] == (True, True, False)   # one item, Windows' window, no error
    assert dialog.calls[2] == ("transfer", scanner.FORMAT_PNG)


def test_cancelling_the_choice_or_the_scan_saves_nothing(tmp_path):
    s = scanner.Scanner(_factory(FakeDialog(device=None)))
    assert not s.choose()
    s = scanner.Scanner(_factory(FakeDialog(pages=[])))
    assert s.choose()
    assert not s.scan(str(tmp_path / "scan_001.png"))
    assert not os.listdir(tmp_path)


def test_no_scanner_is_told_apart(tmp_path):
    s = scanner.Scanner(_factory(FakeDialog(no_device=True)))
    with pytest.raises(scanner.NoScanner):
        s.choose()


def test_a_page_not_in_png_is_converted(tmp_path):
    class Process:
        def __init__(self):
            self.applied = None
            prop = type("P", (), {"Value": None})()
            self.prop = prop
            filt = type("F", (), {"Properties": type("Ps", (), {"Item": lambda _s, n: prop})()})()
            self.Filters = type("Fs", (), {"Add": lambda _s, fid: None, "Item": lambda _s, i: filt})()
            info = type("I", (), {"FilterID": "convert-id"})()
            self.FilterInfos = type("Is", (), {"Item": lambda _s, n: info})()

        def Apply(self, image):
            self.applied = image
            return FakeImage(data=b"converted")

    process = Process()
    bmp = FakeImage(fmt="{B96B3CAB-0728-11D3-9D7B-0000F81EF32E}")
    s = scanner.Scanner(_factory(FakeDialog(pages=[bmp]), process))
    s.choose()
    assert s.scan(str(tmp_path / "scan_001.png"))
    assert process.applied is bmp and process.prop.Value == scanner.FORMAT_PNG
    assert (tmp_path / "scan_001.png").read_bytes() == b"converted"


def test_available_only_on_windows_with_wia(monkeypatch):
    def broken(name):
        raise OSError("no WIA")
    monkeypatch.setattr(scanner.sys, "platform", "linux")
    assert not scanner.available(lambda name: object())
    monkeypatch.setattr(scanner.sys, "platform", "win32")
    assert scanner.available(lambda name: object())
    assert not scanner.available(broken)


# ------------------------------------------------------- the book's menu

class FakeDevice:
    """scanner.Scanner as the menu uses it."""
    def __init__(self, pages, chosen=True, fail=None):
        self.pages, self.chosen, self.fail = pages, chosen, fail

    def choose(self):
        if self.fail == "choose":
            raise scanner.NoScanner("none")
        return self.chosen

    def scan(self, path):
        if not self.pages:
            return False
        page = self.pages.pop(0)
        if page == "error":
            raise RuntimeError("paper jam")
        with open(path, "wb") as f:
            f.write(page)
        return True


@pytest.fixture
def book(tmp_path, monkeypatch):
    p.init()
    p.display.set_mode((400, 300))
    monkeypatch.setattr(book_import, "BOOKS_FOLDER", str(tmp_path))
    said = {"messages": [], "notices": [], "asked": []}
    monkeypatch.setattr(book_import, "_message", lambda text, seconds=2.0: said["messages"].append(text))
    monkeypatch.setattr(book_import.glc, "show_notice", lambda title, lines: said["notices"].append(title))
    return tmp_path, said


def _answers(monkeypatch, said, answers):
    def ask(page, saved):
        said["asked"].append(page)
        return answers.pop(0)
    monkeypatch.setattr(book_import, "_ask_next_page", ask)


def test_the_pages_go_into_the_book_folder_until_the_user_says_done(book, monkeypatch):
    folder, said = book
    os.makedirs(folder / "My book")
    (folder / "My book" / "scan_002.png").write_bytes(b"old")
    _answers(monkeypatch, said, [True, False])
    device = FakeDevice([b"one", b"two", b"three"])
    assert book_import.scan_pages(" My book? ", device) == 2
    assert sorted(os.listdir(folder / "My book")) == ["scan_002.png", "scan_003.png", "scan_004.png"]
    assert said["asked"] == ["scan_003.png", "scan_004.png"]
    assert said["messages"] == ["2 pages of My book scanned: now Read the pages"]
    assert device.pages == [b"three"]


def test_closing_the_window_of_the_scan_ends_without_asking(book, monkeypatch):
    folder, said = book
    _answers(monkeypatch, said, [True])
    assert book_import.scan_pages("Book", FakeDevice([b"one"])) == 1
    assert said["asked"] == ["scan_001.png"]       # after the page, the scan window is closed
    assert said["messages"] == ["1 page of Book scanned: now Read the pages"]


def test_without_a_name_or_a_scanner_nothing_is_saved(book, monkeypatch):
    folder, said = book
    assert book_import.scan_pages("  ", FakeDevice([b"one"])) == 0
    assert said["messages"] == ["Write the name of the book first"]
    assert book_import.scan_pages("Book", FakeDevice([b"one"], chosen=False)) == 0
    assert book_import.scan_pages("Book", FakeDevice([b"one"], fail="choose")) == 0
    assert said["notices"] == ["No scanner found"]
    assert os.listdir(folder / "Book") == []


def test_a_scanner_stopping_keeps_the_pages_already_scanned(book, monkeypatch):
    folder, said = book
    _answers(monkeypatch, said, [True, True])
    assert book_import.scan_pages("Book", FakeDevice([b"one", "error"])) == 1
    assert said["notices"] == ["The scanner stopped"]
    assert os.listdir(folder / "Book") == ["scan_001.png"]


def _buttons(menu):
    return [w.get_title() for w in menu.get_widgets() if type(w).__name__ == "Button"]


def test_the_button_is_there_only_when_the_computer_can_scan(monkeypatch):
    p.init()
    p.display.set_mode((400, 300))
    monkeypatch.setattr(scanner, "available", lambda: True)
    assert "Scan pages" in _buttons(book_import.buildBookImportMenu(400, 300))
    monkeypatch.setattr(scanner, "available", lambda: False)
    assert "Scan pages" not in _buttons(book_import.buildBookImportMenu(400, 300))
