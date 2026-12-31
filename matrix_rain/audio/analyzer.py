"""Pure-NumPy spectrum analysis for audio-driven Matrix columns.

This module deliberately has **no** dependency on sounddevice, Pygame, OpenGL,
or the simulation. It turns mono/stereo PCM blocks into normalized, smoothed
log-frequency bands.
"""

from __future__ import annotations

import numpy as np

from .model import AudioBlock, AudioSpectrum

_EPSILON = 1e-10
_NOISE_FLOOR_DB = -70.0
_CEILING_DB = -12.0
_GAMMA = 1.4
_ATTACK = 0.55


class SpectrumAnalyzer:
    """Rolling-buffer FFT analyzer with log-spaced bands and smoothing."""

    def __init__(
        self,
        sample_rate: int = 48000,
        fft_size: int = 2048,
        band_count: int = 40,
        min_hz: float = 30.0,
        max_hz: float = 16000.0,
        sensitivity: float = 1.25,
        smoothing: float = 0.82,
    ):
        if fft_size < 2:
            raise ValueError("fft_size must be at least 2")
        if band_count < 1:
            raise ValueError("band_count must be at least 1")
        if min_hz <= 0 or max_hz <= min_hz:
            raise ValueError("require 0 < min_hz < max_hz")
        if not 0.0 <= smoothing < 1.0:
            raise ValueError("smoothing must be in [0, 1)")

        self.sample_rate = int(sample_rate)
        self.fft_size = int(fft_size)
        self.band_count = int(band_count)
        self.min_hz = float(min_hz)
        self.max_hz = float(max_hz)
        self.sensitivity = float(sensitivity)
        self.smoothing = float(smoothing)

        self._window = np.hanning(self.fft_size).astype(np.float32)
        # Dividing the rfft magnitudes by the window's coherent gain makes a
        # full-scale sine peak land near 1.0 (0 dB), which is the scale the
        # dB noise-floor/ceiling constants were chosen for.
        self._magnitude_scale = float(self._window.sum()) / 2.0
        self._buffer = np.zeros(self.fft_size, dtype=np.float32)
        self._last_mono = np.zeros(0, dtype=np.float32)
        self._previous = np.zeros(self.band_count, dtype=np.float32)

        nyquist = self.sample_rate / 2.0
        upper = min(self.max_hz, nyquist)
        # geomspace requires start < stop; guard against extreme configs.
        lower = min(self.min_hz, upper * 0.5)
        self._edges = np.geomspace(lower, upper, self.band_count + 1)

        frequencies = np.fft.rfftfreq(self.fft_size, 1.0 / self.sample_rate)
        self._band_bins = self._build_band_bins(frequencies)

    def _build_band_bins(self, frequencies: np.ndarray) -> list[np.ndarray]:
        bins: list[np.ndarray] = []
        for band in range(self.band_count):
            low = self._edges[band]
            high = self._edges[band + 1]
            if band == self.band_count - 1:
                mask = (frequencies >= low) & (frequencies <= high)
            else:
                mask = (frequencies >= low) & (frequencies < high)

            indices = np.flatnonzero(mask)
            if indices.size == 0:
                # Narrow low-frequency log bands can be narrower than one FFT
                # bin. Fall back to the bin nearest the band centre so no band
                # is permanently silent.
                centre = np.sqrt(low * high)
                nearest = int(np.argmin(np.abs(frequencies - centre)))
                indices = np.array([nearest], dtype=int)
            bins.append(indices)
        return bins

    @staticmethod
    def _to_mono(samples: np.ndarray, channels: int) -> np.ndarray:
        array = np.asarray(samples, dtype=np.float32)
        if array.ndim == 1:
            return array
        if array.shape[1] == 1:
            return array[:, 0]
        # Average interleaved/planar channels. sounddevice blocks arrive as
        # (frames, channels); this also tolerates (channels, frames) only when
        # the caller passes the correct channel count, so prefer axis 1.
        return array.mean(axis=1).astype(np.float32, copy=False)

    def feed(self, block: AudioBlock | np.ndarray, channels: int | None = None) -> None:
        """Append one block to the rolling mono buffer."""
        if isinstance(block, AudioBlock):
            mono = self._to_mono(block.samples, block.channels)
        else:
            mono = self._to_mono(block, channels or 1)

        mono = np.asarray(mono, dtype=np.float32).reshape(-1)
        if mono.size == 0:
            return

        self._last_mono = mono
        combined = np.concatenate((self._buffer, mono))
        self._buffer = combined[-self.fft_size :].astype(np.float32, copy=False)

    def analyze(self, timestamp: float = 0.0) -> AudioSpectrum:
        """Compute the current smoothed spectrum from the rolling buffer."""
        windowed = self._buffer * self._window
        spectrum = np.fft.rfft(windowed)
        magnitudes = (
            np.abs(spectrum).astype(np.float32) / self._magnitude_scale
        )

        band_magnitudes = np.empty(self.band_count, dtype=np.float32)
        for band, indices in enumerate(self._band_bins):
            band_magnitudes[band] = float(magnitudes[indices].mean())

        magnitude_db = 20.0 * np.log10(band_magnitudes + _EPSILON)
        normalized = (magnitude_db - _NOISE_FLOOR_DB) / (
            _CEILING_DB - _NOISE_FLOOR_DB
        )
        normalized = np.clip(normalized, 0.0, 1.0)
        normalized = np.power(normalized, _GAMMA, dtype=np.float32)
        normalized = np.clip(normalized * self.sensitivity, 0.0, 1.0)

        target = normalized
        previous = self._previous
        attack_mask = target > previous
        attacked = previous + (target - previous) * _ATTACK
        released = previous * self.smoothing + target * (1.0 - self.smoothing)
        smoothed = np.where(attack_mask, attacked, released).astype(np.float32)
        smoothed = np.clip(smoothed, 0.0, 1.0)
        self._previous = smoothed

        if self._last_mono.size:
            rms = float(np.sqrt(np.mean(self._last_mono.astype(np.float64) ** 2)))
            peak = float(np.max(np.abs(self._last_mono)))
        else:
            rms = 0.0
            peak = 0.0

        return AudioSpectrum(
            bands=tuple(float(value) for value in smoothed),
            rms=max(0.0, min(1.0, rms)),
            peak=max(0.0, min(1.0, peak)),
            sample_rate=self.sample_rate,
            timestamp=float(timestamp),
        )

    def process_block(self, block: AudioBlock) -> AudioSpectrum:
        """Convenience: feed a block and immediately analyze it."""
        self.feed(block)
        return self.analyze(block.timestamp)
