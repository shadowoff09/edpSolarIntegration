import sys
from unittest.mock import MagicMock

# Mock homeassistant and AWS dependencies before importing custom_components
for mod_name in [
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.sensor",
    "homeassistant.const",
    "homeassistant.helpers",
    "homeassistant.helpers.dispatcher",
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

import asyncio
import json
import time
import unittest
from custom_components.edp_solar.devices_enum import DeviceConfig
from custom_components.edp_solar.trapezoidal_riemann_sum import TrapezoidalRiemannSum
from custom_components.edp_solar.edp_solar_api import EdpSolarApi, DEFAULT_STALE_TIMEOUT

class MockHass:
    def __init__(self):
        self.loop = asyncio.new_event_loop()
        self.dispatched = []

    async def async_add_executor_job(self, func, *args):
        return func(*args)

    def is_running(self):
        return True

class TestEdpSolarStaleness(unittest.TestCase):
    def setUp(self):
        self.hass = MockHass()
        self.api = EdpSolarApi("test_user", "test_pass", self.hass, stale_timeout=45.0)
        self.api.available_devices = {
            "prod_meter_01": {
                "device_id": "dev_prod_1",
                "deviceLocalId": "prod_meter_01",
                "type": "meter",
                "device_type": DeviceConfig.PRODUCTION.name,
                "status": "online",
                "serialNumber": "SN_PROD_1",
                "last_seen": None,
                "is_stale": False,
            },
            "grid_meter_01": {
                "device_id": "dev_grid_1",
                "deviceLocalId": "grid_meter_01",
                "type": "meter",
                "device_type": DeviceConfig.GRID.name,
                "status": "online",
                "serialNumber": "SN_GRID_1",
                "last_seen": None,
                "is_stale": False,
            }
        }
        self.api.available_device_ids = ["prod_meter_01", "grid_meter_01"]

    def tearDown(self):
        if not self.hass.loop.is_closed():
            self.hass.loop.close()

    def _simulate_production_message(self, power_w, timestamp):
        msg = MagicMock()
        msg.topic = "meter/prod_meter_01/fromDev/realtime"
        payload = {
            "data": [{
                "stateVariables": {
                    "emeter:power_aminus": power_w
                }
            }]
        }
        msg.payload = json.dumps(payload).encode()
        orig_time = time.time
        try:
            time.time = lambda: timestamp
            self.api.custom_callback(None, None, msg)
        finally:
            time.time = orig_time

    def _simulate_grid_message(self, power_aplus, power_aminus, timestamp):
        msg = MagicMock()
        msg.topic = "meter/grid_meter_01/fromDev/realtime"
        payload = {
            "data": [{
                "stateVariables": {
                    "emeter:power_aplus": power_aplus,
                    "emeter:power_aminus": power_aminus
                }
            }]
        }
        msg.payload = json.dumps(payload).encode()
        orig_time = time.time
        try:
            time.time = lambda: timestamp
            self.api.custom_callback(None, None, msg)
        finally:
            time.time = orig_time

    def test_normal_telemetry(self):
        t0 = 1000.0
        self._simulate_production_message(500, t0)
        self._simulate_grid_message(200, 0, t0)

        values = self.api.get_values()
        self.assertEqual(values["instant_power_produced"], 500)
        self.assertEqual(values["instant_power_from_grid"], 200)
        self.assertEqual(values["instant_power_injected"], 0)
        # Consumed = Produced + Grid - Injected = 500 + 200 - 0 = 700
        self.assertEqual(values["instant_power_consumed"], 700)
        self.assertEqual(values["production_status"], "online")
        self.assertEqual(values["grid_status"], "online")

    def test_production_meter_timeout(self):
        t0 = 1000.0
        self._simulate_production_message(151, t0)
        self._simulate_grid_message(300, 0, t0)

        values = self.api.get_values()
        self.assertEqual(values["instant_power_produced"], 151)
        self.assertEqual(values["instant_power_consumed"], 451)

        # At t0 + 20s: grid sends new data, production silent (still within 45s tolerance)
        t1 = 1020.0
        self._simulate_grid_message(350, 0, t1)
        with self.api._lock:
            self.api._check_staleness_locked(t1)
        values = self.api.get_values()
        self.assertEqual(values["instant_power_produced"], 151)
        self.assertEqual(values["instant_power_consumed"], 501)

        # At t0 + 50s: 50s have passed since production meter sent data (> 45s timeout)
        t2 = 1050.0
        with self.api._lock:
            changed = self.api._check_staleness_locked(t2)
        self.assertTrue(changed)

        values = self.api.get_values()
        # Production power must be reset to 0 W
        self.assertEqual(values["instant_power_produced"], 0)
        # Consumed must be recalculated: 0 + 350 - 0 = 350 W
        self.assertEqual(values["instant_power_consumed"], 350)
        # Status must be offline
        self.assertEqual(self.api.available_devices["prod_meter_01"]["status"], "offline")
        self.assertEqual(values["production_status"], "offline")

    def test_production_recovery_after_timeout(self):
        t0 = 1000.0
        self._simulate_production_message(151, t0)
        self._simulate_grid_message(300, 0, t0)

        # Timeout production at t = 1050
        t1 = 1050.0
        with self.api._lock:
            self.api._check_staleness_locked(t1)
        self.assertEqual(self.api.instant_power_produced, 0)

        # While offline for 2 hours (until t = 8250), periodic watchdog anchors 0 every 10s
        for t in range(1060, 8250, 10):
            with self.api._lock:
                self.api._check_staleness_locked(float(t))

        sum_before_recovery = self.api.energy_produced.get_sum()

        # Production recovers at t = 8250 with 200W
        t_rec = 8250.0
        self._simulate_production_message(200, t_rec)

        values = self.api.get_values()
        self.assertEqual(values["instant_power_produced"], 200)
        self.assertEqual(self.api.available_devices["prod_meter_01"]["status"], "online")
        self.assertEqual(values["production_status"], "online")

        # Check that energy sum did not blow up with a 2-hour trapezoid
        sum_after_recovery = self.api.energy_produced.get_sum()
        # Delta_t from last 0 anchor (8240) to recovery (8250) is 10s:
        # Area = 0.5 * (0 + 200) * 10 = 1000 Ws
        added_energy = sum_after_recovery - sum_before_recovery
        self.assertAlmostEqual(added_energy, 1000.0, delta=50.0)

    def test_grid_meter_timeout(self):
        t0 = 1000.0
        self._simulate_production_message(500, t0)
        self._simulate_grid_message(300, 50, t0)

        # Timeout grid at t = 1050
        t1 = 1050.0
        self._simulate_production_message(520, t1)
        with self.api._lock:
            changed = self.api._check_staleness_locked(t1)
        self.assertTrue(changed)

        values = self.api.get_values()
        self.assertEqual(values["instant_power_from_grid"], 0)
        self.assertEqual(values["instant_power_injected"], 0)
        self.assertEqual(values["instant_power_produced"], 520)
        # Consumed = 520 + 0 - 0 = 520
        self.assertEqual(values["instant_power_consumed"], 520)
        self.assertEqual(self.api.available_devices["grid_meter_01"]["status"], "offline")
        self.assertEqual(values["grid_status"], "offline")

    def test_device_offline_status_immediate_reset(self):
        t0 = 1000.0
        self._simulate_production_message(200, t0)
        self.assertEqual(self.api.instant_power_produced, 200)

        # Notification arrives saying production meter is offline
        self.api.available_devices["prod_meter_01"]["status"] = "offline"
        with self.api._lock:
            changed = self.api._check_staleness_locked(t0 + 5)
        self.assertTrue(changed)
        self.assertEqual(self.api.instant_power_produced, 0)
        self.assertEqual(self.api.production_status, "offline")

    def test_module_changed_mqtt_message(self):
        t0 = 1000.0
        self._simulate_production_message(250, t0)
        self.assertEqual(self.api.instant_power_produced, 250)

        # MQTT module changed message arrives
        msg = MagicMock()
        msg.topic = "meter/prod_meter_01/fromDev/module/changed"
        msg.payload = json.dumps({"connectivityState": "offline"}).encode()

        orig_time = time.time
        try:
            time.time = lambda: t0 + 10
            self.api.custom_callback(None, None, msg)
        finally:
            time.time = orig_time

        values = self.api.get_values()
        self.assertEqual(values["instant_power_produced"], 0)
        self.assertEqual(values["production_status"], "offline")

if __name__ == "__main__":
    unittest.main()
