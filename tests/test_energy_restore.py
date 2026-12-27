import sys
from unittest.mock import MagicMock, AsyncMock

class MockEntity:
    async def async_added_to_hass(self):
        pass

class MockSensorEntity(MockEntity):
    pass

class MockRestoreEntity(MockEntity):
    async def async_get_last_state(self):
        return None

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
sys.modules["homeassistant.helpers.restore_state"].RestoreEntity = MockRestoreEntity

import unittest
from custom_components.edp_solar.trapezoidal_riemann_sum import TrapezoidalRiemannSum
from custom_components.edp_solar.sensor import EdpSolarEnergyProduced

class TestEnergyRestore(unittest.IsolatedAsyncioTestCase):
    def test_riemann_sum_set_initial_sum(self):
        r = TrapezoidalRiemannSum()
        r.set_initial_sum(12500.0)
        self.assertEqual(r.get_sum(), 12500.0)

        # Adding points continues accumulating on top of 12500
        t0 = 1000.0
        r.add_point(t0, 100)
        t1 = 1010.0
        r.add_point(t1, 100)
        # Area = 1000 Ws
        self.assertEqual(r.get_sum(), 13500.0)

    async def test_sensor_restores_state_on_added_to_hass(self):
        api = MagicMock()
        api.energy_produced = TrapezoidalRiemannSum()

        sensor = EdpSolarEnergyProduced(api, "test_entry")
        # Mock restored state from HA (in Wh, e.g. 10.0 Wh = 36000.0 Ws)
        state_mock = MagicMock()
        state_mock.state = "10.0"
        sensor.async_get_last_state = AsyncMock(return_value=state_mock)

        await sensor.async_added_to_hass()
        # Initial sum in Ws should be restored to 10.0 * 3600 = 36000.0
        self.assertEqual(api.energy_produced.get_sum(), 36000.0)

if __name__ == "__main__":
    unittest.main()
