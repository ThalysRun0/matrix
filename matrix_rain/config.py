from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

DEFAULT_SCREEN_WIDTH = (1920 // 5) * 2  # 768
DEFAULT_SCREEN_HEIGHT = (1080 // 5) * 4  # 864
DEFAULT_FONT_SIZE = 18
DEFAULT_GRID_SEP = 1
DEFAULT_FPS = 60
DEFAULT_MAX_STREAMS_MULTIPLIER = 3


@dataclass(frozen=True)
class ScreenConfig:
    width: int = DEFAULT_SCREEN_WIDTH
    height: int = DEFAULT_SCREEN_HEIGHT
    font_size: int = DEFAULT_FONT_SIZE
    grid_sep: int = DEFAULT_GRID_SEP
    fps: int = DEFAULT_FPS
    fullscreen: bool = False

    def validate(self) -> None:
        if self.width < 160:
            raise ValueError("width must be at least 160 pixels")
        if self.height < 120:
            raise ValueError("height must be at least 120 pixels")
        if self.font_size < 8:
            raise ValueError("font-size must be at least 8")
        if self.grid_sep < 0:
            raise ValueError("grid-sep cannot be negative")
        if self.fps < 1:
            raise ValueError("fps must be at least 1")

        pitch = self.font_size + self.grid_sep
        if self.width // pitch < 1:
            raise ValueError("screen width is too small for the selected font size")
        if self.height // pitch < 1:
            raise ValueError("screen height is too small for the selected font size")


@dataclass(frozen=True)
class ScreenMetrics:
    width: int
    height: int
    cell_width: int
    cell_height: int
    cols: int
    first_row: int
    row_count: int
    x_offset: int
    y_offset: int

    @property
    def last_row(self) -> int:
        return self.first_row + self.row_count - 1

    def x_for_col(self, col: int) -> int:
        return self.x_offset + col * self.cell_width

    def y_for_row(self, row: int) -> int:
        return self.y_offset + row * self.cell_height

    @classmethod
    def from_pixels(
        cls,
        width: int,
        height: int,
        font_size: int,
        grid_sep: int,
    ) -> "ScreenMetrics":
        cell = font_size + grid_sep
        cols = max(1, width // cell)

        # One row above and one below the visible area provide overscan and
        # prevent edge gaps when glyph surfaces are taller than the pitch.
        visible_rows = math.ceil(height / cell)
        first_row = -1
        row_count = visible_rows + 2

        x_offset = (width - cols * cell) // 2
        return cls(
            width=width,
            height=height,
            cell_width=cell,
            cell_height=cell,
            cols=cols,
            first_row=first_row,
            row_count=row_count,
            x_offset=x_offset,
            y_offset=0,
        )


@dataclass(frozen=True)
class SourceConfig:
    kind: str = "stdin"
    interfaces: tuple[str, ...] = ()
    replay_file: Path | None = None
    loop_replay: bool = False


@dataclass(frozen=True)
class RenderConfig:
    backend: str = "pygame"
    bloom: bool = True


@dataclass(frozen=True)
class SimulationConfig:
    max_streams: int | None = None
    max_streams_multiplier: int = DEFAULT_MAX_STREAMS_MULTIPLIER
    zero_intro: bool = True
    zero_wall_fade_duration: float = 1.6
    zero_step_interval: float = 0.025
    glyph_set: str = "matrix_default"


@dataclass(frozen=True)
class AppConfig:
    screen: ScreenConfig
    source: SourceConfig
    render: RenderConfig
    simulation: SimulationConfig = SimulationConfig()
    frames: int | None = None
    benchmark: bool = False
