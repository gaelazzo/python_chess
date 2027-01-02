"""The help of a mode over the whole window: every command, in groups, with its
icon, its key and what it does, taken from the toolbar buttons themselves (so a
new button appears here too), plus the commands that have only a key.

And the hint line under the engine: what the icon under the pointer does, at
once, or how to open this help.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, Iterable, List, Optional, Sequence, Tuple, Union

import pygame as p

import BoardScreen as BS
from toolbar import ToolbarAction, _load_icon

_BG = p.Color(232, 236, 244)
_TITLE = p.Color(40, 70, 120)
_GROUP = p.Color(40, 70, 120)
_KEY = p.Color(160, 80, 0)
_TEXT = p.Color(30, 30, 40)
_OFF = p.Color(150, 150, 160)
_RULE = p.Color(190, 200, 220)
_HINT_BG = p.Color(32, 36, 48)
_HINT_FG = p.Color(205, 212, 225)

HINT_HEIGHT = 22
IDLE_HINT = "Point at an icon to see what it does  ·  H or the right button: all the commands and keys"

_TOOLTIP = re.compile(r"^(.*?)\s*\(([^()]*)\)\s*(?:--\s*(.*?))?\s*$")


def split_tooltip(tooltip: str) -> Tuple[str, str, bool]:
    """"Open / load game (O) -- analysis only" -> ("Open / load game", "O", True);
    another note after "--" stays with the text: "Next position (N) -- after a
    correct answer" -> ("Next position, after a correct answer", "N", False)."""
    m = _TOOLTIP.match(tooltip or "")
    if not m:
        return (tooltip or "").strip(), "", False
    text, key, note = m.group(1).strip(), m.group(2).strip(), (m.group(3) or "").strip()
    if note == "analysis only":
        return text, key, True
    return (f"{text}, {note}" if note else text), key, False


@dataclass
class Row:
    icon: Optional[str]
    key: str
    text: str
    enabled: bool = True


# An entry of a group: the label of a toolbar button, or (key, text) for a
# command that has only a key.
Entry = Union[str, Tuple[str, str]]


def build_groups(actions: Iterable[ToolbarAction],
                 spec: Sequence[Tuple[str, Sequence[Entry]]]) -> List[Tuple[str, List[Row]]]:
    """The rows of each group. A button that is off now (e.g. analysis only,
    while playing the computer) is kept, greyed, with the reason."""
    by_label = {a.label: a for a in actions if a is not None}
    groups = []
    for title, entries in spec:
        rows = []
        for entry in entries:
            if isinstance(entry, str):
                action = by_label.get(entry)
                if action is None:
                    continue
                text, key, analysis_only = split_tooltip(action.tooltip)
                enabled = bool(action.enabled())
                if not enabled and analysis_only:
                    text += " (only in Analysis)"
                rows.append(Row(action.icon, key, text, enabled))
            else:
                key, text = entry
                rows.append(Row(None, key, text))
        if rows:
            groups.append((title, rows))
    return groups


def exercise_groups(actions: Iterable[ToolbarAction], commands) -> List[Tuple[str, List[Row]]]:
    """The help of an exercise: the buttons above the board, then the keys
    that have no button (`commands`: (key, text) pairs, as in the Commands box)."""
    actions = [a for a in actions if a is not None]
    spec = [("Buttons above the board", [a.label for a in actions])]
    with_button = {split_tooltip(a.tooltip)[1] for a in actions}
    spec.append(("Keys", [(key, text[:1].upper() + text[1:]) for key, text in commands
                          if key not in with_button and key != "H"]))   # H: in Help below
    spec.append(("Help", [("H", "This help"), ("Right button", "Hold it down: this help")]))
    return build_groups(actions, spec)


def _fit(font, text: str, width: int) -> str:
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


def _columns(groups, n: int = 2):
    """Whole groups in `n` columns, in order, as even as the groups allow."""
    sizes = [1 + len(rows) for _, rows in groups]
    total = sum(sizes)
    cols, current, used = [], [], 0
    for g, size in zip(groups, sizes):
        if current and len(cols) < n - 1 and used + size / 2 > total * (len(cols) + 1) / n:
            cols.append(current)
            current = []
        current.append(g)
        used += size
    cols.append(current)
    return cols


_fonts: dict = {}


def _font(size: int, bold: bool = False):
    if (size, bold) not in _fonts:
        _fonts[(size, bold)] = p.font.SysFont("Arial", size, bold=bold)
    return _fonts[(size, bold)]


def draw_help(surface, title: str, groups, footer: str) -> None:
    """Paint the help over the whole window."""
    w, h = surface.get_size()
    surface.fill(_BG)
    title_font = _font(24, True)
    group_font = _font(17, True)
    key_font = _font(15, True)
    text_font = _font(15)
    surface.blit(title_font.render(title, True, _TITLE), (20, 12))
    fs = text_font.render(footer, True, _TITLE)
    surface.blit(fs, (w - fs.get_width() - 20, 20))
    p.draw.line(surface, _RULE, (20, 48), (w - 20, 48))

    cols = _columns(groups)
    col_w = (w - 40) // len(cols)
    row_h = 24
    icon_size = 20
    key_w = 106
    for c, col in enumerate(cols):
        x = 20 + c * col_w
        y = 58
        for gtitle, rows in col:
            surface.blit(group_font.render(gtitle, True, _GROUP), (x, y))
            y += row_h + 4
            for row in rows:
                if y + row_h > h - 8:
                    break
                colour = _TEXT if row.enabled else _OFF
                if row.icon:
                    icon = _load_icon(row.icon, icon_size)
                    if icon is not None:
                        if not row.enabled:
                            icon = icon.copy()
                            icon.fill((255, 255, 255, 80), special_flags=p.BLEND_RGBA_MULT)
                        surface.blit(icon, (x, y + (row_h - icon_size) // 2 - 2))
                ks = key_font.render(row.key, True, _KEY if row.enabled else _OFF)
                surface.blit(ks, (x + icon_size + 8, y))
                text = _fit(text_font, row.text, col_w - icon_size - 8 - key_w - 12)
                surface.blit(text_font.render(text, True, colour), (x + icon_size + 8 + key_w, y))
                y += row_h
            y += 8


class HelpOverlay:
    """The help of a mode: shown over the whole window, and what was under it
    put back when it closes (the engine strip, the panels, everything)."""

    FOOTER = "H, Esc or a click: back to the board"
    HELD = "Let the right button go: back to the board"

    def __init__(self, title: str, groups_fn: Callable[[], list], footer: str = FOOTER):
        self.title = title
        self._groups_fn = groups_fn
        self.footer = footer
        self._under = None
        self._held = False         # opened by holding the right button down

    @property
    def shown(self) -> bool:
        return self._under is not None

    def show(self, surface, held: bool = False) -> None:
        """Open the help. `held`: opened by holding the right button down, so
        the last line says to let it go."""
        if self._under is None:
            self._under = surface.copy()
            self._held = held

    def hide(self, surface) -> None:
        if self._under is not None:
            surface.blit(self._under, (0, 0))
            self._under = None
            p.display.flip()

    def toggle(self, surface) -> None:
        self.hide(surface) if self.shown else self.show(surface)

    def draw(self, surface) -> None:
        draw_help(surface, self.title, self._groups_fn(), self.HELD if self._held else self.footer)
        p.display.flip()

    @staticmethod
    def closes(event) -> bool:
        """The events that close the help: H or Esc, a click, the right button let go."""
        return ((event.type == p.KEYDOWN and event.key in (p.K_h, p.K_ESCAPE))
                or (event.type == p.MOUSEBUTTONDOWN and event.button == 1)
                or (event.type == p.MOUSEBUTTONUP and event.button == 3))


def hint_rect() -> p.Rect:
    return p.Rect(BS.CPU_X, BS.CPU_Y + BS.CPU_HEIGHT - HINT_HEIGHT, BS.CPU_WIDTH, HINT_HEIGHT)


def hint_text(action: Optional[ToolbarAction]) -> str:
    """What the icon under the pointer does, or how to open the help."""
    if action is None:
        return IDLE_HINT
    text, key, analysis_only = split_tooltip(action.tooltip)
    line = f"{key}: {text}" if key else text
    if analysis_only and not action.enabled():
        line += "  (only in Analysis)"
    return line


def draw_toolbar_hint(surface, *toolbars) -> None:
    """The hint line for the first of `toolbars` with an icon under the pointer."""
    action = next((a for a in (tb.hovered_action() for tb in toolbars) if a is not None), None)
    draw_hint(surface, action)


def draw_hint(surface, action: Optional[ToolbarAction]) -> None:
    rect = hint_rect()
    surface.fill(_HINT_BG, rect)
    font = _font(14)
    text = _fit(font, hint_text(action), rect.width - 12)
    ts = font.render(text, True, _HINT_FG)
    surface.blit(ts, (rect.x + 6, rect.y + (rect.height - ts.get_height()) // 2))
