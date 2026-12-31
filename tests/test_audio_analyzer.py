import math

import numpy as np
import pytest

from matrix_rain.audio.analyzer import SpectrumAnalyzer
from matrix_rain.audio.model import AudioBlock

SAMPLE_RATE = 48000
FFT_SIZE = 2048


def tone(frequency: float, samples: int = FFT_SIZE, amplitude: float = 1.0) -> np.ndarray:
    t = np.arange(samples, dtype=np.float64) / SAMPLE_RATE
    return (amplitude * np.sin(2.0 * math.pi * frequency * t)).astype(np.float32)


def analyze_signal(
    signal: np.ndarray,
    band_count: int = 40,
    repeats: int = 30,
    **kwargs,
):
    analyzer = SpectrumAnalyzer(
        sample_rate=SAMPLE_RATE,
        fft_size=FFT_SIZE,
        band_count=band_count,
        **kwargs,
    )
    analyzer.feed(AudioBlock(signal, SAMPLE_RATE, 1, 0.0))
    spectrum = None
    for _ in range(repeats):
        spectrum = analyzer.analyze()
    return spectrum


def test_silence_produces_near_zero_bands():
    spectrum = analyze_signal(np.zeros(FFT_SIZE, dtype=np.float32))
    assert max(spectrum.bands) < 1e-3
    assert spectrum.rms == pytest.approx(0.0, abs=1e-6)


def test_low_frequency_energy_sits_in_low_bands():
    bands = np.array(analyze_signal(tone(80.0)).bands)
    third = len(bands) // 3

    assert int(np.argmax(bands)) < third
    assert float(bands[:third].sum()) > float(bands[-third:].sum())
    assert float(bands[:8].max()) > 0.5


def test_high_frequency_energy_sits_in_high_bands():
    bands = np.array(analyze_signal(tone(8000.0)).bands)
    third = len(bands) // 3

    assert int(np.argmax(bands)) >= 2 * third
    assert float(bands[-third:].sum()) > float(bands[:third].sum())
    # A pure high tone concentrates in one or two wide log bands, so assert
    # on the strongest high band rather than an average over all high bands.
    assert float(bands[-8:].max()) > 0.5


def test_low_and_high_tones_occupy_different_regions():
    low = np.array(analyze_signal(tone(80.0)).bands)
    high = np.array(analyze_signal(tone(8000.0)).bands)
    assert float(low[:8].sum()) > float(high[:8].sum())
    assert float(high[-8:].sum()) > float(low[-8:].sum())


def test_band_count_is_respected():
    spectrum = analyze_signal(tone(440.0), band_count=12)
    assert len(spectrum.bands) == 12


def test_all_bands_are_finite_and_normalized():
    spectrum = analyze_signal(tone(1200.0) * 0.8)
    assert len(spectrum.bands) == 40
    for value in spectrum.bands:
        assert math.isfinite(value)
        assert 0.0 <= value <= 1.0
    assert 0.0 <= spectrum.rms <= 1.0
    assert 0.0 <= spectrum.peak <= 1.0


def test_smoothing_softens_the_first_response():
    analyzer = SpectrumAnalyzer(band_count=8)
    analyzer.feed(AudioBlock(tone(440.0), SAMPLE_RATE, 1, 0.0))

    first = analyzer.analyze()
    active = int(np.argmax(first.bands))
    # Fast attack moves only part of the way on the first frame.
    assert 0.0 < first.bands[active] < 0.9

    for _ in range(40):
        converged = analyzer.analyze()
    # Repeated frames converge upward toward the instantaneous target.
    assert converged.bands[active] > first.bands[active] + 1e-4
    assert converged.bands[active] <= 1.0


def test_stereo_is_downmixed_to_mono():
    mono = tone(440.0)
    stereo = np.stack([mono, mono], axis=1)

    downmixed = SpectrumAnalyzer._to_mono(stereo, 2)
    assert downmixed.shape == (FFT_SIZE,)

    mono_spectrum = analyze_signal(mono)
    stereo_spectrum = analyze_signal(stereo)
    np.testing.assert_allclose(
        stereo_spectrum.bands, mono_spectrum.bands, atol=1e-5
    )


def test_short_input_is_zero_padded_without_error():
    analyzer = SpectrumAnalyzer(band_count=16)
    analyzer.feed(
        AudioBlock(np.zeros(128, dtype=np.float32), SAMPLE_RATE, 1, 0.0)
    )
    spectrum = analyzer.analyze()
    assert len(spectrum.bands) == 16
    assert all(math.isfinite(v) and 0.0 <= v <= 1.0 for v in spectrum.bands)


def test_process_block_returns_timestamped_spectrum():
    analyzer = SpectrumAnalyzer(band_count=8)
    block = AudioBlock(tone(300.0), SAMPLE_RATE, 1, 123.5)
    spectrum = analyzer.process_block(block)
    assert spectrum.timestamp == 123.5
    assert spectrum.sample_rate == SAMPLE_RATE


@pytest.mark.parametrize(
    "kwargs",
    [
        {"fft_size": 1},
        {"band_count": 0},
        {"min_hz": 1000.0, "max_hz": 100.0},
        {"smoothing": 1.0},
        {"smoothing": -0.1},
    ],
)
def test_invalid_analyzer_configuration(kwargs):
    with pytest.raises(ValueError):
        SpectrumAnalyzer(**kwargs)
