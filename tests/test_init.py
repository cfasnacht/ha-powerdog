"""Test integration setup, unload and update behaviour."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.powerdog.client import PowerDogError
from custom_components.powerdog.const import DOMAIN


async def test_setup_creates_entities(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Loading the entry registers switches, numbers and sensors."""
    assert init_integration.state is ConfigEntryState.LOADED

    # Setable ManualValue regulation -> switch + number
    assert hass.states.get("switch.q_h_0_100") is not None
    assert hass.states.get("number.q_h_0_100") is not None

    # Energy-typed setable -> number with API max (no switch — no Percent slider).
    ueberschuss = hass.states.get("number.ueberschuss_pv")
    assert ueberschuss is not None
    assert float(ueberschuss.state) == 250.0
    assert float(ueberschuss.attributes["max"]) == 7000.0

    # Non-setable regulation surfaces as a sensor (preserves old entity_ids).
    assert hass.states.get("sensor.q_hybrid") is not None


async def test_unload_entry(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Unloading the entry removes the entities and tears down platforms."""
    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.NOT_LOADED


async def test_nan_value_renders_as_unknown(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """PowerDog occasionally returns 'nan' (e.g. Anforderung WP idle) — HA must
    not raise on numeric sensors but render the state as ``unknown``."""
    from copy import deepcopy

    from .const import CURRENT_VALUES

    bad = deepcopy(CURRENT_VALUES)
    bad["regulation_4"]["Current_Value"] = "nan"
    mock_powerdog_client.get_all_current_values.return_value = bad

    coordinator = hass.data["powerdog"][init_integration.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    state = hass.states.get("sensor.q_hybrid")
    assert state is not None
    assert state.state == "unknown"


async def test_coordinator_marks_entities_unavailable_on_api_error(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """When the device starts failing, entities flip to unavailable on the next refresh."""
    mock_powerdog_client.get_all_current_values.side_effect = PowerDogError("offline")

    coordinator = hass.data["powerdog"][init_integration.entry_id]
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert coordinator.last_update_success is False
    assert hass.states.get("switch.q_h_0_100").state == STATE_UNAVAILABLE


async def test_setup_retries_when_device_offline(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """An unreachable device at startup schedules a retry instead of a half-loaded entry."""
    mock_powerdog_client.get_all_current_values.side_effect = PowerDogError("offline")
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert not er.async_entries_for_config_entry(
        er.async_get(hass), mock_config_entry.entry_id
    )


async def test_all_entities_created_after_offline_start(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """Once the device is back, the retry creates every entity, including usage sensors."""
    mock_powerdog_client.get_all_current_values.side_effect = PowerDogError("offline")
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_powerdog_client.get_all_current_values.side_effect = None
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("sensor.powerdog_quantum_usage_today") is not None
    assert hass.states.get("sensor.powerdog_gas_usage_today") is not None


async def test_device_info_failure_is_not_fatal_and_retried(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """getDeviceInfo failing doesn't block setup and is retried on the next update."""
    mock_powerdog_client.get_powerdog_info.side_effect = PowerDogError("unsupported")
    mock_config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    coordinator = hass.data[DOMAIN][mock_config_entry.entry_id]
    assert coordinator.device_info is None

    mock_powerdog_client.get_powerdog_info.side_effect = None
    await coordinator.async_refresh()
    assert coordinator.serial_number == "TEST-0001"


async def test_legacy_entry_is_migrated_keeping_entity_ids(
    hass: HomeAssistant,
    mock_powerdog_client: MagicMock,
) -> None:
    """Entries and entities from older versions get device-scoped unique_ids, same entity_ids."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    legacy = {
        ("sensor", "powerdog_buscounter_1", "quantum"),
        ("sensor", "powerdog_buscounter_1_today_usage", "my_custom_today"),
        ("switch", "powerdog_switch_regulation_1", "q_h_0_100"),
        ("number", "powerdog_number_regulation_1", "q_h_0_100"),
    }
    for domain, unique_id, object_id in legacy:
        registry.async_get_or_create(
            domain, DOMAIN, unique_id,
            config_entry=entry, suggested_object_id=object_id,
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.unique_id == "TEST-0001"
    for domain, unique_id, object_id in legacy:
        assert registry.async_get_entity_id(domain, DOMAIN, unique_id) is None
        entity_id = registry.async_get_entity_id(domain, DOMAIN, f"TEST-0001_{unique_id}")
        assert entity_id == f"{domain}.{object_id}"
        assert hass.states.get(entity_id) is not None
    # No duplicate entities were created next to the migrated ones.
    assert hass.states.get("sensor.quantum_2") is None
    assert hass.states.get("sensor.powerdog_quantum_usage_today") is None


async def test_legacy_entry_without_device_info_uses_host(
    hass: HomeAssistant,
    mock_powerdog_client: MagicMock,
) -> None:
    """Devices without getDeviceInfo fall back to the host as identifier."""
    mock_powerdog_client.get_powerdog_info.side_effect = PowerDogError("unsupported")
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.unique_id == "192.0.2.10"
    device = dr.async_get(hass).async_get_device(identifiers={(DOMAIN, "192.0.2.10")})
    assert device is not None


async def test_two_powerdogs_coexist(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """Two devices with the same device keys don't collide."""
    second = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "192.0.2.11", "password": "secret", "port": 20000},
        unique_id="TEST-0002",
    )
    for entry in (mock_config_entry, second):
        entry.add_to_hass(hass)
        assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    registry = er.async_get(hass)
    first_entities = er.async_entries_for_config_entry(registry, mock_config_entry.entry_id)
    second_entities = er.async_entries_for_config_entry(registry, second.entry_id)
    assert len(first_entities) == len(second_entities) > 0
    assert len(dr.async_entries_for_config_entry(dr.async_get(hass), second.entry_id)) == 1


async def test_float_scan_interval_option(
    hass: HomeAssistant,
    mock_powerdog_client: MagicMock,
) -> None:
    """Numeric options of any type are converted to a timedelta."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={"host": "192.0.2.10", "password": "secret", "port": 20000},
        options={"scan_interval": 45.0},
        unique_id="TEST-0001",
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)

    coordinator = hass.data[DOMAIN][entry.entry_id]
    assert coordinator.update_interval == timedelta(seconds=45)
