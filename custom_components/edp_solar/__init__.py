from .const import DOMAIN, CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT
import logging
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_registry import async_migrate_entries
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .edp_solar_api import EdpSolarApi

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up configured EDP Solar."""
    # We allow setup only through config flow type of config
    return True

async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up EDP Solar from a config entry."""
    _LOGGER.debug("Starting EDP Solar Integration")
    session = async_get_clientsession(hass)

    stale_timeout = entry.options.get(
        CONF_STALE_TIMEOUT,
        entry.data.get(CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT)
    )

    # Create and start the API
    api = EdpSolarApi(
        entry.data["username"],
        entry.data["password"],
        hass,
        stale_timeout=stale_timeout,
        session=session,
    )
    api.start()

    # Store config entry data if needed
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = api

    # Listen for options updates
    entry.async_on_unload(entry.add_update_listener(update_listener))

    # Forward setup to the sensor and binary_sensor platforms
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor", "binary_sensor"])
    return True

async def update_listener(hass: HomeAssistant, entry: ConfigEntry):
    """Handle options update."""
    if entry.entry_id in hass.data.get(DOMAIN, {}):
        api = hass.data[DOMAIN][entry.entry_id]
        new_timeout = entry.options.get(CONF_STALE_TIMEOUT, DEFAULT_STALE_TIMEOUT)
        api.stale_timeout = float(new_timeout)
        _LOGGER.info("Updated EDP Solar stale_timeout to %s seconds", new_timeout)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(
        entry, ["sensor", "binary_sensor"]
    )
    if unload_ok:
        api = hass.data[DOMAIN].pop(entry.entry_id, None)
        if api:
            api.stop()
    return unload_ok
