import logging
from homeassistant.components.binary_sensor import (
    BinarySensorEntity,
    BinarySensorDeviceClass,
)
from homeassistant.const import EntityCategory
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from .const import DOMAIN
from .devices_enum import DeviceConfig

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, entry, async_add_entities):
    """Set up EDP Solar binary sensors from a config entry."""
    api = hass.data[DOMAIN][entry.entry_id]

    binary_sensors = [
        EdpSolarProductionMeterConnectivityBinarySensor(api, entry.entry_id),
        EdpSolarGridMeterConnectivityBinarySensor(api, entry.entry_id),
    ]
    async_add_entities(binary_sensors)

    # Listen for updates from the API
    async def _update_binary_sensors():
        for sensor in binary_sensors:
            sensor.async_schedule_update_ha_state(True)

    entry.async_on_unload(
        async_dispatcher_connect(hass, "edp_solar_update", _update_binary_sensors)
    )

class EdpSolarBaseBinarySensor(BinarySensorEntity):
    """Base binary sensor for EDP Solar."""

    def __init__(self, api, entry_id):
        self.api = api
        self._entry_id = entry_id

    @property
    def should_poll(self):
        return False

    def _get_meter_device(self, device_type):
        values = self.api.get_values()
        for dev in values.get("available_devices", {}).values():
            if dev.get("device_type") == device_type:
                return dev
        return None

    def _production_meter_device_info(self):
        dev = self._get_meter_device(DeviceConfig.PRODUCTION.name)
        serial = dev.get("serialNumber") if dev else None
        return {
            "identifiers": {(DOMAIN, f"{self._entry_id}_production")},
            "name": "EDP Solar Production Meter",
            "manufacturer": "EDP",
            "model": "EDP Solar Production Meter",
            "serial_number": serial,
            "via_device": (DOMAIN, self._entry_id),
        }

    def _grid_meter_device_info(self):
        dev = self._get_meter_device(DeviceConfig.GRID.name)
        serial = dev.get("serialNumber") if dev else None
        return {
            "identifiers": {(DOMAIN, f"{self._entry_id}_grid")},
            "name": "EDP Solar Grid Meter",
            "manufacturer": "EDP",
            "model": "EDP Solar Grid Meter",
            "serial_number": serial,
            "via_device": (DOMAIN, self._entry_id),
        }

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._entry_id)},
            "name": "EDP Solar",
            "manufacturer": "EDP",
            "model": "EDP Solar Integration",
        }

class EdpSolarProductionMeterConnectivityBinarySensor(EdpSolarBaseBinarySensor):
    """Binary sensor representing production meter connectivity."""
    _attr_name = "Production Meter Connectivity"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_unique_id = "edp_solar_production_meter_connectivity"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._production_meter_device_info()

    @property
    def is_on(self):
        return self.api.get_values().get("production_status") == "online"

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        prod_device = None
        for dev in values.get("available_devices", {}).values():
            if dev.get("device_type") == DeviceConfig.PRODUCTION.name:
                prod_device = dev
                break

        return {
            "status": values.get("production_status"),
            "last_seen": values.get("production_last_seen"),
            "device_local_id": prod_device.get("deviceLocalId") if prod_device else None,
            "serial_number": prod_device.get("serialNumber") if prod_device else None,
        }

class EdpSolarGridMeterConnectivityBinarySensor(EdpSolarBaseBinarySensor):
    """Binary sensor representing grid meter connectivity."""
    _attr_name = "Grid Meter Connectivity"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_unique_id = "edp_solar_grid_meter_connectivity"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._grid_meter_device_info()

    @property
    def is_on(self):
        return self.api.get_values().get("grid_status") == "online"

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        grid_device = None
        for dev in values.get("available_devices", {}).values():
            if dev.get("device_type") == DeviceConfig.GRID.name:
                grid_device = dev
                break

        return {
            "status": values.get("grid_status"),
            "last_seen": values.get("grid_last_seen"),
            "device_local_id": grid_device.get("deviceLocalId") if grid_device else None,
            "serial_number": grid_device.get("serialNumber") if grid_device else None,
        }
