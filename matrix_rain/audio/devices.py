"""Audio device discovery and pure device-spec resolution.

The resolver (:func:`resolve_audio_device`) is pure and unit-testable with a
fake device list. Real PortAudio discovery is lazy: :mod:`sounddevice` is only
imported when :func:`query_audio_devices` is called, so the rest of the
application and the test suite do not require audio hardware or the optional
dependency.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass


class AudioSetupError(Exception):
    """Base class for audio configuration/startup problems."""


class AudioDependencyError(AudioSetupError):
    """Raised when sounddevice/PortAudio is unavailable."""


class AudioDeviceError(AudioSetupError):
    """Raised when a requested audio device cannot be resolved or opened."""


@dataclass(frozen=True)
class AudioDeviceInfo:
    index: int
    name: str
    max_input_channels: int = 0
    max_output_channels: int = 0
    default_samplerate: float = 0.0
    host_api: str = ""
    is_default_input: bool = False
    is_default_output: bool = False

    @property
    def is_input(self) -> bool:
        return self.max_input_channels > 0


def _dependency_message(exc: BaseException | None = None) -> str:
    lines = [
        "Audio support requires the optional audio dependencies.",
        "Install them with:",
        f"  {sys.executable} -m pip install -r requirements-audio.txt",
        "You may also need the system PortAudio package, for example:",
        "  sudo apt install libportaudio2",
    ]
    if exc is not None:
        lines.append(f"Details: {type(exc).__name__}: {exc}")
    return "\n".join(lines)


def _load_sounddevice():
    try:
        import sounddevice as sd
    except (ImportError, OSError) as exc:  # missing package or libportaudio
        raise AudioDependencyError(_dependency_message(exc)) from exc
    return sd


def query_audio_devices() -> list[AudioDeviceInfo]:
    """Return every PortAudio device, marking the system defaults.

    Output-only devices are included so ``--list-audio-devices`` can show
    them, but the resolver only selects input-capable devices.
    """
    sd = _load_sounddevice()

    try:
        raw_devices = list(sd.query_devices())
    except Exception as exc:  # pragma: no cover - depends on host audio stack
        raise AudioDeviceError(f"Could not query audio devices: {exc}") from exc

    default_input = -1
    default_output = -1
    try:
        default_pair = sd.default.device
        if default_pair is not None:
            default_input = int(default_pair[0])
            default_output = int(default_pair[1])
    except (TypeError, ValueError, IndexError):
        pass

    host_api_names: dict[int, str] = {}

    def host_name(host_api_index: int) -> str:
        if host_api_index not in host_api_names:
            try:
                host_api_names[host_api_index] = str(
                    sd.query_hostapis(host_api_index).get("name", "")
                )
            except Exception:
                host_api_names[host_api_index] = ""
        return host_api_names[host_api_index]

    devices: list[AudioDeviceInfo] = []
    for index, raw in enumerate(raw_devices):
        devices.append(
            AudioDeviceInfo(
                index=index,
                name=str(raw.get("name", f"device-{index}")),
                max_input_channels=int(raw.get("max_input_channels", 0) or 0),
                max_output_channels=int(raw.get("max_output_channels", 0) or 0),
                default_samplerate=float(raw.get("default_samplerate", 0.0) or 0.0),
                host_api=host_name(int(raw.get("hostapi", 0) or 0)),
                is_default_input=(index == default_input),
                is_default_output=(index == default_output),
            )
        )

    return devices


def _input_devices(devices: list[AudioDeviceInfo] | tuple[AudioDeviceInfo, ...]):
    return [device for device in devices if device.is_input]


def _default_input(devices) -> AudioDeviceInfo | None:
    inputs = _input_devices(devices)
    for device in inputs:
        if device.is_default_input:
            return device
    return inputs[0] if inputs else None


def _device_listing_hint(devices) -> str:
    names = "\n".join(
        f"  [{d.index}] {d.name} (in={d.max_input_channels})"
        for d in _input_devices(devices)
    )
    if not names:
        return "No input-capable audio devices were found."
    return f"Available input devices:\n{names}"


def resolve_audio_device(
    spec: str | int | None,
    devices: list[AudioDeviceInfo] | tuple[AudioDeviceInfo, ...],
) -> AudioDeviceInfo:
    """Resolve a CLI device spec against a device list.

    Accepted specs are documented in
    ``.opencode/implements/10-audio-spectrum-visualizer.md`` section 4.3.
    """
    inputs = _input_devices(devices)

    if spec is None:
        spec_text = "default"
    else:
        spec_text = str(spec).strip()

    lowered = spec_text.lower()

    if lowered in ("", "default"):
        device = _default_input(devices)
        if device is None:
            raise AudioDeviceError(
                "No default audio input is available.\n" + _device_listing_hint(devices)
            )
        return device

    if lowered == "fake":
        # Synthetic marker; the application builds FakeAudioInput directly and
        # never opens this index through PortAudio.
        return AudioDeviceInfo(
            index=-1,
            name="Fake Audio Device",
            max_input_channels=2,
            default_samplerate=48000.0,
        )

    if lowered == "monitor":
        for device in inputs:
            name = device.name.lower()
            if "monitor" in name or "loopback" in name:
                return device
        raise AudioDeviceError(
            "No monitor/loopback audio source was found.\n"
            "System-audio capture needs a monitor source such as "
            "'<output>.monitor'. You can inspect PipeWire/PulseAudio with:\n"
            "  pactl list sources short   (pipewire-pulse / PulseAudio)\n"
            "  pw-cli ls Node             (native PipeWire)\n"
            + _device_listing_hint(devices)
        )

    # Exact numeric index.
    if spec_text.isdigit() or (spec_text.startswith("-") and spec_text[1:].isdigit()):
        wanted_index = int(spec_text)
        for device in devices:
            if device.index == wanted_index:
                if not device.is_input:
                    raise AudioDeviceError(
                        f"Audio device {wanted_index} ({device.name!r}) has no "
                        "input channels and cannot be used for capture."
                    )
                return device
        raise AudioDeviceError(
            f"No audio device with index {wanted_index}.\n"
            + _device_listing_hint(devices)
        )

    # Exact case-insensitive name match (input devices only).
    exact = [device for device in inputs if device.name.lower() == lowered]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        matches = ", ".join(f"[{d.index}] {d.name}" for d in exact)
        raise AudioDeviceError(
            f"Audio device name {spec_text!r} is ambiguous: {matches}. "
            "Use the numeric index instead."
        )

    # Unique case-insensitive substring match.
    substring_matches = [
        device for device in inputs if lowered in device.name.lower()
    ]
    if len(substring_matches) == 1:
        return substring_matches[0]
    if len(substring_matches) > 1:
        matches = "\n".join(
            f"  [{d.index}] {d.name}" for d in substring_matches
        )
        raise AudioDeviceError(
            f"Audio device substring {spec_text!r} matches multiple devices:\n"
            f"{matches}\nUse a more specific name or the numeric index."
        )

    raise AudioDeviceError(
        f"No audio input device matches {spec_text!r}.\n"
        + _device_listing_hint(devices)
    )


def format_device_table(devices: list[AudioDeviceInfo]) -> str:
    """Render the ``--list-audio-devices`` table as plain text."""
    lines = [
        "Index  Name                                             In  Out  Rate      Default",
        "-----  -----------------------------------------------  --  ---  --------  -------",
    ]
    for device in devices:
        default_markers = []
        if device.is_default_input:
            default_markers.append("input")
        if device.is_default_output:
            default_markers.append("output")
        default_label = ",".join(default_markers)

        name = device.name
        if len(name) > 47:
            name = name[:46] + "…"

        lines.append(
            f"{device.index:<5}  {name:<47}  "
            f"{device.max_input_channels:<2}  {device.max_output_channels:<3}  "
            f"{device.default_samplerate:<8.0f}  {default_label}"
        )

    default_input = next((d for d in devices if d.is_default_input), None)
    if default_input is not None:
        lines.append("")
        lines.append(
            f"Default input: [{default_input.index}] {default_input.name}"
        )
    return "\n".join(lines)


def print_device_listing() -> int:
    """Print the device table or an actionable dependency message.

    Returns a process exit code (``0`` on success, ``1`` if the optional
    audio dependency/PortAudio is unavailable).
    """
    try:
        devices = query_audio_devices()
    except AudioDependencyError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(format_device_table(devices))
    return 0
