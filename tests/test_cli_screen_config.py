import pytest

from matrix_rain.cli import parse_config
from matrix_rain.config import ScreenMetrics


def test_defaults_match_original_screen():
    config = parse_config([])

    assert config.screen.width == 768
    assert config.screen.height == 864
    assert config.screen.font_size == 18
    assert config.screen.grid_sep == 1
    assert config.screen.fps == 60
    assert config.source.kind == "stdin"
    assert config.render.backend == "pygame"
    assert config.render.bloom is True


def test_custom_screen_arguments():
    config = parse_config([
        "--width", "1280",
        "--height", "720",
        "--font-size", "20",
        "--grid-sep", "2",
        "--fps", "30",
        "--source", "dummy",
        "--renderer", "dummy",
        "--no-bloom",
    ])

    assert config.screen.width == 1280
    assert config.screen.height == 720
    assert config.screen.font_size == 20
    assert config.screen.grid_sep == 2
    assert config.screen.fps == 30
    assert config.source.kind == "dummy"
    assert config.render.backend == "dummy"
    assert config.render.bloom is False


@pytest.mark.parametrize("arguments", [
    ["--width", "0"],
    ["--height", "-1"],
    ["--font-size", "4"],
    ["--grid-sep", "-1"],
    ["--fps", "0"],
])
def test_invalid_numeric_arguments_exit(arguments):
    with pytest.raises(SystemExit) as exc_info:
        parse_config(arguments)
    assert exc_info.value.code == 2


def test_replay_requires_file():
    with pytest.raises(SystemExit) as exc_info:
        parse_config(["--source", "replay"])
    assert exc_info.value.code == 2


def test_default_metrics():
    metrics = ScreenMetrics.from_pixels(768, 864, 18, 1)

    assert metrics.cell_width == 19
    assert metrics.cell_height == 19
    assert metrics.cols == 40
    assert metrics.x_offset == 4
    assert metrics.first_row == -1
    assert metrics.row_count == 48
    assert metrics.last_row == 46


def test_larger_screen_creates_more_columns_and_rows():
    hd = ScreenMetrics.from_pixels(1280, 720, 18, 1)
    full_hd = ScreenMetrics.from_pixels(1920, 1080, 22, 1)

    assert hd.cols > 40
    assert hd.row_count < 48
    assert full_hd.cols > hd.cols
    assert full_hd.x_offset >= 0
