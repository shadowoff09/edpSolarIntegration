import sys
from unittest.mock import MagicMock

class MockOptionsFlow:
    def __init__(self, *args, **kwargs):
        pass
    def async_show_form(self, step_id, data_schema=None, errors=None):
        return {"type": "form", "step_id": step_id, "data_schema": data_schema}
    def async_create_entry(self, title="", data=None):
        return {"type": "create_entry", "title": title, "data": data}

class MockConfigFlow:
    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)
    def __init__(self, *args, **kwargs):
        pass

# Ensure homeassistant.config_entries module is set up with classes
config_entries_mod = MagicMock()
config_entries_mod.OptionsFlow = MockOptionsFlow
config_entries_mod.ConfigFlow = MockConfigFlow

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

sys.modules["homeassistant"].config_entries = config_entries_mod
sys.modules["homeassistant.config_entries"] = config_entries_mod

import unittest
from custom_components.edp_solar.config_flow import EdpSolarOptionsFlowHandler
from custom_components.edp_solar.const import CONF_STALE_TIMEOUT
from custom_components.edp_solar import update_listener

class TestOptionsFlow(unittest.IsolatedAsyncioTestCase):
    async def test_options_flow_init(self):
        config_entry = MagicMock()
        config_entry.options = {CONF_STALE_TIMEOUT: 60}
        flow = EdpSolarOptionsFlowHandler(config_entry)

        result = await flow.async_step_init()
        self.assertEqual(result["type"], "form")
        self.assertEqual(result["step_id"], "init")

    async def test_options_flow_save(self):
        config_entry = MagicMock()
        config_entry.options = {CONF_STALE_TIMEOUT: 45}
        flow = EdpSolarOptionsFlowHandler(config_entry)

        result = await flow.async_step_init(user_input={CONF_STALE_TIMEOUT: 90})
        self.assertEqual(result["type"], "create_entry")
        self.assertEqual(result["data"][CONF_STALE_TIMEOUT], 90)

    async def test_update_listener_applies_new_stale_timeout(self):
        hass = MagicMock()
        api = MagicMock()
        api.stale_timeout = 45.0
        hass.data = {"edp_solar": {"test_entry_id": api}}

        config_entry = MagicMock()
        config_entry.entry_id = "test_entry_id"
        config_entry.options = {CONF_STALE_TIMEOUT: 60}

        await update_listener(hass, config_entry)
        self.assertEqual(api.stale_timeout, 60.0)

if __name__ == "__main__":
    unittest.main()
