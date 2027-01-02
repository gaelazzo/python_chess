"""The strip under the board in the exercises: what to do now, and where the
player is (exercise_guide.Guide). It sits in the navigation strip, which the
exercise screens do not use; the analysis keeps its navigation toolbar there
and never sets a guide."""
import pygame as p

import BoardScreen as BS
from .base import Panel

_BACKGROUND = p.Color(32, 36, 48)
_TONES = {"play": p.Color("white"), "right": p.Color(120, 220, 120), "wrong": p.Color(255, 170, 80)}
_PROGRESS = p.Color(205, 212, 225)


class TaskPanel(Panel):
    """Two lines: the task (coloured by its tone) and the progress, each cut to
    the width of the strip."""

    def __init__(self, rect_fn, task_font, progress_font):
        super().__init__(rect_fn)
        self._task_font = task_font
        self._progress_font = progress_font

    def render(self, screen, guide) -> None:
        rect = self.rect
        p.draw.rect(screen, _BACKGROUND, rect)
        if guide is None or not self.visible:
            return
        prev_clip = screen.get_clip()
        screen.set_clip(rect)
        try:
            y = rect.y + 3
            for text, font, color in ((guide.task, self._task_font, _TONES.get(guide.tone, _TONES["play"])),
                                      (guide.progress, self._progress_font, _PROGRESS)):
                surf = font.render(_fit(text, font, rect.width - 12), True, color)
                screen.blit(surf, (rect.x + 6, y))
                y += surf.get_height()
        finally:
            screen.set_clip(prev_clip)


def _fit(text: str, font, width: int) -> str:
    """The text, cut with an ellipsis where it would not fit."""
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text + "…"


class CommandsPanel(Panel):
    """The keys of the exercise beside the board: a title, then each key (in
    yellow) with what it does, the text wrapped under it when long."""

    def __init__(self, rect_fn, font, title="Commands"):
        super().__init__(rect_fn, title)
        self._font = font

    # The rows of the list under the keys (BS.side_list): the colour of each state
    STATE_COLORS = {"now": (255, 220, 110), "done": (120, 235, 140), "skipped": (150, 150, 160),
                    "todo": (220, 220, 225)}

    def render(self, screen, commands) -> None:
        rect = self.clear(screen)
        if not commands or not self.visible:
            return
        font = self._font
        prev_clip = screen.get_clip()
        screen.set_clip(rect)
        try:
            x, y = rect.x + 6, rect.y + 6
            title = font.render(self.title, True, p.Color("cyan"))
            screen.blit(title, (x, y))
            y += title.get_height() + 6
            key_w = max(font.size(k)[0] for k, _ in commands) + 10
            text_w = rect.width - 12 - key_w
            for key, text in commands:
                screen.blit(font.render(key, True, p.Color(255, 220, 110)), (x, y))
                for line in _wrap(text, font, text_w):
                    screen.blit(font.render(line, True, p.Color("white")), (x + key_w, y))
                    y += font.get_height()
                y += 3
            if BS.side_list is not None:
                self._render_list(screen, x, y + 14, rect.width - 12, *BS.side_list)
        finally:
            screen.set_clip(prev_clip)

    def _render_list(self, screen, x, y, width, title, rows) -> None:
        font = self._font
        screen.blit(font.render(title, True, p.Color("cyan")), (x, y))
        y += font.get_height() + 6
        for text, state in rows:
            color = self.STATE_COLORS.get(state, self.STATE_COLORS["todo"])
            for line in _wrap(text, font, width):
                screen.blit(font.render(line, True, color), (x, y))
                y += font.get_height()
            y += 2


def _wrap(text: str, font, width: int) -> list:
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if line and font.size(trial)[0] > width:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + ([line] if line else [])
