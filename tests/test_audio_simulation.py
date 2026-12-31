import pytest

from matrix_rain.audio.model import AudioSpectrum
from matrix_rain.config import ScreenMetrics
from matrix_rain.model import ColorId
from matrix_rain.simulation.audio_engine import (
    AudioRainSimulation,
    resample_bands,
)


def make_metrics(width: int = 320, height: int = 240) -> ScreenMetrics:
    return ScreenMetrics.from_pixels(width, height, 18, 1)


def spectrum(values, sample_rate: int = 48000) -> AudioSpectrum:
    bands = tuple(float(v) for v in values)
    energy = max(bands) if bands else 0.0
    return AudioSpectrum(
        bands=bands,
        rms=energy * 0.5,
        peak=energy,
        sample_rate=sample_rate,
        timestamp=0.0,
    )


def test_zero_intro_fills_every_visible_cell_with_zeros():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    snapshot = sim.snapshot()
    assert snapshot.cols == metrics.cols
    assert len(sim.zero_streams) == metrics.cols
    assert snapshot.stats.zero_stream_count == metrics.cols
    assert all(cell.glyph == "0" for cell in snapshot.cells)
    assert snapshot.stats.intro_active is True


def test_columns_start_distributed_across_rows():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    rows = [column.row for column in sim.columns]
    # Deterministic spread: not all columns share one synchronized row.
    assert len(set(rows)) > metrics.cols // 2
    assert all(metrics.first_row <= row <= metrics.last_row for row in rows)


def test_silent_spectrum_with_idle_rain_keeps_columns_moving():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics, idle_rain=True)
    sim.start_zero_intro()

    before = [column.row for column in sim.columns]
    silence = spectrum([0.0] * metrics.cols)
    for _ in range(12):
        sim.update_audio(silence, 0.2)

    after = [column.row for column in sim.columns]
    assert before != after
    snapshot = sim.snapshot()
    assert snapshot.cells  # wall/trail cells remain
    assert any(cell.is_head for cell in snapshot.cells)
    assert all(isinstance(cell.color_id, ColorId) for cell in snapshot.cells)


def test_silent_spectrum_without_idle_rain_keeps_columns_dormant():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics, idle_rain=False)
    sim.start_zero_intro()

    before = [(column.row, column.accumulator) for column in sim.columns]
    silence = spectrum([0.0] * metrics.cols)
    for _ in range(12):
        sim.update_audio(silence, 0.2)

    after = [(column.row, column.accumulator) for column in sim.columns]
    # Dormant columns must not advance or accumulate step time.
    assert before == after


def test_full_scale_spectrum_activates_every_column():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    loud = spectrum([1.0] * metrics.cols)
    for _ in range(80):
        sim.update_audio(loud, 0.05)

    assert all(column.row >= 0 for column in sim.columns)
    snapshot = sim.snapshot()
    assert snapshot.stats.flow_count == metrics.cols
    assert any(cell.is_head for cell in snapshot.cells)


def test_bass_energy_targets_left_columns():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    bands = [0.0] * metrics.cols
    for index in range(3):
        bands[index] = 1.0

    sim.update_audio(spectrum(bands), 0.05)

    assert sim.columns[0].energy == pytest.approx(1.0)
    assert sim.columns[-1].energy == pytest.approx(0.0)
    # Strong bass -> short step interval; silent right side stays slow/idle.
    assert sim.columns[0].step_interval < sim.columns[-1].step_interval


def test_treble_energy_targets_right_columns():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    bands = [0.0] * metrics.cols
    for index in range(metrics.cols - 3, metrics.cols):
        bands[index] = 1.0

    sim.update_audio(spectrum(bands), 0.05)

    assert sim.columns[-1].energy == pytest.approx(1.0)
    assert sim.columns[0].energy == pytest.approx(0.0)
    assert sim.columns[-1].step_interval < sim.columns[0].step_interval


def test_snapshot_uses_only_known_color_ids():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    loud = spectrum([0.8] * metrics.cols)
    for _ in range(20):
        sim.update_audio(loud, 0.05)

    valid = set(ColorId)
    for cell in sim.snapshot().cells:
        assert cell.color_id in valid


def test_strong_energy_sets_longer_trail_fade_on_demoted_head():
    metrics = make_metrics()
    # Disable the zero sweep so only the audio columns write cells.
    sim = AudioRainSimulation(metrics, zero_intro_enabled=False)
    sim.start_zero_intro()

    loud = spectrum([1.0] * metrics.cols)
    sim.update_audio(loud, 0.1)  # activate first heads
    sim.update_audio(loud, 0.1)  # advance; demote the previous heads

    column_zero_fades = [
        cell.fade_duration
        for col, _row, cell in sim.grid.visible_cells()
        if col == 0 and cell.color_id != ColorId.HEAD
    ]
    # The demoted audio head carries the strong-energy trail duration.
    assert any(abs(fade - 1.8) < 0.05 for fade in column_zero_fades)


def test_grid_activate_head_applies_custom_trail_fade():
    from matrix_rain.simulation.grid import GridState

    metrics = make_metrics()
    grid = GridState(metrics)
    grid.activate_head(0, 5, "A", ColorId.TCP, stream_id=1)
    grid.activate_head(
        0, 6, "B", ColorId.TCP, stream_id=1, trail_fade_duration=1.7
    )

    demoted = grid.get(0, 5)
    assert demoted is not None
    assert demoted.color_id == ColorId.TCP
    assert demoted.fade_duration == pytest.approx(1.7)
    assert demoted.age == 0.0

    head = grid.get(0, 6)
    assert head is not None and head.color_id == ColorId.HEAD


def test_columns_wrap_instead_of_being_destroyed():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics, zero_intro_enabled=False)
    sim.start_zero_intro()

    loud = spectrum([1.0] * metrics.cols)
    # Enough steps to travel past the bottom and wrap.
    for _ in range(metrics.row_count + 10):
        sim.update_audio(loud, 0.05)

    column = sim.columns[0]
    assert column.alive is True
    assert 0 <= column.row <= metrics.last_row


def test_resample_bands_maps_counts_and_clamps():
    assert resample_bands([0.1, 0.9], 4) == pytest.approx([0.1, 0.3667, 0.6333, 0.9], abs=1e-3)
    assert resample_bands([], 3) == [0.0, 0.0, 0.0]
    assert resample_bands([0.5], 3) == [0.5, 0.5, 0.5]
    assert resample_bands([2.0, -1.0], 2) == [1.0, 0.0]
    assert resample_bands([0.2] * 40, 16) == pytest.approx([0.2] * 16)
