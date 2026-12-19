"""PowerDog integration for Home Assistant."""
import logging
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_SCAN_INTERVAL,
    CONF_PORT,
    Platform,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
import homeassistant.helpers.config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .coordinator import PowerDogCoordinator
from .const import DOMAIN, DEFAULT_SCAN_INTERVAL, DEFAULT_PORT, LEGACY_UNIQUE_ID_PREFIX
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.SWITCH, Platform.NUMBER]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the PowerDog services."""
    await async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up PowerDog from a config entry."""
    host = entry.data[CONF_HOST]
    password = entry.data[CONF_PASSWORD]
    port = entry.data.get(CONF_PORT, DEFAULT_PORT)

    scan_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    if isinstance(scan_interval, (int, float)):
        scan_interval = timedelta(seconds=scan_interval)

    coordinator = PowerDogCoordinator(hass, entry, host, password, scan_interval, port)

    # Raises ConfigEntryNotReady so Home Assistant retries while the device is offline.
    await coordinator.async_config_entry_first_refresh()

    _async_ensure_entry_unique_id(hass, entry, coordinator)
    _async_migrate_entity_unique_ids(hass, entry, coordinator.unique_id_prefix)

    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    return True


@callback
def _async_ensure_entry_unique_id(
    hass: HomeAssistant, entry: ConfigEntry, coordinator: PowerDogCoordinator
) -> None:
    """Give entries created before unique_id support a stable unique_id."""
    if entry.unique_id is not None:
        return
    unique_id = coordinator.serial_number or entry.data[CONF_HOST]
    if any(
        other.unique_id == unique_id
        for other in hass.config_entries.async_entries(DOMAIN)
        if other.entry_id != entry.entry_id
    ):
        _LOGGER.warning(
            "Another PowerDog entry already uses %s; remove the duplicate entry", unique_id
        )
        return
    hass.config_entries.async_update_entry(entry, unique_id=unique_id)


@callback
def _async_migrate_entity_unique_ids(
    hass: HomeAssistant, entry: ConfigEntry, prefix: str
) -> None:
    """Scope entity unique_ids to the device, keeping existing entity_ids."""
    entity_registry = er.async_get(hass)
    for entity_entry in er.async_entries_for_config_entry(entity_registry, entry.entry_id):
        unique_id = entity_entry.unique_id
        if unique_id.startswith(f"{prefix}_"):
            continue
        if unique_id.startswith(LEGACY_UNIQUE_ID_PREFIX):
            base = unique_id
        elif unique_id.startswith(f"{entry.entry_id}_"):
            base = unique_id[len(entry.entry_id) + 1:]
        else:
            continue
        new_unique_id = f"{prefix}_{base}"
        if entity_registry.async_get_entity_id(
            entity_entry.domain, entity_entry.platform, new_unique_id
        ):
            _LOGGER.warning(
                "Cannot migrate %s: unique_id %s already in use",
                entity_entry.entity_id, new_unique_id,
            )
            continue
        entity_registry.async_update_entity(
            entity_entry.entity_id, new_unique_id=new_unique_id
        )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload the config entry when it changed."""
    await hass.config_entries.async_reload(entry.entry_id)
