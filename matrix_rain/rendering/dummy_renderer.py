from __future__ import annotations

import time

from ..config import ScreenMetrics
from ..model import InputAction, MatrixSnapshot


class DummyMatrixRenderer:
    """No-window renderer used by tests, CI, and simulation benchmarks."""

    def __init__(self):
        self.metrics: ScreenMetrics | None = None
        self.last_snapshot: MatrixSnapshot | None = None
        self.frames_rendered = 0
        self.total_cells = 0
        self.open_count = 0
        self.closed = False
        self._start_time = 0.0

    def open(self, config) -> ScreenMetrics:
        self.open_count += 1
        self.metrics = ScreenMetrics.from_pixels(
            config.width,
            config.height,
            config.font_size,
            config.grid_sep,
        )
        self._start_time = time.perf_counter()
        return self.metrics

    def pump_actions(self) -> list[InputAction]:
        return []

    def prepare_resources(self, glyphs, dt: float) -> float:
        return 1.0

    def render_loading(self, progress: float) -> None:
        return None

    def render(self, snapshot: MatrixSnapshot) -> None:
        self.last_snapshot = snapshot
        self.frames_rendered += 1
        self.total_cells += len(snapshot.cells)

    def present(self) -> None:
        return None

    def resize(self, width: int, height: int) -> None:
        if self.metrics is None:
            return
        font_size = max(8, self.metrics.cell_width - 1)
        self.metrics = ScreenMetrics.from_pixels(width, height, font_size, 1)

    def close(self) -> None:
        self.closed = True

    def benchmark_report(self) -> dict:
        elapsed = max(1e-6, time.perf_counter() - self._start_time)
        return {
            "renderer": "dummy",
            "frames": self.frames_rendered,
            "cells_total": self.total_cells,
            "cells_last_frame": len(self.last_snapshot.cells) if self.last_snapshot else 0,
            "elapsed_seconds": elapsed,
            "fps": self.frames_rendered / elapsed,
        }
