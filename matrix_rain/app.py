from __future__ import annotations

import statistics
import time
from collections.abc import Sequence

from .config import AppConfig
from .glyph_catalog import GLYPH_SETS
from .rendering import build_renderer
from .simulation import MatrixSimulation
from .sources import build_source


class FrameClock:
    def __init__(self, fps: int):
        self.target_seconds = 1.0 / max(1, fps)
        self._last = time.perf_counter()

    def tick(self) -> float:
        now = time.perf_counter()
        dt = now - self._last
        self._last = now
        return min(max(dt, 0.0), 0.1)

    def sleep_remaining(self, frame_started: float) -> None:
        remaining = self.target_seconds - (time.perf_counter() - frame_started)
        if remaining > 0:
            time.sleep(remaining)


def _print_benchmark(config: AppConfig, renderer, frame_times: Sequence[float], frame_count: int) -> None:
    print("\n=== Matrix benchmark ===")
    print(f"renderer: {config.render.backend}")
    print(f"source: {config.source.kind}")
    print(f"frames: {frame_count}")

    if frame_times:
        ordered = sorted(frame_times)
        average = statistics.mean(frame_times)
        median = statistics.median(frame_times)
        p95_index = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
        p95 = ordered[p95_index]
        print(f"avg frame: {average * 1000:.2f} ms")
        print(f"median frame: {median * 1000:.2f} ms")
        print(f"p95 frame: {p95 * 1000:.2f} ms")
        print(f"avg FPS: {1.0 / average:.1f}")

    report = getattr(renderer, "benchmark_report", None)
    if callable(report):
        for key, value in report().items():
            print(f"{key}: {value}")


def run(config: AppConfig) -> int:
    source = build_source(config.source)
    renderer = build_renderer(config.render)

    metrics = renderer.open(config.screen)
    max_streams = (
        config.simulation.max_streams
        if config.simulation.max_streams is not None
        else metrics.cols * config.simulation.max_streams_multiplier
    )

    simulation = MatrixSimulation(
        metrics=metrics,
        max_streams=max_streams,
        zero_intro_enabled=config.simulation.zero_intro,
        zero_fade_duration=config.simulation.zero_wall_fade_duration,
        zero_step_interval=config.simulation.zero_step_interval,
    )
    glyphs = GLYPH_SETS[config.simulation.glyph_set]

    source.start()

    # Present the zero wall before the first potentially slow font-map scan.
    # The dummy and GL backends may no-op or show a clear screen here.
    renderer.render_loading(0.0)
    renderer.present()

    clock = FrameClock(config.screen.fps)

    running = True
    paused = False
    loading_complete = False
    intro_started = False
    frame_count = 0
    buffered_events = []
    frame_times: list[float] = []

    try:
        while running:
            frame_started = time.perf_counter()
            dt = clock.tick()

            for action in renderer.pump_actions():
                if action.kind == "quit":
                    running = False
                elif action.kind == "pause":
                    paused = not paused

            if not loading_complete:
                progress = renderer.prepare_resources(glyphs, dt)
                if progress >= 1.0:
                    loading_complete = True
                renderer.render_loading(progress)
                renderer.present()

                # Keep reading sources during the one-time font/cache load so
                # piped tcpdump output is not allowed to back up unnecessarily.
                buffered_events.extend(source.drain(max_events=256))

                frame_count += 1
                if config.frames is not None and frame_count >= config.frames:
                    running = False

                if config.render.backend != "dummy" and not config.benchmark:
                    clock.sleep_remaining(frame_started)
                continue

            if not intro_started:
                simulation.start_zero_intro()
                intro_started = True

            buffered_events.extend(source.drain(max_events=256))
            if buffered_events:
                simulation.ingest_all(buffered_events)
                buffered_events.clear()

            if not paused:
                simulation.update(dt)

            renderer.render(simulation.snapshot())
            renderer.present()

            frame_count += 1
            if config.benchmark:
                frame_times.append(time.perf_counter() - frame_started)

            if config.frames is not None and frame_count >= config.frames:
                running = False

            if config.render.backend != "dummy" and not config.benchmark:
                clock.sleep_remaining(frame_started)

    except KeyboardInterrupt:
        pass
    finally:
        source.close()
        renderer.close()

    if config.benchmark:
        _print_benchmark(config, renderer, frame_times, frame_count)

    return 0
