"""The dosing pump card, served with the integration.

The card (``www/chihiros-pump-card.js``) is registered on every dashboard when
the integration loads, so it needs no separate install. It asks the
``chihiros/pump_entities`` websocket command which entity plays which part on
each channel of a pump, and uses the entities' own states and services.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import DOMAIN
from .entity import chihiros_unique_id

CARD_URL = f"/{DOMAIN}_static"
CARD_FILE = "chihiros-pump-card.js"
CARD_DIR = Path(__file__).parent / "www"
WS_PUMP_ENTITIES = f"{DOMAIN}/pump_entities"

# Part of a channel → (platform, unique ID suffix after ``dosing_pump_N_``).
_CHANNEL_PARTS: dict[str, tuple[str, str]] = {
    "liquid": ("text", "liquid"),
    "schedule": ("switch", "schedule"),
    "schedule_type": ("select", "schedule_type"),
    "days": ("select", "schedule_days"),
    "daily_dose": ("number", "daily_dose"),
    "dose_time": ("time", "dose_time"),
    "hourly_minute": ("number", "hourly_minute"),
    "container_size": ("number", "container_size"),
    "container_remaining": ("number", "container_remaining"),
    "container_refilled": ("button", "container_refilled"),
    "days_left": ("sensor", "container_days_left"),
    "dose": ("button", "dose"),
    "dose_volume": ("number", "dose_volume"),
    "dosed_today": ("sensor", "dosing_daily_ul"),
    **{f"timer_{n}_time": ("time", f"timer_{n}_time") for n in range(1, 5)},
    **{f"timer_{n}_ml": ("number", f"timer_{n}_ml") for n in range(1, 5)},
    **{f"window_{n}_{part}": ("time", f"window_{n}_{part}") for n in (1, 2) for part in ("start", "end")},
    **{f"window_{n}_count": ("number", f"window_{n}_count") for n in (1, 2)},
}


async def async_register_card(hass: HomeAssistant) -> None:
    """Serve the card and load it on every dashboard; the file's hash keeps browsers from using an old copy."""
    websocket_api.async_register_command(hass, ws_pump_entities)
    if hass.http is None:
        return
    content = await hass.async_add_executor_job((CARD_DIR / CARD_FILE).read_bytes)
    version = hashlib.sha256(content).hexdigest()[:8]
    await hass.http.async_register_static_paths([StaticPathConfig(CARD_URL, str(CARD_DIR), False)])
    if "frontend" in hass.config.components:  # loaded first, as an after-dependency, when it runs at all
        add_extra_js_url(hass, f"{CARD_URL}/{CARD_FILE}?v={version}")


def pump_entities(hass: HomeAssistant, device_id: str) -> dict[str, Any] | None:
    """Return a pump's name and, per channel, the entity ID of each part; ``None`` for no pump."""
    device = dr.async_get(hass).async_get(device_id)
    if device is None:
        return None
    registry = er.async_get(hass)
    for entry_id in device.config_entries:
        data = hass.data.get(DOMAIN, {}).get(entry_id)
        containers = getattr(data, "containers", None)
        if containers is None:
            continue
        address = data.coordinator.address
        channels = []
        for pump_number in range(1, containers.pump_count + 1):
            parts = {
                part: registry.async_get_entity_id(
                    platform, DOMAIN, chihiros_unique_id(address, f"dosing_pump_{pump_number}_{suffix}")
                )
                for part, (platform, suffix) in _CHANNEL_PARTS.items()
            }
            channels.append({"channel": pump_number, "entities": parts})
        return {"name": device.name_by_user or device.name, "channels": channels}
    return None


@websocket_api.websocket_command({vol.Required("type"): WS_PUMP_ENTITIES, vol.Required("device_id"): str})
@callback
def ws_pump_entities(hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]) -> None:
    """Answer which entities the card shows for a pump."""
    result = pump_entities(hass, msg["device_id"])
    if result is None:
        connection.send_error(msg["id"], "not_found", "No Chihiros dosing pump with this device ID")
        return
    connection.send_result(msg["id"], result)
