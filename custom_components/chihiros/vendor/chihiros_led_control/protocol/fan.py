"""Stand-alone cooling fan command codec.

The Chihiros cooling fan (advertised as ``DYNFAN`` / ``DYFAN``) cools the tank
water with its own temperature control. Frames follow the vendor app's
``DataMaker`` (``setManualFanCode``, ``setFanEco``, ``setFanTemperature``,
``setFanAlert``) and the chihiros-esphome project's btsnoop captures:

* ``5a .. 07 ff <speed>``: run at a fixed speed (0–100 %, 0 stops it)
* ``5a .. 05 <23|22> ff ff``: eco (quiet) mode on or off
* ``a5 .. 21 <start °C> <full speed °C> ff``: temperature control, the fan
  starts at the first temperature and reaches full speed at the second
* ``5a .. 28 <°C> 00``: high-temperature alarm threshold
* ``a5 .. 04 06`` and ``a5 .. 04 08``: the fan's two extra authentication steps

Status notifications carry the fan speed (byte 5), the room temperature
(bytes 6–7, 1/256 °C), the water temperature (bytes 10–11, 0.1 °C) and the
humidity (byte 12) when byte 4 is ``0x01``.
"""

from __future__ import annotations

from .frame import create_command_encoding
from .notifications import CoolingFanNotification

FAN_SKIP = 0xFF
FAN_ECO_ON = 0x23
FAN_ECO_OFF = 0x22
FAN_EXTRA_AUTH = (0x06, 0x08)
FAN_STATUS_MARKER = 0x01
FAN_TEMPERATURE_MIN_C = 15
FAN_TEMPERATURE_MAX_C = 40


def create_extra_auth_commands(next_msg_id) -> list[bytearray]:
    """Return the fan's two extra authentication frames; ``next_msg_id`` yields message ids."""
    return [create_command_encoding(165, 4, next_msg_id(), [step]) for step in FAN_EXTRA_AUTH]


def create_speed_command(msg_id: tuple[int, int], speed_percent: int) -> bytearray:
    """Run the fan at a fixed speed; 0 stops it."""
    if not 0 <= speed_percent <= 100:
        raise ValueError("Fan speed must be between 0 and 100 percent")
    return create_command_encoding(90, 7, msg_id, [FAN_SKIP, speed_percent])


def create_eco_command(msg_id: tuple[int, int], enabled: bool) -> bytearray:
    """Switch the quiet eco mode on or off."""
    return create_command_encoding(90, 5, msg_id, [FAN_ECO_ON if enabled else FAN_ECO_OFF, FAN_SKIP, FAN_SKIP])


def create_temperature_command(msg_id: tuple[int, int], start_c: int, full_speed_c: int) -> bytearray:
    """Let the fan follow the water temperature between two thresholds."""
    for value in (start_c, full_speed_c):
        if not FAN_TEMPERATURE_MIN_C <= value <= FAN_TEMPERATURE_MAX_C:
            raise ValueError(f"Fan temperatures must be between {FAN_TEMPERATURE_MIN_C} and {FAN_TEMPERATURE_MAX_C} °C")
    if full_speed_c <= start_c:
        raise ValueError("The full-speed temperature must be above the start temperature")
    return create_command_encoding(165, 33, msg_id, [start_c, full_speed_c, FAN_SKIP])


def create_alert_command(msg_id: tuple[int, int], temperature_c: int) -> bytearray:
    """Set the high-temperature alarm threshold."""
    if not FAN_TEMPERATURE_MIN_C <= temperature_c <= FAN_TEMPERATURE_MAX_C:
        raise ValueError(
            f"The alarm temperature must be between {FAN_TEMPERATURE_MIN_C} and {FAN_TEMPERATURE_MAX_C} °C"
        )
    return create_command_encoding(90, 40, msg_id, [temperature_c, 0])


def parse_notification(data: bytes | bytearray) -> CoolingFanNotification | None:
    """Parse a fan status notification, or return ``None``."""
    if len(data) < 13 or data[4] != FAN_STATUS_MARKER:
        return None
    return CoolingFanNotification(
        speed_percent=data[5],
        room_temperature_celsius=round(((data[6] << 8) | data[7]) / 256, 1),
        water_temperature_celsius=round(((data[10] << 8) | data[11]) / 10, 1),
        humidity_percent=data[12],
        raw=bytes(data),
    )


__all__ = [
    "create_alert_command",
    "create_eco_command",
    "create_extra_auth_commands",
    "create_speed_command",
    "create_temperature_command",
    "parse_notification",
]
