"""Tests for the stand-alone cooling fan and the Doctor: detection, frames and client API."""

from __future__ import annotations

import pytest

from chihiros_led_control.devices import ChihirosCoolingFan, ChihirosDoctor
from chihiros_led_control.factory import create_device, detect_model
from chihiros_led_control.models import DeviceKind
from chihiros_led_control.protocol import fan as fan_codec
from chihiros_led_control.protocol.notifications import CoolingFanNotification
from chihiros_led_control.registry import COOLING_FAN, DOCTOR
from chihiros_led_control.testing import ScriptedBLEDevice, ScriptedTransport

TEST_ADDRESS = "AA:BB:CC:DD:EE:01"


def _reference_frame(header: int, seq: int, cmd: int, data: list[int]) -> bytes:
    """Frame as built by the chihiros-esphome reference implementation."""
    frame = [0x01, 5 + len(data), 0x00, seq, cmd, *data]
    crc = 0
    for byte in frame:
        crc ^= byte
    return bytes([header, *frame, crc])


@pytest.mark.unit
@pytest.mark.parametrize(
    ("name", "model", "kind", "driver"),
    [
        ("DYNFAN1A2B3C", COOLING_FAN, DeviceKind.FAN, ChihirosCoolingFan),
        ("DYFAN1A2B3C", COOLING_FAN, DeviceKind.FAN, ChihirosCoolingFan),
        ("DYNDOC1A2B3C", DOCTOR, DeviceKind.DOCTOR, ChihirosDoctor),
        ("DYDOC1A2B3C", DOCTOR, DeviceKind.DOCTOR, ChihirosDoctor),
    ],
)
def test_fan_and_doctor_prefixes_select_their_family(name, model, kind, driver) -> None:
    """The advertised prefixes pick the new families, not a lamp or a dosing pump."""
    assert detect_model(name) is model
    assert model.device_kind is kind
    assert isinstance(create_device(ScriptedBLEDevice(name, TEST_ADDRESS)), driver)  # type: ignore[arg-type]


@pytest.mark.unit
def test_fan_frames_match_reference_implementation() -> None:
    """Speed, eco, temperature and auth frames are byte-identical to the ESPHome bridge."""
    assert bytes(fan_codec.create_speed_command((0, 3), 60)) == _reference_frame(0x5A, 3, 0x07, [0xFF, 60])
    assert bytes(fan_codec.create_eco_command((0, 4), True)) == _reference_frame(0x5A, 4, 0x05, [0x23, 0xFF, 0xFF])
    assert bytes(fan_codec.create_eco_command((0, 4), False)) == _reference_frame(0x5A, 4, 0x05, [0x22, 0xFF, 0xFF])
    assert bytes(fan_codec.create_temperature_command((0, 5), 26, 30)) == _reference_frame(
        0xA5, 5, 0x21, [26, 30, 0xFF]
    )
    ids = iter([(0, 6), (0, 7)])
    assert [bytes(frame) for frame in fan_codec.create_extra_auth_commands(lambda: next(ids))] == [
        _reference_frame(0xA5, 6, 0x04, [0x06]),
        _reference_frame(0xA5, 7, 0x04, [0x08]),
    ]
    with pytest.raises(ValueError):
        fan_codec.create_temperature_command((0, 1), 30, 26)


@pytest.mark.unit
def test_fan_notification_carries_speed_and_readings() -> None:
    """The status frame gives speed, room and water temperature and humidity."""
    frame = bytes([0x5B, 0x01, 0x0D, 0x00, 0x01, 45, 0x1A, 0x80, 0x00, 0x00, 0x00, 0xFA, 62, 0x00])
    assert fan_codec.parse_notification(frame) == CoolingFanNotification(45, 26.5, 25.0, 62)
    assert fan_codec.parse_notification(frame[:12]) is None


@pytest.mark.component
async def test_fan_client_authenticates_twice_more_before_a_command() -> None:
    """The fan's connection adds its two extra authentication steps before the speed frame."""
    transport = ScriptedTransport(name="DYNFAN-test", realtime=False)
    fan = ChihirosCoolingFan(ScriptedBLEDevice(transport.name, transport.address), transport=transport)  # type: ignore[arg-type]
    try:
        await fan.set_speed(70)
        assert [(frame[0], frame[5], list(frame[6:-1])) for frame in transport.writes] == [
            (0x5A, 4, [1]),
            (0x5A, 9, list(transport.writes[1][6:-1])),
            (0xA5, 4, [6]),
            (0xA5, 4, [8]),
            (0x5A, 7, [0xFF, 70]),
        ]
    finally:
        await fan.disconnect()


@pytest.mark.component
async def test_doctor_sends_tds_then_volume() -> None:
    """The Doctor authenticates with its own header, then gets TDS before volume."""
    transport = ScriptedTransport(name="DYNDOC-test", realtime=False)
    doctor = ChihirosDoctor(ScriptedBLEDevice(transport.name, transport.address), transport=transport)  # type: ignore[arg-type]
    try:
        await doctor.set_settings(80, 60)
        frames = [(frame[0], frame[5], list(frame[6:-1])) for frame in transport.writes]
        assert frames[0] == (0xA5, 4, [1])
        assert frames[1][:2] == (0x5A, 9)
        assert frames[2:] == [(0xA5, 1, [0, 200]), (0xA5, 1, [0, 120])]
    finally:
        await doctor.disconnect()
    with pytest.raises(ValueError):
        await doctor.set_settings(0, 60)
