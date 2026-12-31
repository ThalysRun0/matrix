"""Audio capture backends.

The PortAudio callback is intentionally tiny: it only copies PCM into a
bounded queue. FFT analysis and simulation updates happen on the application
thread. :class:`FakeAudioInput` lives in :mod:`matrix_rain.audio.fake_audio`.
"""

from __future__ import annotations

import queue
import time
from typing import Protocol

from .devices import (
    AudioDeviceError,
    query_audio_devices,
    resolve_audio_device,
)
from .fake_audio import FakeAudioInput
from .model import AudioBlock


class AudioInput(Protocol):
    def start(self) -> None: ...

    def drain_blocks(self, max_blocks: int = 8) -> list[AudioBlock]: ...

    def close(self) -> None: ...


class SoundDeviceAudioInput:
    """sounddevice/PortAudio input with a small callback queue."""

    def __init__(
        self,
        device: int | None = None,
        sample_rate: int = 48000,
        block_size: int = 1024,
        channels: int = 1,
        queue_size: int = 64,
    ):
        self.device = device
        self.sample_rate = int(sample_rate)
        self.block_size = int(block_size)
        self.channels = int(channels)

        self._queue: queue.Queue[AudioBlock] = queue.Queue(maxsize=queue_size)
        self._stream = None
        self._sd = None
        self._closed = False

        self.dropped_blocks = 0
        self.overflow_count = 0
        self.status_count = 0

    def start(self) -> None:
        try:
            import sounddevice as sd
        except (ImportError, OSError) as exc:
            from .devices import AudioDependencyError, _dependency_message

            raise AudioDependencyError(_dependency_message(exc)) from exc

        self._sd = sd

        def callback(indata, frames, time_info, status):  # noqa: ANN001
            if status:
                self.status_count += 1
            block = AudioBlock(
                samples=indata.copy(),
                sample_rate=self.sample_rate,
                channels=self.channels,
                timestamp=time.time(),
            )
            try:
                self._queue.put_nowait(block)
            except queue.Full:
                # Analysis only needs recent audio: drop the oldest block.
                try:
                    self._queue.get_nowait()
                    self._queue.put_nowait(block)
                except queue.Empty:
                    pass
                self.dropped_blocks += 1
                self.overflow_count += 1

        stream = None
        try:
            stream = sd.InputStream(
                samplerate=self.sample_rate,
                blocksize=self.block_size,
                device=self.device,
                channels=self.channels,
                dtype="float32",
                callback=callback,
            )
            stream.start()
            self._stream = stream
        except Exception as exc:
            # Release a partially opened stream before reporting failure.
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass
            raise AudioDeviceError(
                f"Could not open audio input device {self.device!r} "
                f"at {self.sample_rate} Hz: {exc}"
            ) from exc

    def drain_blocks(self, max_blocks: int = 8) -> list[AudioBlock]:
        blocks: list[AudioBlock] = []
        for _ in range(max_blocks):
            try:
                blocks.append(self._queue.get_nowait())
            except queue.Empty:
                break
        return blocks

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        stream = self._stream
        if stream is not None:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
        self._stream = None


def create_audio_input(audio_config) -> AudioInput:
    """Build the configured audio input.

    ``fake`` never touches PortAudio. Everything else is resolved against the
    real device list and opened through :class:`SoundDeviceAudioInput`.
    """
    spec = (getattr(audio_config, "device", "default") or "default").strip()

    if spec.lower() == "fake":
        return FakeAudioInput(
            sample_rate=audio_config.sample_rate,
            block_size=audio_config.block_size,
        )

    devices = query_audio_devices()
    info = resolve_audio_device(spec, devices)

    device_index = info.index if info.index >= 0 else None
    return SoundDeviceAudioInput(
        device=device_index,
        sample_rate=audio_config.sample_rate,
        block_size=audio_config.block_size,
        channels=1,
    )
