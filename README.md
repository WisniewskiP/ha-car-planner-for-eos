# Trip Planner for Home Assistant and EOS

> **Created by AI:** this integration, including its code, tests and documentation, was written by an AI (Claude, by Anthropic) under human direction. Please check it yourself before you rely on it for a car you need in the morning.

**When must my car be ready, and how far must it be charged?**

Plan car trips on a dashboard: single ones and repeating ones. The trips tell [Akkudoktor EOS](https://github.com/Akkudoktor-EOS/EOS) by when to charge the car, and how far. If a trip needs more than the charge limit, the planner can raise the limit for that trip and set it back afterwards.

> Status: version 0.2.0, not published. Tested with automated tests and in a development Home Assistant with a **dummy** car. Changing a real car's charge limit has not been tested.

## What you can do

| | Single trip | Whole series | This and all following | One trip of a series |
|---|---|---|---|---|
| Create | ✔ | ✔ every day, Mon–Fri, or chosen weekdays; optional last day | | |
| Edit | ✔ | ✔ | ✔ | ✔ marked "changed" |
| Cancel | ✔ removed | ✔ removed | ✔ | ✔ stays in the list as "cancelled", can be restored |

- **Trip:** name, departure, expected return (optional), charge level at departure (empty = default).
- **List:** next 7 days, next 30 days, or your own number of days or date range. The browser remembers the filter.
- **EOS box:** what EOS is aiming for now: charge level, departure, and which trip it comes from.
- **Languages:** German and English, following the user's profile.
- Home Assistant's own Calendar page shows the trips too, read-only. Edit them in the card.

After "this and all following", the series is two series: the part before and the part after.

## Set-up

1. Copy `custom_components/trip_planner` to `/config/custom_components/` and restart.
2. Settings → Devices & services → Add integration → **Trip Planner**.
3. Add the card **Trip planner** to a dashboard (`type: custom:trip-planner-card`). The integration loads it by itself; no resource is needed. `dashboard/car-trips.json` is a ready-made dashboard.

The set-up and *Configure* (later) show the same settings. Changing them keeps the trips.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| Default charge level | – | Entity (number or sensor, in %) used for trips without their own charge level. Empty: 80 %. |
| Car's charge limit | – | The number entity that sets how far the car charges, from your car's integration. Needed for the button "Raise limit" and for raising automatically. **Empty: the planner never changes anything.** |
| Planner's maximum charge level | – | The number entity with the highest level your energy planner (EOS) uses for the car, if there is one. The lower of the two limits counts, so both are raised and set back together. |
| Show a warning when a trip needs more than the limit | on | Off: the list only says neutrally what is needed and what is reachable, without the button. **Off, and not raising automatically, means such a trip starts with too little charge and nobody warns you.** Failures are always shown. |
| Raise the limit automatically | off | Raises the limits by itself, see below. Needs the car's charge limit. |

Card options (all optional): `title`, `departure_entity`, `level_entity` (what EOS reads), `soc_entity` (the car's charge level now).

## Raising the charge limit

A trip needs more than the limit: the card shows a warning with the button **Raise limit**. Nothing else changes the limits, unless you turned on "Raise the limit automatically".

| | Button | Automatic |
|---|---|---|
| Raised | at once, also days ahead | when the next departure is within 36 h, for every trip that counts for it (see "Two trips close together") |
| Not raised | | again for a trip after "Set back now", or after you changed the limit by hand |

- **How far:** to what the trip needs, rounded up to the next value the entity accepts. If its maximum is lower than that, it is raised to the maximum and the card says so. Only limits that are too low are changed.
- **Several trips:** the highest need counts. When that trip has left, the limit goes down to what the next raised trip needs, and finally to the value it had before all of them.
- **Set back:**
  - at the **planned departure**;
  - when the trip is cancelled, needs less, or moves to more than 36 h ahead;
  - with **Set back now**;
  - when the option or the car's limit is removed from the settings, or the integration is deleted.
- **Why the planned time, and not "the car has left":** a short errand before the trip looks the same and would set the limit back too early. If you leave late, the car keeps what it has. EOS has also finished charging for this trip by then. To keep charging for a later start, move the trip.
- **Changed by hand:** if you, or the car's app, set another value in the meantime, it stays. The planner leaves this limit alone for the trips it was raised for, and does not set it back.
  - A change made outside Home Assistant is noticed after 2 minutes.
  - Exception: setting the *old* value outside Home Assistant within 15 minutes after raising looks like a car that did not take the value, so it is tried again, up to three times in all. Use "Set back now" instead.
- **Checked:** the value is read back. Cars often show the new value at once and correct it later, so it counts as taken only after 15 minutes.
- **Failures** are shown in the card, and after 10 minutes also under Settings → Repairs:
  - raising: three attempts, 5 minutes apart, then press the button again;
  - setting back: every 5 minutes until it works;
  - entity unavailable: continues as soon as it is back.
- **Restart:** the previous values are saved before anything is written. After a restart the planner continues, also if the departure passed in the meantime.
- **While the integration is disabled,** nothing is set back. It happens when it is enabled again.

## Entities

| Entity | Value |
|---|---|
| `sensor.trip_planner_next_departure` | Next departure; `unknown` = no trip. Attribute `status`: `ok` or `trips_lost`. |
| `sensor.trip_planner_needed_charge_level` | Level to reach by then (see below), with the trip that decides it. |
| `sensor.trip_planner_expected_return` | Return of the trip under way, otherwise of the next one. |
| `binary_sensor.trip_planner_charge_limit_too_low` | On when a trip of the next 14 days needs more than the limit and nothing raises it. Always off when the warning is turned off. |
| `calendar.trip_planner_trips` | All trips. |

## How it feeds EOS

```
trips → sensor.trip_planner_* → eos/eos_to_eos.yaml → sensor.car_for_eos_* → EOS (configuration unchanged)
```

`eos/eos_to_eos.yaml` replaces the package file of the same name. The entity names and formats EOS reads stay the same.

**Two trips close together.** EOS takes one deadline per car. The deadline is always the next departure. The charge level is the highest one of:

1. the next trip,
2. every other trip that departs within 36 hours,
3. trips that depart before the car has been home for 8 hours after the last of those, if its return is known.

Example: 40 % for a trip today and 80 % for one tomorrow means 80 % before today's trip. This can use a little more grid power than needed, but the demanding trip is not missed.

**Other rules**

- More than 36 h before the next trip, EOS only keeps the minimum level (`input_number.car_for_eos_min_soc`), as before. A trip never lowers that minimum.
- The level is capped at the car's limit and `car_for_eos_max_soc`, as before. If a trip needs more, see [Raising the charge limit](#raising-the-charge-limit).
- While the car is away, EOS may plan charging from the expected return of the trip under way. Without one: from `input_datetime.car_for_eos_expected_arrival`, as before.

**Fallback.** When the planner is missing, stopped, or has lost its file, EOS gets a departure **every day** at `input_datetime.car_for_eos_departure_time` (or the one-off date, if that is earlier), with the default level. That charges too often rather than too little. `binary_sensor.car_for_eos_trip_planner_ok` is then off, and a notification appears after 10 minutes. "No trips planned" is not a fault: EOS then keeps the minimum level.

## Good to know

- Deleting the integration keeps the trips; they are back when you add it again.
- Times are wall-clock times of the house: a 07:00 trip stays at 07:00 when the clocks change.
- The trips are in `/config/.storage/trip_planner.trips`, saved with every change and part of Home Assistant backups.
- A changed occurrence keeps only what was changed; everything else still follows the series. If the series moves to another weekday, changes and cancellations of the old days are dropped.

## Limits

- One car. No monthly or every-second-week repeats. A trip lasts at most 60 days.
- A distance is not converted to a charge level.
- If the car leaves late, EOS already plans for the following trip from the planned departure time on.
- The planner does not check whether the car is plugged in.

## Why not Home Assistant's Local Calendar

Its library (`ical` 14.3.1) was tried first. "Cancel this and following" leaves an already changed later occurrence behind, which would be a departure nobody planned. "Edit the whole series" silently drops single changes. It also removes cancelled occurrences, so they could not be shown or restored. Hence the small store of its own; the ideas (series, occurrence, "this and following", RRULE for the calendar) are the same.

## Development

Home Assistant does not run on Windows, so the tests run in a Linux container (Git Bash):

```
docker build -f Dockerfile.test -t trip-planner-test .
sh run-tests.sh
```

102 tests:
- `tests/test_model.py`: repeats, changed and cancelled occurrences, clock changes, choice of the next departure;
- `tests/test_integration.py`: set-up, card commands, permissions, entities, calendar, restart, lost file;
- `tests/test_limits.py`: raising and setting back with a simulated car: failures, changes by hand, restart, all combinations of the two options;
- `tests/test_eos_package.py`: the values EOS reads, from the real package file, and the fallback.

The card is tested by hand, see `CLAUDE.md`. Installing in production: `INSTALL-PRODUCTION.md`.
