"""Audio-spectrum input, analysis, and capture.

This package is intentionally split so that:

- :mod:`matrix_rain.audio.devices` and :mod:`matrix_rain.audio.analyzer`
  have no hard dependency on PortAudio/sounddevice,
- :mod:`matrix_rain.audio.capture` is the only module that starts real audio
  streams,
- the simulation only consumes :class:`~matrix_rain.audio.model.AudioSpectrum`.
"""

from __future__ import annotations
