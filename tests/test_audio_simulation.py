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


def test_bar_height_is_energy_scaled_and_balanced():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)

    assert sim._spectrum_max_rows == 14  # ~30% of 48 grid rows, clamped 4..16

    length = sim._spectrum_bar_length
    assert length(0.0, 14) == 0
    assert length(0.21, 14) == 0
    assert length(0.22, 14) == 1
    assert length(1.0, 14) == 14

    moderate = length(0.5, 14)
    assert 2 <= moderate < 14

    # Monotonic in energy.
    values = [length(e / 10.0, 14) for e in range(3, 11)]
    assert values == sorted(values)

    # Small screens get a shorter bar.
    small = AudioRainSimulation(make_metrics(320, 240))
    assert 1 <= small._spectrum_max_rows <= 6


def test_loud_spectrum_builds_vertical_red_bars():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    loud = spectrum([1.0] * metrics.cols)
    # Several frames let the synchronized zero heads move off the top rows.
    for _ in range(12):
        sim.update_audio(loud, 0.05)

    red_positions = [
        (col, row)
        for col, row, cell in sim.grid.visible_cells()
        if cell.color_id == ColorId.SPECTRUM
    ]
    assert red_positions, "expected red spectrum cells"

    red_rows = {row for _col, row in red_positions}
    # Red propagates vertically well beyond the single top row.
    assert max(red_rows) >= 3
    assert len(red_rows) >= 4

    # Every column carries a substantial red run (a head cell may be skipped).
    per_column = {}
    for col, _row in red_positions:
        per_column[col] = per_column.get(col, 0) + 1
    assert per_column  # some columns active
    assert sum(per_column.values()) >= metrics.cols * 4

    snapshot = sim.snapshot()
    assert any(cell.color_id == ColorId.SPECTRUM for cell in snapshot.cells)


def test_bars_stay_within_top_and_bottom_grid_bounds():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()
    for _ in range(6):
        sim.update_audio(spectrum([1.0] * metrics.cols), 0.05)

    top = sim._spectrum_row
    for col, row, cell in sim.grid.visible_cells():
        if cell.color_id == ColorId.SPECTRUM:
            assert top <= row <= metrics.last_row


def test_head_cell_inside_bar_is_preserved_white():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    col = 5
    head_row = sim._spectrum_row + 2
    sim.grid.set_cell(
        col=col,
        row=head_row,
        glyph="X",
        color_id=ColorId.HEAD,
        brightness=1.0,
        age=0.0,
        fade_duration=1.0,
    )

    sim._update_spectrum_markers([1.0] * metrics.cols)

    head = sim.grid.get(col, head_row)
    assert head is not None and head.color_id == ColorId.HEAD
    # Neighboring depth in the same column is painted red.
    assert sim.grid.get(col, sim._spectrum_row).color_id == ColorId.SPECTRUM


def test_runaway_head_is_pushed_to_bar_bottom():
    metrics = make_metrics(768, 864)  # 14-row bars -> bottom row 13
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    col = 0
    sim.columns[col].row = 0
    sim.columns[col].accumulator = 0.0

    # A large (clamped) dt lets the fast cadence burst through the whole bar.
    sim.update_audio(spectrum([1.0] * metrics.cols), 0.1)

    bottom = sim._spectrum_row + sim._spectrum_max_rows - 1
    assert sim.columns[col].row == bottom
    head = sim.grid.get(col, bottom)
    assert head is not None and head.color_id == ColorId.HEAD


def test_runaway_advances_multiple_rows_in_one_update():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    col = 0
    sim.columns[col].row = 0
    sim.columns[col].accumulator = 0.0

    sim.update_audio(spectrum([1.0] * metrics.cols), 1.0 / 60.0)

    # Normal cadence would move one row; the runaway burst covers several.
    assert sim.columns[col].row > 1
    assert sim.columns[col].row < sim._spectrum_row + sim._spectrum_max_rows


def test_head_below_bar_advances_one_row_normally():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    col = 0
    sim.columns[col].row = 30  # well below the 14-row top bar
    sim.columns[col].accumulator = 0.0

    sim.update_audio(spectrum([1.0] * metrics.cols), 0.05)

    assert sim.columns[col].row == 31


def test_quiet_column_does_not_runaway():
    metrics = make_metrics(768, 864)
    sim = AudioRainSimulation(metrics)  # idle rain keeps a slow floor speed
    sim.start_zero_intro()

    col = 0
    sim.columns[col].row = 5
    sim.columns[col].accumulator = 0.0

    sim.update_audio(spectrum([0.0] * metrics.cols), 0.05)

    # No red bar -> no fast burst; the idle interval is longer than this dt.
    assert sim.columns[col].row == 5


def test_silent_spectrum_creates_no_red_bars():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    sim.update_audio(spectrum([0.0] * metrics.cols), 0.05)

    assert all(
        cell.color_id != ColorId.SPECTRUM
        for _col, _row, cell in sim.grid.visible_cells()
    )


def test_released_red_bar_cells_recolor_to_column_green():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    col = 3
    # A vertical run of aged red cells left behind by a shrinking bar.
    for depth in range(4):
        sim.grid.set_cell(
            col=col,
            row=sim._spectrum_row + depth,
            glyph="0",
            color_id=ColorId.SPECTRUM,
            brightness=1.0,
            age=1.0,  # older than the red hold
            fade_duration=1.0,
        )

    sim._update_spectrum_markers([0.0] * metrics.cols)

    for depth in range(4):
        cell = sim.grid.get(col, sim._spectrum_row + depth)
        assert cell is not None
        assert cell.color_id != ColorId.SPECTRUM
        assert cell.color_id in {ColorId.TCP, ColorId.ARP, ColorId.TCP6}
        assert cell.age == 0.0
        assert cell.fade_duration > 0.0


def test_red_caps_clear_after_sound_stops():
    metrics = make_metrics()
    sim = AudioRainSimulation(metrics)
    sim.start_zero_intro()

    sim.update_audio(spectrum([1.0] * metrics.cols), 0.05)
    assert any(
        cell.color_id == ColorId.SPECTRUM
        for _c, _r, cell in sim.grid.visible_cells()
    )

    silence = spectrum([0.0] * metrics.cols)
    for _ in range(40):  # ~2 s: red hold + green fade both elapse
        sim.update_audio(silence, 0.05)

    assert all(
        cell.color_id != ColorId.SPECTRUM
        for _c, _r, cell in sim.grid.visible_cells()
    )


def test_resample_bands_maps_counts_and_clamps():
    assert resample_bands([0.1, 0.9], 4) == pytest.approx([0.1, 0.3667, 0.6333, 0.9], abs=1e-3)
    assert resample_bands([], 3) == [0.0, 0.0, 0.0]
    assert resample_bands([0.5], 3) == [0.5, 0.5, 0.5]
    assert resample_bands([2.0, -1.0], 2) == [1.0, 0.0]
    assert resample_bands([0.2] * 40, 16) == pytest.approx([0.2] * 16)
