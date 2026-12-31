from __future__ import annotations

import random
from dataclasses import dataclass, field

from ..glyph_catalog import GLYPHS
from ..model import ColorId


@dataclass
class CellState:
    glyph: str = "0"
    color_id: ColorId = ColorId.AMBIENT
    brightness: float = 0.0
    age: float = 0.0
    fade_duration: float = 1.0
    dirty: bool = True
    occupied_by: int | None = None
    switch_elapsed: float = 0.0
    switch_interval: float = field(default_factory=lambda: random.uniform(1.5, 3.5))


class GridState:
    """Renderer-independent character grid.

    The grid only stores cells that have been activated recently. Expired
    cells are removed by :meth:`update_aging`.
    """

    def __init__(self, metrics):
        self.metrics = metrics
        self._cells: dict[tuple[int, int], CellState] = {}
        self._stream_positions: dict[int, tuple[int, int]] = {}

    @staticmethod
    def key(col: int, row: int) -> tuple[int, int]:
        return (col, row)

    def in_visible_range(self, row: int) -> bool:
        return self.metrics.first_row <= row <= self.metrics.last_row

    def get(self, col: int, row: int) -> CellState | None:
        return self._cells.get((col, row))

    def set_cell(
        self,
        col: int,
        row: int,
        glyph: str,
        color_id: ColorId,
        brightness: float = 1.0,
        age: float = 0.0,
        fade_duration: float = 1.0,
        occupied_by: int | None = None,
    ) -> CellState:
        cell = CellState(
            glyph=glyph,
            color_id=color_id,
            brightness=brightness,
            age=age,
            fade_duration=fade_duration,
            dirty=True,
            occupied_by=occupied_by,
        )
        self._cells[(col, row)] = cell
        return cell

    def activate_head(
        self,
        col: int,
        row: int,
        glyph: str,
        trail_color_id: ColorId,
        stream_id: int,
        head_color_id: ColorId = ColorId.HEAD,
        trail_fade_duration: float | None = None,
    ) -> None:
        previous = self._stream_positions.get(stream_id)
        if previous is not None and previous != (col, row):
            previous_cell = self.get(*previous)
            if previous_cell is not None and previous_cell.color_id == ColorId.HEAD:
                previous_cell.color_id = trail_color_id
                if trail_fade_duration is not None:
                    # Give the demoted head a full, energy-scaled trail life
                    # starting now rather than inheriting the head's age.
                    previous_cell.fade_duration = max(0.05, float(trail_fade_duration))
                    previous_cell.age = 0.0
                previous_cell.dirty = True

        self.set_cell(
            col=col,
            row=row,
            glyph=glyph,
            color_id=head_color_id,
            brightness=1.0,
            age=0.0,
            fade_duration=1.0,
            occupied_by=stream_id,
        )
        self._stream_positions[stream_id] = (col, row)

    def release_stream(self, stream_id: int) -> None:
        self._stream_positions.pop(stream_id, None)

    def update_aging(self, dt: float) -> None:
        expired: list[tuple[int, int]] = []

        for position, cell in self._cells.items():
            cell.age += dt

            # Trail glyphs occasionally mutate in place, matching the old
            # Dot.update() random glyph switching behavior. Heads are owned by
            # their flow until the next step.
            if cell.color_id != ColorId.HEAD:
                cell.switch_elapsed += dt
                if cell.switch_elapsed >= cell.switch_interval:
                    cell.glyph = random.choice(GLYPHS)
                    cell.switch_elapsed = 0.0
                    cell.switch_interval = random.uniform(1.5, 3.5)

            progress = min(cell.age / cell.fade_duration, 1.0)
            cell.brightness = max(0.0, 1.0 - progress)
            cell.dirty = True

            if cell.age >= cell.fade_duration and cell.brightness <= 0.0:
                expired.append(position)

        for position in expired:
            self._cells.pop(position, None)

    def visible_cells(self):
        for (col, row), cell in self._cells.items():
            if self.in_visible_range(row):
                yield col, row, cell

    def clear(self) -> None:
        self._cells.clear()
        self._stream_positions.clear()
