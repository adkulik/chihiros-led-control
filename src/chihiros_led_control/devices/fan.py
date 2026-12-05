"""Stand-alone cooling fan family driver."""

from __future__ import annotations

from collections.abc import Sequence

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from ..models import DeviceModel
from ..protocol import fan as commands
from ..protocol.notifications import CoolingFanNotification, ParsedNotification
from ..registry import COOLING_FAN
from ..transport import ChihirosTransport
from .base import BaseChihirosDevice, DeviceClock

STATUS_NOTIFICATION_WAIT = 3.0


class ChihirosCoolingFan(BaseChihirosDevice):
    """BLE client for a Chihiros stand-alone cooling fan.

    The fan reports its speed, the room and water temperature and the humidity
    while connected. Its settings are write-only.
    """

    def __init__(
        self,
        ble_device: BLEDevice,
        model: DeviceModel = COOLING_FAN,
        advertisement_data: AdvertisementData | None = None,
        *,
        transport: ChihirosTransport | None = None,
        clock: DeviceClock | None = None,
    ) -> None:
        """Create a cooling fan client."""
        super().__init__(ble_device, model, advertisement_data, transport=transport, clock=clock)
        self.last_fan_notification: CoolingFanNotification | None = None

    def _parse_notification(self, data: bytes | bytearray) -> ParsedNotification | None:
        """Parse the fan's status notifications."""
        return commands.parse_notification(data)

    def _record_notification(self, parsed: ParsedNotification) -> None:
        super()._record_notification(parsed)
        if isinstance(parsed, CoolingFanNotification):
            self.last_fan_notification = parsed

    async def _connection_prelude(self) -> Sequence[bytes]:
        """Authenticate, set the clock, then the fan's two extra authentication steps."""
        return [*await super()._connection_prelude(), *commands.create_extra_auth_commands(self.get_next_msg_id)]

    async def set_speed(self, speed_percent: int) -> None:
        """Run the fan at a fixed speed; 0 stops it."""
        await self._send_command(commands.create_speed_command(self.get_next_msg_id(), speed_percent), 3)

    async def set_eco(self, enabled: bool) -> None:
        """Switch the quiet eco mode on or off."""
        await self._send_command(commands.create_eco_command(self.get_next_msg_id(), enabled), 3)

    async def set_temperature_control(self, start_c: int, full_speed_c: int) -> None:
        """Let the fan follow the water temperature between two thresholds."""
        cmd = commands.create_temperature_command(self.get_next_msg_id(), start_c, full_speed_c)
        await self._send_command(cmd, 3)

    async def set_alert_temperature(self, temperature_c: int) -> None:
        """Set the high-temperature alarm threshold."""
        await self._send_command(commands.create_alert_command(self.get_next_msg_id(), temperature_c), 3)

    async def query_status(self) -> None:
        """Connect and wait for the fan's status notification."""
        cmds = commands.create_extra_auth_commands(self.get_next_msg_id)
        await self._send_command(cmds, 3, notification_wait=STATUS_NOTIFICATION_WAIT)


__all__ = ["ChihirosCoolingFan"]
