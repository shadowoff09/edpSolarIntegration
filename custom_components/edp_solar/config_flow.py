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

    def __init__(self, config_entry=None) -> None:
        """Initialize options flow."""
        if config_entry is not None:
            self._config_entry = config_entry

    @property
    def _entry(self):
        """Return the config entry, supporting both modern and legacy HA Core."""
        return getattr(self, "config_entry", getattr(self, "_config_entry", None))

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        entry = self._entry
        current_stale_timeout = DEFAULT_STALE_TIMEOUT
        if entry:
            current_stale_timeout = entry.options.get(
                CONF_STALE_TIMEOUT,
                entry.data.get(CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT),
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
