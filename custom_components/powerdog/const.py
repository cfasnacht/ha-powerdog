"""Constants for the PowerDog integration."""
from datetime import timedelta

DOMAIN = "powerdog"
DEFAULT_SCAN_INTERVAL = timedelta(seconds=30)
DEFAULT_PORT = 20000
MIN_SCAN_INTERVAL = 5
LEGACY_UNIQUE_ID_PREFIX = "powerdog_"
