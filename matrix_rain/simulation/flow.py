from __future__ import annotations

import random
from collections import deque
from dataclasses import dataclass, field

from ..glyph_catalog import GLYPHS
from ..model import ColorId, PacketEvent
from .colors import PROTOCOL_COLORS
from .grid import GridState
from .speed import scale_value


@dataclass
class Flow:
    stream_id: int
    event: PacketEvent
    col: int
    row: int = -1
    glyph: str = "0"
    color_id: ColorId = ColorId.TCP
    step_interval: float = 0.1
    accumulator: float = 0.0
    glyph_switch_timer: float = 0.0
    glyph_switch_interval: float = 2.0
    alive: bool = True
    trail: deque[str] = field(default_factory=lambda: deque(maxlen=30))

    @classmethod
    def from_event(cls, stream_id: int, event: PacketEvent, col: int) -> "Flow":
        length = event.packet_length if event.packet_length is not None else event.summary_length

        # Preserve the original visual speed mapping from main.py initially.
        speed = scale_value(
            length,
            (min(random.randint(50, 250), length), max(length, 500)),
            (0.01, 1.5),
        )
        step_interval = max(0.003, speed / 3.0)

        return cls(
            stream_id=stream_id,
            event=event,
            col=col,
            glyph=random.choice(GLYPHS),
            color_id=PROTOCOL_COLORS.get(event.protocol, ColorId.OTHER),
            step_interval=step_interval,
            glyph_switch_interval=random.uniform(2.0, 3.0),
        )

    def update(self, dt: float, grid: GridState) -> None:
        self.accumulator += dt
        self.glyph_switch_timer += dt

        if self.glyph_switch_timer >= self.glyph_switch_interval:
            self.glyph = random.choice(GLYPHS)
            self.glyph_switch_timer = 0.0
            self.glyph_switch_interval = random.uniform(2.0, 3.0)

        if self.accumulator >= self.step_interval:
            # The original implementation advanced one grid row per step.
            # Resetting rather than accumulating avoids fast streams jumping
            # many rows after a short frame hitch.
            self.accumulator = 0.0
            self.row += 1

            # The old Flow rotated a list of random glyphs, so successive head
            # positions usually received different characters.
            self.glyph = random.choice(GLYPHS)
            self.trail.appendleft(self.glyph)

            grid.activate_head(
                col=self.col,
                row=self.row,
                glyph=self.glyph,
                trail_color_id=self.color_id,
                stream_id=self.stream_id,
            )

        if self.row > grid.metrics.last_row + 2:
            self.alive = False
