"""Tests for the PowerDog services."""
from __future__ import annotations

from copy import deepcopy
from unittest.mock import MagicMock

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.powerdog.client import PowerDogError
from custom_components.powerdog.const import DOMAIN

from .const import CURRENT_VALUES, REGULATIONS


async def _set_counter(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call(
        DOMAIN,
        "set_counter_value",
        {"entity_id": entity_id, "value": "150.5", "meter_reading": "10002"},
        blocking=True,
    )


async def test_set_counter_value(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """The service writes value and meter reading to the counter behind the entity."""
    await _set_counter(hass, "sensor.quantum")
    mock_powerdog_client.set_linear_counter_value.assert_called_once_with(
        "buscounter_1", "150.5", "10002"
    )


async def test_set_counter_value_via_usage_sensor(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """Usage sensors resolve to their counter."""
    await _set_counter(hass, "sensor.powerdog_gas_usage_today")
    mock_powerdog_client.set_linear_counter_value.assert_called_once_with(
        "buscounter_2", "150.5", "10002"
    )


@pytest.mark.parametrize("entity_id", ["sensor.puffer_oben", "sensor.does_not_exist"])
async def test_set_counter_value_rejects_non_counter(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
    entity_id: str,
) -> None:
    """Non-counter or unknown entities raise a clear error."""
    with pytest.raises(HomeAssistantError):
        await _set_counter(hass, entity_id)
    mock_powerdog_client.set_linear_counter_value.assert_not_called()


async def test_set_counter_value_propagates_api_failure(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """Device errors surface as HomeAssistantError."""
    mock_powerdog_client.set_linear_counter_value.side_effect = PowerDogError("nope")
    with pytest.raises(HomeAssistantError):
        await _set_counter(hass, "sensor.quantum")


async def test_reload_devices_adds_new_entities(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """Devices added on the PowerDog show up after reload_devices."""
    regulations = deepcopy(REGULATIONS)
    regulations["regulation_5"] = {
        **regulations["regulation_4"],
        "Name": "Neue Regelung",
    }
    values = deepcopy(CURRENT_VALUES)
    values["regulation_5"] = dict(regulations["regulation_5"])
    mock_powerdog_client.get_regulations.return_value = regulations
    mock_powerdog_client.get_all_current_values.return_value = values

    await hass.services.async_call(DOMAIN, "reload_devices", {}, blocking=True)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.neue_regelung") is not None
    # Services stay registered after reloading the only entry.
    assert hass.services.has_service(DOMAIN, "set_counter_value")


async def test_reload_devices_for_entity(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """reload_devices accepts an entity_id to reload a single PowerDog."""
    await hass.services.async_call(
        DOMAIN, "reload_devices", {"entity_id": "sensor.quantum"}, blocking=True
    )
    await hass.async_block_till_done()
    assert init_integration.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.quantum") is not None
