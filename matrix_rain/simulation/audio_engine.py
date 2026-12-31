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

# Top spectrum bars: only columns whose band energy clears this are painted
# red. Each active column grows a vertical red run from the first visible row;
# released cells hold red briefly, then are recolored to the column's normal
# trail color and fade with the rest of the rain.
_SPECTRUM_THRESHOLD = 0.22
_SPECTRUM_RED_HOLD = 0.16
_SPECTRUM_GREEN_FADE = 0.75
_SPECTRUM_MIN_BRIGHTNESS = 0.5

# Balanced default bar height: ~30% of the grid rows, clamped to 4..16 glyphs.
_SPECTRUM_BAR_MAX_FRACTION = 0.30
_SPECTRUM_BAR_MIN_ROWS = 4
_SPECTRUM_BAR_HARD_MAX = 16
# Gamma < 1 lengthens mid-energy bars so moderate bands stay visible.
_SPECTRUM_BAR_GAMMA = 0.7

# A bright column head crossing a red spectrum bar is accelerated ("runaway")
# and pushed down to the bar's lower red tip. This is the fast step cadence
# and the per-update safety cap on how many bar rows one burst may cover.
_RUNAWAY_STEP_INTERVAL = 0.006
_RUNAWAY_MAX_STEPS = 16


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
        spectrum_markers: bool = True,
        spectrum_threshold: float = _SPECTRUM_THRESHOLD,
        spectrum_bar_rows: int | None = None,
    ):
        self.metrics = metrics
        self.glyphs: tuple[str, ...] = tuple(glyphs) if glyphs else tuple(GLYPHS)
        self.idle_rain = bool(idle_rain)
        self.zero_intro_enabled = zero_intro_enabled
        self.zero_fade_duration = zero_fade_duration
        self.zero_step_interval = zero_step_interval
        self.spectrum_markers = bool(spectrum_markers)
        self.spectrum_threshold = float(spectrum_threshold)

        # first_row is the off-screen overscan row (-1); first_row + 1 is the
        # first fully visible row at the very top of the window.
        self._spectrum_row = metrics.first_row + 1

        available_rows = max(
            1, metrics.last_row - self._spectrum_row + 1
        )
        if spectrum_bar_rows is not None:
            self._spectrum_max_rows = max(
                1, min(int(spectrum_bar_rows), available_rows)
            )
        else:
            proportional = int(
                round(metrics.row_count * _SPECTRUM_BAR_MAX_FRACTION)
            )
            target = max(
                _SPECTRUM_BAR_MIN_ROWS,
                min(_SPECTRUM_BAR_HARD_MAX, proportional),
            )
            self._spectrum_max_rows = max(1, min(target, available_rows))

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

            # The red bar this column currently shows. While the head still has
            # red glyphs below it inside the bar, it goes into "runaway": a much
            # faster cadence that pushes it to the bar's lower red tip.
            bar_length = self._spectrum_bar_length(
                energy, self._spectrum_max_rows
            )
            bar_bottom = (
                self._spectrum_row + bar_length - 1
                if bar_length > 0
                else None
            )
            runaway = (
                bar_bottom is not None
                and self._spectrum_row - 1 <= state.row < bar_bottom
            )
            effective_interval = (
                _RUNAWAY_STEP_INTERVAL if runaway else state.step_interval
            )

            state.accumulator += dt
            if state.accumulator < effective_interval:
                continue

            fraction = state.col / last_col if self.metrics.cols > 1 else 0.0
            trail_color = _column_color(fraction)
            glyph = random.choice(self.glyphs)

            if runaway:
                # Cover several bar rows in one update (bounded burst). The
                # head lands exactly on the last red row and waits there.
                time_steps = int(state.accumulator // _RUNAWAY_STEP_INTERVAL)
                remaining = max(1, bar_bottom - state.row)
                advance = max(
                    1,
                    min(time_steps, remaining, _RUNAWAY_MAX_STEPS),
                )
                state.row = min(state.row + advance, bar_bottom)
                state.accumulator = 0.0
            else:
                # Match the network flows: one row per step, discard the
                # remainder rather than jumping many rows after a hitch.
                state.accumulator = 0.0
                next_row = state.row + 1
                if next_row > self.metrics.last_row:
                    # Persistent audio columns wrap back to the top instead of
                    # being destroyed like packet flows.
                    next_row = 0
                state.row = next_row

            self.grid.activate_head(
                col=state.col,
                row=state.row,
                glyph=glyph,
                trail_color_id=trail_color,
                stream_id=state.stream_id,
                trail_fade_duration=state.trail_fade_duration,
            )

        if self.spectrum_markers:
            self._update_spectrum_markers(energies)

        self._active_columns = active
        self.intro_active = bool(self.zero_streams)

    # --------------------------------------------------- spectrum top bars
    def _marker_glyph_for(self, col: int, depth: int) -> str:
        """Stable filler glyph for an empty bar cell (no per-frame flicker)."""
        index = int(
            _unit_hash(col * 131 + depth * 17 + 5) * len(self.glyphs)
        ) % len(self.glyphs)
        return self.glyphs[index]

    def _spectrum_bar_length(self, energy: float, max_rows: int) -> int:
        """Number of red bar glyphs for a column at this energy (0..max)."""
        if energy < self.spectrum_threshold or max_rows <= 0:
            return 0
        span = max(1e-6, 1.0 - self.spectrum_threshold)
        normalized = _clamp01((energy - self.spectrum_threshold) / span)
        normalized = normalized ** _SPECTRUM_BAR_GAMMA
        return 1 + int(round(normalized * (max_rows - 1)))

    def _update_spectrum_markers(self, energies: Sequence[float]) -> None:
        """Paint energy-scaled red spectrum bars hanging from the top row.

        Each active column grows a vertical red run downward from the first
        visible row; its length follows that band's energy. Bars tint the rain
        glyphs already in those cells. Cells that leave a shrinking bar are no
        longer refreshed; once they age past the short red hold they are
        recolored to the column's normal trail color and fade through the
        ordinary grid aging, so the red merges into the green rain.
        """
        top_row = self._spectrum_row
        max_rows = self._spectrum_max_rows
        last_col = max(1, self.metrics.cols - 1)

        # 1) Release transition for red cells that are no longer refreshed.
        #    Runs before repainting so freshly painted cells (age ~0) are not
        #    converted in the same pass.
        for col, _row, cell in self.grid.visible_cells():
            if cell.color_id != ColorId.SPECTRUM:
                continue
            if cell.age < _SPECTRUM_RED_HOLD:
                continue
            fraction = col / last_col if self.metrics.cols > 1 else 0.0
            cell.color_id = _column_color(fraction)
            cell.age = 0.0
            cell.fade_duration = _SPECTRUM_GREEN_FADE
            cell.dirty = True

        # 2) Paint the current vertical bars.
        for col in range(self.metrics.cols):
            energy = energies[col] if col < len(energies) else 0.0
            length = self._spectrum_bar_length(energy, max_rows)
            if length <= 0:
                continue

            base_brightness = _clamp01(
                _SPECTRUM_MIN_BRIGHTNESS
                + (1.0 - _SPECTRUM_MIN_BRIGHTNESS) * energy
            )

            for depth in range(length):
                row = top_row + depth
                if row > self.metrics.last_row:
                    break

                existing = self.grid.get(col, row)

                # Keep the bright falling head white as it crosses the bar.
                if existing is not None and existing.color_id == ColorId.HEAD:
                    continue

                # Preserve the actual rain glyph; only fill empty cells.
                glyph = (
                    existing.glyph
                    if existing is not None
                    else self._marker_glyph_for(col, depth)
                )

                # Slight brightness falloff toward the lower tip of the bar.
                tip = depth / max(1, length - 1)
                brightness = _clamp01(base_brightness * (1.0 - 0.25 * tip))

                self.grid.set_cell(
                    col=col,
                    row=row,
                    glyph=glyph,
                    color_id=ColorId.SPECTRUM,
                    brightness=brightness,
                    age=0.0,
                    fade_duration=_SPECTRUM_RED_HOLD + _SPECTRUM_GREEN_FADE,
                )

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
