const byId = id => document.getElementById(id);
const form = byId("form");
const note = byId("note");
let report;
let version = 0;
let example;

function element(tag, text) {
  const el = document.createElement(tag);
  el.textContent = text;
  return el;
}

function clear(message) {
  version++;
  report = null;
  byId("report").hidden = true;
  byId("download").disabled = true;
  byId("status").textContent = message;
}

function render(data) {
  report = data;
  byId("drugs").textContent = data.drugs.length;
  byId("pairs").textContent = data.pairs_checked;
  byId("matches").textContent = data.interactions.length;
  const evidence = byId("evidence");
  evidence.replaceChildren();
  evidence.classList.toggle("match", data.interactions.length > 0);
  if (!data.interactions.length) {
    evidence.textContent = data.pairs_checked ? "No matching record in the one-pair demo table." :
      "At least two distinct recognized drugs are needed for a lookup.";
  }
  for (const pair of data.interactions) {
    evidence.append(element("h4", pair.drugs.join(" ↔ ")));
    for (const row of pair.records) {
      evidence.append(element("p", row.description || "No description supplied."));
    }
  }
  const rows = byId("rows");
  rows.replaceChildren();
  for (const m of data.mentions) {
    const row = document.createElement("tr");
    for (const value of [m.mention, m.variant, m.canonical, m.edits]) {
      row.append(element("td", value));
    }
    if (m.edits) row.lastChild.classList.add("edited");
    rows.append(row);
  }
  const unresolved = byId("unresolved");
  unresolved.replaceChildren();
  if (!data.mentions.length) unresolved.append(element("p", "No resolved mentions."));
  for (const item of data.ambiguous) {
    unresolved.append(element("p", item.mention + " is unresolved. Possible matches include " +
      item.candidates.join(", ") + "."));
  }
  byId("status").textContent = "";
  byId("report").hidden = false;
  byId("download").disabled = false;
}

async function check() {
  clear("Checking note…");
  const current = version;
  try {
    const response = await fetch("/api/check", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({text: note.value, max_edits: Number(form.elements.edits.value)})
    });
    if (!response.ok) throw new Error();
    const data = await response.json();
    if (current === version) render(data);
  } catch {
    if (current === version) clear("Could not check the note. Check the local server and try again.");
  }
}

async function reset() {
  clear("Loading example…");
  const current = version;
  try {
    if (!example) {
      const response = await fetch("/api/example");
      if (!response.ok) throw new Error();
      example = (await response.json()).text;
    }
    if (current !== version) return;
    note.value = example;
    form.elements.edits.value = "3";
    await check();
  } catch {
    if (current === version) clear("Could not load the example. Try resetting it.");
  }
}

form.addEventListener("input", () => clear("The input changed. Check the note to update results."));
form.addEventListener("submit", event => {
  event.preventDefault();
  check();
});
byId("reset").onclick = reset;
byId("help").onclick = () => document.querySelector("dialog").showModal();
byId("download").onclick = () => {
  if (!report) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: "application/json"}));
  link.download = "d2d-demo.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
};
reset();
