import sys
from unittest.mock import MagicMock, AsyncMock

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
import unittest
from custom_components.edp_solar.edp_solar_api import EdpSolarApi
from custom_components.edp_solar.devices_enum import DeviceConfig

class TestAiohttpRetrieval(unittest.IsolatedAsyncioTestCase):
    async def test_async_retrieve_devices_and_modules_aiohttp(self):
        hass = MagicMock()
        api = EdpSolarApi("test_user", "test_pass", hass)
        api.id_token = "mock_id_token"

        # Mock aiohttp responses
        houses_data = {"houses": [{"houseId": "house_123"}]}
        devices_data = [
            {"deviceId": "dev_1", "deviceLocalId": "local_1", "type": "meter"},
            {"deviceId": "dev_2", "deviceLocalId": "local_2", "type": "meter"}
        ]
        modules_data = {
            "Modules": [
                {"deviceId": "dev_1", "groups": ["PRODUCTION_METER"], "serialNumber": "SN_1", "connectivityState": "online"},
                {"deviceId": "dev_2", "groups": ["CONSUMPTION_METER"], "serialNumber": "SN_2", "connectivityState": "offline"}
            ]
        }

        class MockResponse:
            def __init__(self, json_data):
                self._json_data = json_data
            async def json(self):
                return self._json_data
            async def __aenter__(self):
                return self
            async def __aexit__(self, exc_type, exc, tb):
                pass

        mock_session = MagicMock()
        def mock_get(url, **kwargs):
            if "/equipment/houses/" in url and url.endswith("/device"):
                return MockResponse(devices_data)
            elif "/equipment/houses/" in url and url.endswith("/modules"):
                return MockResponse(modules_data)
            elif url.endswith("/equipment/houses"):
                return MockResponse(houses_data)
            raise ValueError(f"Unexpected url: {url}")

        mock_session.get = mock_get
        api.session = mock_session

        await api._async_retrieve_devices_and_modules()

        self.assertEqual(api.house_id, "house_123")
        self.assertEqual(len(api.available_device_ids), 2)
        self.assertIn("local_1", api.available_devices)
        self.assertEqual(api.available_devices["local_1"]["serialNumber"], "SN_1")
        self.assertEqual(api.available_devices["local_1"]["device_type"], DeviceConfig.PRODUCTION.name)
        self.assertEqual(api.available_devices["local_2"]["status"], "offline")

if __name__ == "__main__":
    unittest.main()
