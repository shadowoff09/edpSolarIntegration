from homeassistant import config_entries
from homeassistant.core import callback
import voluptuous as vol
from .const import DOMAIN, CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT

class EdpSolarConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for EDP Solar."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return EdpSolarOptionsFlowHandler(config_entry)

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            # Here you could add authentication logic, e.g., test credentials
            # For basic storage, just create the entry
            return self.async_create_entry(
                title=user_input["username"],
                data={
                    "username": user_input["username"],
                    "password": user_input["password"]
                }
            )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required("username"): str,
                vol.Required("password"): str
            }),
            errors=errors
        )

class EdpSolarOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle options flow for EDP Solar."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Initialize options flow."""
        self.config_entry = config_entry

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_stale_timeout = self.config_entry.options.get(
            CONF_STALE_TIMEOUT,
            self.config_entry.data.get(CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT),
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({
                vol.Optional(
                    CONF_STALE_TIMEOUT,
                    default=current_stale_timeout,
                ): vol.All(vol.Coerce(int), vol.Range(min=15, max=300)),
            }),
        )
