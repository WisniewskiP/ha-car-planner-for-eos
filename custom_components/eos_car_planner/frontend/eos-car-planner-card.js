/* Car Planner for EOS: the card. Served and loaded by the eos_car_planner integration; no dashboard resource needed.
 *
 *   type: custom:eos-car-planner-card
 *   title: Car trips                                          (optional)
 *   departure_entity: sensor.car_for_eos_next_departure       (optional, what EOS reads; default: the planner's own)
 *   level_entity: sensor.car_for_eos_min_soc_percentage       (optional, what EOS reads; default: the planner's own)
 *   soc_entity: sensor.my_car_battery_level                   (optional, the car's charge level now; default: none)
 *
 * All trip times are wall-clock times of the house ("2026-12-16T07:00"). They are formatted as UTC, so the
 * time zone of the phone never shifts them.
 */

const TEXT = {
  en: {
    title: "Car trips",
    add: "Add trip",
    week: "Week", month: "Month", custom: "Custom",
    nextDays: "Next days", from: "From", to: "To", days: "days",
    none: "No trips in this period.",
    loading: "Loading …",
    notRunning: "The car planner is not running. EOS uses its fallback: a departure every day.",
    lost: "The stored trips are missing. EOS uses its fallback (a departure every day) until you confirm that your trips are complete. Enter the missing ones again, or restore a backup.",
    confirmTrips: "My trips are complete",
    conflict: (target, value, found, wanted) => `Something else keeps changing the car's goal in ${target}: ${value} was set to ${found} instead of ${wanted}.`,
    conflictRetry: (time) => `The planner tries again at ${time}.`, conflictTrying: "The planner is trying again now.",
    eosTitle: "EOS is aiming for",
    eosTarget: (level, when) => `${level} % by ${when}`,
    eosFar: (when, level) => `Next trip: ${when}. It is more than 36 h away, so EOS only keeps at least ${level} % for now.`,
    eosNoTrip: (level) => `No trip planned. EOS keeps at least ${level} %.`,
    eosFallback: (level, when) => `Fallback, because the car planner is not working: ${level} % by ${when}`,
    eosMissing: "The EOS values are not available.",
    planTitle: "Goal for the next trip", planMissing: "The planner's values are not available.", planNone: "No trip planned.",
    decisive: (level, name, when) => `The level comes from a later trip: ${name}, ${when}, needs ${level} %.`,
    carNow: (soc) => `Car now: ${soc} %`,
    inTime: (t) => `in ${t}`,
    overLimit: (need, limit, name) => `Needs ${need} %, but charging stops at ${limit} % (${name}).`,
    neutralLimit: (need, reach) => `Needs ${need} %, reachable ${reach} %.`,
    handLimit: (need) => `Set the limit in the car's app to at least ${need} %`,
    handLimitBack: (limit) => `Back to ${limit} % after the trip.`,
    raiseBox: "Raise the charge limit for this trip", raising: "The limit is being raised …", retry: "Try again",
    raiseHint: "Raised at most 36 h before departure, and only after the trip before it has left. Set back at departure.",
    raiseHow: "To raise the limit for it, edit the trip.",
    raiseHowCalendar: (marker) => `To raise the limit for it, add "+" to the "${marker}:" line in the calendar.`,
    fromCalendar: (name) => `📅 ${name}`,
    calendarHint: "From the calendar; change or delete it there.",
    levelUnreadable: (marker) => `The charge level in the "${marker}:" line can't be read; the default level is used.`,
    calendarFailing: (name) => `The calendar ${name} can't be read. Its last known trips are shown and used.`,
    calendarNotRead: (name) => `The calendar ${name} has not been read yet.`,
    raiseOnly: (level) => `The limit can be raised to ${level} % at most.`,
    raisedTo: (level) => `limit raised to ${level} %`,
    raiseLater: (limit, when) => `The limit (${limit} %) will be raised for this trip on ${when}.`,
    raisedTitle: "Charge limit raised", automatically: "automatically",
    raisedFor: (trips) => `For: ${trips}`,
    limitLine: (name, set, previous) => `${name}: ${set} %, back to ${previous} % at departure`,
    settingBack: (name, value) => `${name} is being set back to ${value} % …`,
    byHand: (name) => `${name} was changed by hand and stays as it is.`,
    setBack: "Set back now",
    problem: {
      unavailable: (n) => `${n} is not available right now. It is tried again as soon as it is.`,
      raise: (n, v) => `${n} could not be set to ${v} %. Trying again.`,
      raiseGivenUp: (n, v) => `${n} could not be set to ${v} %. Try again, or set it by hand.`,
      restore: (n, v) => `${n} could not be set back to ${v} %. Trying again every 5 minutes.`,
    },
    defaultLevel: "default",
    back: "back", returnUnknown: "return unknown",
    changed: "changed", cancelled: "cancelled", departed: "departed",
    movedFrom: (d) => `moved from ${d}`,
    daily: "daily", weekdays: "Mon–Fri", weekly: "weekly", until: (d) => `until ${d}`,
    skipped: (d) => `skipped: ${d}`, driving: (d) => `${d}: driving anyway`,
    drive: "Drive anyway", skipAgain: "Skip again",
    skipBox: "Skip on public holidays",
    skipHint: (place) => `Public holidays: ${place}. Days you changed yourself are not skipped.`,
    skipNationwide: (country) => `${country}, nationwide only`,
    skipNoRegion: "No region is chosen in the integration's settings, so only nationwide holidays are skipped.",
    skipNoCountry: "No country is chosen in the integration's settings, so nothing is skipped.",
    edit: "Edit", cancelTrip: "Cancel trip", restore: "Restore", close: "Close", save: "Save", keep: "Keep",
    newTrip: "New trip", editTrip: "Edit trip", editOne: "Edit only this trip",
    editFollowing: "Edit this and all following trips", editSeries: "Edit the whole series",
    which: "This trip repeats. What do you want to change?",
    whichCancel: "This trip repeats. What do you want to cancel?",
    one: (d) => `Only ${d}`, following: "This and all following", all: "The whole series",
    deleteSingle: (name, d) => `Cancel “${name}” on ${d}? It is removed from the list.`,
    name: "Name", namePlaceholder: "e.g. Office", date: "Departure date", firstDay: "First day", time: "Time",
    hasReturn: "Return known", returnDate: "Return date", returnTime: "Return time", daysLater: "Days later",
    length: "Trip length", lengthLabel: (m) => (m % 1440 === 0 ? `${m / 1440} ${m === 1440 ? "day" : "days"}` : m % 60 === 0 ? `${m / 60} h` : `${m} min`),
    level: "Charge level at departure (%)", levelHint: (d) => `Empty = default (${d} %)`,
    repeat: "Repeat", never: "Does not repeat", rDaily: "Every day", rWeekdays: "Weekdays (Mon–Fri)", rWeekly: "Weekly on …",
    endDate: "Last day (empty = no end)",
    seriesHint: "Single trips you changed or cancelled stay as they are, if the series still has that day.",
    errors: {
      name_missing: "Please enter a name.", invalid_time: "Please check date and time.",
      return_before_departure: "The return must be after the departure.", trip_too_long: "The return must be within 60 days.",
      invalid_level: "The charge level must be between 1 and 100 %.", invalid_days: "Please choose at least one weekday.",
      until_before_start: "The last day is before the first day.", no_occurrence: "No day in this period matches the chosen weekdays.",
      cannot_raise: "The limit cannot be raised for this trip.", start_before_split: "The first day must not be before the trip you chose.", not_found: "This trip no longer exists.",
      unauthorized: "You may not change trips.", past: "This departure is in the past.", invalid_range: "Please check the period.",
    },
    failed: (m) => `Not saved: ${m}`,
  },
  de: {
    title: "Autofahrten",
    add: "Neue Fahrt",
    week: "Woche", month: "Monat", custom: "Eigener",
    nextDays: "Nächste Tage", from: "Von", to: "Bis", days: "Tage",
    none: "Keine Fahrten in diesem Zeitraum.",
    loading: "Lädt …",
    notRunning: "Car Planner for EOS läuft nicht. EOS nutzt die Ersatzregel: jeden Tag eine Abfahrt.",
    lost: "Die gespeicherten Fahrten fehlen. EOS nutzt die Ersatzregel (jeden Tag eine Abfahrt), bis du bestätigst, dass deine Fahrten vollständig sind. Fehlende neu eintragen oder Backup einspielen.",
    confirmTrips: "Meine Fahrten sind vollständig",
    conflict: (target, value, found, wanted) => `Etwas anderes ändert immer wieder das Ziel des Autos in ${target}: ${value} wurde auf ${found} statt ${wanted} gesetzt.`,
    conflictRetry: (time) => `Der Planer versucht es um ${time} erneut.`, conflictTrying: "Der Planer versucht es gerade erneut.",
    eosTitle: "EOS lädt auf",
    eosTarget: (level, when) => `${level} % bis ${when}`,
    eosFar: (when, level) => `Nächste Fahrt: ${when}. Sie ist mehr als 36 h entfernt, daher hält EOS vorerst nur mindestens ${level} %.`,
    eosNoTrip: (level) => `Keine Fahrt geplant. EOS hält mindestens ${level} %.`,
    eosFallback: (level, when) => `Ersatzregel, weil Car Planner for EOS nicht funktioniert: ${level} % bis ${when}`,
    eosMissing: "Die EOS-Werte sind nicht verfügbar.",
    planTitle: "Ziel für die nächste Fahrt", planMissing: "Die Werte des Planers sind nicht verfügbar.", planNone: "Keine Fahrt geplant.",
    decisive: (level, name, when) => `Der Ladestand kommt von einer späteren Fahrt: ${name}, ${when}, braucht ${level} %.`,
    carNow: (soc) => `Auto jetzt: ${soc} %`,
    inTime: (t) => `in ${t}`,
    overLimit: (need, limit, name) => `Braucht ${need} %, geladen wird aber nur bis ${limit} % (${name}).`,
    neutralLimit: (need, reach) => `Braucht ${need} %, erreichbar ${reach} %.`,
    handLimit: (need) => `Grenze in der Auto-App auf mindestens ${need} % stellen`,
    handLimitBack: (limit) => `Nach der Fahrt zurück auf ${limit} %.`,
    raiseBox: "Ladegrenze für diese Fahrt anheben", raising: "Die Grenze wird angehoben …", retry: "Erneut versuchen",
    raiseHint: "Frühestens 36 h vor der Abfahrt und erst, wenn die Fahrt davor gestartet ist. Zur Abfahrt wird sie zurückgesetzt.",
    raiseHow: "Zum Anheben die Fahrt bearbeiten.",
    raiseHowCalendar: (marker) => `Zum Anheben im Kalender ein „+“ an die Zeile „${marker}:“ anhängen.`,
    fromCalendar: (name) => `📅 ${name}`,
    calendarHint: "Aus dem Kalender; dort ändern oder löschen.",
    levelUnreadable: (marker) => `Der Ladestand in der Zeile „${marker}:“ ist nicht lesbar; es gilt der Standard-Ladestand.`,
    calendarFailing: (name) => `Der Kalender ${name} ist nicht lesbar. Seine zuletzt bekannten Fahrten werden gezeigt und genutzt.`,
    calendarNotRead: (name) => `Der Kalender ${name} wurde noch nicht gelesen.`,
    raiseOnly: (level) => `Die Grenze lässt sich höchstens auf ${level} % anheben.`,
    raisedTo: (level) => `Grenze auf ${level} % angehoben`,
    raiseLater: (limit, when) => `Die Grenze (${limit} %) wird für diese Fahrt am ${when} angehoben.`,
    raisedTitle: "Ladegrenze angehoben", automatically: "automatisch",
    raisedFor: (trips) => `Für: ${trips}`,
    limitLine: (name, set, previous) => `${name}: ${set} %, zur Abfahrt zurück auf ${previous} %`,
    settingBack: (name, value) => `${name} wird auf ${value} % zurückgesetzt …`,
    byHand: (name) => `${name} wurde von Hand geändert und bleibt so.`,
    setBack: "Jetzt zurücksetzen",
    problem: {
      unavailable: (n) => `${n} ist gerade nicht verfügbar. Sobald das wieder so ist, geht es weiter.`,
      raise: (n, v) => `${n} ließ sich nicht auf ${v} % setzen. Neuer Versuch folgt.`,
      raiseGivenUp: (n, v) => `${n} ließ sich nicht auf ${v} % setzen. Versuche es erneut oder setze sie von Hand.`,
      restore: (n, v) => `${n} ließ sich nicht auf ${v} % zurücksetzen. Neuer Versuch alle 5 Minuten.`,
    },
    defaultLevel: "Standard",
    back: "zurück", returnUnknown: "Rückkehr offen",
    changed: "geändert", cancelled: "abgesagt", departed: "abgefahren",
    movedFrom: (d) => `verschoben von ${d}`,
    daily: "täglich", weekdays: "Mo–Fr", weekly: "wöchentlich", until: (d) => `bis ${d}`,
    skipped: (d) => `fällt aus: ${d}`, driving: (d) => `${d}: fährt trotzdem`,
    drive: "Trotzdem fahren", skipAgain: "Wieder ausfallen lassen",
    skipBox: "An Feiertagen ausfallen lassen",
    skipHint: (place) => `Feiertage: ${place}. Tage, die du selbst geändert hast, fallen nicht aus.`,
    skipNationwide: (country) => `${country}, nur bundesweite`,
    skipNoRegion: "In den Einstellungen der Integration ist keine Region gewählt, daher fallen nur bundesweite Feiertage aus.",
    skipNoCountry: "In den Einstellungen der Integration ist kein Land gewählt, daher fällt nichts aus.",
    edit: "Bearbeiten", cancelTrip: "Fahrt absagen", restore: "Wiederherstellen", close: "Schließen", save: "Speichern", keep: "Behalten",
    newTrip: "Neue Fahrt", editTrip: "Fahrt bearbeiten", editOne: "Nur diese Fahrt bearbeiten",
    editFollowing: "Diese und alle folgenden bearbeiten", editSeries: "Ganze Serie bearbeiten",
    which: "Diese Fahrt wiederholt sich. Was möchtest du ändern?",
    whichCancel: "Diese Fahrt wiederholt sich. Was möchtest du absagen?",
    one: (d) => `Nur ${d}`, following: "Diese und alle folgenden", all: "Die ganze Serie",
    deleteSingle: (name, d) => `„${name}“ am ${d} absagen? Die Fahrt wird aus der Liste entfernt.`,
    name: "Name", namePlaceholder: "z. B. Büro", date: "Abfahrt am", firstDay: "Erster Tag", time: "Uhrzeit",
    hasReturn: "Rückkehr bekannt", returnDate: "Rückkehr am", returnTime: "Rückkehr um", daysLater: "Tage später",
    length: "Dauer der Fahrt", lengthLabel: (m) => (m % 1440 === 0 ? `${m / 1440} ${m === 1440 ? "Tag" : "Tage"}` : m % 60 === 0 ? `${m / 60} h` : `${m} min`),
    level: "Ladestand bei Abfahrt (%)", levelHint: (d) => `Leer = Standard (${d} %)`,
    repeat: "Wiederholung", never: "Keine", rDaily: "Jeden Tag", rWeekdays: "Werktags (Mo–Fr)", rWeekly: "Wöchentlich am …",
    endDate: "Letzter Tag (leer = ohne Ende)",
    seriesHint: "Einzeln geänderte oder abgesagte Fahrten bleiben, wie sie sind, sofern die Serie diesen Tag noch hat.",
    errors: {
      name_missing: "Bitte einen Namen eingeben.", invalid_time: "Bitte Datum und Uhrzeit prüfen.",
      return_before_departure: "Die Rückkehr muss nach der Abfahrt liegen.", trip_too_long: "Die Rückkehr muss innerhalb von 60 Tagen liegen.",
      invalid_level: "Der Ladestand muss zwischen 1 und 100 % liegen.", invalid_days: "Bitte mindestens einen Wochentag wählen.",
      until_before_start: "Der letzte Tag liegt vor dem ersten.", no_occurrence: "Kein Tag im Zeitraum passt zu den gewählten Wochentagen.",
      cannot_raise: "Für diese Fahrt lässt sich die Grenze nicht anheben.", start_before_split: "Der erste Tag darf nicht vor der gewählten Fahrt liegen.", not_found: "Diese Fahrt gibt es nicht mehr.",
      unauthorized: "Du darfst Fahrten nicht ändern.", past: "Diese Abfahrt liegt in der Vergangenheit.", invalid_range: "Bitte den Zeitraum prüfen.",
    },
    failed: (m) => `Nicht gespeichert: ${m}`,
  },
};

const ALL = [0, 1, 2, 3, 4, 5, 6];
const WORKDAYS = [0, 1, 2, 3, 4];
const FILTER_KEY = "eos-car-planner-card.filter";
const DAY_MS = 86400000;

const STYLE = `
  :host { display: block; }
  ha-card { padding: 16px; color: var(--primary-text-color); }
  * { box-sizing: border-box; }
  .head { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
  h2 { flex: 1; margin: 0; font-size: 1.4em; font-weight: 500; }
  h3 { margin: 0 0 12px; font-size: 1.2em; font-weight: 500; }
  button { font: inherit; cursor: pointer; border-radius: 18px; min-height: 36px; padding: 6px 14px;
    border: 1px solid var(--divider-color, #ccc); background: transparent; color: var(--primary-text-color); }
  button:focus-visible, input:focus-visible, select:focus-visible { outline: 2px solid var(--primary-color); outline-offset: 1px; }
  button.main { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.danger { color: var(--error-color, #db4437); border-color: var(--error-color, #db4437); }
  button.on { background: var(--primary-color); border-color: var(--primary-color); color: var(--text-primary-color, #fff); }
  button.icon { border: none; padding: 6px; min-width: 40px; min-height: 40px; color: var(--secondary-text-color); }
  button.icon ha-icon { pointer-events: none; }
  .eos { border-radius: 12px; padding: 12px; margin-bottom: 12px; background: var(--secondary-background-color, #f2f2f2); }
  .eos .label { color: var(--secondary-text-color); font-size: .9em; }
  .eos .target { font-size: 1.25em; font-weight: 500; }
  .note { margin-top: 4px; font-size: .95em; }
  .warn { border-left: 4px solid var(--warning-color, #ffa600); padding: 4px 8px; margin-top: 6px; font-size: .95em;
    background: color-mix(in srgb, var(--warning-color, #ffa600) 12%, transparent); border-radius: 4px; }
  .bad { border-left-color: var(--error-color, #db4437); background: color-mix(in srgb, var(--error-color, #db4437) 12%, transparent); margin-bottom: 12px; }
  .trip > .warn, .trip > .note { flex: 1 0 100%; }
  .hand { flex: 1 0 100%; box-sizing: border-box; display: flex; align-items: center; gap: 10px; margin-top: 8px; padding: 10px 12px;
    border-radius: 8px; background: var(--warning-color, #ffa600); color: #1c1c1c; }
  .hand strong { display: block; font-size: 1.05em; }
  .hand ha-icon { flex: none; }
  .warn button { display: block; margin-top: 6px; }
  .raised { border-radius: 12px; padding: 12px; margin-bottom: 12px; border: 1px solid var(--primary-color); }
  .raised button { margin-top: 8px; }
  .filters { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
  .custom { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; align-items: end; }
  .custom label { flex: 1 1 130px; margin: 0; }
  .day { margin-top: 14px; padding-bottom: 4px; font-weight: 500; color: var(--secondary-text-color); border-bottom: 1px solid var(--divider-color, #ccc); }
  .trip { display: flex; flex-wrap: wrap; gap: 0 12px; padding: 10px 0; border-bottom: 1px solid var(--divider-color, #eee); }
  .trip .time { flex: 0 0 auto; min-width: 3.6em; font-size: 1.15em; font-weight: 500; }
  .trip .body { flex: 1; min-width: 0; }
  .trip .name { font-weight: 500; overflow-wrap: anywhere; }
  .trip .sub { color: var(--secondary-text-color); font-size: .95em; }
  .trip .acts { display: flex; align-items: start; }
  .off .time, .off .name { text-decoration: line-through; }
  .off .time, .off .name, .past .time, .past .name { color: var(--secondary-text-color); }
  .chip { display: inline-block; font-size: .85em; border-radius: 10px; padding: 1px 8px; margin: 2px 4px 0 0;
    border: 1px solid var(--divider-color, #ccc); color: var(--secondary-text-color); }
  .chip.changed { border-color: var(--warning-color, #ffa600); color: var(--primary-text-color); }
  .chip.cancelled { border-color: var(--error-color, #db4437); color: var(--error-color, #db4437); }
  .empty { padding: 20px 0; color: var(--secondary-text-color); text-align: center; }
  dialog { border: none; border-radius: 16px; padding: 20px; width: min(440px, calc(100vw - 24px)); max-height: calc(100dvh - 24px);
    overflow: auto; color: var(--primary-text-color); background: var(--card-background-color, #fff); }
  dialog::backdrop { background: rgba(0, 0, 0, .5); }
  label { display: block; margin-bottom: 12px; font-size: .9em; color: var(--secondary-text-color); }
  label.check { display: flex; align-items: center; gap: 8px; font-size: 1em; color: var(--primary-text-color); }
  label.check input { width: 20px; height: 20px; margin: 0; }
  input, select { display: block; width: 100%; min-height: 42px; margin-top: 4px; padding: 8px; font: inherit; font-size: 16px;
    color: var(--primary-text-color); background: var(--secondary-background-color, #f5f5f5); border: 1px solid var(--divider-color, #ccc); border-radius: 8px; }
  .row { display: flex; gap: 10px; }
  .row label { flex: 1; min-width: 0; }
  .weekdays { display: flex; gap: 4px; margin-bottom: 12px; }
  .weekdays button { flex: 1; padding: 6px 0; min-width: 0; }
  .presets { display: flex; flex-wrap: wrap; gap: 4px; margin: -4px 0 12px; }
  .presets button { flex: 1 0 auto; padding: 6px 10px; }
  .presets-label { display: block; margin-bottom: 8px; }
  .hint { font-size: .9em; color: var(--secondary-text-color); margin: -6px 0 12px; }
  .choices { display: flex; flex-direction: column; gap: 10px; margin: 12px 0; }
  .choices button { min-height: 44px; }
  .actions { display: flex; justify-content: flex-end; gap: 8px; margin-top: 8px; }
  .error { color: var(--error-color, #db4437); margin-bottom: 8px; }
  [hidden] { display: none !important; }
`;

const escapeHtml = (value) =>
  String(value).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const asUtc = (stamp) => new Date((stamp.length === 10 ? `${stamp}T00:00` : stamp) + "Z");
const dateOf = (date) => date.toISOString().slice(0, 10);
const addDays = (day, n) => dateOf(new Date(asUtc(day).getTime() + n * DAY_MS));
const daysApart = (a, b) => Math.round((asUtc(b.slice(0, 10)) - asUtc(a.slice(0, 10))) / DAY_MS);
const weekday = (day) => (asUtc(day).getUTCDay() + 6) % 7;
const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
const round = (value) => Math.round(Number(value));

const OWN_DEPARTURE = "sensor.eos_car_planner_next_departure";
const OWN_LEVEL = "sensor.eos_car_planner_needed_charge_level";

class EosCarPlannerCard extends HTMLElement {
  static getStubConfig() {
    return {};
  }

  setConfig(config) {
    this._config = {
      departure_entity: OWN_DEPARTURE,
      level_entity: OWN_LEVEL,
      ...config,
    };
    this._filter = { mode: "week", count: 14, from: "", to: "", ...this._loadFilter() };
  }

  getCardSize() {
    return 8;
  }

  getGridOptions() {
    return { columns: "full", min_columns: 6 };
  }

  _loadFilter() {
    try {
      return JSON.parse(localStorage.getItem(FILTER_KEY)) || {};
    } catch {
      return {};
    }
  }

  set hass(hass) {
    const first = !this._hass;
    const before = this._hass;
    this._hass = hass;
    if (first) {
      this._build();
      this._connect();
      return;
    }
    const c = this._config;
    const watched = [c.departure_entity, c.level_entity, c.soc_entity, OWN_LEVEL, OWN_DEPARTURE, "binary_sensor.eos_car_planner_charge_limit_too_low"];
    if (watched.some((id) => before.states[id] !== hass.states[id])) {
      this._renderEos();
      // levels, limits or the next trip changed, or the planner came back: the list may be different
      this._refreshSoon();
    }
  }

  connectedCallback() {
    if (this._hass && this.shadowRoot) this._connect();
  }

  disconnectedCallback() {
    this._unsubscribe?.then((stop) => stop()).catch(() => {});
    this._unsubscribe = undefined;
    clearInterval(this._timer);
    clearTimeout(this._soon);
  }

  _connect() {
    clearInterval(this._timer);
    this._timer = setInterval(() => this._refresh(), 60000); // "departed", and the day rolls over
    this._refresh();
  }

  _subscribe() {
    if (this._unsubscribe) return;
    this._unsubscribe = this._hass.connection.subscribeMessage(() => this._refresh(), { type: "eos_car_planner/subscribe" });
    this._unsubscribe.catch(() => (this._unsubscribe = undefined)); // planner not running yet: next refresh retries
  }

  // ---- texts and dates ----

  get _lang() {
    return (this._hass.locale?.language || this._hass.language || "en").startsWith("de") ? "de" : "en";
  }

  get _t() {
    return TEXT[this._lang];
  }

  _format(stamp, options) {
    const locale = this._hass.locale?.language || this._lang;
    return new Intl.DateTimeFormat(locale, { timeZone: "UTC", ...options }).format(asUtc(stamp));
  }

  _date(stamp) {
    return this._format(stamp, { weekday: "short", day: "numeric", month: "short" });
  }

  _time(stamp) {
    const setting = this._hass.locale?.time_format;
    const hour12 = setting === "12" ? true : setting === "24" ? false : undefined;
    return this._format(stamp, { hour: this._lang === "de" || hour12 === false ? "2-digit" : "numeric", minute: "2-digit", ...(hour12 === undefined ? {} : { hour12 }) });
  }

  /** An instant ("...+01:00") as wall-clock time of the house. */
  _local(value) {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone: this._hass.config.time_zone, hourCycle: "h23",
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit",
    }).formatToParts(new Date(value));
    const p = Object.fromEntries(parts.map((x) => [x.type, x.value]));
    return `${p.year}-${p.month}-${p.day}T${p.hour}:${p.minute}`;
  }

  get _now() {
    return this._local(Date.now());
  }

  _repeatText(trip) {
    const t = this._t;
    let text;
    if (same(trip.days, ALL)) text = t.daily;
    else if (same(trip.days, WORKDAYS)) text = t.weekdays;
    else text = `${t.weekly} ${trip.days.map((d) => this._weekdayName(d)).join(", ")}`;
    return trip.until ? `${text}, ${t.until(this._format(trip.until, { day: "numeric", month: "short", year: "numeric" }))}` : text;
  }

  _weekdayName(day) {
    return this._format(addDays("2024-01-01", day), { weekday: "short" }); // a Monday
  }

  // ---- frame ----

  _build() {
    this.attachShadow({ mode: "open" });
    this.shadowRoot.innerHTML = `<style>${STYLE}</style>
      <ha-card>
        <div class="head"><h2></h2><button class="main" data-act="add"></button></div>
        <div class="eos" aria-live="polite"></div>
        <div class="limits" aria-live="polite"></div>
        <div class="filters" role="group"></div>
        <div class="custom"></div>
        <div class="list"></div>
      </ha-card>
      <dialog></dialog>`;
    const find = (selector) => this.shadowRoot.querySelector(selector);
    this._el = { title: find("h2"), add: find('[data-act="add"]'), eos: find(".eos"), limits: find(".limits"), filters: find(".filters"),
      custom: find(".custom"), list: find(".list"), dialog: find("dialog") };
    this._el.title.textContent = this._config.title || this._t.title;
    this._el.add.textContent = `+ ${this._t.add}`;
    this._el.add.addEventListener("click", () => this._openForm("new"));
    this._el.list.addEventListener("click", (ev) => this._onListClick(ev));
    this._el.limits.addEventListener("click", (ev) => {
      const button = ev.target.closest("button[data-type]");
      if (button) this._change(button, { type: `eos_car_planner/${button.dataset.type}` });
    });
    this._renderEos();
    this._renderFilters();
  }

  // ---- filter ----

  _range() {
    const today = this._now.slice(0, 10);
    const f = this._filter;
    if (f.mode === "week") return [today, addDays(today, 6)];
    if (f.mode === "month") return [today, addDays(today, 29)];
    if (f.from || f.to) {
      const from = f.from || today;
      return [from, f.to || addDays(from, f.count - 1)];
    }
    return [today, addDays(today, f.count - 1)];
  }

  _setFilter(change) {
    Object.assign(this._filter, change);
    try {
      localStorage.setItem(FILTER_KEY, JSON.stringify(this._filter));
    } catch {
      /* private mode: the filter just is not remembered */
    }
    this._refresh();
  }

  _renderFilters() {
    const t = this._t;
    const f = this._filter;
    this._el.filters.innerHTML = ["week", "month", "custom"]
      .map((m) => `<button data-mode="${m}" class="${f.mode === m ? "on" : ""}" aria-pressed="${f.mode === m}">${t[m]}</button>`)
      .join("");
    for (const button of this._el.filters.children)
      button.addEventListener("click", () => {
        this._setFilter({ mode: button.dataset.mode });
        this._renderFilters();
      });
    this._el.custom.hidden = f.mode !== "custom";
    this._el.custom.innerHTML = `
      <label>${t.nextDays}<input type="number" name="count" min="1" max="365" value="${f.count}"></label>
      <label>${t.from}<input type="date" name="from" value="${escapeHtml(f.from)}"></label>
      <label>${t.to}<input type="date" name="to" value="${escapeHtml(f.to)}"></label>`;
    const input = (name) => this._el.custom.querySelector(`[name=${name}]`);
    input("count").addEventListener("change", (ev) => {
      // a number of days counts from today again
      const count = Math.min(365, Math.max(1, round(ev.target.value) || 14));
      this._setFilter({ count, from: "", to: "" });
      this._renderFilters();
    });
    for (const name of ["from", "to"])
      input(name).addEventListener("change", (ev) => this._setFilter({ [name]: ev.target.value }));
  }

  // ---- what EOS is aiming for ----

  _renderEos() {
    const t = this._t;
    const states = this._hass.states;
    const c = this._config;
    const departure = states[c.departure_entity];
    const level = states[c.level_entity];
    const soc = states[c.soc_entity];
    const known = (s) => s && !["unknown", "unavailable"].includes(s.state);
    // the planner's own values say what the trip needs, not what EOS does with it
    const own = c.departure_entity === OWN_DEPARTURE;
    let html;
    if (own && departure?.state === "unknown" && departure.attributes.status === "ok") {
      html = `<div>${t.planNone}</div>`;
    } else if (!known(departure) || !known(level)) {
      html = `<div class="note">${own ? t.planMissing : t.eosMissing}</div>`;
    } else {
      const local = this._local(departure.state);
      const when = `${this._date(local)}, ${this._time(local)}`;
      const hours = (new Date(departure.state) - Date.now()) / 3600000;
      const left = hours < 1 ? `${Math.max(0, Math.round(hours * 60))} min` : `${Math.round(hours)} h`;
      const percent = round(level.state);
      const planned = known(states[OWN_DEPARTURE]);
      const trip = departure.attributes.trip;
      if (trip === "fallback") {
        html = `<div class="warn">${escapeHtml(t.eosFallback(percent, when))}</div>`;
      } else if (!planned) {
        html = `<div>${escapeHtml(t.eosNoTrip(percent))}</div>`;
      } else if (!own && hours > 36) {
        html = `<div>${escapeHtml(t.eosFar(`${trip}, ${when}`, percent))}</div>`;
      } else {
        html = `<div class="label">${own ? t.planTitle : t.eosTitle}</div>
          <div class="target">${escapeHtml(t.eosTarget(percent, when))}</div>
          <div class="note">${escapeHtml(trip)} · ${t.inTime(left)}</div>`;
        const needed = states[OWN_LEVEL];
        const decisive = needed?.attributes.decisive_trip;
        if (decisive && new Date(decisive.departure).getTime() !== new Date(departure.state).getTime()) {
          const later = this._local(decisive.departure);
          html += `<div class="note">${escapeHtml(t.decisive(round(decisive.level), decisive.name, `${this._date(later)}, ${this._time(later)}`))}</div>`;
        }
      }
    }
    if (known(soc)) html += `<div class="note label">${t.carNow(round(soc.state))}</div>`;
    this._el.eos.innerHTML = html;
  }

  // ---- list ----

  _refreshSoon() {
    clearTimeout(this._soon);
    this._soon = setTimeout(() => this._refresh(), 300);
  }

  async _refresh() {
    this._subscribe();
    const [start, end] = this._range();
    const request = (this._request = (this._request || 0) + 1);
    let data;
    let error;
    try {
      data = await this._hass.callWS({ type: "eos_car_planner/list", start, end });
    } catch (err) {
      error = err;
    }
    if (request !== this._request) return; // a newer request is on its way
    this._data = data;
    this._renderLimits();
    this._renderList(error);
  }

  _renderList(error) {
    const t = this._t;
    const data = this._data;
    this._el.add.hidden = !data?.can_edit;
    if (!data) {
      const text = error?.code === "invalid_range" ? t.errors.invalid_range : t.notRunning;
      this._el.list.innerHTML = `<div class="warn bad">${text}</div>`;
      return;
    }
    const now = this._now;
    let html = data.status === "ok" ? "" : `<div class="warn bad">${t.lost}${data.can_edit ? `<button data-type="confirm_trips">${t.confirmTrips}</button>` : ""}</div>`;
    let day = "";
    data.occurrences.forEach((occ, index) => {
      const date = occ.departure.slice(0, 10);
      if (date !== day) {
        day = date;
        html += `<div class="day">${this._format(day, { weekday: "long", day: "numeric", month: "long" })}</div>`;
      }
      html += this._row(occ, index, now);
    });
    if (!data.occurrences.length) html += `<div class="empty">${t.none}</div>`;
    this._el.list.innerHTML = html;
  }

  /** What is raised now, for which trips, and every failure (also with the warning turned off). */
  _renderLimits() {
    const t = this._t;
    const raised = this._data?.raised;
    let html = this._deliveryHtml() + (this._data?.calendars || [])
      .filter((c) => c.state !== "ok")
      .map((c) => `<div class="warn${c.state === "failing" ? " bad" : ""}">⚠ ${escapeHtml(t[c.state === "failing" ? "calendarFailing" : "calendarNotRead"](c.name))}</div>`)
      .join("");
    if (!raised) {
      this._el.limits.innerHTML = html;
      return;
    }
    if (raised.trips.length) {
      const trips = raised.trips
        .map((trip) => `${trip.name}, ${this._date(trip.departure)}, ${this._time(trip.departure)}${trip.source === "automatic" ? ` (${t.automatically})` : ""}`)
        .join("; ");
      const lines = raised.limits.map((l) => t.limitLine(l.name, round(l.set), round(l.previous))).concat(raised.by_hand.map(t.byHand));
      html += `<div class="raised"><strong>${raised.limits.every((l) => l.value === l.set) ? t.raisedTitle : t.raising}</strong><div class="note">${escapeHtml(t.raisedFor(trips))}</div>
        ${lines.map((line) => `<div class="note">${escapeHtml(line)}</div>`).join("")}
        ${this._data.can_edit ? `<button data-type="set_back">${t.setBack}</button>` : ""}</div>`;
    }
    if (!raised.trips.length && !raised.problems.length) {
      const waiting = raised.limits.filter((l) => l.value !== l.set);
      html += waiting.map((l) => `<div class="raised">${escapeHtml(t.settingBack(l.name, round(l.set)))}</div>`).join("");
    }
    for (const p of raised.problems) {
      const text = p.kind === "unavailable" ? t.problem.unavailable(p.name)
        : t.problem[p.restoring ? "restore" : p.given_up ? "raiseGivenUp" : "raise"](p.name, round(p.set));
      html += `<div class="warn bad">⚠ ${escapeHtml(text)}${p.detail ? `<div class="hint" style="margin:4px 0 0">${escapeHtml(p.detail)}</div>` : ""}${p.given_up && this._data.can_edit ? `<button data-type="retry">${t.retry}</button>` : ""}</div>`;
    }
    this._el.limits.innerHTML = html;
  }

  /** Another program keeps changing the goal in EOS or Energiezentrale. */
  _deliveryHtml() {
    const t = this._t;
    const delivery = this._data?.delivery;
    if (!delivery?.warning) return "";
    const { value, found, wanted } = delivery.overwritten;
    const text = t.conflict(delivery.target === "eos" ? "EOS" : "Energiezentrale", value, found, wanted);
    const next = delivery.retry_at ? t.conflictRetry(this._time(this._local(delivery.retry_at))) : t.conflictTrying;
    return `<div class="warn bad">⚠ ${escapeHtml(text)} ${escapeHtml(next)}</div>`;
  }

  /** The limit line of one trip, by `limit_state` from the integration. */
  _limitHtml(occ) {
    const t = this._t;
    const need = round(occ.effective_level);
    const limit = occ.limit && round(occ.limit.level);
    const line = (text) => `<div class="note sub">${escapeHtml(text)}</div>`;
    if (occ.limit_state === "raising") return line(t.raising);
    if (occ.limit_state === "planned") return line(t.raiseLater(limit, `${this._date(occ.raise_at)}, ${this._time(occ.raise_at)}`));
    if (occ.limit_state !== "over") return "";
    if (!this._data.warn) return line(t.neutralLimit(need, limit));
    const how = occ.raise_limit || !this._canRaise(occ.effective_level) ? ""
      : occ.source ? ` ${t.raiseHowCalendar(this._data.marker)}`
      : this._data.can_edit ? ` ${t.raiseHow}` : "";
    return `<div class="warn">⚠ ${escapeHtml(t.overLimit(need, limit, occ.limit.name) + how)}</div>`;
  }

  /** Trips above the limit that only the user can change, in the car's app. */
  _handHtml(need) {
    const limit = this._data.hand_limit;
    if (limit == null || need <= limit) return "";
    return `<div class="hand"><ha-icon icon="mdi:cellphone-cog"></ha-icon><div><strong>${this._t.handLimit(round(need))}</strong>${this._t.handLimitBack(round(limit))}</div></div>`;
  }

  /** Can the limit be raised for a trip that needs this level? */
  _canRaise(need) {
    const { limit, highest_limit: highest } = this._data;
    return Boolean(limit) && highest !== null && need > limit.level && highest > limit.level;
  }

  _row(occ, index, now) {
    const t = this._t;
    const data = this._data;
    const past = occ.departure <= now;
    const chips = [];
    if (occ.source) chips.push(`<span class="chip" title="${escapeHtml(t.calendarHint)}">${escapeHtml(t.fromCalendar(occ.source_name))}</span>`);
    if (occ.recurring) chips.push(`<span class="chip">↻ ${escapeHtml(this._repeatText(data.trips[occ.uid]))}</span>`);
    if (occ.changed) {
      const moved = occ.day !== occ.departure.slice(0, 10) ? ` (${t.movedFrom(this._date(occ.day))})` : "";
      chips.push(`<span class="chip changed">${t.changed}${escapeHtml(moved)}</span>`);
    }
    if (occ.cancelled) chips.push(`<span class="chip cancelled">${t.cancelled}</span>`);
    else if (occ.skipped) chips.push(`<span class="chip changed">${escapeHtml(t.skipped(occ.holiday))}</span>`);
    else if (past) chips.push(`<span class="chip">${t.departed}</span>`);
    if (occ.holiday && !occ.skipped && !occ.cancelled) chips.push(`<span class="chip">${escapeHtml(t.driving(occ.holiday))}</span>`);
    let back = t.returnUnknown;
    if (occ.return) {
      const sameDay = occ.return.slice(0, 10) === occ.departure.slice(0, 10);
      back = `${t.back} ${sameDay ? "" : `${this._date(occ.return)}, `}${this._time(occ.return)}`;
    }
    const level = `${round(occ.effective_level)} %${occ.level === null ? ` (${t.defaultLevel})` : ""}`;
    const warn = occ.cancelled || occ.skipped || past ? "" : this._handHtml(occ.effective_level) + this._limitHtml(occ);
    if (occ.limit_state === "raised" && !occ.cancelled && !occ.skipped) chips.push(`<span class="chip">${t.raisedTo(round(occ.limit.level))}</span>`);
    const icon = (act, name, label) =>
      `<button class="icon" data-act="${act}" data-i="${index}" title="${label}" aria-label="${label}: ${escapeHtml(occ.name)}, ${this._date(occ.departure)}"><ha-icon icon="${name}"></ha-icon></button>`;
    const acts = !data.can_edit || occ.source ? "" : occ.cancelled
      ? icon("restore", "mdi:restore", t.restore)
      : occ.skipped ? (past ? "" : icon("drive", "mdi:car-arrow-right", t.drive))
      : (occ.holiday && !occ.changed && !past ? icon("skip", "mdi:calendar-minus", t.skipAgain) : "") + icon("edit", "mdi:pencil", t.edit) + icon("cancel", "mdi:calendar-remove", t.cancelTrip);
    return `<div class="trip ${occ.cancelled ? "off" : past || occ.skipped ? "past" : ""}">
      <div class="time">${this._time(occ.departure)}</div>
      <div class="body"><div class="name">${escapeHtml(occ.name)}</div>
        <div class="sub">🔋 ${level} · ${escapeHtml(back)}</div>${chips.join("")}${occ.source && !past ? `<div class="note sub">${escapeHtml(t.calendarHint)}</div>` : ""}${occ.note === "level_unreadable" && !past ? `<div class="warn">⚠ ${escapeHtml(t.levelUnreadable(data.marker))}</div>` : ""}</div>
      <div class="acts">${acts}</div>${warn}</div>`;
  }

  _onListClick(ev) {
    const command = ev.target.closest("button[data-type]");
    if (command) {
      this._change(command, { type: `eos_car_planner/${command.dataset.type}` });
      return;
    }
    const button = ev.target.closest("button[data-act]");
    const occ = button && this._data.occurrences[button.dataset.i];
    if (!occ) return;
    if (button.dataset.act === "restore") this._change(button, { type: "eos_car_planner/restore", uid: occ.uid, day: occ.day });
    else if (["drive", "skip"].includes(button.dataset.act)) this._change(button, { type: "eos_car_planner/drive", uid: occ.uid, day: occ.day, drive: button.dataset.act === "drive" });
    else if (button.dataset.act === "cancel") this._openCancel(occ);
    else if (occ.recurring) this._openScope(occ);
    else this._openForm("single", occ);
  }

  /** A change without a dialog. */
  async _change(button, message) {
    button.disabled = true;
    try {
      await this._hass.callWS(message);
    } catch (err) {
      this._message(this._errorText(err));
    }
    this._refresh();
  }

  // ---- dialogs ----

  _show(html) {
    const dialog = this._el.dialog;
    dialog.innerHTML = html;
    for (const button of dialog.querySelectorAll("[data-close]")) button.addEventListener("click", () => dialog.close());
    if (!dialog.open) dialog.showModal();
    return dialog;
  }

  _message(text) {
    this._show(`<p>${escapeHtml(text)}</p><div class="actions"><button data-close>${this._t.close}</button></div>`);
  }

  _errorText(err) {
    return this._t.errors[err?.code] || this._t.failed(err?.message || err);
  }

  _choices(question, occ, pick, style = "") {
    const t = this._t;
    const choice = (scope, label) => `<button class="${style}" data-scope="${scope}">${escapeHtml(label)}</button>`;
    const dialog = this._show(`<h3>${escapeHtml(occ.name)}</h3><p>${question}</p>
      <div class="choices">${choice("one", t.one(this._date(occ.departure)))}${choice("following", t.following)}${choice("all", t.all)}</div>
      <div class="error" role="alert" hidden></div>
      <div class="actions"><button data-close>${t.close}</button></div>`);
    for (const button of dialog.querySelectorAll("[data-scope]"))
      button.addEventListener("click", () => pick(button.dataset.scope));
  }

  _openScope(occ) {
    this._choices(this._t.which, occ, (scope) => this._openForm(scope, occ));
  }

  _openCancel(occ) {
    const t = this._t;
    const cancel = (scope) => this._send({ type: "eos_car_planner/cancel", uid: occ.uid, scope, day: occ.day });
    if (occ.recurring) {
      this._choices(t.whichCancel, occ, cancel, "danger");
      return;
    }
    const dialog = this._show(`<p>${escapeHtml(t.deleteSingle(occ.name, this._date(occ.departure)))}</p>
      <div class="error" role="alert" hidden></div>
      <div class="actions"><button data-close>${t.keep}</button><button class="danger" data-yes>${t.cancelTrip}</button></div>`);
    dialog.querySelector("[data-yes]").addEventListener("click", () => cancel("all"));
  }

  /** Send a change; close the dialog when it worked, show the reason in it when not. */
  async _send(message) {
    const dialog = this._el.dialog;
    dialog.querySelector(".error").hidden = true;
    const buttons = [...dialog.querySelectorAll("button")];
    buttons.forEach((b) => (b.disabled = true)); // no double trips from a double tap
    try {
      await this._hass.callWS(message);
      dialog.close();
      this._refresh();
    } catch (err) {
      this._dialogError(this._errorText(err));
    } finally {
      buttons.forEach((b) => (b.disabled = false));
    }
  }

  _dialogError(text) {
    const box = this._el.dialog.querySelector(".error");
    box.textContent = text;
    box.hidden = false;
    box.scrollIntoView({ block: "nearest" });
  }

  /** mode: new | single | one | following | all */
  _openForm(mode, occ) {
    const t = this._t;
    const data = this._data;
    const trip = this._formValues(mode, occ);
    const canRepeat = mode !== "one";
    const repeat = !trip.days.length ? "never" : same(trip.days, ALL) ? "daily" : same(trip.days, WORKDAYS) ? "weekdays" : "weekly";
    const [depDate, depTime] = trip.departure.split("T");
    const [retDate, retTime] = trip.return ? trip.return.split("T") : [depDate, "17:00"];
    const option = (value, label) => `<option value="${value}" ${repeat === value ? "selected" : ""}>${label}</option>`;
    const title = { new: t.newTrip, single: t.editTrip, one: t.editOne, following: t.editFollowing, all: t.editSeries }[mode];
    const level = trip.level === null ? "" : trip.level;

    const dialog = this._show(`<form novalidate><h3>${title}</h3>
      <label>${t.name}<input name="name" maxlength="80" autocomplete="off" placeholder="${t.namePlaceholder}" value="${escapeHtml(trip.name)}"></label>
      <div class="row"><label><span data-date-label></span><input type="date" name="date" value="${depDate}"></label>
        <label>${t.time}<input type="time" name="time" value="${depTime}"></label></div>
      ${(data.length_presets || []).length ? `<span class="presets-label">${t.length}</span><div class="presets" data-length-presets>${data.length_presets
        .map((m) => `<button type="button" data-length="${m}">${t.lengthLabel(m)}</button>`).join("")}</div>` : ""}
      <label class="check"><input type="checkbox" name="hasReturn" ${trip.return ? "checked" : ""}>${t.hasReturn}</label>
      <div class="row" data-return><label data-return-date>${t.returnDate}<input type="date" name="returnDate" value="${retDate}"></label>
        <label>${t.returnTime}<input type="time" name="returnTime" value="${retTime}"></label>
        <label data-return-days>${t.daysLater}<input type="number" name="returnDays" min="0" max="60" value="${daysApart(depDate, retDate)}"></label></div>
      <label>${t.level}<input type="number" name="level" min="1" max="100" inputmode="numeric" placeholder="${round(data.default_level)}" value="${level}"></label>
      ${(data.level_presets || []).length ? `<div class="presets" data-level-presets>${data.level_presets
        .map((p) => `<button type="button" data-level="${p}">${p} %</button>`).join("")}</div>` : ""}
      <div class="hint">${t.levelHint(round(data.default_level))}</div>
      <div data-raise hidden><label class="check"><input type="checkbox" name="raiseLimit" ${trip.raise_limit ? "checked" : ""}>${t.raiseBox}</label>
        <div class="hint">${t.raiseHint}</div></div>
      <div data-hand hidden style="margin-bottom:12px"></div>
      <div class="warn" data-limit hidden style="margin-bottom:12px"></div>
      <div ${canRepeat ? "" : "hidden"}>
        <label>${t.repeat}<select name="repeat">${option("never", t.never)}${option("daily", t.rDaily)}${option("weekdays", t.rWeekdays)}${option("weekly", t.rWeekly)}</select></label>
        <div class="weekdays" data-weekdays>${ALL.map((d) => `<button type="button" data-day="${d}">${this._weekdayName(d)}</button>`).join("")}</div>
        <label data-until>${t.endDate}<input type="date" name="until" value="${trip.until || ""}"></label>
        <div data-skip><label class="check"><input type="checkbox" name="skipHolidays" ${trip.skip_holidays ? "checked" : ""}>${t.skipBox}</label>
          <div class="hint">${escapeHtml(this._holidayHint())}</div></div>
        ${mode === "all" || mode === "following" ? `<div class="hint">${t.seriesHint}</div>` : ""}
      </div>
      <div class="error" role="alert" hidden></div>
      <div class="actions"><button type="button" data-close>${t.close}</button><button class="main">${t.save}</button></div></form>`);

    const form = dialog.querySelector("form");
    const field = (name) => form.elements.namedItem(name);
    let days = new Set(trip.days.length ? trip.days : [weekday(depDate)]);
    let daysChosen = trip.days.length > 0;
    let lastDate = depDate;

    const minutesOf = (time) => {
      const [h, m] = (time || "").split(":").map(Number);
      return Number.isFinite(h) && Number.isFinite(m) ? h * 60 + m : null;
    };
    /** How long the trip lasts as entered, in minutes of wall-clock time; null without a return. */
    const tripMinutes = () => {
      if (!field("hasReturn").checked) return null;
      const recurring = canRepeat && field("repeat").value !== "never";
      const start = minutesOf(field("time").value), end = minutesOf(field("returnTime").value);
      const days = recurring ? round(field("returnDays").value) || 0 : field("returnDate").value && field("date").value
        ? daysApart(field("date").value, field("returnDate").value) : null;
      return start === null || end === null || days === null ? null : days * 1440 + end - start;
    };
    /** A length button: the return is the departure plus this much wall-clock time. */
    const setLength = (minutes) => {
      const start = minutesOf(field("time").value);
      if (start === null || !field("date").value) return;
      const total = start + minutes;
      const days = Math.floor(total / 1440), rest = total % 1440;
      field("hasReturn").checked = true;
      field("returnTime").value = `${String(Math.floor(rest / 60)).padStart(2, "0")}:${String(rest % 60).padStart(2, "0")}`;
      field("returnDate").value = addDays(field("date").value, days);
      field("returnDays").value = days;
      update();
    };

    const update = () => {
      const recurring = canRepeat && field("repeat").value !== "never";
      form.querySelector("[data-date-label]").textContent = recurring ? t.firstDay : t.date;
      form.querySelector("[data-return]").hidden = !field("hasReturn").checked;
      form.querySelector("[data-return-date]").hidden = recurring;
      form.querySelector("[data-return-days]").hidden = !recurring;
      form.querySelector("[data-weekdays]").hidden = field("repeat").value !== "weekly";
      form.querySelector("[data-until]").hidden = !recurring;
      form.querySelector("[data-skip]").hidden = !recurring;
      for (const b of form.querySelectorAll("[data-day]")) {
        const on = days.has(Number(b.dataset.day));
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on);
      }
      for (const b of form.querySelectorAll("[data-level]")) {
        const on = field("level").value !== "" && Number(field("level").value) === Number(b.dataset.level);
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on);
      }
      const length = tripMinutes();
      for (const b of form.querySelectorAll("[data-length]")) {
        const on = length === Number(b.dataset.length);
        b.classList.toggle("on", on);
        b.setAttribute("aria-pressed", on);
      }
      const need = field("level").value === "" ? data.default_level : Number(field("level").value);
      const hand = form.querySelector("[data-hand]");
      hand.innerHTML = this._handHtml(need);
      hand.hidden = !hand.innerHTML;
      const box = form.querySelector("[data-limit]");
      const canRaise = this._canRaise(need);
      form.querySelector("[data-raise]").hidden = !canRaise || data.auto_raise;
      const raise = canRaise && (data.auto_raise || field("raiseLimit").checked);
      let text = "";
      if (raise && data.highest_limit < need) text = t.raiseOnly(round(data.highest_limit));
      else if (!raise && data.warn && data.limit && need > data.limit.level) text = t.overLimit(round(need), round(data.limit.level), data.limit.name);
      box.hidden = !text;
      box.textContent = `⚠ ${text}`;
    };
    field("date").addEventListener("change", () => {
      const date = field("date").value;
      if (!date) return;
      // the return moves along, and so does the weekday while it was not chosen by hand
      if (field("returnDate").value) field("returnDate").value = addDays(field("returnDate").value, daysApart(lastDate, date));
      lastDate = date;
      if (!daysChosen) days = new Set([weekday(date)]);
      update();
    });
    field("returnDate").addEventListener("change", () => {
      if (field("returnDate").value) field("returnDays").value = Math.max(0, daysApart(field("date").value, field("returnDate").value));
    });
    field("returnDays").addEventListener("change", () => {
      field("returnDate").value = addDays(field("date").value, round(field("returnDays").value) || 0);
    });
    for (const name of ["hasReturn", "repeat", "raiseLimit"]) field(name).addEventListener("change", update);
    field("level").addEventListener("input", update);
    for (const name of ["time", "returnTime", "returnDays", "returnDate"]) field(name).addEventListener("change", update);
    for (const b of form.querySelectorAll("[data-level]"))
      b.addEventListener("click", () => {
        field("level").value = b.dataset.level;
        update();
      });
    for (const b of form.querySelectorAll("[data-length]")) b.addEventListener("click", () => setLength(Number(b.dataset.length)));
    for (const b of form.querySelectorAll("[data-day]"))
      b.addEventListener("click", () => {
        const day = Number(b.dataset.day);
        days.has(day) ? days.delete(day) : days.add(day);
        daysChosen = true;
        update();
      });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      this._save(mode, occ, field, days);
    });
    update();
    if (mode === "new") field("name").focus();
  }

  _holidayHint() {
    const t = this._t;
    const place = this._data.holidays;
    if (!place) return t.skipNoCountry;
    if (!place.region) return t.skipNoRegion;
    return t.skipHint(place.region === "nationwide" ? t.skipNationwide(place.country) : `${place.country}, ${place.region}`);
  }

  _formValues(mode, occ) {
    if (mode === "new") {
      return { name: "", departure: `${addDays(this._now.slice(0, 10), 1)}T07:00`, return: null, level: null, days: [], until: null, raise_limit: false };
    }
    if (mode === "single" || mode === "one") return { ...occ, days: [], until: null };
    const series = this._data.trips[occ.uid];
    if (mode === "all") return series;
    // this and following: the series' values, starting on the chosen day
    const shift = daysApart(series.departure, occ.day);
    const move = (stamp) => stamp && `${addDays(stamp.slice(0, 10), shift)}${stamp.slice(10)}`;
    return { ...series, departure: move(series.departure), return: move(series.return) };
  }

  _save(mode, occ, field, chosen) {
    const t = this._t;
    const repeat = mode === "one" ? "never" : field("repeat").value;
    const recurring = repeat !== "never";
    const date = field("date").value;
    const time = field("time").value;
    if (!field("name").value.trim()) return this._dialogError(t.errors.name_missing);
    if (!date || !time) return this._dialogError(t.errors.invalid_time);
    const departure = `${date}T${time}`;
    // a trip that has left can still get another return, with the departure it had
    if (!recurring && departure <= this._now && departure !== occ?.departure) return this._dialogError(t.errors.past);
    let back = null;
    if (field("hasReturn").checked) {
      const day = recurring ? addDays(date, round(field("returnDays").value) || 0) : field("returnDate").value;
      if (!day || !field("returnTime").value) return this._dialogError(t.errors.invalid_time);
      back = `${day}T${field("returnTime").value}`;
    }
    const days = { never: [], daily: ALL, weekdays: WORKDAYS, weekly: [...chosen].sort() }[repeat];
    if (recurring && !days.length) return this._dialogError(t.errors.invalid_days);
    const levelText = field("level").value;
    if (levelText === "" && field("level").validity.badInput) return this._dialogError(t.errors.invalid_level);
    const message = {
      type: "eos_car_planner/save",
      trip: {
        name: field("name").value, departure, return: back, level: levelText === "" ? null : Number(levelText),
        days, until: recurring ? field("until").value || null : null,
        raise_limit: field("raiseLimit").checked,
        skip_holidays: recurring && field("skipHolidays").checked,
      },
    };
    if (mode !== "new") Object.assign(message, { uid: occ.uid, scope: mode === "single" ? "all" : mode, day: occ.day });
    this._send(message);
  }
}

if (!customElements.get("eos-car-planner-card")) {
  customElements.define("eos-car-planner-card", EosCarPlannerCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: "eos-car-planner-card",
    name: "Car Planner for EOS",
    description: "Plan car trips for EOS: single and repeating, with edit and cancel.",
  });
}
