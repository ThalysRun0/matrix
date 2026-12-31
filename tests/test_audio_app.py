import os

# Must be set before any test triggers pygame display initialization.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pytest

from matrix_rain.cli import main, parse_config


def test_audio_mode_defaults():
    config = parse_config(["--mode", "audio"])
    assert config.mode == "audio"
    assert config.audio.device == "default"
    assert config.audio.sample_rate == 48000
    assert config.audio.fft_size == 2048
    assert config.audio.band_count is None
    assert config.audio.idle_rain is True
    assert config.audio.mapping == "rain"


def test_network_mode_remains_default():
    config = parse_config([])
    assert config.mode == "network"
    assert config.audio is not None


def test_audio_cli_overrides():
    config = parse_config([
        "--mode", "audio",
        "--audio-device", "monitor",
        "--audio-bands", "48",
        "--audio-sensitivity", "2.0",
        "--no-audio-idle-rain",
        "--audio-mapping", "rain",
    ])
    assert config.audio.device == "monitor"
    assert config.audio.band_count == 48
    assert config.audio.sensitivity == 2.0
    assert config.audio.idle_rain is False


@pytest.mark.parametrize(
    "arguments",
    [
        ["--mode", "audio", "--audio-smoothing", "1.5"],
        ["--mode", "audio", "--audio-smoothing", "-0.2"],
        ["--mode", "audio", "--audio-min-hz", "1000", "--audio-max-hz", "100"],
        ["--mode", "audio", "--audio-fft-size", "1"],
        ["--mode", "audio", "--audio-bands", "0"],
        ["--mode", "audio", "--audio-sensitivity", "0"],
    ],
)
def test_invalid_audio_arguments_exit(arguments):
    with pytest.raises(SystemExit) as exc_info:
        parse_config(arguments)
    assert exc_info.value.code == 2


def test_fake_audio_dummy_app_runs_fixed_frames():
    # Plan doc 10 section 12.4: hardware-independent end-to-end run.
    result = main([
        "--mode", "audio",
        "--audio-device", "fake",
        "--renderer", "dummy",
        "--width", "320",
        "--height", "240",
        "--frames", "120",
    ])
    assert result == 0


def test_fake_audio_dummy_benchmark_runs():
    result = main([
        "--mode", "audio",
        "--audio-device", "fake",
        "--renderer", "dummy",
        "--width", "320",
        "--height", "240",
        "--frames", "40",
        "--benchmark",
    ])
    assert result == 0


def test_invalid_audio_device_returns_clean_error_without_traceback(capsys):
    result = main([
        "--mode", "audio",
        "--audio-device", "zzz-no-such-device-xyz",
        "--renderer", "dummy",
        "--frames", "3",
    ])
    assert result == 2
    captured = capsys.readouterr()
    assert "error:" in captured.err.lower()
    # With PortAudio present the bad spec is echoed; without the optional
    # dependency the actionable install guidance is shown instead.
    assert (
        "zzz-no-such-device-xyz" in captured.err
        or "requirements-audio" in captured.err
    )


def test_list_audio_devices_does_not_open_window():
    result = main(["--list-audio-devices"])
    # 0 when PortAudio is present, 1 with install guidance otherwise.
    assert result in (0, 1)


def test_audio_mode_ignores_packet_source_validation():
    # --source replay without --replay-file must not reject audio mode.
    config = parse_config([
        "--mode", "audio",
        "--audio-device", "fake",
        "--source", "replay",
    ])
    assert config.mode == "audio"
    assert config.source.kind == "replay"  # parsed but unused by audio runtime

    result = main([
        "--mode", "audio",
        "--audio-device", "fake",
        "--source", "replay",
        "--renderer", "dummy",
        "--frames", "10",
    ])
    assert result == 0


def test_fake_audio_pygame_headless_smoke():
    result = main([
        "--mode", "audio",
        "--audio-device", "fake",
        "--renderer", "pygame",
        "--width", "320",
        "--height", "240",
        "--frames", "60",
    ])
    assert result == 0


def test_pygame_renders_spectrum_red_cap():
    from matrix_rain.config import ScreenConfig
    from matrix_rain.model import CellSnapshot, ColorId, MatrixSnapshot, SimulationStats
    from matrix_rain.rendering.pygame_renderer import PygameMatrixRenderer

    renderer = PygameMatrixRenderer(bloom=False)
    try:
        metrics = renderer.open(ScreenConfig(width=320, height=240))
        snapshot = MatrixSnapshot(
            cols=metrics.cols,
            rows=metrics.row_count,
            stats=SimulationStats(),
            cells=[
                CellSnapshot(
                    col=0,
                    row=0,
                    glyph="0",
                    color_id=ColorId.SPECTRUM,
                    brightness=1.0,
                    age=0.0,
                    is_head=False,
                )
            ],
        )
        # Must not raise (palette + colored glyph cache understand SPECTRUM).
        renderer.render(snapshot)
        renderer.present()
    finally:
        renderer.close()
