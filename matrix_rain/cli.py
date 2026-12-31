from __future__ import annotations

import argparse
from pathlib import Path

from .config import (
    DEFAULT_FONT_SIZE,
    DEFAULT_FPS,
    DEFAULT_GRID_SEP,
    DEFAULT_SCREEN_HEIGHT,
    DEFAULT_SCREEN_WIDTH,
    AppConfig,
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
        description="Network-traffic-driven Matrix rain visualizer.",
    )

    screen = parser.add_argument_group("screen")
    screen.add_argument("--width", type=positive_int, default=DEFAULT_SCREEN_WIDTH)
    screen.add_argument("--height", type=positive_int, default=DEFAULT_SCREEN_HEIGHT)
    screen.add_argument("--font-size", type=positive_int, default=DEFAULT_FONT_SIZE)
    screen.add_argument("--grid-sep", type=non_negative_int, default=DEFAULT_GRID_SEP)
    screen.add_argument("--fps", type=positive_int, default=DEFAULT_FPS)
    screen.add_argument("--fullscreen", action="store_true", default=False)

    source = parser.add_argument_group("packet source")
    source.add_argument(
        "--source",
        choices=("stdin", "tcpdump", "dummy", "replay"),
        default="stdin",
    )
    source.add_argument("--iface", action="append", default=None)
    source.add_argument("--replay-file", type=Path, default=None)
    source.add_argument("--loop-replay", action="store_true", default=False)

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
    try:
        screen_config.validate()
    except ValueError as exc:
        parser.error(str(exc))

    if args.source == "replay" and args.replay_file is None:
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
    )


def main(argv: list[str] | None = None) -> int:
    config = parse_config(argv)

    # Imported here so `matrix_rain.cli` remains usable for config tests
    # without importing pygame or the application loop.
    from .app import run

    return run(config)
