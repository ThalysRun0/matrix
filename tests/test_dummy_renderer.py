from matrix_rain.cli import main
from matrix_rain.config import ScreenConfig
from matrix_rain.model import MatrixSnapshot, SimulationStats
from matrix_rain.rendering.dummy_renderer import DummyMatrixRenderer


def test_dummy_renderer_records_snapshot():
    renderer = DummyMatrixRenderer()
    metrics = renderer.open(ScreenConfig(width=320, height=240))

    assert metrics.cols > 0
    snapshot = MatrixSnapshot(cols=metrics.cols, rows=metrics.row_count, stats=SimulationStats())
    renderer.render(snapshot)
    renderer.present()

    assert renderer.frames_rendered == 1
    assert renderer.last_snapshot is snapshot
    renderer.close()
    assert renderer.closed is True


def test_dummy_app_runs_fixed_frames_without_window():
    result = main([
        "--source", "dummy",
        "--renderer", "dummy",
        "--width", "320",
        "--height", "240",
        "--frames", "60",
    ])

    assert result == 0
