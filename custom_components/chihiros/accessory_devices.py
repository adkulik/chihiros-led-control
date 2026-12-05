"""Stand-alone cooling fans and Doctors.

Both devices take settings but report few of them back, so Home Assistant keeps
the settings it last sent (per device, in storage) and shows those. The fan
pushes its speed, room and water temperature and humidity while connected;
Home Assistant asks for them every few minutes.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from homeassistant.components.bluetooth.passive_update_coordinator import PassiveBluetoothCoordinatorEntity
from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import PERCENTAGE, UnitOfTemperature, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.storage import Store

from .coordinator import ChihirosDataUpdateCoordinator
from .entity import chihiros_device_info, chihiros_unique_id
from .models import ChihirosData
from .names import set_entity_name
from .runtime import is_device_kind
from .vendor.chihiros_led_control.models import DeviceKind
from .vendor.chihiros_led_control.protocol.doctor import DOCTOR_TDS_MAX_PPM, DOCTOR_VOLUME_MAX_L
from .vendor.chihiros_led_control.protocol.fan import FAN_TEMPERATURE_MAX_C, FAN_TEMPERATURE_MIN_C

STORAGE_VERSION = 1
ATTR_COOLING_FAN_SPEED = "cooling_fan_speed"
ATTR_COOLING_FAN_ROOM_TEMPERATURE = "cooling_fan_room_temperature"
ATTR_COOLING_FAN_WATER_TEMPERATURE = "cooling_fan_water_temperature"
ATTR_COOLING_FAN_HUMIDITY = "cooling_fan_humidity"
PRESET_AUTO = "Auto"
PRESET_MANUAL = "Manual"


@dataclass
class FanSettings:
    """Settings last sent to a cooling fan."""

    preset: str = PRESET_AUTO
    speed: int = 50  # the manual speed, kept while the fan is off
    running: bool = True
    start: int = 26
    full_speed: int = 30
    alert: int = 32
    eco: bool = False


@dataclass
class DoctorSettings:
    """Settings last sent to a Doctor."""

    tds: float = 100.0
    volume: float = 60.0


@dataclass
class AccessoryChihirosData(ChihirosData):
    """Data held for a cooling fan or Doctor entry."""

    settings: FanSettings | DoctorSettings = field(default_factory=FanSettings)
    store: Store[dict[str, Any]] | None = None

    async def async_save(self) -> None:
        """Persist the settings last sent."""
        if self.store is not None:
            await self.store.async_save(asdict(self.settings))


async def async_create_accessory_data(
    hass: HomeAssistant, title: str, client: Any, coordinator: ChihirosDataUpdateCoordinator
) -> AccessoryChihirosData:
    """Load a fan's or Doctor's stored settings."""
    is_fan = is_device_kind(client, DeviceKind.FAN)
    settings_type = FanSettings if is_fan else DoctorSettings
    store: Store[dict[str, Any]] = Store(
        hass, STORAGE_VERSION, f"chihiros_accessory_{coordinator.address.lower().replace(':', '_')}"
    )
    stored = await store.async_load() or {}
    known = {key: value for key, value in stored.items() if key in settings_type.__dataclass_fields__}
    if is_fan:
        coordinator.async_start_dosing_refresh()  # the same periodic status request
    return AccessoryChihirosData(title, client, coordinator, settings=settings_type(**known), store=store)


class _AccessoryEntity(PassiveBluetoothCoordinatorEntity[ChihirosDataUpdateCoordinator]):
    _attr_should_poll = False
    _uid = ""
    _label = ""

    def __init__(self, data: AccessoryChihirosData, key: str | None = None, name: str | None = None) -> None:
        """Name the entity after its device."""
        super().__init__(data.coordinator)
        self._data = data
        set_entity_name(self, name or self._label)
        self._attr_unique_id = chihiros_unique_id(data.coordinator.address, key or self._uid)
        self._attr_device_info = chihiros_device_info(data.device, data.coordinator.address)

    @property
    def available(self) -> bool:
        """Show stored settings while the device is out of reach."""
        return True

    async def _send(self, action: Any) -> None:
        try:
            await action
        except ValueError as ex:
            raise ServiceValidationError(str(ex)) from ex
        except Exception as ex:
            raise HomeAssistantError(f"Failed to update {self._data.device.name}: {ex}") from ex
        await self._data.async_save()
        self.coordinator.async_update_listeners()


# Cooling fan ---------------------------------------------------------------


class ChihirosCoolingFanEntity(_AccessoryEntity, FanEntity):
    """The fan: a fixed speed, or Auto to follow the water temperature."""

    _attr_supported_features = (
        FanEntityFeature.SET_SPEED | FanEntityFeature.PRESET_MODE | FanEntityFeature.TURN_ON | FanEntityFeature.TURN_OFF
    )
    _attr_preset_modes = [PRESET_AUTO, PRESET_MANUAL]

    _uid = "cooling_fan"
    _label = "Fan"

    @property
    def _settings(self) -> FanSettings:
        return self._data.settings  # type: ignore[return-value]

    @property
    def is_on(self) -> bool:
        """Return whether the fan runs or follows the temperature."""
        return self._settings.preset == PRESET_AUTO or self._settings.running

    @property
    def percentage(self) -> int | None:
        """Return the reported speed, else the manual speed."""
        reported = self.coordinator.data.get(ATTR_COOLING_FAN_SPEED)
        if reported is not None:
            return reported
        return self._settings.speed if self.is_on else 0

    @property
    def preset_mode(self) -> str:
        """Return Auto or Manual."""
        return self._settings.preset

    async def async_set_percentage(self, percentage: int) -> None:
        """Run at a fixed speed."""
        settings = self._settings
        await self._send(self._data.device.set_speed(percentage))
        settings.preset = PRESET_MANUAL
        settings.running = percentage > 0
        if percentage > 0:
            settings.speed = percentage
        await self._data.async_save()

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        """Follow the water temperature, or return to the manual speed."""
        if preset_mode == PRESET_AUTO:
            settings = self._settings
            await self._send(self._data.device.set_temperature_control(settings.start, settings.full_speed))
            settings.preset = PRESET_AUTO
            await self._data.async_save()
        else:
            await self.async_set_percentage(self._settings.speed or 50)

    async def async_turn_on(self, percentage: int | None = None, preset_mode: str | None = None, **kwargs: Any) -> None:
        """Turn on at a speed, or in a preset mode."""
        if preset_mode is not None:
            await self.async_set_preset_mode(preset_mode)
        else:
            await self.async_set_percentage(percentage or self._settings.speed or 50)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the fan."""
        await self.async_set_percentage(0)


class _FanTemperature(_AccessoryEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = FAN_TEMPERATURE_MIN_C
    _attr_native_max_value = FAN_TEMPERATURE_MAX_C
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _field = ""

    @property
    def native_value(self) -> int:
        """Return the setting last sent."""
        return getattr(self._data.settings, self._field)

    async def async_set_native_value(self, value: float) -> None:
        """Send the new threshold."""
        settings: FanSettings = self._data.settings  # type: ignore[assignment]
        previous = getattr(settings, self._field)
        setattr(settings, self._field, int(value))
        try:
            await self._send(self._write(settings))
        except Exception:
            setattr(settings, self._field, previous)
            raise

    async def _write(self, settings: FanSettings) -> None:
        if settings.preset == PRESET_AUTO:
            await self._data.device.set_temperature_control(settings.start, settings.full_speed)
        elif settings.full_speed <= settings.start:
            raise ValueError("The full-speed temperature must be above the start temperature")


class ChihirosFanStartTemperature(_FanTemperature):
    """Water temperature the fan starts at."""

    _field = "start"

    _uid = "cooling_fan_start_temperature"
    _label = "Fan start temp"


class ChihirosFanFullSpeedTemperature(_FanTemperature):
    """Water temperature the fan reaches full speed at."""

    _field = "full_speed"

    _uid = "cooling_fan_full_speed_temperature"
    _label = "Fan full speed temp"


class ChihirosFanAlertTemperature(_FanTemperature):
    """High-temperature alarm threshold."""

    _field = "alert"

    _uid = "cooling_fan_alert_temperature"
    _label = "Fan alarm temp"

    async def _write(self, settings: FanSettings) -> None:
        await self._data.device.set_alert_temperature(settings.alert)


class ChihirosFanEcoSwitch(_AccessoryEntity, SwitchEntity):
    """Quiet eco mode."""

    _attr_entity_category = EntityCategory.CONFIG

    _uid = "cooling_fan_eco"
    _label = "Fan eco mode"

    @property
    def is_on(self) -> bool:
        """Return the mode last sent."""
        return self._data.settings.eco  # type: ignore[union-attr]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Switch eco mode on."""
        await self._set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch eco mode off."""
        await self._set(False)

    async def _set(self, enabled: bool) -> None:
        await self._send(self._data.device.set_eco(enabled))
        self._data.settings.eco = enabled  # type: ignore[union-attr]
        await self._data.async_save()


class ChihirosFanReading(_AccessoryEntity, SensorEntity):
    """A reading the fan reports."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, data: AccessoryChihirosData, key: str, name: str, unit: str, device_class: Any) -> None:
        """Show one reported value."""
        super().__init__(data, key, name)
        self._key = key
        self._attr_native_unit_of_measurement = unit
        self._attr_device_class = device_class

    @property
    def available(self) -> bool:
        """Follow the fan's availability: readings are live."""
        return self.coordinator.always_available or self.coordinator.available

    @property
    def native_value(self) -> float | None:
        """Return the last reported reading."""
        return self.coordinator.data.get(self._key)


# Doctor ---------------------------------------------------------------------


class _DoctorNumber(_AccessoryEntity, NumberEntity):
    _attr_mode = NumberMode.BOX
    _field = ""

    @property
    def native_value(self) -> float:
        """Return the setting last sent."""
        return getattr(self._data.settings, self._field)

    async def async_set_native_value(self, value: float) -> None:
        """Send both settings; the Doctor takes them in a fixed order."""
        settings: DoctorSettings = self._data.settings  # type: ignore[assignment]
        previous = getattr(settings, self._field)
        setattr(settings, self._field, float(value))
        try:
            await self._send(self._data.device.set_settings(settings.tds, settings.volume))
        except Exception:
            setattr(settings, self._field, previous)
            raise


class ChihirosDoctorTds(_DoctorNumber):
    """Water hardness of the tank."""

    _attr_native_min_value = 1
    _attr_native_max_value = DOCTOR_TDS_MAX_PPM
    _attr_native_step = 1
    _attr_native_unit_of_measurement = "ppm"
    _field = "tds"

    _uid = "doctor_tds"
    _label = "TDS"


class ChihirosDoctorVolume(_DoctorNumber):
    """Water volume of the tank."""

    _attr_native_min_value = 1
    _attr_native_max_value = DOCTOR_VOLUME_MAX_L
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_device_class = NumberDeviceClass.VOLUME_STORAGE
    _field = "volume"

    _uid = "doctor_volume"
    _label = "Tank volume"


def accessory_entities(data: object, platform: str) -> list[Any]:
    """Return a cooling fan's or Doctor's entities on one platform."""
    if not isinstance(data, AccessoryChihirosData):
        return []
    if is_device_kind(data.device, DeviceKind.DOCTOR):
        return [ChihirosDoctorTds(data), ChihirosDoctorVolume(data)] if platform == "number" else []
    return {
        "fan": lambda: [ChihirosCoolingFanEntity(data)],
        "number": lambda: [
            ChihirosFanStartTemperature(data),
            ChihirosFanFullSpeedTemperature(data),
            ChihirosFanAlertTemperature(data),
        ],
        "switch": lambda: [ChihirosFanEcoSwitch(data)],
        "sensor": lambda: [
            ChihirosFanReading(data, ATTR_COOLING_FAN_SPEED, "Fan level", PERCENTAGE, None),
            ChihirosFanReading(
                data,
                ATTR_COOLING_FAN_WATER_TEMPERATURE,
                "Water temperature",
                UnitOfTemperature.CELSIUS,
                SensorDeviceClass.TEMPERATURE,
            ),
            ChihirosFanReading(
                data,
                ATTR_COOLING_FAN_ROOM_TEMPERATURE,
                "Room temperature",
                UnitOfTemperature.CELSIUS,
                SensorDeviceClass.TEMPERATURE,
            ),
            ChihirosFanReading(data, ATTR_COOLING_FAN_HUMIDITY, "Humidity", PERCENTAGE, SensorDeviceClass.HUMIDITY),
        ],
    }.get(platform, list)()
