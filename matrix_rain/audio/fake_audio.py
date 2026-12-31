"""Deterministic synthetic audio for tests, demos, and benchmarks.

The fake source produces real PCM blocks (rather than injecting spectra), so
the whole capture -> analysis -> simulation chain is exercised without audio
hardware. The signal is a fixed, seed-free mixture of a pulsing bass tone, a
swelling mid chord, and a tremolo high tone.
"""

from __future__ import annotations

import math

import numpy as np

from .model import AudioBlock

_TWO_PI = 2.0 * math.pi


class FakeAudioInput:
    """Produces one deterministic PCM block per :meth:`drain_blocks` call."""

    def __init__(
        self,
        sample_rate: int = 48000,
        block_size: int = 1024,
        channels: int = 1,
    ):
        self.sample_rate = int(sample_rate)
        self.block_size = int(block_size)
        self.channels = int(channels)
        self._frame_offset = 0
        # Fixed-seed generator makes the noise bed deterministic.
        self._rng = np.random.default_rng(20261231)
        self.dropped_blocks = 0
        self.overflow_count = 0
        self.started = False
        self.closed = False

    def start(self) -> None:
        self.started = True

    def _make_block(self) -> AudioBlock:
        n = self.block_size
        start = self._frame_offset
        # float64 for phase accuracy; the analyzer converts to float32.
        t = (np.arange(n, dtype=np.float64) + start) / self.sample_rate

        # Slow bass pulse (~0.5 Hz amplitude LFO) on a 60 Hz fundamental.
        bass_env = 0.55 + 0.45 * np.sin(_TWO_PI * 0.5 * t)
        bass = 0.55 * np.sin(_TWO_PI * 60.0 * t) * bass_env

        # Mid chord with an 8-second swell.
        mid_env = 0.5 + 0.5 * np.sin(_TWO_PI * (1.0 / 8.0) * t + math.pi)
        mid = (
            0.30 * np.sin(_TWO_PI * 440.0 * t)
            + 0.20 * np.sin(_TWO_PI * 554.37 * t)
            + 0.15 * np.sin(_TWO_PI * 659.25 * t)
        ) * mid_env

        # Bright high tone with a fast tremolo and a slow pitch sweep.
        high_freq = 6500.0 + 1500.0 * np.sin(_TWO_PI * (1.0 / 16.0) * t)
        high_phase = _TWO_PI * (
            6500.0 * t
            + 1500.0
            * (16.0 / _TWO_PI)
            * (1.0 - np.cos(_TWO_PI * (1.0 / 16.0) * t))
        )
        high_env = 0.35 * (0.5 + 0.5 * np.sin(_TWO_PI * 3.0 * t)) ** 2
        high = 0.25 * np.sin(high_phase) * high_env
        # Keep the frequency variable referenced for readability/debugging.
        _ = high_freq

        # Soft broadband noise bed so the spectrum has energy across every
        # band and idle columns still receive a little motion. A slow amplitude
        # LFO keeps it from sounding/static-looking constant.
        noise_lfo = 0.6 + 0.4 * (0.5 + 0.5 * np.sin(_TWO_PI * 0.2 * t))
        noise = 0.045 * self._rng.standard_normal(n) * noise_lfo

        mix = bass + mid + high + noise
        mix = np.tanh(mix * 1.2) * 0.9
        samples = mix.astype(np.float32)

        if self.channels > 1:
            samples = np.repeat(samples[:, None], self.channels, axis=1)

        self._frame_offset += n
        timestamp = self._frame_offset / self.sample_rate
        return AudioBlock(
            samples=samples,
            sample_rate=self.sample_rate,
            channels=self.channels,
            timestamp=timestamp,
        )

    def drain_blocks(self, max_blocks: int = 8) -> list[AudioBlock]:
        if max_blocks <= 0:
            return []
        return [self._make_block()]

    def close(self) -> None:
        self.closed = True
