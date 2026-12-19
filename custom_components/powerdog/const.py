"""Constants for the PowerDog integration."""
from datetime import timedelta

DOMAIN = "powerdog"
DEFAULT_SCAN_INTERVAL = timedelta(seconds=10)
DEFAULT_PORT = 20000
MIN_SCAN_INTERVAL = 1
LEGACY_UNIQUE_ID_PREFIX = "powerdog_"
