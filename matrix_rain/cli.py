from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .audio.devices import AudioSetupError
from .config import (
    DEFAULT_AUDIO_BLOCK_SIZE,
    DEFAULT_AUDIO_FFT_SIZE,
    DEFAULT_AUDIO_MAX_HZ,
    DEFAULT_AUDIO_MIN_HZ,
    DEFAULT_AUDIO_SAMPLE_RATE,
    DEFAULT_AUDIO_SENSITIVITY,
    DEFAULT_AUDIO_SMOOTHING,
    DEFAULT_FONT_SIZE,
    DEFAULT_FPS,
    DEFAULT_GRID_SEP,
    DEFAULT_SCREEN_HEIGHT,
    DEFAULT_SCREEN_WIDTH,
    AUDIO_MAPPINGS,
    AppConfig,
    AudioConfig,
    RenderConfig,
    ScreenConfig,
    SimulationConfig,
    SourceConfig,
)
from .glyph_catalog import GLYPH_SETS, DEFAULT_GLYPH_SET


def positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("must be an integer") from exc
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return parsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="matrix-rain",
        description="Network-traffic and audio-spectrum Matrix rain visualizer.",
    )

    mode = parser.add_argument_group("mode")
    mode.add_argument(
        "--mode",
        choices=("network", "audio"),
        default="network",
        help="Input mode: packet-driven network rain or audio-spectrum rain "
        "(default: network).",
    )

    screen = parser.add_argument_group("screen")
    screen.add_argument("--width", type=positive_int, default=DEFAULT_SCREEN_WIDTH)
    screen.add_argument("--height", type=positive_int, default=DEFAULT_SCREEN_HEIGHT)
    screen.add_argument("--font-size", type=positive_int, default=DEFAULT_FONT_SIZE)
    screen.add_argument("--grid-sep", type=non_negative_int, default=DEFAULT_GRID_SEP)
    screen.add_argument("--fps", type=positive_int, default=DEFAULT_FPS)
    screen.add_argument("--fullscreen", action="store_true", default=False)

    source = parser.add_argument_group("packet source (network mode)")
    source.add_argument(
        "--source",
        choices=("stdin", "tcpdump", "dummy", "replay"),
        default="stdin",
    )
    source.add_argument("--iface", action="append", default=None)
    source.add_argument("--replay-file", type=Path, default=None)
    source.add_argument("--loop-replay", action="store_true", default=False)

    audio = parser.add_argument_group("audio (audio mode)")
    audio.add_argument(
        "--audio-device",
        default="default",
        help="Audio input: 'default', 'fake', 'monitor', a device index, or a "
        "device-name substring (default: default).",
    )
    audio.add_argument(
        "--list-audio-devices",
        action="store_true",
        default=False,
        help="List usable audio input/output devices and exit.",
    )
    audio.add_argument(
        "--audio-sample-rate",
        type=positive_int,
        default=DEFAULT_AUDIO_SAMPLE_RATE,
    )
    audio.add_argument(
        "--audio-block-size",
        type=positive_int,
        default=DEFAULT_AUDIO_BLOCK_SIZE,
    )
    audio.add_argument(
        "--audio-fft-size",
        type=positive_int,
        default=DEFAULT_AUDIO_FFT_SIZE,
    )
    audio.add_argument(
        "--audio-bands",
        type=positive_int,
        default=None,
        help="Analyzer band count; defaults to the grid column count.",
    )
    audio.add_argument("--audio-min-hz", type=float, default=DEFAULT_AUDIO_MIN_HZ)
    audio.add_argument("--audio-max-hz", type=float, default=DEFAULT_AUDIO_MAX_HZ)
    audio.add_argument(
        "--audio-sensitivity",
        type=float,
        default=DEFAULT_AUDIO_SENSITIVITY,
    )
    audio.add_argument(
        "--audio-smoothing",
        type=float,
        default=DEFAULT_AUDIO_SMOOTHING,
        help="Release smoothing in [0, 1); higher values fall more slowly.",
    )
    audio.add_argument(
        "--audio-mapping",
        choices=AUDIO_MAPPINGS,
        default="rain",
        help="Audio visualization mapping (v1 implements 'rain').",
    )
    audio.add_argument(
        "--audio-idle-rain",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="Keep sparse rain moving during silence (default: enabled).",
    )

    renderer = parser.add_argument_group("renderer")
    renderer.add_argument("--renderer", choices=("dummy", "pygame", "gl"), default="pygame")
    renderer.add_argument("--no-bloom", action="store_true", default=False)

    simulation = parser.add_argument_group("simulation")
    simulation.add_argument("--max-streams", type=positive_int, default=None)
    simulation.add_argument("--no-zero-intro", action="store_true", default=False)
    simulation.add_argument(
        "--glyph-set",
        choices=tuple(GLYPH_SETS.keys()),
        default=DEFAULT_GLYPH_SET,
    )

    benchmark = parser.add_argument_group("benchmark")
    benchmark.add_argument("--frames", type=positive_int, default=None)
    benchmark.add_argument("--benchmark", action="store_true", default=False)

    return parser


def _audio_config_from_args(args: argparse.Namespace) -> AudioConfig:
    return AudioConfig(
        device=args.audio_device,
        sample_rate=args.audio_sample_rate,
        block_size=args.audio_block_size,
        fft_size=args.audio_fft_size,
        band_count=args.audio_bands,
        min_hz=args.audio_min_hz,
        max_hz=args.audio_max_hz,
        sensitivity=args.audio_sensitivity,
        smoothing=args.audio_smoothing,
        mapping=args.audio_mapping,
        idle_rain=args.audio_idle_rain,
    )


def parse_config(argv: list[str] | None = None) -> AppConfig:
    parser = build_parser()
    args = parser.parse_args(argv)

    screen_config = ScreenConfig(
        width=args.width,
        height=args.height,
        font_size=args.font_size,
        grid_sep=args.grid_sep,
        fps=args.fps,
        fullscreen=args.fullscreen,
    )

    audio_config = _audio_config_from_args(args)

    try:
        screen_config.validate()
        audio_config.validate()
    except ValueError as exc:
        parser.error(str(exc))

    # Packet-source validation only applies to network mode; audio mode
    # ignores the packet source options entirely.
    if (
        args.mode == "network"
        and args.source == "replay"
        and args.replay_file is None
    ):
        parser.error("--replay-file is required when --source replay")

    return AppConfig(
        screen=screen_config,
        source=SourceConfig(
            kind=args.source,
            interfaces=tuple(args.iface or ()),
            replay_file=args.replay_file,
            loop_replay=args.loop_replay,
        ),
        render=RenderConfig(backend=args.renderer, bloom=not args.no_bloom),
        simulation=SimulationConfig(
            max_streams=args.max_streams,
            zero_intro=not args.no_zero_intro,
            glyph_set=args.glyph_set,
        ),
        frames=args.frames,
        benchmark=args.benchmark,
        mode=args.mode,
        audio=audio_config,
        list_audio_devices=args.list_audio_devices,
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_config(argv)

    if config.list_audio_devices:
        # Imported lazily so `--list-audio-devices` stays light and never opens
        # a renderer window.
        from .audio.devices import print_device_listing

        return print_device_listing()

    # Imported here so `matrix_rain.cli` remains usable for config tests
    # without importing pygame or the application loop.
    from .app import run

    try:
        return run(config)
    except AudioSetupError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
