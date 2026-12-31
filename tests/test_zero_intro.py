from matrix_rain.config import ScreenMetrics
from matrix_rain.simulation.engine import MatrixSimulation


def make_simulation():
    metrics = ScreenMetrics.from_pixels(320, 240, 18, 1)
    return MatrixSimulation(metrics, max_streams=10)


def test_zero_wall_fills_every_visible_cell():
    simulation = make_simulation()
    simulation.start_zero_intro()
    snapshot = simulation.snapshot()

    expected_cells = simulation.metrics.cols * simulation.metrics.row_count
    assert len(snapshot.cells) == expected_cells
    assert all(cell.glyph == "0" for cell in snapshot.cells)
    assert all(cell.brightness > 0.99 for cell in snapshot.cells)


def test_one_intro_stream_per_column_and_not_counted_as_flow():
    simulation = make_simulation()
    simulation.start_zero_intro()

    assert len(simulation.zero_streams) == simulation.metrics.cols
    assert len(simulation.flows) == 0
    assert simulation.snapshot().stats.zero_stream_count == simulation.metrics.cols
    assert simulation.snapshot().stats.intro_active is True


def test_zero_streams_move_downward():
    simulation = make_simulation()
    simulation.start_zero_intro()
    stream = simulation.zero_streams[0]
    initial_row = stream.row

    for _ in range(10):
        simulation.update(0.05)

    assert stream.row > initial_row


def test_zero_intro_finishes_and_cells_expire():
    simulation = make_simulation()
    simulation.start_zero_intro()

    # 4 seconds is enough for streams to leave the screen and wall cells to fade.
    for _ in range(100):
        simulation.update(0.04)

    assert simulation.zero_streams == []
    assert simulation.intro_active is False
    assert simulation.snapshot().stats.intro_active is False
