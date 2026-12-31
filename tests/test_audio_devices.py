import pytest

from matrix_rain.audio.devices import (
    AudioDependencyError,
    AudioDeviceError,
    AudioDeviceInfo,
    format_device_table,
    print_device_listing,
    query_audio_devices,
    resolve_audio_device,
)

# Mirrors the fake device list in plan doc 10 section 12.2.
DEVICES = [
    AudioDeviceInfo(index=0, name="Analog Input", max_input_channels=2),
    AudioDeviceInfo(index=1, name="Analog Output Monitor", max_input_channels=2),
    AudioDeviceInfo(index=2, name="HDMI Output", max_output_channels=2),
]


def test_numeric_index_selects_device():
    assert resolve_audio_device("0", DEVICES).index == 0
    assert resolve_audio_device("1", DEVICES).index == 1


def test_monitor_keyword_selects_monitor_source():
    device = resolve_audio_device("monitor", DEVICES)
    assert device.index == 1
    assert "monitor" in device.name.lower()


def test_name_substring_selects_unique_input():
    device = resolve_audio_device("analog input", DEVICES)
    assert device.index == 0


def test_output_only_device_is_not_selectable_for_capture():
    with pytest.raises(AudioDeviceError):
        resolve_audio_device("hdmi", DEVICES)
    with pytest.raises(AudioDeviceError):
        resolve_audio_device("2", DEVICES)


def test_ambiguous_substring_raises_with_matches():
    devices = DEVICES + [
        AudioDeviceInfo(index=3, name="USB Mic B", max_input_channels=1),
        AudioDeviceInfo(index=4, name="USB Mic A", max_input_channels=1),
    ]
    with pytest.raises(AudioDeviceError) as exc_info:
        resolve_audio_device("usb mic", devices)
    message = str(exc_info.value)
    assert "multiple" in message.lower()
    assert "USB Mic A" in message and "USB Mic B" in message


def test_unknown_name_raises_and_lists_inputs():
    with pytest.raises(AudioDeviceError) as exc_info:
        resolve_audio_device("does-not-exist", DEVICES)
    message = str(exc_info.value)
    assert "Analog Input" in message
    assert "Analog Output Monitor" in message
    # Output-only devices should not be offered as capture choices.
    assert "HDMI Output" not in message


def test_default_uses_flagged_default_input():
    devices = [
        AudioDeviceInfo(index=0, name="First Input", max_input_channels=1),
        AudioDeviceInfo(
            index=5,
            name="Default Input",
            max_input_channels=1,
            is_default_input=True,
        ),
    ]
    assert resolve_audio_device("default", devices).index == 5
    assert resolve_audio_device(None, devices).index == 5


def test_default_falls_back_to_first_input():
    assert resolve_audio_device("default", DEVICES).index == 0


def test_fake_returns_marker_without_hardware():
    fake = resolve_audio_device("fake", DEVICES)
    assert fake.index == -1
    assert "fake" in fake.name.lower()


def test_unknown_numeric_index_raises():
    with pytest.raises(AudioDeviceError):
        resolve_audio_device("42", DEVICES)


def test_monitor_missing_gives_pactl_hint():
    with pytest.raises(AudioDeviceError) as exc_info:
        resolve_audio_device("monitor", [DEVICES[0]])
    assert "pactl" in str(exc_info.value)


def test_format_table_contains_devices_and_default():
    devices = [
        AudioDeviceInfo(
            index=3,
            name="Loopback Monitor",
            max_input_channels=2,
            default_samplerate=48000.0,
            is_default_input=True,
        )
    ]
    table = format_device_table(devices)
    assert "Loopback Monitor" in table
    assert "input" in table
    assert "48000" in table


def test_print_listing_returns_status_without_raising():
    # Returns 0 when PortAudio is available, 1 with an actionable message
    # when the optional dependency is missing. Never raises.
    result = print_device_listing()
    assert result in (0, 1)


def test_real_query_or_dependency_error():
    try:
        devices = query_audio_devices()
    except AudioDependencyError:
        pytest.skip("sounddevice/PortAudio not available")
    assert isinstance(devices, list)
    if devices:
        assert all(isinstance(d, AudioDeviceInfo) for d in devices)
