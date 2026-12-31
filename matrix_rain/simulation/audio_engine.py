"""Audio-driven Matrix rain simulation.

This is the audio-mode counterpart of :class:`MatrixSimulation`. It consumes
only :class:`~matrix_rain.audio.model.AudioSpectrum` data (never sounddevice or
capture objects), reuses :class:`GridState` and the deterministic zero intro,
and produces the same :class:`MatrixSnapshot` contract consumed by every
renderer.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Sequence

from ..glyph_catalog import GLYPHS
from ..model import CellSnapshot, ColorId, MatrixSnapshot, SimulationStats
from .grid import GridState
from .zero_intro import ZeroColumnStream

if TYPE_CHECKING:  # pragma: no cover - typing only, keeps numpy/audio out at runtime
    from ..audio.model import AudioSpectrum

# Energy -> seconds per grid row (strong energy falls faster).
_MAX_STEP_INTERVAL = 0.22
_MIN_STEP_INTERVAL = 0.028

# Energy -> trail lifetime in seconds (strong energy leaves longer trails).
_MIN_TRAIL_FADE = 0.35
_MAX_TRAIL_FADE = 1.8

# Silence handling.
_IDLE_ENERGY_FLOOR = 0.06
_SILENCE_THRESHOLD = 0.04

# Positional frequency regions (left = bass, right = treble).
_BASS_CUTOFF = 0.22
_TREBLE_START = 0.72


@dataclass
class AudioColumnState:
    col: int
    row: int = -1
    accumulator: float = 0.0
    step_interval: float = _MAX_STEP_INTERVAL
    energy: float = 0.0
    trail_fade_duration: float = _MIN_TRAIL_FADE
    alive: bool = True
    stream_id: int = 0
    # Stable per-column speed variation keeps neighboring columns from
    # stepping in lockstep and forming horizontal rows of heads.
    speed_jitter: float = 1.0


def _unit_hash(seed: int) -> float:
    """Deterministic pseudo-random value in ``[0, 1)`` from an integer seed."""
    value = (seed * 1103515245 + 12345) & 0x7FFFFFFF
    value ^= value >> 16
    return (value & 0xFFFF) / 0x10000


def _clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _lerp(low: float, high: float, t: float) -> float:
    return low + (high - low) * t


def resample_bands(bands: Sequence[float], column_count: int) -> list[float]:
    """Linearly resample analyzer bands to one energy value per column."""
    if column_count <= 0:
        return []

    count = len(bands)
    if count == 0:
        return [0.0] * column_count
    if count == column_count:
        return [_clamp01(float(value)) for value in bands]
    if count == 1:
        return [_clamp01(float(bands[0]))] * column_count
    if column_count == 1:
        return [_clamp01(sum(bands) / count)]

    result: list[float] = []
    last = count - 1
    for col in range(column_count):
        position = (col / (column_count - 1)) * last
        index = int(position)
        fraction = position - index
        if index >= last:
            value = bands[last]
        else:
            value = bands[index] * (1.0 - fraction) + bands[index + 1] * fraction
        result.append(_clamp01(float(value)))
    return result


def _column_color(fraction: float) -> ColorId:
    if fraction < _BASS_CUTOFF:
        return ColorId.ARP
    if fraction >= _TREBLE_START:
        return ColorId.TCP6
    return ColorId.TCP


class AudioRainSimulation:
    """One persistent falling stream per grid column, driven by spectrum."""

    def __init__(
        self,
        metrics,
        glyphs: Sequence[str] | None = None,
        idle_rain: bool = True,
        zero_intro_enabled: bool = True,
        zero_fade_duration: float = 1.6,
        zero_step_interval: float = 0.025,
    ):
        self.metrics = metrics
        self.glyphs: tuple[str, ...] = tuple(glyphs) if glyphs else tuple(GLYPHS)
        self.idle_rain = bool(idle_rain)
        self.zero_intro_enabled = zero_intro_enabled
        self.zero_fade_duration = zero_fade_duration
        self.zero_step_interval = zero_step_interval

        self.grid = GridState(metrics)

        # Spread each persistent column's head across the grid from the start
        # so the steady state reads as vertical rain rather than a synchronized
        # horizontal line. The cursor position does not create cells until the
        # column steps, so the initial snapshot is still the full zero wall.
        self._initial_rows: list[int] = []
        self.columns: list[AudioColumnState] = []
        for col in range(metrics.cols):
            spread = _unit_hash(col * 7 + 13)
            initial_row = metrics.first_row + int(
                spread * max(1, metrics.row_count - 1)
            )
            speed_jitter = 0.85 + 0.30 * _unit_hash(col * 31 + 97)
            self._initial_rows.append(initial_row)
            self.columns.append(
                AudioColumnState(
                    col=col,
                    row=initial_row,
                    stream_id=-3000 - col,
                    speed_jitter=speed_jitter,
                )
            )

        self.zero_streams: list[ZeroColumnStream] = []
        self.intro_active = False

        self._updates = 0
        self._active_columns = 0
        self._last_energies: list[float] = [0.0] * metrics.cols

    # ------------------------------------------------------------------ intro
    def start_zero_intro(self) -> None:
        """Fill the first simulation frame with zeros and sweep zero columns."""
        self.grid.clear()

        for row in range(
            self.metrics.first_row,
            self.metrics.first_row + self.metrics.row_count,
        ):
            for col in range(self.metrics.cols):
                self.grid.set_cell(
                    col=col,
                    row=row,
                    glyph="0",
                    color_id=ColorId.AMBIENT,
                    brightness=1.0,
                    age=0.0,
                    fade_duration=self.zero_fade_duration,
                )

        # Reset persistent audio streams to their distributed starting phase.
        for state, initial_row in zip(self.columns, self._initial_rows):
            state.row = initial_row
            state.accumulator = 0.0

        if self.zero_intro_enabled:
            self.zero_streams = [
                ZeroColumnStream(
                    col=col,
                    stream_id=-1000 - col,
                    step_interval=self.zero_step_interval,
                )
                for col in range(self.metrics.cols)
            ]
            self.intro_active = True

    # ----------------------------------------------------------------- update
    def update_audio(self, spectrum: "AudioSpectrum", dt: float) -> None:
        dt = max(0.0, min(float(dt), 0.1))
        self._updates += 1

        energies = resample_bands(spectrum.bands, self.metrics.cols)
        self._last_energies = energies

        # Age first; newly activated heads reset their own cell age.
        self.grid.update_aging(dt)

        for stream in self.zero_streams:
            stream.update(dt, self.grid)
        self.zero_streams = [stream for stream in self.zero_streams if stream.alive]

        active = 0
        last_col = max(1, self.metrics.cols - 1)

        for state in self.columns:
            energy = energies[state.col] if state.col < len(energies) else 0.0
            state.energy = energy

            if self.idle_rain:
                effective = max(energy, _IDLE_ENERGY_FLOOR)
            else:
                if energy < _SILENCE_THRESHOLD:
                    # Silent column stays dormant (existing cells still fade
                    # via the global aging pass).
                    continue
                effective = energy

            active += 1

            base_interval = _lerp(
                _MAX_STEP_INTERVAL, _MIN_STEP_INTERVAL, effective
            )
            state.step_interval = max(0.008, base_interval * state.speed_jitter)
            state.trail_fade_duration = _lerp(
                _MIN_TRAIL_FADE, _MAX_TRAIL_FADE, effective
            )

            state.accumulator += dt
            if state.accumulator < state.step_interval:
                continue
            # Match the network flows: one row per step, discard the remainder
            # rather than jumping many rows after a hitch.
            state.accumulator = 0.0

            next_row = state.row + 1
            if next_row > self.metrics.last_row:
                # Persistent audio columns wrap back to the top instead of
                # being destroyed like packet flows.
                next_row = 0
            state.row = next_row

            fraction = state.col / last_col if self.metrics.cols > 1 else 0.0
            trail_color = _column_color(fraction)
            glyph = random.choice(self.glyphs)

            self.grid.activate_head(
                col=state.col,
                row=state.row,
                glyph=glyph,
                trail_color_id=trail_color,
                stream_id=state.stream_id,
                trail_fade_duration=state.trail_fade_duration,
            )

        self._active_columns = active
        self.intro_active = bool(self.zero_streams)

    # --------------------------------------------------------------- snapshot
    def snapshot(self) -> MatrixSnapshot:
        cells = [
            CellSnapshot(
                col=col,
                row=row,
                glyph=cell.glyph,
                color_id=cell.color_id,
                brightness=cell.brightness,
                age=cell.age,
                is_head=cell.color_id == ColorId.HEAD,
                dirty=cell.dirty,
            )
            for col, row, cell in self.grid.visible_cells()
        ]

        return MatrixSnapshot(
            cols=self.metrics.cols,
            rows=self.metrics.row_count,
            cells=cells,
            stats=SimulationStats(
                flow_count=self._active_columns,
                intro_active=self.intro_active,
                active_cell_count=len(cells),
                events_ingested=self._updates,
                events_dropped_by_limit=0,
                zero_stream_count=len(self.zero_streams),
            ),
        )
