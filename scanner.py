"""scanner.py -- the pages of a book straight from a scanner, on Windows.

It goes through Windows' own scanning (WIA, Windows Image Acquisition): no
extra program and nothing to pay. The windows are those of Windows: the first
time the choice of the scanner (only when there is more than one), then for
every page the one of the scan, with the preview and the settings (colour,
resolution: 300 dpi reads the diagrams well). Each page is saved as a PNG in
the book's folder, where "Read the pages" finds it (book_import).

WIA is reached through comtypes, which the desktop program already carries
(the voice uses it). Elsewhere than on Windows, or without WIA, `available()`
is False and the menu leaves the button out. The web page has no scanner: a
browser cannot reach one.
"""
from __future__ import annotations

import os
import re
import sys

SCANNER = 1                                           # WiaDeviceType: ScannerDeviceType
FORMAT_PNG = "{B96B3CAF-0728-11D3-9D7B-0000F81EF32E}"  # wiaFormatPNG
UNSPECIFIED_INTENT = 0                                # the user picks colour or grey
MAXIMIZE_QUALITY = 131072                             # WiaImageBias
PAGE_NAME = "scan_{:03d}.png"


def _create(name: str):
    import comtypes.client
    return comtypes.client.CreateObject(name, dynamic=True)


def available(create=_create) -> bool:
    """Whether this computer can scan from the program: Windows with WIA."""
    if sys.platform != "win32":
        return False
    try:
        create("WIA.DeviceManager")
        return True
    except Exception:
        return False


def next_page_name(folder: str) -> str:
    """The name of the next scanned page of a folder: scan_001.png, scan_002.png...
    after the highest one already there (page names sort by their numbers)."""
    used = [int(m.group(1)) for f in (os.listdir(folder) if os.path.isdir(folder) else ())
            for m in [re.fullmatch(r"scan_(\d+)\.png", f, re.IGNORECASE)] if m]
    return PAGE_NAME.format(max(used, default=0) + 1)


class NoScanner(Exception):
    """Windows found no scanner (off, not connected, no driver)."""


class Scanner:
    """A scanner chosen once, then one page at a time."""

    def __init__(self, create=_create):
        self._create = create
        self._dialog = None
        self._device = None

    def choose(self) -> bool:
        """Windows' choice of the scanner (asked only when there is more than
        one). False if the user cancels; NoScanner when there is none."""
        self._dialog = self._create("WIA.CommonDialog")
        try:
            # ShowSelectDevice(DeviceType, AlwaysSelectDevice, CancelError)
            self._device = self._dialog.ShowSelectDevice(SCANNER, False, False)
        except Exception as e:                  # WIA_S_NO_DEVICE_AVAILABLE and the like
            raise NoScanner(str(e)) from e
        return self._device is not None

    def scan(self, path: str) -> bool:
        """Windows' window of the scan (preview, colour, resolution), then the
        page into `path` as a PNG. False if the user cancels."""
        # ShowSelectItems(Device, Intent, Bias, SingleSelect, UseCommonUI, CancelError)
        items = self._dialog.ShowSelectItems(self._device, UNSPECIFIED_INTENT, MAXIMIZE_QUALITY,
                                             True, True, False)
        if items is None or items.Count == 0:
            return False
        # ShowTransfer(Item, FormatID, CancelError)
        image = self._dialog.ShowTransfer(items.Item(1), FORMAT_PNG, False)
        if image is None:
            return False
        if str(image.FormatID).upper() != FORMAT_PNG:
            image = self._to_png(image)         # a driver that gives only BMP or JPEG
        if os.path.exists(path):
            os.remove(path)                     # SaveFile does not overwrite
        image.SaveFile(path)
        return True

    def _to_png(self, image):
        process = self._create("WIA.ImageProcess")
        process.Filters.Add(process.FilterInfos.Item("Convert").FilterID)
        process.Filters.Item(1).Properties.Item("FormatID").Value = FORMAT_PNG
        return process.Apply(image)
