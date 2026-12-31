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

DEFAULT_AUDIO_SAMPLE_RATE = 48000
DEFAULT_AUDIO_BLOCK_SIZE = 1024
DEFAULT_AUDIO_FFT_SIZE = 2048
DEFAULT_AUDIO_MIN_HZ = 30.0
DEFAULT_AUDIO_MAX_HZ = 16000.0
DEFAULT_AUDIO_SENSITIVITY = 1.25
DEFAULT_AUDIO_SMOOTHING = 0.82
AUDIO_MAPPINGS = ("rain", "bars")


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
class AudioConfig:
    """Configuration for the audio-spectrum input mode."""

    device: str = "default"
    sample_rate: int = DEFAULT_AUDIO_SAMPLE_RATE
    block_size: int = DEFAULT_AUDIO_BLOCK_SIZE
    fft_size: int = DEFAULT_AUDIO_FFT_SIZE
    # None means "match the resolved grid column count".
    band_count: int | None = None
    min_hz: float = DEFAULT_AUDIO_MIN_HZ
    max_hz: float = DEFAULT_AUDIO_MAX_HZ
    sensitivity: float = DEFAULT_AUDIO_SENSITIVITY
    smoothing: float = DEFAULT_AUDIO_SMOOTHING
    mapping: str = "rain"
    idle_rain: bool = True

    def validate(self) -> None:
        if self.sample_rate < 1:
            raise ValueError("audio sample rate must be at least 1")
        if self.block_size < 1:
            raise ValueError("audio block size must be at least 1")
        if self.fft_size < 2:
            raise ValueError("audio fft size must be at least 2")
        if self.band_count is not None and self.band_count < 1:
            raise ValueError("audio bands must be at least 1")
        if self.min_hz <= 0:
            raise ValueError("audio min-hz must be greater than zero")
        if self.max_hz <= self.min_hz:
            raise ValueError("audio max-hz must be greater than min-hz")
        if self.sensitivity <= 0:
            raise ValueError("audio sensitivity must be greater than zero")
        if not 0.0 <= self.smoothing < 1.0:
            raise ValueError("audio smoothing must be in the range [0, 1)")
        if self.mapping not in AUDIO_MAPPINGS:
            raise ValueError(
                f"audio mapping must be one of {', '.join(AUDIO_MAPPINGS)}"
            )


@dataclass(frozen=True)
class AppConfig:
    screen: ScreenConfig
    source: SourceConfig
    render: RenderConfig
    simulation: SimulationConfig = SimulationConfig()
    frames: int | None = None
    benchmark: bool = False
    mode: str = "network"
    audio: AudioConfig = AudioConfig()
    list_audio_devices: bool = False
