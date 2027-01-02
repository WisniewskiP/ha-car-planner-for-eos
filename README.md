# Car Planner for EOS

**When must my car be ready, and how far must it be charged?**

Plan car trips on a Home Assistant dashboard, or mark them in your calendar. The planner tells [Akkudoktor EOS](https://github.com/Akkudoktor-EOS/EOS) by when to charge the car, and how far. If a trip needs more than the car's charge limit, it can raise the limit for that trip and set it back afterwards.

| The card | A trip that needs more than the limit | Dark, German |
|---|---|---|
| ![The card with four trips](images/card.png) | ![The trip dialog](images/trip-dialog.png) | ![The card in German, dark](images/card-dark-de.png) |

The trips in the pictures are made up.

> **Created by AI:** the code, tests and documentation were written by an AI (Claude, by Anthropic) under human direction. Check it yourself before you rely on it for a car you need in the morning.
>
> **Not an official project:** this is an independent community project, not made, reviewed or supported by the makers of Akkudoktor EOS or by Home Assistant.
>
> **Early version,** used in one home with one car:
> - **Through Home Assistant sensors** (the default): in use since December 2026, with EOS 0.4 and since January 2027 with EOS 0.5.
> - **EOS directly, and EOS Energiezentrale:** only tested (EOS directly with EOS 0.5.2), never used for real charging.
> - **Raising the charge limit:** tested with a simulated car. A real Škoda showed the raised limit in Home Assistant, but still stopped at the limit set in its app for the home location, which Home Assistant cannot change. Try it with your car first. For such cars there is the setting "Limit set in the car's app".

## Contents

- [What you can do](#what-you-can-do)
- [Set-up](#set-up)
- [Trips from calendars](#trips-from-calendars)
- [Settings](#settings)
- [Public holidays](#public-holidays)
- [Raising the charge limit](#raising-the-charge-limit)
- [Where the plan goes](#where-the-plan-goes), and [what EOS needs](#what-eos-needs)
- [Which level and departure count](#which-level-and-departure-count)
- [Entities](#entities)
- [Limits](#limits)

## What you can do

| | Single trip | Whole series | This and all following | One trip of a series |
|---|---|---|---|---|
| Create | ✔ | ✔ every day, Mon–Fri, or chosen weekdays; optional last day | | |
| Edit | ✔ | ✔ | ✔ | ✔ marked "changed" |
| Cancel | ✔ removed | ✔ removed | ✔ | ✔ stays in the list as "cancelled", can be restored |

- **Trip:** name, departure, expected return (optional), charge level at departure (empty = default), and, if it needs more than the charge limit, whether to raise the limit for it.
- **After the departure:** a trip can still be edited, e.g. to enter a later return. Its departure stays, or moves to a time that is still ahead.
- **Quick choices:** buttons for the charge level (e.g. 60 %, 70 %, 80 %) and for the trip length (e.g. 2 h, 4 h, 1 day). A length button sets the return to the departure plus that time, in wall-clock time. Both lists are set in the settings.
- **Public holidays:** a series can skip them, see below.
- **List:** next 7 days, next 30 days, or your own number of days or date range. The browser remembers the filter.
- **Goal box:** the goal for the next trip: charge level, departure, and which trip it comes from. It can show what EOS reads instead, see the card options.
- **Languages:** German and English, following the user's profile.
- **Calendars:** trips can also come from your calendars, see [Trips from calendars](#trips-from-calendars). The other way round, Home Assistant's own Calendar page shows all planned trips, read-only.

After "this and all following", the series is two series: the part before and the part after.

## Set-up

Needs Home Assistant 2026.12 or later.

1. Install the files, one of the two ways:
   - **Marketplace** (built into Home Assistant, it replaces HACS): Settings → Marketplace → *Add from link* → `https://github.com/WisniewskiP/ha-car-planner-for-eos`, type *Integration*, then install **Car Planner for EOS**. Adding from a link needs the Marketplace's GitHub connection.
   - **By hand:** copy `custom_components/eos_car_planner` to `/config/custom_components/`.

   Then restart Home Assistant.
2. Settings → Devices & services → Add integration → **Car Planner for EOS**.
3. Add the card **Car Planner for EOS** to a dashboard (`type: custom:eos-car-planner-card`). The integration loads it by itself; no resource is needed. `dashboard/car-trips.json` is a ready-made dashboard.
4. Tell EOS: see [Where the plan goes](#where-the-plan-goes). **Without this step EOS knows nothing about the trips.**

**Updating:** install the update in the Marketplace (or replace the files by hand), then restart Home Assistant. Your trips and settings stay. If you use the package `eos/car_to_eos.yaml`, compare your copy with the new one: the Marketplace does not update it.

If a phone shows "Configuration error" instead of the card after an installation or update, close the Home Assistant app completely and open it again.

You can change all settings later with *Configure*. That keeps the trips.

## Trips from calendars

You can plan trips in a calendar you already use, e.g. the family calendar on your phone. The planner reads any calendar that Home Assistant shows (CalDAV, Google, Local Calendar …); it needs no account of its own.

**Set it up**

1. Add your calendar to Home Assistant, if it isn't there yet.
2. In the planner's settings, choose one or more calendars under **Calendars with trips**.
3. Enter a **Marker word** of your choice. There is no default. The examples here use `Car`.

**Mark an event as a trip**

Write the marker word and a colon at the start of a line in the event's **description**, for example:

- Title: Visit grandma
- Time: Saturday, 09:00 to 18:00
- Description: `Car: 90 % +`

The car is then to be charged to 90 % by Saturday 09:00, is expected back at 18:00, and the charge limit is raised for this trip.

| Line in the description | Trip |
|---|---|
| `Car:` | with the default charge level |
| `Car: 80 %`, `car:80`, `CAR: 80` | with 80 % |
| `Car: 90 % +`, `car:90+` | with 90 %, and the charge limit is raised for it, like the checkbox in the trip dialog |
| `Car: +` | default level, limit raised |
| `Car: lots` | a trip anyway, with the default level and a warning in the card: when unsure, charge |

- Events without such a line are ignored. The title is not checked, and the word in the middle of a sentence doesn't count. Upper or lower case and spaces don't matter.
- The event's start is the departure, its end the return.
- An all-day event departs at 07:00 on its first day and is back at 18:00 on its last day. "EOS directly" uses the fallback departure and usual return from its settings instead, "EOS Energiezentrale" the fallback departure.
- Every date of a repeating event is a trip of its own. Public holidays don't skip them.

**What happens then**

- Calendar trips count exactly like trips entered in the card. The card shows them with the calendar's name.
- **The calendar stays in charge:** change or delete the event there, and the trip follows. The card can't edit these trips, and the planner never writes to your calendars.
- The planner reads every 5 minutes, from 7 days back to 60 days ahead. The calendar integration itself may take longer to fetch a new event (CalDAV: about 15 minutes).
- **If a calendar can't be read,** its last known trips still count, also after a restart. The card shows a warning, and after 30 minutes there is a message under Settings → Repairs. The planner tries again every minute.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| Default charge level | – | Entity (number or sensor, in %) used for trips without their own charge level. Empty: 80 %. |
| Car's charge limit | – | The number entity that sets how far the car charges, from your car's integration. Needed to raise the limit for a trip. **Empty: the planner never changes anything.** |
| Planner's maximum charge level | – | The number entity with the highest level your energy planner (EOS) uses for the car, if there is one. The lower of the two limits counts, so both are raised and set back together. |
| Limit set in the car's app | – | For cars whose limit Home Assistant cannot change, for example a limit per location. Enter the value set in the app, e.g. 80: the card then marks every trip that needs more in orange, with the level to set in the app. The planner cannot see or change this limit, so the mark stays until departure. It only reminds you; the other limits work as before. Empty: no marks. |
| Show a warning when a trip needs more than the limit | on | Off: the list only says neutrally what is needed and what the limit is. The checkbox in the trip is there either way. **Off, and not raising automatically, means such a trip starts with too little charge and nobody warns you.** Failures are always shown. |
| Raise the limit automatically | off | For every trip that needs more, without ticking it in the trip. Needs the car's charge limit. |
| Country, then region, for public holidays | Home Assistant's country; region not chosen | Whose holidays a series can skip. Until you choose a region, only nationwide holidays are known. |
| Charge level buttons | 60, 70, 80 | Quick choices for a trip's charge level in the dialog, in %, separated by commas; at most 8. Empty: no buttons. |
| Trip length buttons | 2h, 4h, 1d | Quick choices for a trip's length, with `m`, `h` or `d`, separated by commas; at most 8, each at most 60 days. They set the return. Empty: no buttons. |
| Calendars with trips | – | Home Assistant calendars to read trips from, one or more: see [Trips from calendars](#trips-from-calendars). Empty: none. |
| Marker word | – | The word that marks a calendar event as a trip, e.g. `Car`. You choose it; required when calendars are chosen. |
| Send the plan to | Home Assistant sensors | Where the plan goes: see [Where the plan goes](#where-the-plan-goes). The two other choices ask further settings in a step of their own. |

Card options, all optional:

| Option | Default | Meaning |
|---|---|---|
| `title` | Car trips | |
| `departure_entity`, `level_entity` | the planner's own sensors | What the box at the top shows. With the package of [What EOS needs](#what-eos-needs), use `sensor.car_for_eos_next_departure` and `sensor.car_for_eos_min_soc_percentage`: the box then shows what EOS really reads, also the minimum level and the fallback. |
| `soc_entity` | none | The car's charge level now, from your car's integration. |

## Public holidays

Tick **Skip on public holidays** in a repeating trip, for example the office day. It is off by default. Single trips are never skipped.

- A skipped day stays in the list with the holiday's name. It doesn't count for the next departure, the charge level or the charge limit, and it isn't in the calendar.
- **Drive anyway** on a skipped day makes it a trip again, for that one day. **Skip again** undoes it.
- **A day you changed yourself is never skipped,** also if you changed it before you ticked the box, or saved it without a difference. To leave it out, cancel it.
- The day of the departure counts, not the days until the return.
- After a change of country or region, all days are worked out again. Your own choices for single days stay.
- **If the holidays cannot be found** (no country, or an unknown region), nothing is skipped, so the car is charged.
- The days come from the [holidays](https://github.com/vacanza/holidays) library, which Home Assistant's own Holiday and Workday integrations use too. Only public holidays count, not school holidays, bridge days, 24 or 31 December.

## Raising the charge limit

If a trip needs more than the limit, its dialog shows the checkbox **Raise the charge limit for this trip**. It works for a single trip, one trip of a series, or the whole series. With the option "Raise the limit automatically", every such trip counts as ticked. Nothing else changes the limits.

- **When:** 36 h before departure, but **not before the trip ahead of it has left**. The list shows the time.
  - Example: 80 % every Monday, 90 % this Tuesday, both at 07:00. The limit goes up on Monday at 07:00 and back on Tuesday at 07:00. Monday's trip is charged as if Tuesday's did not exist, so you can plan Tuesday at the weekend.
  - Exception: if the car is home for less than 8 hours between the two trips, there is no time to charge in between. The limit then goes up before the earlier trip. Without a known return, the time between the two departures counts.
- **Not again:** after "Set back now", or after you changed the limit by hand, the box is unticked for that trip. Tick it again if you want.
- **How far:** to what the trip needs, rounded up to the next value the entity accepts. If its maximum is lower than that, it is raised to the maximum and the card says so. Only limits that are too low are changed.
- **Several trips:** the highest need counts. When that trip has left, the limit goes down to what the next raised trip needs, and finally to the value it had before all of them.
- **Set back:**
  - at the **planned departure**;
  - when the trip is cancelled, needs less, moves to a later day, or the box is unticked; also when a new trip is planned before it;
  - with **Set back now**;
  - when the option or the car's limit is removed from the settings, or the integration is deleted. If the car doesn't accept it when the integration is deleted, nobody tries again: a notification then names the limit and the value to set by hand.
- **Why the planned time, and not "the car has left":** a short errand before the trip looks the same and would set the limit back too early. If you leave late, the car keeps what it has. EOS has also finished charging for this trip by then. To keep charging for a later start, move the trip.
- **Changed by hand:** if you, or the car's app, set another value in the meantime, it stays. The planner leaves this limit alone for the trips it was raised for, and does not set it back.
  - A change made outside Home Assistant is noticed after 2 minutes.
  - Exception: setting the *old* value outside Home Assistant within 15 minutes after raising looks like a car that did not take the value, so it is tried again, up to three times in all. Use "Set back now" instead.
- **Cars that round:** some accept 85 % and make 90 % of it. If the value changes to the next multiple of 5 or 10 within 15 minutes after raising, it counts as the car's version of the planner's value, and the limit is set back as usual.
- **Checked:** the value is read back. Cars often show the new value at once and correct it later, so it counts as taken only after 15 minutes.
- **Failures** are shown in the card, and after 10 minutes also under Settings → Repairs:
  - raising: three attempts, 5 minutes apart, then the button **Try again**;
  - setting back: every 5 minutes until it works;
  - entity unavailable: continues as soon as it is back.
- **Restart:** the previous values are saved before anything is written. After a restart the planner continues, also if the departure passed in the meantime.
- **While the integration is disabled,** nothing is set back. It happens when it is enabled again.

## Where the plan goes

The setting **Send the plan to** has three choices. Only one is active, so a car's charging goal always has one writer. EOS takes **one goal per car** (a level, a deadline, a maximum and the earliest start), and so does Energiezentrale. Two writers on the same car would overwrite each other.

| Choice | What happens | For |
|---|---|---|
| **Home Assistant sensors** (default) | The planner writes nothing. EOS reads the planner's sensors through its own Home Assistant adapter and the package `eos/car_to_eos.yaml`. See [What EOS needs](#what-eos-needs). | EOS with its Home Assistant adapter |
| **EOS directly** | The planner writes the car's four values into EOS itself, over EOS's web API. | EOS without the adapter for the car, e.g. next to Energiezentrale when Energiezentrale does **not** manage the car |
| **EOS Energiezentrale** | The planner sets Energiezentrale's charging goal, and Energiezentrale passes it to EOS. | Energiezentrale manages the car and the wallbox |

**EOS directly**

- Settings: EOS's address (e.g. `http://localhost:8503`), the car's device id in EOS (empty: the only car), the minimum level (30 %), the fallback departure (07:00), the usual return (18:00), and optionally a "car at home" entity (device tracker or person: `home`; binary sensor: `on`) and a "plugged in" entity (binary sensor `on`, or a sensor above 0 like a cable state). Without both, the car may always charge now.
- Every minute the planner reads the car's device in EOS (`GET /v1/config/devices/electric_vehicles/<car>`) and writes only what differs, one key at a time (`PUT …/<car>/<key>`): `min_soc_percentage`, `max_soc_percentage`, `min_soc_deadline_datetime`, `charge_start_datetime`. Then it reads them back. If EOS has a list of allowed host names (`server.trusted_hosts`, EOS 0.5), the name in the planner's EOS address must be in it. It never touches anything else in EOS.
- The values follow the same rules as the package: the departure and level of [Which level and departure count](#which-level-and-departure-count), the minimum, the lowest charge limit as maximum, the charge start from the return, and the fallback. To keep EOS from planning anew every minute, a charge start that is already past, or moves by less than 15 minutes, and a "no trip" deadline beyond EOS's horizon are not rewritten.
- **Before switching:** remove these four keys from EOS's Home Assistant adapter (`adapter/homeassistant/config_entity_ids`), or the adapter writes them back before every run. If Energiezentrale manages the same car, choose "EOS Energiezentrale" instead.
- The values are changed in EOS's running configuration, not in its file. After an EOS restart the file's values come back for at most a minute, until the planner writes again.

**EOS Energiezentrale**

- Settings: Energiezentrale's three entities for its single goal: the select "Departure schedule", the text "One-time departure (ISO timestamp)" and the number "Target SoC". The planner suggests them when Energiezentrale is installed. Plus the fallback departure.
- With a trip, the planner writes the next departure, the needed level (capped at the charge limit) and the schedule "once", in this order. Without a trip: "off". Energiezentrale then sends this goal to EOS itself (and also uses this level for fast charging).
- **This works only while no goal list is saved in Energiezentrale's car panel.** Once a list is saved, these three entities become unavailable. The planner then stops, says so in the delivery sensor and under Repairs, and continues when they are back.
- Energiezentrale only sends a goal to EOS while it controls the wallbox and knows the car's charge level.

**Both modes**

- **Another writer:** if something else changes a value the planner delivered, the planner writes it again without a message. The third time within an hour it pauses: the delivery sensor says `conflict`, and the card and Settings → Repairs show which value was changed to what, and when. It then tries once every hour. The warning goes when a try has lasted for an hour. Remove the other writer; a reload tries again at once.
  - An EOS restart brings back the values of its file. That does not count as another writer: EOS says when it was started. An EOS that doesn't say so may cause a pause after three restarts within an hour.
- **Failures** (EOS unreachable, a value refused) are retried every minute and reported under Repairs after 15 minutes. They never count as another writer.
- **Fallback:** when the trips are lost, the goal is the fallback departure every day with the default level, as in the package. See [Lost trips](#lost-trips).
- **Not covered:** if Home Assistant or the integration stops, nothing is written, and EOS keeps the last goal. The package's fallback (`binary_sensor.car_for_eos_car_planner_ok`) only exists in the sensors mode.

## What EOS needs

This section is for the default choice, **Home Assistant sensors**. For the other two see [Where the plan goes](#where-the-plan-goes).

**A default EOS installation does not use the planner.** EOS only reads values from Home Assistant if you configure that, and it needs a car device. You set up everything below yourself; no EOS default contains these entity names.

The planner itself works without EOS: its sensors (see [Entities](#entities)) can feed any other optimiser.

Written for the EOS Home Assistant add-on 0.4 and 0.5, and Home Assistant 2026.12.

**1. In the EOS configuration** (`EOS.config.json`, or `PUT /v1/config`). `<car>` is any device id you choose.

| Key | Value |
|---|---|
| `devices/max_electric_vehicles` | `1` |
| `devices/electric_vehicles/<car>` | the car: capacity, charge power, charge rates, minimum and maximum level |
| `adapter/provider` | `["HomeAssistant"]` |
| `adapter/homeassistant/config_entity_ids` | `devices/electric_vehicles/<car>/min_soc_deadline_datetime` → `sensor.car_for_eos_next_departure`<br>`…/min_soc_percentage` → `sensor.car_for_eos_min_soc_percentage`<br>`…/max_soc_percentage` → `sensor.car_for_eos_max_soc_percentage`<br>`…/charge_start_datetime` → `sensor.car_for_eos_charge_start` |
| `adapter/homeassistant/device_measurement_entity_ids` | `<car>-soc-factor` → `sensor.car_for_eos_soc_factor` |
| `ems/mode` | `OPTIMIZATION`, so that EOS plans regularly, e.g. every 15 min |

Everything else in EOS (forecasts, prices, battery, household load) is independent of the planner.

**2. In Home Assistant**

- **Copy the package `eos/car_to_eos.yaml`** to `/config/packages/`. It turns the planner's sensors into the `sensor.car_for_eos_*` values above: the deadline, the level within 36 h, the caps and the fallback. It brings its own helpers (default, minimum and maximum level, fallback departure, usual arrival). `configuration.yaml` must load packages:

  ```yaml
  homeassistant:
    packages: !include_dir_named packages
  ```
- **Replace four entities in it** by those of your car and wallbox: charge level (`sensor.my_car_battery_level`), charge limit (`number.my_car_charge_limit`), location (`device_tracker.my_car`) and cable (`binary_sensor.my_car_plugged_in`). The top of the file explains each, also what to do without one.
- Restart, and check that `binary_sensor.car_for_eos_car_planner_ok` is on.
- In the planner's settings, choose `input_number.car_for_eos_departure_soc` as the default charge level and `input_number.car_for_eos_max_soc` as the planner's maximum.

**3. Starting and stopping the wallbox is not included.** EOS only plans. It writes its decision for the car to `sensor.eos_<car>`, and something else has to start and stop the wallbox accordingly, e.g. your own automation.

The whole way:

```
trips → sensor.eos_car_planner_* → eos/car_to_eos.yaml → sensor.car_for_eos_* → EOS
```

## Which level and departure count

**Two trips close together.** EOS takes one deadline per car. The deadline is always the next departure. The charge level is the highest one of:

1. the next trip,
2. every other trip that departs within 36 hours,
3. trips that depart before the car has been home for 8 hours after the last of those, if its return is known.

Example: 40 % for a trip today and 80 % for one tomorrow means 80 % before today's trip. This can use a little more grid power than needed, but the demanding trip is not missed.

A later trip counts only up to the normal charge limit until the limit is raised for it. So 90 % on Tuesday does not change Monday's 80 %.

**Other rules**

- More than 36 h before the next trip, EOS only keeps the minimum level (`input_number.car_for_eos_min_soc`). A trip never lowers that minimum.
- The level is capped at the car's limit and `input_number.car_for_eos_max_soc`. If a trip needs more, see [Raising the charge limit](#raising-the-charge-limit).
- While the car is away, EOS may plan charging from the expected return of the trip under way. Without one: from `input_datetime.car_for_eos_expected_arrival`.

<a id="lost-trips"></a>**Lost trips.** If the file with the trips is gone or unreadable at a start, the planner reports it in the card and under Repairs, and the fallback below is used. That lasts, also over restarts, until you press **My trips are complete** in the card, because one trip entered again doesn't mean that all are there. Until then, trips that are known (entered again, or from calendars) count too if they leave earlier or need more than the fallback.

**Fallback.** When the planner is missing, stopped, or has lost its file, EOS gets a departure **every day** at `input_datetime.car_for_eos_departure_time`, with the default level. That charges too often rather than too little. `binary_sensor.car_for_eos_car_planner_ok` is then off, and a notification appears after 10 minutes. "No trips planned" is not a fault: EOS then keeps the minimum level.

## Entities

| Entity | Value |
|---|---|
| `sensor.eos_car_planner_next_departure` | Next departure; `unknown` = no trip. Attribute `status`: `ok` or `trips_lost`. With calendars chosen, attribute `calendars`: each one `ok`, `failing` (its last known trips are used) or `not_read`. |
| `sensor.eos_car_planner_needed_charge_level` | Level to reach by then (see below), with the trip that decides it. |
| `sensor.eos_car_planner_expected_return` | Return of the trip under way, otherwise of the next one. |
| `binary_sensor.eos_car_planner_charge_limit_too_low` | On when a trip of the next 14 days needs more than the limit and nothing raises it. Always off when the warning is turned off. |
| `calendar.eos_car_planner_trips` | All trips. |
| `sensor.eos_car_planner_delivery` | Only with "EOS directly" or "EOS Energiezentrale": `ok`, `waiting`, `failed`, `conflict` (paused for an hour: something else changes the goal) or `goal_list` (stopped: Energiezentrale uses a goal list). Attributes: the goal sent, whether it is the fallback, the last success, and with a conflict what was changed (`overwritten`) and the next try (`retry_at`). |

## Good to know

- Deleting the integration keeps the trips; they are back when you add it again.
- Times are wall-clock times of the house: a 07:00 trip stays at 07:00 when the clocks change.
- The trips are in `/config/.storage/eos_car_planner.trips`, saved with every change and part of Home Assistant backups.
- A changed occurrence keeps only what was changed; everything else still follows the series. If the series moves to another weekday, changes and cancellations of the old days are dropped.

## Limits

- One car. No monthly or every-second-week repeats. A trip lasts at most 60 days.
- A distance is not converted to a charge level.
- If the car leaves late, EOS already plans for the following trip from the planned departure time on.
- The planner only looks at whether the car is home or plugged in with "EOS directly", and only if you choose those entities. Otherwise EOS's package or Energiezentrale decides that.
- EOS and Energiezentrale take one charging goal per car; the planner hands on only the next departure (see [Which level and departure count](#which-level-and-departure-count)).

## Similar projects

As of December 2026:

| Project | What it does | Difference |
|---|---|---|
| [EOS Energiezentrale](https://github.com/Akkudoktor-EOS/EOS-Energiezentrale) | EOS's official Home Assistant integration: set-up, battery, wallbox, charging goals | Covers much more than the car, but has no exceptions for single dates and doesn't raise the car's limit. The planner can feed it. |
| [Home-Assistant-EV-Scheduler](https://github.com/BarBaar44/Home-Assistant-EV-Scheduler) | Trips from a card or by inviting the car to a meeting; raises the car's limit | For evcc or a plan sensor. Needs a mailbox. |
| [charge-ahead](https://github.com/FariSoftware/charge-ahead) | Trips from any Home Assistant calendar | Not made for EOS. |
| [ha-ev-trip-planner](https://github.com/informatico-madrid/ha-ev-trip-planner) | One-off and repeating trips | For EMHASS. |

## Development

The tests run in a Linux container:

```
docker build -f Dockerfile.test -t eos-car-planner-test .
sh run-tests.sh
```

- `tools/card_demo.html` shows the card in a browser with made-up trips, without Home Assistant (`?lang=de`, `?dark=1`, `?form=1`, `?hand=1`, `?lost=1`, `?conflict=1`).
- `py tools/check_card.py` checks the card in Microsoft Edge; `py tools/screenshots.py` makes the pictures above.
- `py tools/fake_eos.py` is a fake EOS with one car, for trying "EOS directly".

## Licence

Apache License 2.0, see `LICENSE`. Copyright 2026 WisniewskiP.
