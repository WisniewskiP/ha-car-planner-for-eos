// Checks of the card, run by tools/check_card.py in card_demo.html?check=1. Each prints "ok" or "FAILED".
const sent = [];
const results = [];
const wait = (ms = 50) => new Promise((ok) => setTimeout(ok, ms));
const inside = (selector) => card.shadowRoot.querySelector(selector);
const check = (name, passed, detail = "") => results.push(`${passed ? "ok" : "FAILED"} ${name}${passed ? "" : ` ${detail}`}`);
const field = (name) => inside("dialog form").elements.namedItem(name);
const submit = async () => {
  inside("dialog form").requestSubmit();
  await wait();
};
const show = async (change) => {
  Object.assign(data, change);
  await card._refresh();
};

async function run() {
  card.hass = { ...card._hass, callWS: async (message) => {
    if (message.type.endsWith("/list")) return data;
    sent.push(message);
  } };
  await show({});

  const keys = (texts) => Object.keys(texts).sort().join();
  for (const group of [(t) => t, (t) => t.errors, (t) => t.problem])
    check("the same texts in English and German", keys(group(TEXT.en)) === keys(group(TEXT.de)));
  check("four trips", inside(".list").querySelectorAll(".trip").length === 4);
  check("a calendar trip has no buttons", !inside(".list").querySelectorAll(".trip")[1].querySelector("button"));

  await show({ hand_limit: 80 });
  check("one trip needs the limit in the app", inside(".list").querySelectorAll(".hand").length === 1);
  await show({ hand_limit: null });
  check("no mark without that setting", !inside(".hand"));

  check("no confirm button normally", !inside("[data-type=confirm_trips]"));
  await show({ status: "trips_lost" });
  inside("[data-type=confirm_trips]").click();
  await wait();
  check("lost trips: the button confirms", sent.pop()?.type === "eos_car_planner/confirm_trips");
  await show({ can_edit: false });
  check("lost trips: no button without permission", !inside("[data-type=confirm_trips]"));
  await show({ status: "ok", can_edit: true });

  const overwritten = { value: "min_soc_percentage", wanted: 85, found: 55, at: "2027-03-01T09:30:00+01:00" };
  await show({ delivery: { target: "eos", state: "conflict", overwritten, retry_at: "2027-03-01T10:30:00+01:00", warning: true } });
  const text = inside(".limits").textContent;
  check("another writer: what and when", /min_soc_percentage.*55.*85.*10:30/.test(text), text);
  await show({ delivery: { target: "eos", state: "ok", overwritten: null, retry_at: null, warning: false } });
  check("no warning when it arrives", !inside(".limits").textContent.trim());

  const left = trip("d", "Out", "2027-03-01T07:00", "2027-03-01T09:00", {});
  card._openForm("single", left);
  field("returnTime").value = "21:00";
  await submit();
  const saved = sent.pop();
  check("a departed trip gets a later return", saved?.trip.return === "2027-03-01T21:00" && saved.uid === "d", JSON.stringify(saved));
  card._openForm("single", left);
  field("time").value = "08:00";
  await submit();
  check("but no other departure in the past", !sent.length && !inside("dialog .error").hidden);
  inside("dialog").close();
  card._openForm("new");
  field("name").value = "Old";
  field("date").value = "2027-02-28";
  await submit();
  check("no new trip in the past", !sent.length && !inside("dialog .error").hidden);
  inside("dialog").close();

  card._openForm("new");
  field("name").value = "Beach";
  inside('[data-length="240"]').click();
  inside('[data-level="70"]').click();
  await submit();
  const added = sent.pop()?.trip;
  check("quick choices", added?.return === "2027-03-02T11:00" && added.level === 70, JSON.stringify(added));
}

run().catch((err) => results.push(`FAILED ${err.stack}`)).finally(() => {
  const out = document.createElement("pre");
  out.id = "results";
  out.textContent = [...results, "done"].join("\n");
  document.body.append(out);
});
