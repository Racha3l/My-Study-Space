// session_plan.js
// ------------------------------------------------------------------
// Runs a session's plan page (session_plan.html, Phase 5 S1):
//   1. AUTOSAVES the session's details (name, date, start time, focus),
//   2. draws the FLOW (tasks and breaks) from the saved data, and
//      AUTOSAVES each task or break on its own,
//   3. "+ Add task" / "+ Add break", ↑ ↓ to move, ✕ to remove,
//   4. keeps the summary up to date: "Thu 03/12/2026 · 3 tasks · 1 break ·
//      1 h 35 min · 17:00–18:35" (always UK style, whatever the computer's
//      own date and time boxes show).
// The same autosave idea as the rest of the app: wait for a 1-second pause
// in typing, then save in the background (see note_editor.js).
// ------------------------------------------------------------------

(function () {
  const pageData = JSON.parse(document.getElementById("plan-data").textContent);
  const statusText = document.getElementById("save-status");
  const list = document.getElementById("flow-list");
  const flowError = document.getElementById("flow-error");

  // Everything still waiting to be saved, so leaving the page can send it.
  // Each entry is {url, body} (body = a function giving what to send).
  const waiting = new Map();

  function setStatus(element, message, isError) {
    element.textContent = message;
    element.classList.toggle("save-error", Boolean(isError));
  }

  // Send JSON to app.py; gives its reply, or throws its error message.
  async function postJson(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const reply = await response.json();
    if (!response.ok || reply.saved === false) throw new Error(reply.error || "Couldn't save.");
    return reply;
  }


  // --- 1. The session's details ----------------------------------------------
  const details = document.querySelectorAll("[data-detail]");
  let detailsTimer = null;

  function currentDetails() {
    const values = {};
    details.forEach((box) => (values[box.dataset.detail] = box.value));
    return values;
  }

  async function saveDetails() {
    clearTimeout(detailsTimer);
    waiting.delete("details");
    setStatus(statusText, "Saving…");
    try {
      const reply = await postJson(pageData.save_url, currentDetails());
      setStatus(statusText, "Saved " + reply.saved_at);
    } catch (problem) {
      setStatus(statusText, problem.message, true);
    }
  }

  details.forEach(function (box) {
    box.addEventListener("input", function () {
      setStatus(statusText, "Unsaved changes…");
      waiting.set("details", { url: pageData.save_url, body: currentDetails });
      clearTimeout(detailsTimer);
      // Date, time and focus save straight away; the name after a pause
      detailsTimer = setTimeout(saveDetails, box.dataset.detail === "title" ? 1000 : 0);
      updateTotals();   // the start time changes the end time
    });
  });


  // --- 2. The flow: tasks and breaks -----------------------------------------------

  // Make the row for one task or break (from its blank copy), fill it in
  // with the saved data, and set up its buttons and autosave.
  function makeRow(item) {
    const template = document.getElementById(item.kind === "break" ? "break-template" : "task-template");
    const row = template.content.firstElementChild.cloneNode(true);
    row.dataset.id = item.id;
    const state = { item: item, row: row, timer: null };

    // Fill in the boxes (.value, never as HTML, so nothing typed can break the page)
    row.querySelectorAll("[data-field]").forEach(function (box) {
      const value = item[box.dataset.field];
      box.value = value === null || value === undefined ? "" : String(value);
    });
    // To-dos (tasks only)
    const todoList = row.querySelector("[data-todos]");
    if (todoList) (item.todos || []).forEach((todo) => addTodo(state, todo.text, false));
    showSetBox(row);

    // Typing or choosing anything: save this row soon
    row.addEventListener("input", function (event) {
      if (event.target.matches("[data-field='destination']")) showSetBox(row);
      scheduleRowSave(state, event.target.tagName === "SELECT" ? 0 : 1000);
      updateTotals();
    });
    // The row's buttons (one listener for all of them)
    row.addEventListener("click", function (event) {
      const button = event.target.closest("button");
      if (!button) return;
      if (button.dataset.move) moveRow(row, button.dataset.move);
      if (button.hasAttribute("data-remove")) removeRow(state);
      if (button.hasAttribute("data-add-todo")) {
        addTodo(state, "", true);
        scheduleRowSave(state, 1000);
      }
      if (button.hasAttribute("data-remove-todo")) {
        button.closest("li").remove();
        scheduleRowSave(state, 0);
      }
    });
    return row;
  }

  // The "Question set" choice only shows for Training ground tasks
  function showSetBox(row) {
    const setBox = row.querySelector("[data-set-box]");
    if (setBox) setBox.hidden = row.querySelector("[data-field='destination']").value !== "training";
  }

  // Add one to-do line (focus = put the cursor in it)
  function addTodo(state, text, focus) {
    const line = document.getElementById("todo-template").content.firstElementChild.cloneNode(true);
    const box = line.querySelector("[data-todo]");
    box.value = text;
    state.row.querySelector("[data-todos]").append(line);
    if (focus) box.focus();
  }

  // Everything about one row, as app.py saves it
  function rowData(state) {
    const row = state.row;
    const value = (field) => {
      const box = row.querySelector(`[data-field='${field}']`);
      return box ? box.value : undefined;
    };
    const body = { minutes: value("minutes") };
    if (state.item.kind === "task") {
      body.name = value("name");
      body.destination = value("destination");
      body.set_id = value("set_id") ? Number(value("set_id")) : null;
      body.place = value("place");
      body.todos = [...row.querySelectorAll("[data-todo]")]
        .map((box) => ({ text: box.value.trim(), done: false }))
        .filter((todo) => todo.text);
    }
    return body;
  }

  function scheduleRowSave(state, wait) {
    setStatus(statusText, "Unsaved changes…");
    waiting.set(state.item.id, { url: state.item.save_url, body: () => rowData(state) });
    clearTimeout(state.timer);
    state.timer = setTimeout(() => saveRow(state), wait);
  }

  async function saveRow(state) {
    clearTimeout(state.timer);
    waiting.delete(state.item.id);
    const status = state.row.querySelector("[data-status]");
    try {
      const reply = await postJson(state.item.save_url, rowData(state));
      setStatus(status, "");
      setStatus(statusText, "Saved " + reply.saved_at);
    } catch (problem) {
      setStatus(status, problem.message, true);
      setStatus(statusText, "Couldn't save everything", true);
    }
  }

  // ↑ / ↓: move the row, then save the new order
  async function moveRow(row, direction) {
    const other = direction === "up" ? row.previousElementSibling : row.nextElementSibling;
    if (!other) return;
    if (direction === "up") list.insertBefore(row, other);
    else list.insertBefore(other, row);
    numberRows();
    try {
      await postJson(pageData.order_url, { ids: [...list.children].map((r) => Number(r.dataset.id)) });
      setStatus(flowError, "");
    } catch (problem) {
      setStatus(flowError, problem.message, true);
    }
  }

  // ✕: remove a row (asks first if it's a task with anything in it)
  async function removeRow(state) {
    const data = rowData(state);
    const hasContent = state.item.kind === "task" && (data.name || (data.todos && data.todos.length));
    if (hasContent && !window.confirm("Remove this task from the session?")) return;
    clearTimeout(state.timer);
    waiting.delete(state.item.id);
    try {
      await postJson(state.item.delete_url, {});
      state.row.remove();
      numberRows();
      updateTotals();
    } catch (problem) {
      setStatus(flowError, problem.message, true);
    }
  }

  // Number the TASKS 1, 2, 3... (breaks have no number)
  function numberRows() {
    let n = 0;
    list.querySelectorAll(".flow-item").forEach(function (row) {
      row.querySelector("[data-number]").textContent = row.classList.contains("flow-task") ? `${++n}.` : "";
    });
    document.getElementById("flow-empty").hidden = list.children.length > 0;
  }


  // --- 3. Adding tasks and breaks -----------------------------------------------------
  async function addItem(kind) {
    try {
      const reply = await postJson(pageData.add_url, { kind: kind });
      const row = makeRow(reply.item);
      list.append(row);
      numberRows();
      updateTotals();
      setStatus(flowError, "");
      // Put the cursor where you'll type next
      const first = row.querySelector(kind === "task" ? "[data-field='name']" : "[data-field='minutes']");
      first.focus();
    } catch (problem) {
      setStatus(flowError, problem.message, true);
    }
  }
  document.getElementById("add-task").addEventListener("click", () => addItem("task"));
  document.getElementById("add-break").addEventListener("click", () => addItem("break"));


  // --- 4. The totals --------------------------------------------------------------------
  // "Thu 03/12/2026 · 3 tasks · 1 break · 1 h 35 min · 17:00–18:35"
  function minutesText(minutes) {
    const hours = Math.floor(minutes / 60);
    const mins = minutes % 60;
    if (hours && mins) return `${hours} h ${mins} min`;
    return hours ? `${hours} h` : `${mins} min`;
  }
  function updateTotals() {
    const rows = [...list.children];
    const tasks = rows.filter((r) => r.classList.contains("flow-task")).length;
    const breaks = rows.length - tasks;
    const minutes = rows.reduce((sum, r) => sum + (Number(r.querySelector("[data-field='minutes']").value) || 0), 0);
    const parts = [`${tasks} task${tasks === 1 ? "" : "s"}`, `${breaks} break${breaks === 1 ? "" : "s"}`];
    if (minutes) {
      parts.push(minutesText(minutes));
      // The end time: the start time plus the minutes (24-hour clock)
      const start = document.getElementById("session-time").value;
      if (start) {
        const [h, m] = start.split(":").map(Number);
        const end = (h * 60 + m + minutes) % (24 * 60);
        const pad = (n) => String(n).padStart(2, "0");
        parts.push(`${start}–${pad(Math.floor(end / 60))}:${pad(end % 60)}`);
      }
    }
    // The date in UK style, whatever the computer's own date boxes show,
    // e.g. "Thu 03/12/2026" (the date box's value is always "2026-12-03")
    const day = document.getElementById("session-day").value;
    if (day) {
      const [y, mo, d] = day.split("-").map(Number);
      const weekday = new Date(y, mo - 1, d).toLocaleDateString("en-GB", { weekday: "short" });
      parts.unshift(`${weekday} ${String(d).padStart(2, "0")}/${String(mo).padStart(2, "0")}/${y}`);
    }
    document.getElementById("flow-total").textContent = parts.join(" · ");
  }


  // --- 5. The upcoming tasks list (S2) ------------------------------------------------
  // The card is drawn by app.py (upcoming_card.html). After anything
  // changes, it's fetched again and swapped in, so it always shows what's
  // really due. One click listener for the whole card (it gets replaced, so
  // the listener is on the page and checks the click was inside the card).

  const card = () => document.getElementById("upcoming-card");
  const urls = () => document.getElementById("upcoming-urls").dataset;

  // Show a message in the card (isError: red). extra = an element to add
  // after the words (e.g. an Undo button).
  function cardMessage(text, isError, extra) {
    const line = document.getElementById("upcoming-message");
    line.textContent = text;
    line.classList.toggle("save-error", Boolean(isError));
    if (extra) line.append(" ", extra);
  }

  // Fetch the card again and swap it in (the new one is made by app.py from
  // our own template, where every piece of text has been made safe).
  async function refreshCard() {
    const response = await fetch(urls().refresh);
    const holder = document.createElement("div");
    holder.innerHTML = await response.text();
    card().replaceWith(holder.querySelector("#upcoming-card"));
  }

  // An own task's address: the one in the page ends in /0/..., swapped for its id
  const ownUrl = (name, id) => urls()[name].replace("/0/", `/${id}/`);

  document.addEventListener("click", async function (event) {
    const button = event.target.closest("#upcoming-card button");
    if (!button) return;
    try {
      if (button.dataset.add) {
        // + Add: into this session, at the end of the flow
        button.disabled = true;
        const reply = await postJson(urls().add, { source: button.dataset.add });
        list.append(makeRow(reply.item));
        numberRows();
        updateTotals();
        setStatus(statusText, "Saved");
        await refreshCard();
      } else if (button.dataset.reschedule) {
        // 🔁 Reschedule: show (or hide) its date box
        const box = card().querySelector(`[data-reschedule-box="${button.dataset.reschedule}"]`);
        box.hidden = !box.hidden;
      } else if (button.dataset.rescheduleSave) {
        const box = button.closest("[data-reschedule-box]");
        await postJson(urls().reschedule, { source: button.dataset.rescheduleSave, day: box.querySelector("input").value });
        await refreshCard();
        cardMessage("Rescheduled.");
      } else if (button.dataset.done) {
        await postJson(ownUrl("done", button.dataset.done), {});
        await refreshCard();
        cardMessage("Done ✓");
      } else if (button.dataset.delete) {
        // 🗑 Move to the Bin, with Undo
        const reply = await postJson(ownUrl("delete", button.dataset.delete), {});
        await refreshCard();
        const undo = document.createElement("button");
        undo.type = "button";
        undo.className = "button button-secondary button-small";
        undo.textContent = "Undo";
        undo.addEventListener("click", async function () {
          await postJson(reply.undo_url, {});
          await refreshCard();
        });
        cardMessage(`"${reply.name}" was moved to the Bin.`, false, undo);
      } else if (button.id === "own-task-open") {
        // + Your own task: show (or hide) its form
        const form = document.getElementById("own-task-form");
        form.hidden = !form.hidden;
        button.setAttribute("aria-expanded", !form.hidden);
        if (!form.hidden) document.getElementById("own-task-name").focus();
      } else if (button.id === "own-task-save") {
        await postJson(urls().new, {
          name: document.getElementById("own-task-name").value,
          place: document.getElementById("own-task-place").value,
          day: document.getElementById("own-task-day").value,
        });
        await refreshCard();
        cardMessage("Added to the list.");
      }
    } catch (problem) {
      button.disabled = false;
      cardMessage(problem.message, true);
    }
  });

  // --- Leaving the page --------------------------------------------------------------
  // Anything still waiting is sent with sendBeacon, which the browser
  // finishes sending even after the page has closed.
  window.addEventListener("pagehide", function () {
    waiting.forEach(function (entry) {
      navigator.sendBeacon(entry.url, new Blob([JSON.stringify(entry.body())], { type: "application/json" }));
    });
  });

  // --- Starting up: draw the saved flow ------------------------------------------------
  pageData.items.forEach((item) => list.append(makeRow(item)));
  numberRows();
  updateTotals();
})();
