"""Constants of Car Planner for EOS."""

from datetime import timedelta

DOMAIN = "eos_car_planner"  # with the folder, entity ids, card type and storage: from the first name, never change
NAME = "Car Planner for EOS"
OLD_NAME = "EOS Car Planner"  # until 0.7.0
VERSION = "0.10.0"  # keep equal to manifest.json; also used to refresh the card in browsers

CONF_DEFAULT_LEVEL_ENTITY = "default_level_entity"
CONF_CAR_LIMIT_ENTITY = "car_limit_entity"
CONF_MAX_LEVEL_ENTITY = "max_level_entity"
CONF_HAND_LIMIT = "hand_limit"  # a limit only the user can change, in the car's app; None = there is none
CONF_WARN = "warn"
CONF_AUTO_RAISE = "auto_raise"
CONF_COUNTRY = "country"
CONF_REGION = "region"
CONF_INITIALIZED = "initialized"

# Where the plan goes. "sensors": only the sensors (the EOS package reads them; nothing is written anywhere).
CONF_OUTPUT = "output"
OUTPUT_SENSORS = "sensors"
OUTPUT_EOS = "eos"
OUTPUT_EZ = "energiezentrale"
OUTPUTS = [OUTPUT_SENSORS, OUTPUT_EOS, OUTPUT_EZ]
CONF_EOS_URL = "eos_url"
CONF_EOS_CAR = "eos_car"
CONF_MIN_LEVEL = "min_level"
CONF_FALLBACK_TIME = "fallback_time"
CONF_ARRIVAL_TIME = "arrival_time"
CONF_HOME_ENTITY = "home_entity"
CONF_PLUGGED_ENTITY = "plugged_entity"
CONF_EZ_SCHEDULE = "ez_schedule_entity"
CONF_EZ_DEPARTURE = "ez_departure_entity"
CONF_EZ_LEVEL = "ez_level_entity"
EZ_DOMAIN = "eos_energiezentrale"
# their unique ids end with these keys
EZ_KEYS = {CONF_EZ_SCHEDULE: "schedule", CONF_EZ_DEPARTURE: "departure", CONF_EZ_LEVEL: "target_soc"}

DEFAULT_MIN_LEVEL = 30.0
CONF_LEVEL_PRESETS = "level_presets"
CONF_LENGTH_PRESETS = "length_presets"
DEFAULT_LEVEL_PRESETS = "60, 70, 80"
DEFAULT_LENGTH_PRESETS = "2h, 4h, 1d"
# Trips from calendars: the calendars to read and the word that marks an event as a trip ("Car: 80 %").
CONF_CALENDARS = "calendars"
CONF_CALENDAR_MARKER = "calendar_marker"
DEFAULT_CALENDAR_MARKER = "Car"
CALENDAR_BEHIND = timedelta(days=7)  # read this far back (for the card) ...
CALENDAR_AHEAD = timedelta(days=60)  # ... and this far ahead
CALENDAR_EVERY_MIN = 5  # read every 5 minutes; every minute while a calendar fails or was never read
CALENDAR_ISSUE_AFTER = timedelta(minutes=30)  # a calendar failing this long gets a repair issue
ISSUE_CALENDAR = "calendar_unreachable"
DEFAULT_FALLBACK_TIME = "07:00:00"
DEFAULT_ARRIVAL_TIME = "18:00:00"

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
SIGNAL_CHANGED = f"{DOMAIN}_changed"  # the trips or limits changed; the cards listen, also over a reload

STORAGE_KEY = "eos_car_planner.trips"
STORAGE_VERSION = 1

CARD_FILE = "eos-car-planner-card.js"
CARD_URL = f"/{DOMAIN}/{CARD_FILE}"
