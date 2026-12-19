"""Config flow for PowerDog integration."""
import logging
import voluptuous as vol

from homeassistant import config_entries
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_PORT,
)
from homeassistant.core import callback
import homeassistant.helpers.config_validation as cv

from .client import PowerDogClient, PowerDogError
from .const import DOMAIN, DEFAULT_SCAN_INTERVAL, DEFAULT_PORT, MIN_SCAN_INTERVAL

_LOGGER = logging.getLogger(__name__)


def _validate(client: PowerDogClient) -> str | None:
    """Check the connection and return the serial number, if the device reports one."""
    client.get_linear_devices()
    try:
        return client.get_powerdog_info()["SerialNumber"]
    except PowerDogError:
        return None


class PowerDogConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for PowerDog."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            self._async_abort_entries_match({CONF_HOST: host})

            client = PowerDogClient(host, user_input[CONF_PASSWORD], user_input[CONF_PORT])
            try:
                serial = await self.hass.async_add_executor_job(_validate, client)
            except (PowerDogError, OSError) as err:
                _LOGGER.debug("Error during connection test: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during connection test")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(serial or host)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"PowerDog {host}",
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST): str,
                    vol.Required(CONF_PASSWORD): str,
                    vol.Optional(CONF_PORT, default=DEFAULT_PORT): cv.port,
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get the options flow for this handler."""
        return PowerDogOptionsFlowHandler(config_entry)


class PowerDogOptionsFlowHandler(config_entries.OptionsFlow):
    """Handle PowerDog options."""

    def __init__(self, config_entry):
        """Initialize options flow."""
        # Storing config_entry directly is deprecated in newer HA versions.
        self.current_options = config_entry.options

    async def async_step_init(self, user_input=None):
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        current_scan_interval = int(
            self.current_options.get(
                CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL.total_seconds()
            )
        )

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_SCAN_INTERVAL,
                        default=current_scan_interval,
                    ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=3600)),
                }
            ),
        )
