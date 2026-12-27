import sys
from unittest.mock import MagicMock

class MockEntity:
    pass

class MockSensorEntity(MockEntity):
    pass

class MockBinarySensorEntity(MockEntity):
    pass

class MockRestoreEntity(MockEntity):
    pass

# Mock homeassistant and AWS dependencies before importing custom_components
for mod_name in [
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.sensor",
    "homeassistant.components.binary_sensor",
    "homeassistant.const",
    "homeassistant.helpers",
    "homeassistant.helpers.dispatcher",
    "homeassistant.helpers.entity",
    "homeassistant.helpers.restore_state",
    "homeassistant.config_entries",
    "homeassistant.core",
    "homeassistant.exceptions",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.entity_registry",
    "homeassistant.helpers.typing",
    "homeassistant.helpers.update_coordinator",
    "AWSIoTPythonSDK",
    "AWSIoTPythonSDK.MQTTLib",
    "warrant",
    "warrant.aws_srp",
]:
    if mod_name not in sys.modules:
        sys.modules[mod_name] = MagicMock()

sys.modules["homeassistant.components.sensor"].SensorEntity = MockSensorEntity
sys.modules["homeassistant.components.binary_sensor"].BinarySensorEntity = MockBinarySensorEntity
sys.modules["homeassistant.helpers.restore_state"].RestoreEntity = MockRestoreEntity

import unittest
from custom_components.edp_solar.devices_enum import DeviceConfig
from custom_components.edp_solar.sensor import (
    EdpSolarProductionMeterStatusSensor,
    EdpSolarGridMeterStatusSensor,
)
from custom_components.edp_solar.binary_sensor import (
    EdpSolarProductionMeterConnectivityBinarySensor,
    EdpSolarGridMeterConnectivityBinarySensor,
)

class TestMeterStatusSensors(unittest.TestCase):
    def setUp(self):
        self.api = MagicMock()
        self.entry_id = "test_entry_id"
        self.api.get_values.return_value = {
            "production_status": "online",
            "grid_status": "offline",
            "production_last_seen": 1700000000.0,
            "grid_last_seen": 1699990000.0,
            "available_devices": {
                "prod_01": {
                    "device_type": DeviceConfig.PRODUCTION.name,
                    "serialNumber": "SN_PROD",
                    "deviceLocalId": "prod_01",
                },
                "grid_01": {
                    "device_type": DeviceConfig.GRID.name,
                    "serialNumber": "SN_GRID",
                    "deviceLocalId": "grid_01",
                }
            }
        }

    def test_production_status_sensor(self):
        sensor = EdpSolarProductionMeterStatusSensor(self.api, self.entry_id)
        self.assertEqual(sensor.native_value, "online")
        attrs = sensor.extra_state_attributes
        self.assertEqual(attrs.get("last_seen"), 1700000000.0)
        self.assertEqual(attrs.get("device_local_id"), "prod_01")
        self.assertEqual(attrs.get("serial_number"), "SN_PROD")

    def test_grid_status_sensor(self):
        sensor = EdpSolarGridMeterStatusSensor(self.api, self.entry_id)
        self.assertEqual(sensor.native_value, "offline")
        attrs = sensor.extra_state_attributes
        self.assertEqual(attrs.get("last_seen"), 1699990000.0)
        self.assertEqual(attrs.get("device_local_id"), "grid_01")
        self.assertEqual(attrs.get("serial_number"), "SN_GRID")

    def test_production_connectivity_binary_sensor(self):
        binary_sensor = EdpSolarProductionMeterConnectivityBinarySensor(self.api, self.entry_id)
        self.assertTrue(binary_sensor.is_on)
        self.assertEqual(binary_sensor.extra_state_attributes.get("status"), "online")
        self.assertEqual(binary_sensor.extra_state_attributes.get("device_local_id"), "prod_01")

    def test_grid_connectivity_binary_sensor(self):
        binary_sensor = EdpSolarGridMeterConnectivityBinarySensor(self.api, self.entry_id)
        self.assertFalse(binary_sensor.is_on)
        self.assertEqual(binary_sensor.extra_state_attributes.get("status"), "offline")
        self.assertEqual(binary_sensor.extra_state_attributes.get("device_local_id"), "grid_01")

    def test_production_device_info(self):
        sensor = EdpSolarProductionMeterStatusSensor(self.api, self.entry_id)
        dev_info = sensor.device_info
        self.assertEqual(dev_info.get("identifiers"), {("edp_solar", f"{self.entry_id}_production")})
        self.assertEqual(dev_info.get("name"), "EDP Solar Production Meter")
        self.assertEqual(dev_info.get("serial_number"), "SN_PROD")
        self.assertEqual(dev_info.get("via_device"), ("edp_solar", self.entry_id))

    def test_grid_device_info(self):
        sensor = EdpSolarGridMeterStatusSensor(self.api, self.entry_id)
        dev_info = sensor.device_info
        self.assertEqual(dev_info.get("identifiers"), {("edp_solar", f"{self.entry_id}_grid")})
        self.assertEqual(dev_info.get("name"), "EDP Solar Grid Meter")
        self.assertEqual(dev_info.get("serial_number"), "SN_GRID")
        self.assertEqual(dev_info.get("via_device"), ("edp_solar", self.entry_id))

if __name__ == "__main__":
    unittest.main()
