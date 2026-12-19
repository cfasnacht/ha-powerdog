# PowerDog Integration for Home Assistant

This integration allows you to control and monitor ecodata PowerDog devices using the local PowerAPI (XML-RPC).

## Features

- Automatic discovery of all sensors, counters, and regulations from your PowerDog device
- Display sensor readings with appropriate units
- Control regulations as switches (manual mode) and sliders (value)
- Energy usage sensors (today, last 30 days, year) for counters
- Services to set counter values and reload device definitions

## Installation

### HACS

1. In HACS, add `https://github.com/patrickweh/ha-powerdog` as a custom repository (type: Integration).
2. Install "PowerDog Integration" and restart Home Assistant.

### Manual Installation

1. Copy `custom_components/powerdog` into your Home Assistant `custom_components` directory.
2. Restart Home Assistant.

### Setup

1. Go to **Settings > Devices & Services**.
2. Click **Add Integration** and search for "PowerDog".
3. Enter your PowerDog's IP address and PowerAPI password (default is the Unlock Key).

## Configuration

| Parameter | Description | Default |
|-----------|-------------|---------|
| host | The IP address of your PowerDog device | Required |
| password | The PowerAPI password (usually the Unlock Key) | Required |
| port | The port of the PowerAPI service | 20000 |

The update interval (default 30 seconds, minimum 5) can be changed afterwards via **Configure** on the integration.

## Entity Types

### Sensors

- Regular sensors for all sensor devices (temperature, pressure, power, etc.)
- Counter sensors with appropriate units and device classes
- Non-settable regulations as read-only sensors
- Usage sensors for counters (Today, 30 Days, Year). Today and Year can be used in the Energy dashboard.

### Switches

- Manual mode of settable regulations (`onoff` for ManualValue, `manual` for ManualSwitch / ManualAutoSwitch)

### Numbers

- Slider for the value of settable regulations, using the device's min/max

## Services

### `powerdog.set_counter_value`

Sets a value and meter reading for a counter device.

| Parameter | Description | Required |
|-----------|-------------|----------|
| entity_id | The entity ID of the counter sensor | Yes |
| value | The value to set | Yes |
| meter_reading | The meter reading value (should be increasing) | Yes |

```yaml
service: powerdog.set_counter_value
data:
  entity_id: sensor.quantum
  value: "150.5"
  meter_reading: "10002"
```

### `powerdog.reload_devices`

Reloads device definitions from the PowerDog and creates entities for newly added devices. Optionally pass an `entity_id` to reload only that PowerDog.

### `powerdog.set_auto_mode`

Hands a regulation switch back to automatic mode. Only available for regulations with a `manual` parameter (ManualSwitch / ManualAutoSwitch).

```yaml
service: powerdog.set_auto_mode
target:
  entity_id: switch.pumpe_q_h_h_a
```

## Troubleshooting

If you encounter issues with the integration:

1. Check that your PowerDog device is accessible on the network
2. Verify that the PowerAPI service is enabled on your PowerDog (available since version 1.60)
3. Confirm that you're using the correct password (default is the Unlock Key)
4. Check the Home Assistant logs for error messages

The PowerAPI uses unencrypted HTTP, so keep the PowerDog on a trusted network.

## Credits

This integration is based on the PowerAPI specifications from ecodata GmbH.
