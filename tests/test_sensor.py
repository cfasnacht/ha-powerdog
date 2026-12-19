"""Tests for the PowerDog sensor platform."""
from __future__ import annotations

from copy import deepcopy
from unittest.mock import MagicMock

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from .const import CURRENT_VALUES


def _entity_id(hass: HomeAssistant, unique_id: str) -> str | None:
    return er.async_get(hass).async_get_entity_id(
        "sensor", "powerdog", f"TEST-0001_{unique_id}"
    )


async def test_usage_sensor_reports_kwh(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Wh usage values are exposed in kWh."""
    entity_id = _entity_id(hass, "powerdog_buscounter_1_today_usage")
    assert entity_id is not None

    state = hass.states.get(entity_id)
    assert float(state.state) == 1.234
    assert state.attributes["unit_of_measurement"] == "kWh"


async def test_usage_sensor_for_non_energy_counter_keeps_raw_unit(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Non-energy counters get usage sensors too, with raw value and unit."""
    entity_id = _entity_id(hass, "powerdog_buscounter_2_today_usage")
    assert entity_id is not None

    state = hass.states.get(entity_id)
    assert float(state.state) == 2.5
    assert state.attributes["unit_of_measurement"] == "m³"
    assert "device_class" not in state.attributes


async def test_usage_sensor_state_classes(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Resetting periods are total_increasing; the rolling 30-day window has no state class."""
    today = hass.states.get(_entity_id(hass, "powerdog_buscounter_1_today_usage"))
    year = hass.states.get(_entity_id(hass, "powerdog_buscounter_1_year_usage"))
    rolling = hass.states.get(_entity_id(hass, "powerdog_buscounter_1_30day_usage"))

    assert today.attributes["state_class"] == "total_increasing"
    assert year.attributes["state_class"] == "total_increasing"
    assert "state_class" not in rolling.attributes
    assert rolling.attributes["device_class"] == "energy"


async def test_usage_sensor_missing_value_is_unknown(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """A missing or invalid usage value renders as unknown, not as a fake 0."""
    values = deepcopy(CURRENT_VALUES)
    del values["buscounter_1"]["Today_Usage"]
    values["buscounter_1"]["Year_Usage"] = "nan"
    mock_powerdog_client.get_all_current_values.return_value = values

    coordinator = hass.data["powerdog"][init_integration.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    today = hass.states.get(_entity_id(hass, "powerdog_buscounter_1_today_usage"))
    year = hass.states.get(_entity_id(hass, "powerdog_buscounter_1_year_usage"))
    assert today.state == "unknown"
    assert year.state == "unknown"


async def test_percent_sensor_has_no_power_factor_class(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Generic percentages (e.g. regulation outputs) are not labelled as power factor."""
    state = hass.states.get("sensor.q_hybrid")
    assert state.attributes["unit_of_measurement"] == "%"
    assert "device_class" not in state.attributes
