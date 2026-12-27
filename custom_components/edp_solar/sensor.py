from homeassistant.components.sensor import ( 
    SensorEntity,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import UnitOfPower, UnitOfEnergy, EntityCategory
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.restore_state import RestoreEntity
from .const import DOMAIN
from .devices_enum import DeviceConfig
import logging

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(hass, entry, async_add_entities):
    """Set up EDP Solar sensors from a config entry."""
    # Retrieve the API instance
    api = hass.data[DOMAIN][entry.entry_id]

    # Create sensors with entry_id
    sensors = [
        EdpSolarInstantPowerProducedSensor(api, entry.entry_id),
        EdpSolarInstantPowerConsumedSensor(api, entry.entry_id),
        EdpSolarInstantPowerFromGridSensor(api, entry.entry_id),
        EdpSolarInstantPowerInjectedSensor(api, entry.entry_id),
        EdpSolarProductionMeterStatusSensor(api, entry.entry_id),
        EdpSolarGridMeterStatusSensor(api, entry.entry_id),
        EdpSolarAvailableDeviceIdsSensor(api, entry.entry_id),
        EdpSolarHouseIdSensor(api, entry.entry_id),
        EdpSolarUserIdSensor(api, entry.entry_id),
        EdpSolarEnergyConsumed(api, entry.entry_id),
        EdpSolarEnergyFromGrid(api, entry.entry_id),
        EdpSolarEnergyInjected(api, entry.entry_id),
        EdpSolarEnergyProduced(api, entry.entry_id),
    ]
    async_add_entities(sensors)

    # Listen for updates from the API (triggered by MQTT callback)
    async def _update_sensors():
        for sensor in sensors:
            sensor.async_schedule_update_ha_state(True)

    entry.async_on_unload(
        async_dispatcher_connect(hass, "edp_solar_update", _update_sensors)
    )

class EdpSolarBaseSensor(SensorEntity):
    """Base sensor for EDP Solar."""

    def __init__(self, api, entry_id):
        self.api = api
        self._entry_id = entry_id

    @property
    def should_poll(self):
        return False  # Data is pushed via MQTT

    def _get_meter_device(self, device_type):
        """Helper to find metadata for a specific meter type."""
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

class EdpSolarInstantPowerProducedSensor(EdpSolarBaseSensor):
    _attr_name = "Instant Power Produced"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_icon = "mdi:solar-power"
    _attr_unique_id = "edp_solar_instant_power_produced"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._production_meter_device_info()

    @property
    def native_value(self):
        return self.api.get_values().get("instant_power_produced")

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        return {
            "status": values.get("production_status"),
            "last_seen": values.get("production_last_seen"),
        }

class EdpSolarInstantPowerConsumedSensor(EdpSolarBaseSensor):
    _attr_name = "Instant Power Consumed"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_icon = "mdi:flash"
    _attr_unique_id = "edp_solar_instant_power_consumed"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def native_value(self):
        return self.api.get_values().get("instant_power_consumed")

class EdpSolarInstantPowerInjectedSensor(EdpSolarBaseSensor):
    _attr_name = "Instant Power Injected"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_icon = "mdi:transmission-tower-export"
    _attr_unique_id = "edp_solar_instant_power_injected"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._grid_meter_device_info()

    @property
    def native_value(self):
        return self.api.get_values().get("instant_power_injected")

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        return {
            "status": values.get("grid_status"),
            "last_seen": values.get("grid_last_seen"),
        }

class EdpSolarInstantPowerFromGridSensor(EdpSolarBaseSensor):
    _attr_name = "Instant Power From Grid"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_icon = "mdi:transmission-tower"
    _attr_unique_id = "edp_solar_instant_power_from_grid"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._grid_meter_device_info()

    @property
    def native_value(self):
        return self.api.get_values().get("instant_power_from_grid")

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        return {
            "status": values.get("grid_status"),
            "last_seen": values.get("grid_last_seen"),
        }

class EdpSolarAvailableDeviceIdsSensor(EdpSolarBaseSensor):
    _attr_name = "Available Device Ids"
    _attr_icon = "mdi:devices"
    _attr_unique_id = "edp_solar_available_device_ids"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def native_value(self):
        # Return as a comma-separated string for display
        ids = self.api.get_values().get("available_device_ids")
        return ", ".join(ids) if ids else None

class EdpSolarHouseIdSensor(EdpSolarBaseSensor):
    _attr_name = "House Id"
    _attr_icon = "mdi:home"
    _attr_unique_id = "edp_solar_house_id"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def native_value(self):
        return self.api.get_values().get("house_id")

class EdpSolarUserIdSensor(EdpSolarBaseSensor):
    _attr_name = "User Id"
    _attr_icon = "mdi:account"
    _attr_unique_id = "edp_solar_user_id"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def native_value(self):
        return self.api.get_values().get("user_id")

class EdpSolarEnergyBaseSensor(EdpSolarBaseSensor, RestoreEntity):
    """Base class for energy sensors with state restoration."""
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_native_unit_of_measurement = UnitOfEnergy.WATT_HOUR

    def __init__(self, api, entry_id, energy_key, riemann_attr):
        super().__init__(api, entry_id)
        self._energy_key = energy_key
        self._riemann_attr = riemann_attr

    async def async_added_to_hass(self):
        """Restore previous state on restart."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state not in (None, "unknown", "unavailable"):
            try:
                # State in HA is stored in Wh; Riemann sum uses Ws (1 Wh = 3600 Ws)
                restored_wh = float(last_state.state)
                restored_ws = restored_wh * 3600.0
                riemann_sum = getattr(self.api, self._riemann_attr, None)
                if riemann_sum:
                    riemann_sum.set_initial_sum(restored_ws)
                    _LOGGER.info(
                        "Restored energy for %s: %.2f Wh (%.1f Ws)",
                        getattr(self, "entity_id", self._attr_name),
                        restored_wh,
                        restored_ws,
                    )
            except (ValueError, TypeError) as err:
                _LOGGER.warning("Could not restore previous state for %s: %s", self._attr_name, err)

    @property
    def native_value(self):
        ws = self.api.get_values().get(self._energy_key)
        return ws / 3600 if ws is not None else None

class EdpSolarEnergyConsumed(EdpSolarEnergyBaseSensor):
    _attr_name = "Energy Consumed"
    _attr_icon = "mdi:flash"
    _attr_unique_id = "edp_solar_energy_consumed"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id, "energy_consumed", "energy_consumed")

class EdpSolarEnergyFromGrid(EdpSolarEnergyBaseSensor):
    _attr_name = "Energy From Grid"
    _attr_icon = "mdi:transmission-tower"
    _attr_unique_id = "edp_solar_energy_from_grid"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id, "energy_from_grid", "energy_from_grid")

    @property
    def device_info(self):
        return self._grid_meter_device_info()

class EdpSolarEnergyInjected(EdpSolarEnergyBaseSensor):
    _attr_name = "Energy Injected"
    _attr_icon = "mdi:transmission-tower-export"
    _attr_unique_id = "edp_solar_energy_injected"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id, "energy_injected", "energy_injected")

    @property
    def device_info(self):
        return self._grid_meter_device_info()

class EdpSolarEnergyProduced(EdpSolarEnergyBaseSensor):
    _attr_name = "Energy Produced"
    _attr_icon = "mdi:solar-power"
    _attr_unique_id = "edp_solar_energy_produced"

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id, "energy_produced", "energy_produced")

    @property
    def device_info(self):
        return self._production_meter_device_info()

class EdpSolarProductionMeterStatusSensor(EdpSolarBaseSensor):
    _attr_name = "Production Meter Status"
    _attr_icon = "mdi:solar-panel-large"
    _attr_unique_id = "edp_solar_production_meter_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._production_meter_device_info()

    @property
    def native_value(self):
        return self.api.get_values().get("production_status")

    @property
    def icon(self):
        return "mdi:solar-power" if self.native_value == "online" else "mdi:solar-power-variant-outline"

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        prod_device = None
        for dev in values.get("available_devices", {}).values():
            if dev.get("device_type") == DeviceConfig.PRODUCTION.name:
                prod_device = dev
                break

        return {
            "last_seen": values.get("production_last_seen"),
            "device_local_id": prod_device.get("deviceLocalId") if prod_device else None,
            "serial_number": prod_device.get("serialNumber") if prod_device else None,
        }

class EdpSolarGridMeterStatusSensor(EdpSolarBaseSensor):
    _attr_name = "Grid Meter Status"
    _attr_icon = "mdi:transmission-tower"
    _attr_unique_id = "edp_solar_grid_meter_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, api, entry_id):
        super().__init__(api, entry_id)

    @property
    def device_info(self):
        return self._grid_meter_device_info()

    @property
    def native_value(self):
        return self.api.get_values().get("grid_status")

    @property
    def icon(self):
        return "mdi:transmission-tower" if self.native_value == "online" else "mdi:transmission-tower-off"

    @property
    def extra_state_attributes(self):
        values = self.api.get_values()
        grid_device = None
        for dev in values.get("available_devices", {}).values():
            if dev.get("device_type") == DeviceConfig.GRID.name:
                grid_device = dev
                break

        return {
            "last_seen": values.get("grid_last_seen"),
            "device_local_id": grid_device.get("deviceLocalId") if grid_device else None,
            "serial_number": grid_device.get("serialNumber") if grid_device else None,
        }
