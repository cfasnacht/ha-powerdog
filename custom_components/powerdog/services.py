"""PowerDog services."""
import logging
import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_register_admin_service

from .client import PowerDogError
from .const import DOMAIN
from .sensor import USAGE_KEYS

_LOGGER = logging.getLogger(__name__)

SERVICE_SET_COUNTER_VALUE = "set_counter_value"
SERVICE_RELOAD_DEVICES = "reload_devices"

SCHEMA_SET_COUNTER_VALUE = vol.Schema({
    vol.Required("entity_id"): cv.entity_id,
    vol.Required("value"): cv.string,
    vol.Required("meter_reading"): cv.string,
})

SCHEMA_RELOAD_DEVICES = vol.Schema({
    vol.Optional("entity_id"): cv.entity_id,
})


def _get_coordinator(hass: HomeAssistant, entity_id: str):
    """Return the registry entry and coordinator owning a PowerDog entity."""
    entity_entry = er.async_get(hass).async_get(entity_id)
    if entity_entry is None or entity_entry.platform != DOMAIN:
        raise HomeAssistantError(f"{entity_id} is not a PowerDog entity")
    coordinator = hass.data.get(DOMAIN, {}).get(entity_entry.config_entry_id)
    if coordinator is None:
        raise HomeAssistantError(f"PowerDog entry for {entity_id} is not loaded")
    return entity_entry, coordinator


def _get_counter_key(entity_entry: er.RegistryEntry, coordinator) -> str:
    """Return the PowerDog counter key behind a counter or usage sensor."""
    for key, props in coordinator.device_properties.items():
        if not props["is_counter"]:
            continue
        base = coordinator.build_unique_id(f"powerdog_{key}")
        candidates = {base} | {f"{base}_{usage_key.lower()}" for usage_key, _ in USAGE_KEYS}
        if entity_entry.unique_id in candidates:
            return key
    raise HomeAssistantError(f"{entity_entry.entity_id} is not a PowerDog counter")


async def async_setup_services(hass: HomeAssistant) -> None:
    """Set up services for PowerDog integration."""

    async def async_handle_set_counter_value(service_call: ServiceCall) -> None:
        """Handle set counter value service."""
        entity_id = service_call.data["entity_id"]
        entity_entry, coordinator = _get_coordinator(hass, entity_id)
        device_key = _get_counter_key(entity_entry, coordinator)

        try:
            await hass.async_add_executor_job(
                coordinator.api.set_linear_counter_value,
                device_key,
                service_call.data["value"],
                service_call.data["meter_reading"],
            )
        except PowerDogError as err:
            raise HomeAssistantError(
                f"Failed to set counter value for {entity_id}: {err}"
            ) from err

        await coordinator.async_request_refresh()

    async def async_handle_reload_devices(service_call: ServiceCall) -> None:
        """Handle reload devices service."""
        entity_id = service_call.data.get("entity_id")

        if entity_id:
            _, coordinator = _get_coordinator(hass, entity_id)
            coordinators = [coordinator]
        else:
            coordinators = list(hass.data.get(DOMAIN, {}).values())

        # Full reload so newly added PowerDog devices also get entities.
        for coordinator in coordinators:
            await hass.config_entries.async_reload(coordinator.entry.entry_id)

        _LOGGER.info("Reloaded PowerDog device definitions")

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_SET_COUNTER_VALUE,
        async_handle_set_counter_value,
        schema=SCHEMA_SET_COUNTER_VALUE,
    )

    async_register_admin_service(
        hass,
        DOMAIN,
        SERVICE_RELOAD_DEVICES,
        async_handle_reload_devices,
        schema=SCHEMA_RELOAD_DEVICES,
    )
