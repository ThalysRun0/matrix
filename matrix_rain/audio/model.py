from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class AudioBlock:
    """One chunk of PCM audio from an input device or fake source."""

    samples: np.ndarray
    sample_rate: int
    channels: int
    timestamp: float


@dataclass(frozen=True)
class AudioSpectrum:
    """Normalized log-frequency spectrum.

    ``bands`` runs from low frequency (left) to high frequency (right), with
    every value in the closed range ``0.0..1.0``. It is a tuple of plain
    Python floats so simulations and snapshots never retain NumPy arrays.
    """

    bands: tuple[float, ...]
    rms: float
    peak: float
    sample_rate: int
    timestamp: float = 0.0
