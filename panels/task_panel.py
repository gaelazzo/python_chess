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
