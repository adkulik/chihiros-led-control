"""Doctor family driver."""

from __future__ import annotations

from collections.abc import Sequence

from bleak.backends.device import BLEDevice
from bleak.backends.scanner import AdvertisementData

from ..models import DeviceModel
from ..protocol import doctor as commands
from ..protocol.frame import create_command_encoding
from ..registry import DOCTOR
from ..transport import ChihirosTransport
from .base import BaseChihirosDevice, DeviceClock


class ChihirosDoctor(BaseChihirosDevice):
    """BLE client for a Chihiros Doctor.

    The Doctor reports nothing back; Home Assistant sends the tank's TDS and
    volume, from which the device works out its treatment.
    """

    def __init__(
        self,
        ble_device: BLEDevice,
        model: DeviceModel = DOCTOR,
        advertisement_data: AdvertisementData | None = None,
        *,
        transport: ChihirosTransport | None = None,
        clock: DeviceClock | None = None,
    ) -> None:
        """Create a Doctor client."""
        super().__init__(ble_device, model, advertisement_data, transport=transport, clock=clock)

    async def _connection_prelude(self) -> Sequence[bytes]:
        """Authenticate with the Doctor's own header, then set its clock."""
        return [
            commands.create_auth_command(self.get_next_msg_id()),
            create_command_encoding(90, 9, self.get_next_msg_id(), self._encode_device_timestamp()),
        ]

    async def set_settings(self, tds_ppm: float, volume_l: float) -> None:
        """Send the tank's TDS and volume, in that order."""
        await self._send_command(commands.create_settings_commands(self.get_next_msg_id, tds_ppm, volume_l), 3)

    async def query_status(self) -> None:
        """Do nothing: the Doctor has no status readback."""


__all__ = ["ChihirosDoctor"]
