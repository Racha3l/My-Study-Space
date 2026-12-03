// quick_session.js
// ------------------------------------------------------------------
// The "+ New session" pop-up (Phase 5, S6b), from quick_session.html.
//   - Any button with data-quick-session opens it. On the Schedule, a
//     day's "+" also passes data-day (and clicking an empty time in the
//     Week / Day view passes the day AND the time), so it opens ready to
//     schedule for then.
//   - You add tasks and breaks (each needs its minutes), then:
//       ▶ Start now           -> the session is made and started at once
//                                (it asks first if another one is running)
//       📅 Schedule for later -> shows the date and time; pressing it
//                                again saves it to the schedule
//   - What you type stays in the pop-up if you close it, until the session
//     is made, so nothing is lost.
// ------------------------------------------------------------------

(function () {
  const dialog = document.getElementById("quick-session");
  if (!dialog) return;
  const info = JSON.parse(document.getElementById("quick-session-data").textContent);
  const list = document.getElementById("quick-items");
  const whenBox = dialog.querySelector("[data-quick-when]");
  const errorBox = document.getElementById("quick-error");
  const subjectSelect = document.getElementById("quick-subject");   // only on the Schedule
  const dayBox = document.getElementById("quick-day");
  const timeBox = document.getElementById("quick-time");

  // Send JSON to app.py; gives back its reply (with .status and .ok)
  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
    const reply = await response.json().catch(() => ({}));
    reply.status = response.status;
    reply.ok = response.ok;
    return reply;
  }

  // The subject the session is for: the one chosen on the Schedule, or the
  // only one there is (the subject you're in)
  function subjectId() {
    return subjectSelect ? subjectSelect.value : Object.keys(info.subjects)[0];
  }

  // Show only the chosen subject's focus dropdown (each has its own topics)
  function showFocus() {
    dialog.querySelectorAll(".quick-focus").forEach(function (select) {
      select.hidden = select.dataset.subject !== subjectId();
    });
    // The name box suggests "<Subject> session" until you type your own
    document.getElementById("quick-name").placeholder = `${info.subjects[subjectId()].name} session`;
  }
  if (subjectSelect) subjectSelect.addEventListener("change", showFocus);

  // Add a task or break row (copied from its <template>)
  function addRow(kind) {
    const copy = document.getElementById(`quick-${kind}-row`).content.firstElementChild.cloneNode(true);
    list.appendChild(copy);
    return copy;
  }

  // The next whole hour, as "HH:MM" (the start time suggested for later)
  function nextHour() {
    const hour = (new Date().getHours() + 1) % 24;
    return `${String(hour).padStart(2, "0")}:00`;
  }

  // Under the date and time boxes: the same, the UK way, e.g. "Thu 10/12/2026
  // at 18:30" (the boxes themselves follow the computer's language settings)
  const ukLine = document.getElementById("quick-when-uk");
  function showUkWhen() {
    const [year, month, day] = dayBox.value.split("-");
    if (whenBox.hidden || !year) {
      ukLine.textContent = "";
      return;
    }
    // The weekday's short name (a date made at midday, so it's never the wrong day)
    const weekday = new Date(`${dayBox.value}T12:00`).toLocaleDateString("en-GB", { weekday: "short" });
    ukLine.textContent = `${weekday} ${day}/${month}/${year}` + (timeBox.value ? ` at ${timeBox.value}` : "");
  }
  dayBox.addEventListener("input", showUkWhen);
  timeBox.addEventListener("input", showUkWhen);

  // --- Opening and closing --------------------------------------------------------
  function open(button) {
    // The first time: one empty task, ready to fill in
    if (!list.children.length) addRow("task");
    errorBox.textContent = "";
    dialog.querySelector("[data-quick-form]").hidden = false;
    dialog.querySelector("[data-quick-done]").hidden = true;
    // From a day on the Schedule: go straight to "for later" on that day
    if (button.dataset.day) {
      dayBox.value = button.dataset.day;
      timeBox.value = button.dataset.time || timeBox.value || nextHour();
      whenBox.hidden = false;
    } else {
      dayBox.value = dayBox.value || info.today;
      timeBox.value = timeBox.value || nextHour();
    }
    showFocus();
    showUkWhen();
    dialog.hidden = false;
    document.getElementById("quick-name").focus();
  }
  function close() {
    dialog.hidden = true;   // what you typed stays, for next time
  }
  // Forget everything typed (once the session has been made)
  function clear() {
    list.innerHTML = "";
    document.getElementById("quick-name").value = "";
    dialog.querySelectorAll(".quick-focus").forEach((select) => (select.value = ""));
    whenBox.hidden = true;
    dayBox.value = timeBox.value = "";
    showUkWhen();
  }

  document.addEventListener("click", function (event) {
    const opener = event.target.closest("[data-quick-session]");
    if (opener) {
      // The Start panel is a <details>: close it, so it doesn't sit on top
      const panel = opener.closest("details");
      if (panel) panel.open = false;
      open(opener);
    }
    if (event.target.closest("[data-quick-close]")) close();
    // Clicking the dark area around the pop-up closes it too
    if (event.target === dialog) close();
    const adder = event.target.closest("[data-quick-add]");
    if (adder) {
      const row = addRow(adder.dataset.quickAdd);
      row.querySelector("input").focus();
    }
    const remover = event.target.closest("[data-quick-remove]");
    if (remover) remover.closest(".quick-item").remove();
  });
  // Esc closes it
  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && !dialog.hidden) close();
  });

  // --- Making the session ----------------------------------------------------------
  // Everything typed, in the shape app.py's quick_session route expects
  function collect(start) {
    const focus = dialog.querySelector(`.quick-focus[data-subject="${subjectId()}"]`);
    return {
      title: document.getElementById("quick-name").value,
      focus: focus ? focus.value : "",
      start: start,
      day: dayBox.value,
      time: timeBox.value,
      items: Array.from(list.children).map(function (row) {
        const name = row.querySelector("input.quick-item-name");
        const where = row.querySelector(".quick-item-where");
        return {
          kind: row.dataset.kind,
          name: name ? name.value : "",
          minutes: row.querySelector(".quick-item-minutes").value,
          destination: where ? where.value : "",
        };
      }),
    };
  }

  // ▶ Start now
  dialog.querySelector("[data-quick-start]").addEventListener("click", async function () {
    const button = this;
    errorBox.textContent = "";
    // The timer needs a task to time (checked again by app.py)
    if (!list.querySelector('[data-kind="task"]')) {
      errorBox.textContent = "Add at least one task to start the session.";
      return;
    }
    button.disabled = true;
    const made = await post(info.subjects[subjectId()].url, collect(true));
    if (!made.ok) {
      errorBox.textContent = made.error || "The session couldn't be made.";
      button.disabled = false;
      return;
    }
    clear();   // it's saved now, so the pop-up can start empty next time
    // Start it with the usual Start route. Only one session can run at a
    // time, so if another is running it asks before ending that one.
    let started = await post(made.start_url);
    if (started.status === 409) {
      if (window.confirm(`"${started.other}" is still running. End it and start this session?`)) {
        started = await post(made.start_url, { end_other: true });
      } else {
        // Not started: it waits on its plan page (and the schedule)
        window.location.href = made.plan_url;
        return;
      }
    }
    window.location.href = started.ok ? started.url : made.plan_url;
  });

  // 📅 Schedule for later: the first press shows the date and time boxes;
  // pressing it again saves the session
  dialog.querySelector("[data-quick-later]").addEventListener("click", async function () {
    const button = this;
    errorBox.textContent = "";
    if (whenBox.hidden) {
      whenBox.hidden = false;
      showUkWhen();
      dayBox.focus();
      return;
    }
    button.disabled = true;
    const made = await post(info.subjects[subjectId()].url, collect(false));
    button.disabled = false;
    if (!made.ok) {
      errorBox.textContent = made.error || "The session couldn't be saved.";
      return;
    }
    clear();
    if (info.on_schedule) {
      // On the Schedule: reload, so the new session shows straight away
      window.location.reload();
      return;
    }
    // Anywhere else: say where it went, and stay on this page
    dialog.querySelector("[data-quick-form]").hidden = true;
    dialog.querySelector("[data-quick-done]").hidden = false;
    dialog.querySelector("[data-quick-when-text]").textContent = made.when;
    dialog.querySelector("[data-quick-plan]").href = made.plan_url;
  });


  // --- On the Schedule: click an empty time in the Week or Day view --------------
  // The clicked height in the day's column gives the time, rounded DOWN to
  // the quarter hour (clicking a session's box opens that session instead).
  document.addEventListener("click", function (event) {
    const column = event.target.closest(".grid-column[data-day]");
    if (!column || event.target.closest(".timebox")) return;
    const grid = column.closest(".time-grid");
    const hourHeight = parseFloat(getComputedStyle(grid).getPropertyValue("--hour-height"));
    const fromTop = event.clientY - column.getBoundingClientRect().top;
    const minutes = Number(grid.dataset.firstHour) * 60 + Math.floor((fromTop / hourHeight) * 4) * 15;
    const time = `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
    open({ dataset: { day: column.dataset.day, time: time } });
  });
})();
