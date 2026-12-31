from __future__ import annotations

import statistics
import time
from collections.abc import Sequence

from .audio.analyzer import SpectrumAnalyzer
from .audio.capture import create_audio_input
from .audio.model import AudioSpectrum
from .config import AppConfig
from .glyph_catalog import GLYPH_SETS
from .rendering import build_renderer
from .simulation import MatrixSimulation
from .simulation.audio_engine import AudioRainSimulation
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


class NetworkRuntime:
    """Packet-source + MatrixSimulation runtime (the original mode)."""

    mode = "network"

    def __init__(self, config: AppConfig, metrics, glyphs: Sequence[str]):
        self.config = config
        self.metrics = metrics

        max_streams = (
            config.simulation.max_streams
            if config.simulation.max_streams is not None
            else metrics.cols * config.simulation.max_streams_multiplier
        )
        self.simulation = MatrixSimulation(
            metrics=metrics,
            max_streams=max_streams,
            zero_intro_enabled=config.simulation.zero_intro,
            zero_fade_duration=config.simulation.zero_wall_fade_duration,
            zero_step_interval=config.simulation.zero_step_interval,
        )
        self.source = build_source(config.source)
        self._buffered_events = []

    def start(self) -> None:
        self.source.start()

    def loading_tick(self, dt: float) -> None:
        # Keep reading sources during the one-time font/cache load so piped
        # tcpdump output is not allowed to back up unnecessarily.
        self._buffered_events.extend(self.source.drain(max_events=256))

    def start_intro(self) -> None:
        self.simulation.start_zero_intro()

    def advance(self, dt: float, paused: bool):
        self._buffered_events.extend(self.source.drain(max_events=256))
        if self._buffered_events:
            self.simulation.ingest_all(self._buffered_events)
            self._buffered_events.clear()

        if not paused:
            self.simulation.update(dt)

        return self.simulation.snapshot()

    def close(self) -> None:
        self.source.close()

    def input_description(self) -> str:
        return f"source: {self.config.source.kind}"


class AudioRuntime:
    """Audio input + FFT analyzer + AudioRainSimulation runtime."""

    mode = "audio"

    def __init__(self, config: AppConfig, metrics, glyphs: Sequence[str]):
        self.config = config
        self.metrics = metrics
        audio_config = config.audio

        self.band_count = (
            audio_config.band_count
            if audio_config.band_count is not None
            else metrics.cols
        )

        self.analyzer = SpectrumAnalyzer(
            sample_rate=audio_config.sample_rate,
            fft_size=audio_config.fft_size,
            band_count=self.band_count,
            min_hz=audio_config.min_hz,
            max_hz=audio_config.max_hz,
            sensitivity=audio_config.sensitivity,
            smoothing=audio_config.smoothing,
        )
        self.simulation = AudioRainSimulation(
            metrics=metrics,
            glyphs=glyphs,
            idle_rain=audio_config.idle_rain,
            zero_intro_enabled=config.simulation.zero_intro,
            zero_fade_duration=config.simulation.zero_wall_fade_duration,
            zero_step_interval=config.simulation.zero_step_interval,
        )
        # Resolves the device and may raise AudioSetupError before the capture
        # stream is started; run() closes the renderer on failure.
        self.audio_input = create_audio_input(audio_config)

        self._last_spectrum = AudioSpectrum(
            bands=tuple(0.0 for _ in range(self.band_count)),
            rms=0.0,
            peak=0.0,
            sample_rate=audio_config.sample_rate,
            timestamp=0.0,
        )

    def start(self) -> None:
        self.audio_input.start()

    def loading_tick(self, dt: float) -> None:
        # Drain capture blocks while glyphs prepare (the queue is bounded and
        # drop-oldest anyway) and keep the analyzer buffer warm.
        for block in self.audio_input.drain_blocks(max_blocks=8):
            self.analyzer.feed(block)

    def start_intro(self) -> None:
        self.simulation.start_zero_intro()

    def advance(self, dt: float, paused: bool):
        blocks = self.audio_input.drain_blocks(max_blocks=8)
        if blocks:
            for block in blocks:
                self.analyzer.feed(block)
            self._last_spectrum = self.analyzer.analyze(
                timestamp=blocks[-1].timestamp
            )

        if not paused:
            self.simulation.update_audio(self._last_spectrum, dt)

        return self.simulation.snapshot()

    def close(self) -> None:
        self.audio_input.close()

    def input_description(self) -> str:
        return (
            f"audio device: {self.config.audio.device} "
            f"({self.band_count} bands, {self.config.audio.sample_rate} Hz)"
        )


def build_runtime(config: AppConfig, metrics, glyphs: Sequence[str]):
    if config.mode == "audio":
        return AudioRuntime(config, metrics, glyphs)
    return NetworkRuntime(config, metrics, glyphs)


def _print_benchmark(
    config: AppConfig,
    renderer,
    frame_times: Sequence[float],
    frame_count: int,
    runtime=None,
) -> None:
    print("\n=== Matrix benchmark ===")
    print(f"mode: {config.mode}")
    print(f"renderer: {config.render.backend}")
    if runtime is not None:
        print(runtime.input_description())
    else:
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
    renderer = build_renderer(config.render)
    metrics = renderer.open(config.screen)

    runtime = None
    try:
        glyphs = GLYPH_SETS[config.simulation.glyph_set]
        runtime = build_runtime(config, metrics, glyphs)
        runtime.start()
    except BaseException:
        # Do not leak the renderer/window or an opened input if runtime
        # construction or source startup fails (e.g. a bad audio device).
        if runtime is not None:
            try:
                runtime.close()
            except Exception:
                pass
        renderer.close()
        raise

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

                # Keep the input runtime drained during resource loading.
                runtime.loading_tick(dt)

                frame_count += 1
                if config.frames is not None and frame_count >= config.frames:
                    running = False

                if config.render.backend != "dummy" and not config.benchmark:
                    clock.sleep_remaining(frame_started)
                continue

            if not intro_started:
                runtime.start_intro()
                intro_started = True

            snapshot = runtime.advance(dt, paused)
            renderer.render(snapshot)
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
        runtime.close()
        renderer.close()

    if config.benchmark:
        _print_benchmark(config, renderer, frame_times, frame_count, runtime)

    return 0
