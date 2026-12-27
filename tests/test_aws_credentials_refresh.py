import sys
from unittest.mock import MagicMock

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
    "voluptuous",
]:
    if mod_name not in sys.modules:
        sys.modules[mod_name] = MagicMock()

import asyncio
import time
import unittest
from custom_components.edp_solar.edp_solar_api import EdpSolarApi

class TestAwsCredentialsRefresh(unittest.IsolatedAsyncioTestCase):
    def test_credentials_expiration_tracking(self):
        hass = MagicMock()
        api = EdpSolarApi("user", "pass", hass)
        self.assertIsNone(api._credentials_expire_at)
        self.assertFalse(api.is_credentials_expired())

        # Simulate setting expiration to 3600 seconds from now
        t0 = 10000.0
        api.set_credentials_expiration(3600, current_time=t0)
        self.assertEqual(api._credentials_expire_at, 13600.0)

        # At t0 + 1000 (well before expiration), should not be expired
        self.assertFalse(api.is_credentials_expired(current_time=11000.0))

        # At t0 + 3550 (within margin of 60s before 13600), should report expired
        self.assertTrue(api.is_credentials_expired(current_time=13550.0, margin=60))

    async def test_periodic_cognito_refreshes_before_expiration(self):
        hass = MagicMock()
        auth_called = asyncio.Event()

        async def mock_executor_job(func, *args):
            auth_called.set()

        hass.async_add_executor_job = mock_executor_job
        api = EdpSolarApi("user", "pass", hass)
        # Set credentials to expire in 302 seconds; with 300s margin, sleep should be ~2s
        t0 = time.time()
        api._credentials_expire_at = t0 + 302.0

        task = asyncio.create_task(api.periodic_cognito())
        try:
            # Should call auth shortly (within ~3s)
            await asyncio.wait_for(auth_called.wait(), timeout=4.0)
            self.assertTrue(auth_called.is_set())
        finally:
            api._stop_event.set()
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass

    async def test_reconnect_mqtt_refreshes_credentials_if_expired(self):
        hass = MagicMock()
        auth_called = False
        def mock_auth():
            nonlocal auth_called
            auth_called = True

        async def mock_executor_job(func, *args):
            return func(*args)

        hass.async_add_executor_job = mock_executor_job
        api = EdpSolarApi("user", "pass", hass)
        api.auth = mock_auth
        api.subscribeToTopics = MagicMock()

        # Mock MQTT client
        mqtt_mock = MagicMock()
        api._mqtt_client = mqtt_mock
        api._credentials_expire_at = 1000.0  # Already expired in the past

        # Run async_reconnect_mqtt
        await api.async_reconnect_mqtt()

        self.assertTrue(auth_called)
        mqtt_mock.configureIAMCredentials.assert_called()
        mqtt_mock.connect.assert_called()
        api.subscribeToTopics.assert_called()

if __name__ == "__main__":
    unittest.main()
