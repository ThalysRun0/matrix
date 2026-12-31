from __future__ import annotations

from dataclasses import dataclass

from ..model import ColorId
from .grid import GridState


@dataclass
class ZeroColumnStream:
    """One deterministic zero-glyph intro stream for a single column."""

    col: int
    row: int = -1
    step_interval: float = 0.025
    accumulator: float = 0.0
    alive: bool = True
    stream_id: int = -1

    def update(self, dt: float, grid: GridState) -> None:
        self.accumulator += dt

        if self.accumulator >= self.step_interval:
            self.accumulator = 0.0
            self.row += 1
            grid.activate_head(
                col=self.col,
                row=self.row,
                glyph="0",
                trail_color_id=ColorId.AMBIENT,
                stream_id=self.stream_id,
            )

        if self.row > grid.metrics.last_row + 2:
            self.alive = False
