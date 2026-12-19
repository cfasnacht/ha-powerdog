"""Test the PowerDog config flow."""
from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.powerdog.client import PowerDogError
from custom_components.powerdog.const import DOMAIN


async def test_user_flow_creates_entry(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """A successful user-driven config flow stores the connection details."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "PowerDog 192.0.2.10"
    assert result["data"] == {
        "host": "192.0.2.10",
        "password": "secret",
        "port": 20000,
    }


async def test_user_flow_handles_connection_error(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """When the device is unreachable the form re-renders with an error."""
    mock_powerdog_client.get_linear_devices.side_effect = OSError("unreachable")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "10.0.0.1", "password": "wrong", "port": 20000},
    )

    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_sets_serial_as_unique_id(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """The device serial number identifies the config entry."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "TEST-0001"


async def test_user_flow_falls_back_to_host_without_device_info(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """Devices without getDeviceInfo are identified by host."""
    mock_powerdog_client.get_powerdog_info.side_effect = PowerDogError("unsupported")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "192.0.2.10"


async def test_user_flow_aborts_for_same_device(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_powerdog_client: MagicMock,
) -> None:
    """The same PowerDog (by serial) can't be added twice, even via another host."""
    mock_config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "powerdog.local", "password": "secret", "port": 20000},
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_user_flow_aborts_for_same_host(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """The same host can't be added twice."""
    MockConfigEntry(
        domain=DOMAIN,
        data={"host": "192.0.2.10", "password": "secret", "port": 20000},
        unique_id="OTHER",
    ).add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    assert result["type"] == FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    mock_powerdog_client.get_linear_devices.assert_not_called()


async def test_user_flow_handles_api_error(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """API errors (e.g. wrong password) show cannot_connect."""
    mock_powerdog_client.get_linear_devices.side_effect = PowerDogError("ErrorCode=1")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "wrong", "port": 20000},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_handles_unexpected_error(
    hass: HomeAssistant, mock_powerdog_client: MagicMock
) -> None:
    """Unexpected errors show a generic error instead of crashing the flow."""
    mock_powerdog_client.get_linear_devices.side_effect = ValueError("boom")

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        user_input={"host": "192.0.2.10", "password": "secret", "port": 20000},
    )
    assert result["type"] == FlowResultType.FORM
    assert result["errors"] == {"base": "unknown"}


async def test_options_flow_sets_scan_interval(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """The update interval can be changed and the entry reloads with it."""
    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    assert result["type"] == FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], user_input={"scan_interval": 60}
    )
    await hass.async_block_till_done()

    assert result["type"] == FlowResultType.CREATE_ENTRY
    coordinator = hass.data[DOMAIN][init_integration.entry_id]
    assert coordinator.update_interval == timedelta(seconds=60)


async def test_options_flow_rejects_too_short_interval(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Intervals below the minimum would hammer the device and are rejected."""
    result = await hass.config_entries.options.async_init(init_integration.entry_id)
    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], user_input={"scan_interval": 0}
        )
