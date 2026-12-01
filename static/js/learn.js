// ------------------------------------------------------------------
// learn.js: the Learning ground's resources side (learn.html).
// Opens resources in tabs, switches between them and closes them, all
// WITHOUT reloading the page (so a video keeps playing and a PDF keeps its
// place). Whenever what's open changes, it tells app.py, which counts the
// tab as opened and, if "reopen next time" is on, saves it.
// ------------------------------------------------------------------

// The page's parts. "layout" holds the addresses app.py gave us (data-*).
const layout = document.getElementById("learn-layout");
const tabRow = document.getElementById("learn-tabs");
const panels = document.getElementById("learn-panels");
const openBox = document.getElementById("learn-open");
const openToggle = document.getElementById("open-toggle");
const errorLine = document.getElementById("open-error");

// Which resource is showing (its id as a number, or null for none)
let active = Number(layout.dataset.active) || null;

// --- Sending things to app.py -----------------------------------------

// Send JSON to an address and give back the JSON reply. If app.py says
// something went wrong, the reply's "error" is thrown, so it can be shown.
async function postJson(url, data) {
  const reply = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  const answer = await reply.json();
  if (!reply.ok) throw new Error(answer.error || "Something went wrong.");
  return answer;
}

// The ids of the open tabs, in order (left to right)
function openIds() {
  return [...tabRow.querySelectorAll(".learn-tab")].map((tab) => Number(tab.dataset.tab));
}

// Tell app.py what's open. opened = true when a tab was just opened or
// switched to (so it counts as "opened" for Past work).
function saveState(opened) {
  postJson(layout.dataset.stateUrl, {
    tabs: openIds(),
    active: active,
    swapped: layout.classList.contains("swapped"),
    opened: Boolean(opened),
  }).catch(() => {});   // not being saved isn't worth bothering you about
}

// --- Showing tabs -------------------------------------------------------

// Show one resource (and highlight its tab); hide the others. Hidden
// panels stay in the page, so they keep their place.
function show(id) {
  active = id;
  tabRow.querySelectorAll(".learn-tab").forEach((tab) => {
    const on = Number(tab.dataset.tab) === id;
    tab.classList.toggle("active", on);
    // aria-selected tells screen readers which tab is chosen
    tab.querySelector(".learn-tab-title").setAttribute("aria-selected", on);
  });
  panels.querySelectorAll(".learn-panel").forEach((panel) => {
    panel.hidden = Number(panel.dataset.panel) !== id;
  });
}

// Show or hide the "Open a resource" box
function showOpenBox(open) {
  openBox.hidden = !open;
  openToggle.setAttribute("aria-expanded", open);
}

// Make a tab button for a resource (built with textContent, never HTML,
// so a title can't break the page)
function makeTab(item) {
  const tab = document.createElement("span");
  tab.className = "learn-tab";
  tab.dataset.tab = item.id;
  const title = document.createElement("button");
  title.type = "button";
  title.className = "learn-tab-title";
  title.title = item.title;
  title.textContent = `${item.icon} ${item.title}`;
  const close = document.createElement("button");
  close.type = "button";
  close.className = "learn-tab-close";
  close.setAttribute("aria-label", `Close ${item.title}`);
  close.textContent = "×";
  tab.append(title, close);
  // New tabs go just before "+ Open", so "+ Open" stays at the end
  tabRow.insertBefore(tab, openToggle);
}

// Add a tab from app.py's reply (id, title, icon, html), then show it.
// item.html is made by app.py from our own template (learn_panel.html),
// where every piece of text has already been made safe.
function addTab(item) {
  if (!openIds().includes(item.id)) {
    makeTab(item);
    const holder = document.createElement("div");
    holder.innerHTML = item.html;
    panels.append(holder.firstElementChild);
  }
  show(item.id);
  showOpenBox(false);
  saveState(true);
}

// Open a resource by its id (asks app.py for its tab)
async function openResource(id) {
  if (openIds().includes(id)) {   // already open: just switch to it
    show(id);
    showOpenBox(false);
    saveState(true);
    return;
  }
  const reply = await fetch(layout.dataset.tabUrl.replace(/0$/, id));
  const answer = await reply.json();
  if (!reply.ok) throw new Error(answer.error || "That resource couldn't be opened.");
  addTab(answer);
}

// Close a tab: remove it and its viewer, then show a neighbour (or the
// "Open a resource" box if nothing is left open)
function closeTab(id) {
  const ids = openIds();
  const place = ids.indexOf(id);
  tabRow.querySelector(`.learn-tab[data-tab="${id}"]`).remove();
  panels.querySelector(`.learn-panel[data-panel="${id}"]`).remove();
  const left = openIds();
  if (!left.length) {
    active = null;
    showOpenBox(true);
  } else if (active === id) {
    // The tab to its left, or the new first one
    show(left[Math.max(0, place - 1)]);
  }
  saveState(false);
}

// Show a message in the "Open a resource" box ("" hides it)
function showError(message) {
  errorLine.textContent = message;
  errorLine.hidden = !message;
}

// --- Clicks ----------------------------------------------------------------

// One listener for the whole tab row: a title switches, × closes
tabRow.addEventListener("click", (event) => {
  const tab = event.target.closest(".learn-tab");
  if (!tab) return;
  const id = Number(tab.dataset.tab);
  if (event.target.closest(".learn-tab-close")) {
    closeTab(id);
  } else {
    show(id);
    saveState(true);
  }
});

// "+ Open" shows / hides the box
openToggle.addEventListener("click", () => {
  showError("");
  showOpenBox(openBox.hidden);
});

// "Open" (a saved resource)
document.getElementById("open-existing-button").addEventListener("click", () => {
  const id = Number(document.getElementById("open-existing").value);
  if (!id) return showError("Choose a resource first.");
  showError("");
  openResource(id).catch((problem) => showError(problem.message));
});

// The chosen topic or subtopic for a new resource ("" if none chosen yet)
function chosenPlace() {
  return document.getElementById("new-place").value;
}

// "⬆ Upload a file" opens the hidden file picker...
const uploadInput = document.getElementById("upload-input");
document.getElementById("upload-button").addEventListener("click", () => {
  if (!chosenPlace()) return showError("Choose a topic or subtopic to file it in first.");
  uploadInput.click();
});

// ...and once a file is chosen, it's checked and sent
uploadInput.addEventListener("change", async () => {
  const file = uploadInput.files[0];
  if (!file) return;
  uploadInput.value = "";   // so choosing the same file again still works
  if (file.size > Number(layout.dataset.maxMb) * 1024 * 1024) {
    return showError(`That file is too big (the limit is ${layout.dataset.maxMb} MB).`);
  }
  showError("Uploading…");
  // FormData sends a file the same way a normal form would
  const form = new FormData();
  form.append("file", file);
  form.append("place", chosenPlace());
  try {
    const reply = await fetch(layout.dataset.uploadUrl, { method: "POST", body: form });
    const answer = await reply.json();
    if (!reply.ok) throw new Error(answer.error || "The upload didn't work.");
    showError("");
    addSavedOption(answer);
    addTab(answer);
  } catch (problem) {
    showError(problem.message);
  }
});

// "Add link"
const linkInput = document.getElementById("link-input");
async function addLink() {
  if (!chosenPlace()) return showError("Choose a topic or subtopic to file it in first.");
  if (!linkInput.value.trim()) return showError("Paste a web address first.");
  try {
    const answer = await postJson(layout.dataset.linkUrl, { url: linkInput.value, place: chosenPlace() });
    linkInput.value = "";
    showError("");
    addSavedOption(answer);
    addTab(answer);
  } catch (problem) {
    showError(problem.message);
  }
}
document.getElementById("link-button").addEventListener("click", addLink);
// Pressing Enter in the address box does the same
linkInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") addLink();
});

// A newly added resource also goes into the "Open a saved resource" list
// (in a group with its place's name, made if it isn't there yet)
function addSavedOption(item) {
  const list = document.getElementById("open-existing");
  let group = [...list.querySelectorAll("optgroup")].find((g) => g.label === item.where);
  if (!group) {
    group = document.createElement("optgroup");
    group.label = item.where;
    list.append(group);
  }
  group.append(new Option(`${item.icon} ${item.title}`, item.id));
}

// "⇄ Swap sides": the class moves the resources side over (CSS "order"),
// without moving anything in the page, so nothing reloads
document.getElementById("swap-sides").addEventListener("click", () => {
  layout.classList.toggle("swapped");
  saveState(false);
});

// --- "Reopen what you had open next time?" -------------------------------

const rememberSwitch = document.getElementById("remember-switch");
const rememberBox = document.getElementById("remember-box");

// Save the answer (one answer for the whole app, on every device). With
// "yes", what's open now is saved straight away.
async function setRemember(remember) {
  await postJson(layout.dataset.rememberUrl, { remember: remember });
  rememberBox.checked = remember;
  rememberSwitch.hidden = false;
  if (remember) saveState(false);
}

// The one-time question's Yes / No buttons (only there if not asked yet)
document.querySelectorAll("[data-remember]").forEach((button) => {
  button.addEventListener("click", async () => {
    await setRemember(button.dataset.remember === "yes");
    document.getElementById("remember-ask").remove();
  });
});

// The switch at the top
rememberBox.addEventListener("change", () => setRemember(rememberBox.checked));

// --- Starting up ---------------------------------------------------------
// Show the tab that was open last time (if any were reopened)
if (active) show(active);
