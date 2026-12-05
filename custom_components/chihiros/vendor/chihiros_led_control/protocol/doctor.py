"""Doctor command codec.

The Chihiros Doctor (advertised as ``DYNDOC`` / ``DYDOC``) works out its
treatment from the tank's water hardness (TDS) and volume. Frames follow the
chihiros-esphome project's btsnoop captures and the vendor app's ``DataMaker``
(``setDoctorWorkTime``: header ``0xa5``, command 1, a 16-bit value):

* ``a5 .. 04 01``: the Doctor's authentication (``0xa5`` header, unlike lamps)
* ``a5 .. 01 <hi> <lo>``: one setting; TDS goes first (ppm / 0.4), the tank
  volume second (litres × 2). The device tells them apart by their order.
"""

from __future__ import annotations

from .frame import create_command_encoding

DOCTOR_TDS_STEP_PPM = 0.4
DOCTOR_VOLUME_STEP_L = 0.5
DOCTOR_TDS_MAX_PPM = 2000
DOCTOR_VOLUME_MAX_L = 2000


def create_auth_command(msg_id: tuple[int, int]) -> bytearray:
    """Authenticate with the Doctor."""
    return create_command_encoding(165, 4, msg_id, [1])


def _setting(msg_id: tuple[int, int], value: int) -> bytearray:
    return create_command_encoding(165, 1, msg_id, [(value >> 8) & 0xFF, value & 0xFF])


def create_settings_commands(next_msg_id, tds_ppm: float, volume_l: float) -> list[bytearray]:
    """Return the TDS frame, then the volume frame; ``next_msg_id`` yields message ids."""
    if not 0 < tds_ppm <= DOCTOR_TDS_MAX_PPM:
        raise ValueError(f"TDS must be between 0 and {DOCTOR_TDS_MAX_PPM} ppm")
    if not 0 < volume_l <= DOCTOR_VOLUME_MAX_L:
        raise ValueError(f"The tank volume must be between 0 and {DOCTOR_VOLUME_MAX_L} litres")
    return [
        _setting(next_msg_id(), round(tds_ppm / DOCTOR_TDS_STEP_PPM)),
        _setting(next_msg_id(), round(volume_l / DOCTOR_VOLUME_STEP_L)),
    ]


__all__ = ["create_auth_command", "create_settings_commands"]
