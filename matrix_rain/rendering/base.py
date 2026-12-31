from __future__ import annotations

from typing import Protocol, Sequence

from ..config import ScreenConfig, ScreenMetrics
from ..model import InputAction, MatrixSnapshot


class MatrixRenderer(Protocol):
    metrics: ScreenMetrics | None

    def open(self, config: ScreenConfig) -> ScreenMetrics: ...

    def pump_actions(self) -> list[InputAction]: ...

    def prepare_resources(self, glyphs: Sequence[str], dt: float) -> float: ...

    def render_loading(self, progress: float) -> None: ...

    def render(self, snapshot: MatrixSnapshot) -> None: ...

    def present(self) -> None: ...

    def close(self) -> None: ...
