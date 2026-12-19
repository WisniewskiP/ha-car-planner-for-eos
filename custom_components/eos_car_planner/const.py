"""Constants of the EOS Car Planner."""

from datetime import timedelta

DOMAIN = "eos_car_planner"
VERSION = "0.4.0"  # keep equal to manifest.json; also used to refresh the card in browsers

CONF_DEFAULT_LEVEL_ENTITY = "default_level_entity"
CONF_CAR_LIMIT_ENTITY = "car_limit_entity"
CONF_MAX_LEVEL_ENTITY = "max_level_entity"
CONF_WARN = "warn"
CONF_AUTO_RAISE = "auto_raise"
CONF_COUNTRY = "country"
CONF_REGION = "region"
CONF_INITIALIZED = "initialized"

FALLBACK_LEVEL = 80.0

# Trips departing within this window count for the needed charge level. The EOS package uses the same
# 36 h ("raise the minimum charge level"), so change both together.
WINDOW = timedelta(hours=36)
# A known stop at home shorter than this is not relied on for charging (0 -> 80 % takes ~6 h at 11 kW).
MIN_HOME_TIME = timedelta(hours=8)
# How far ahead the sensors look for the next trip, and the charge-limit warning for demanding ones.
LOOKAHEAD = timedelta(days=400)
WARN_AHEAD = timedelta(days=14)
MAX_LIST_DAYS = 400

STATUS_OK = "ok"
STATUS_TRIPS_LOST = "trips_lost"

STORAGE_KEY = "eos_car_planner.trips"
STORAGE_VERSION = 1

CARD_FILE = "eos-car-planner-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
