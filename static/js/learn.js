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

// What's on the notes side: {type: "note"|"subtopic"|"meta", id, mode:
// "write"|"read"}, or null. Set when the frame finishes loading a page.
let right = null;

// How much of the width the LEFT side takes, in % (50 = half each)
let split = Number(layout.dataset.split) || 50;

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
    right: right,
    split: split,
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
  // Start a new note in this resource's subtopic (unless you've already
  // picked one). presetSubtopic is further down, with the notes side.
  presetSubtopic(false);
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
// Each side keeps its size as it moves, so the left side's share swaps too
// (split and setSplit are further down, with the divider).
document.getElementById("swap-sides").addEventListener("click", () => {
  layout.classList.toggle("swapped");
  setSplit(100 - split);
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

// =========================================================================
// The notes side (LG2)
// =========================================================================
// The note (or meta-questions) is shown in a frame: the real note page,
// with ?embed=1. When the frame finishes loading, the page inside tells us
// what it is (its "embed-info"), and the bar above it is set to match.

const frame = document.getElementById("right-frame");
const chooseBox = document.getElementById("right-choose");
const notesBar = document.getElementById("notes-bar");
const modeSwitch = document.getElementById("mode-switch");
const readAllButton = document.getElementById("read-all");
const backButton = document.getElementById("back-to-note");
const switchButton = document.getElementById("switch-right");
const rightError = document.getElementById("right-error");

// The last NOTE shown ({id, mode}), for "← Back to the note"
let lastNote = null;

// Build a page's address: app.py gave us each address with a pretend id
// (data-any-id), which is swapped for the real one here.
function pageAddress(pattern, id) {
  return layout.dataset[pattern].replace(layout.dataset.anyId, id);
}

// The address for what should be on the notes side
function rightAddress(choice) {
  if (choice.type === "note") {
    return pageAddress("notePage", choice.id) + (choice.mode === "read" ? "&mode=read" : "");
  }
  return pageAddress(choice.type === "subtopic" ? "subtopicPage" : "metaPage", choice.id);
}

// Show the choices (New note / Open a note / Meta-questions only) or hide them
function showChoices(open) {
  chooseBox.hidden = !open;
  switchButton.setAttribute("aria-expanded", open);
  if (open) {
    rightError.hidden = true;
    presetSubtopic(true);
  }
}

// A new note starts in the subtopic of the resource you're looking at (if
// it's filed in a subtopic), so it's filed in the right place. always =
// false only fills it in if you haven't chosen one yourself yet.
function presetSubtopic(always) {
  const panel = active && panels.querySelector(`.learn-panel[data-panel="${active}"]`);
  const subtopic = document.getElementById("new-note-subtopic");
  if (panel && panel.dataset.subtopic && (always || !subtopic.value)) {
    subtopic.value = panel.dataset.subtopic;
  }
}

// Show something on the notes side. First the page in the frame finishes
// saving (window.beforeLeaving, see note_editor.js), so nothing is lost and
// the next page shows your latest words.
async function showRight(choice) {
  try {
    const waiting = (frame.contentWindow && frame.contentWindow.beforeLeaving) || [];
    await Promise.all(waiting.map((finish) => finish()));
  } catch (problem) {
    // The page in the frame couldn't be asked: its own last-chance save still runs
  }
  showChoices(false);
  frame.hidden = false;
  frame.src = rightAddress(choice);
}

// Each time the frame loads a page, read what it is and set the bar to match
frame.addEventListener("load", () => {
  let info = null;
  try {
    const block = frame.contentDocument.getElementById("embed-info");
    if (block) info = JSON.parse(block.textContent);
  } catch (problem) {
    info = null;   // not one of our pages (e.g. the empty start page)
  }
  if (!info) return;
  right = { type: info.type, id: info.id, mode: info.mode || "write" };
  if (info.type === "note") lastNote = { id: info.id, mode: info.mode };

  notesBar.hidden = false;
  // ✏️ Write / 📖 Read: only for a WRITTEN note (an uploaded file can only be read)
  modeSwitch.hidden = !(info.type === "note" && info.kind === "text");
  modeSwitch.querySelectorAll("button").forEach((button) => {
    button.classList.toggle("active", button.dataset.mode === right.mode);
    button.setAttribute("aria-pressed", button.dataset.mode === right.mode);
  });
  // 📚 Read all: for a note (its subtopic); ← Back: when reading them all
  readAllButton.hidden = info.type !== "note";
  readAllButton.dataset.subtopic = info.subtopic_id;
  backButton.hidden = !(info.type === "subtopic" && lastNote);
  document.getElementById("full-page").href = info.full_url;
  saveState(false);
});

// ✏️ Write / 📖 Read
modeSwitch.addEventListener("click", (event) => {
  const button = event.target.closest("[data-mode]");
  if (!button || !right || right.type !== "note" || button.dataset.mode === right.mode) return;
  showRight({ type: "note", id: right.id, mode: button.dataset.mode });
});

// 📚 Read all in this subtopic / ← Back to the note
readAllButton.addEventListener("click", () => {
  showRight({ type: "subtopic", id: Number(readAllButton.dataset.subtopic) });
});
backButton.addEventListener("click", () => {
  if (lastNote) showRight({ type: "note", id: lastNote.id, mode: lastNote.mode });
});

// Switch ▾ shows / hides the choices (what's open stays open underneath)
switchButton.addEventListener("click", () => showChoices(chooseBox.hidden));

// Show a message under the choices ("" hides it)
function showRightError(message) {
  rightError.textContent = message;
  rightError.hidden = !message;
}

// 📝 New note: made by app.py, then opened ready to write
document.getElementById("new-note-button").addEventListener("click", async () => {
  const subtopic = Number(document.getElementById("new-note-subtopic").value);
  if (!subtopic) return showRightError("Choose a subtopic for the note first.");
  const titleBox = document.getElementById("new-note-title");
  try {
    const answer = await postJson(layout.dataset.newNoteUrl, { title: titleBox.value, subtopic_id: subtopic });
    titleBox.value = "";
    showRightError("");
    // Add it to "Open a note" too (in its subtopic's group, made if needed)
    const list = document.getElementById("open-note");
    let group = [...list.querySelectorAll("optgroup")].find((g) => g.label === answer.where);
    if (!group) {
      group = document.createElement("optgroup");
      group.label = answer.where;
      list.append(group);
    }
    group.append(new Option(`📝 ${answer.title}`, answer.id));
    showRight({ type: "note", id: answer.id, mode: "write" });
  } catch (problem) {
    showRightError(problem.message);
  }
});

// Pressing Enter in the title box does the same as Create
document.getElementById("new-note-title").addEventListener("keydown", (event) => {
  if (event.key === "Enter") document.getElementById("new-note-button").click();
});

// 📂 Open a note (it opens in Write view; uploaded files show as they are)
document.getElementById("open-note-button").addEventListener("click", () => {
  const id = Number(document.getElementById("open-note").value);
  if (!id) return showRightError("Choose a note first.");
  showRight({ type: "note", id: id, mode: "write" });
});

// ❓ Meta-questions only
document.getElementById("meta-button").addEventListener("click", () => {
  const id = Number(document.getElementById("meta-subtopic").value);
  if (!id) return showRightError("Choose a subtopic first.");
  showRight({ type: "meta", id: id });
});

// =========================================================================
// The divider: resizing the two sides
// =========================================================================
const divider = document.getElementById("learn-divider");
const resourcesSide = layout.querySelector(".learn-resources-side");
const notesSide = layout.querySelector(".learn-notes-side");

// Give each side its share of the width. "split" is the share of whichever
// side is on the LEFT at the moment (it depends on ⇄ Swap).
function applySplit() {
  const swapped = layout.classList.contains("swapped");
  const left = swapped ? notesSide : resourcesSide;
  const rightSide = swapped ? resourcesSide : notesSide;
  // flex: <share> 1 0 means "grow to your share of the room"
  left.style.flex = `${split} 1 0`;
  rightSide.style.flex = `${100 - split} 1 0`;
  divider.setAttribute("aria-valuenow", Math.round(split));
}

// Keep it between 20% and 80%, so neither side can disappear
function setSplit(value) {
  split = Math.min(80, Math.max(20, value));
  applySplit();
}

// Dragging with a mouse, finger or pen ("pointer" events cover all three).
// setPointerCapture keeps the drag going even if the pointer moves fast.
divider.addEventListener("pointerdown", (event) => {
  divider.setPointerCapture(event.pointerId);
  layout.classList.add("resizing");   // see style.css: frames ignore the mouse
});
divider.addEventListener("pointermove", (event) => {
  if (!layout.classList.contains("resizing")) return;
  const box = layout.getBoundingClientRect();
  setSplit(((event.clientX - box.left) / box.width) * 100);
});
function endDrag() {
  if (!layout.classList.contains("resizing")) return;
  layout.classList.remove("resizing");
  saveState(false);   // remember it (if "reopen" is on)
}
divider.addEventListener("pointerup", endDrag);
divider.addEventListener("pointercancel", endDrag);

// Double-click: back to half and half
divider.addEventListener("dblclick", () => {
  setSplit(50);
  saveState(false);
});

// The keyboard: focus the divider (Tab) and press ← or → (5% each time)
divider.addEventListener("keydown", (event) => {
  if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
  event.preventDefault();
  setSplit(split + (event.key === "ArrowLeft" ? -5 : 5));
  saveState(false);
});

// --- 📚 Taken from (LG4) ------------------------------------------------------
// The note in the frame asks this when it saves: "which resource is showing
// right now?" (see note_editor.js). If you've just typed in the note, that
// resource is saved as one of its sources. null when no resource is open.
window.learnActiveResource = () => active;

// --- Starting up ---------------------------------------------------------
// Show the tab that was open last time (if any were reopened)
if (active) show(active);
applySplit();
// Arrived from a 📖 button (?open= / ?note=)? Save what's open now, then tidy
// the address back to plain /learn, so reloading doesn't open it again.
if (layout.dataset.arrived) saveState(false);
if (window.location.search) history.replaceState(null, "", window.location.pathname);
