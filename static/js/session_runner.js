// session_runner.js
// ------------------------------------------------------------------
// Runs a study session on EVERY page in a subject (Phase 5, S3), using
// session_bar.html:
//   1. ▶ Start buttons (the header's Start button, the Start panel, and
//      the plan page): only one session can run at a time, so if another
//      is running it asks whether to end that one first,
//   2. the timer: "12:34 left", or "+2:05 over" in red when time's up. It's
//      worked out from the time spent that app.py sent, plus the time since
//      this page loaded (unless the session is paused),
//   3. ⏸ Pause / ▶ Resume, ✓ Done, next task, ■ End session,
//   4. the flow panel (☰ Flow), ticking off to-dos,
//   5. the arrival notice ("Let's go" closes it, once per task).
// ------------------------------------------------------------------

(function () {
  // Send JSON to app.py; gives its reply (with .status), never throws for a
  // refusal (the caller decides what to do).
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


  // --- 1. ▶ Start ------------------------------------------------------------------
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-start]");
    if (!button) return;
    button.disabled = true;
    let reply = await post(button.dataset.start);
    if (reply.status === 409) {
      // Another session is running: only one at a time
      if (window.confirm(`"${reply.other}" is still running. End it and start this session?`)) {
        reply = await post(button.dataset.start, { end_other: true });
      } else {
        button.disabled = false;
        return;
      }
    }
    if (reply.ok && reply.url) {
      window.location.href = reply.url;   // off to the first task
    } else {
      window.alert(reply.error || "The session couldn't be started.");
      button.disabled = false;
    }
  });

  // The rest is only for a page with a running session on it
  const stateBlock = document.getElementById("session-state");
  if (!stateBlock) return;
  const state = JSON.parse(stateBlock.textContent);
  if (!state || !state.current) return;
  const current = state.current;


  // --- 2. The timer ------------------------------------------------------------------
  const loadedAt = Date.now();
  const plannedSeconds = current.minutes * 60;
  // Minutes and seconds as "12:34" (or "1:02:03" past an hour)
  function clock(seconds) {
    const h = Math.floor(seconds / 3600);
    const m = Math.floor((seconds % 3600) / 60);
    const s = seconds % 60;
    const pad = (n) => String(n).padStart(2, "0");
    return h ? `${h}:${pad(m)}:${pad(s)}` : `${m}:${pad(s)}`;
  }
  function tick() {
    const extra = state.status === "running" ? Math.floor((Date.now() - loadedAt) / 1000) : 0;
    const spent = current.seconds + extra;
    const left = plannedSeconds - spent;
    // "12:34 left", or "+2:05 over" once time's up (shown in red by the CSS)
    const text = left >= 0 ? `${clock(left)} left` : `+${clock(-left)} over`;
    document.querySelectorAll("[data-time]").forEach(function (place) {
      place.textContent = text;
      place.classList.toggle("is-over", left < 0);
    });
    // The big timer on the Now screen (if this is that page)
    const big = document.getElementById("now-clock");
    if (big) {
      big.textContent = left >= 0 ? clock(left) : `+${clock(-left)}`;
      big.classList.toggle("is-over", left < 0);
    }
  }
  tick();
  setInterval(tick, 1000);


  // --- 3. Pause, Resume, Done / next, End ------------------------------------------------
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "end" && !window.confirm("End this session now? Any tasks not done go back on the upcoming tasks list.")) return;
    button.disabled = true;
    const reply = await post(state.urls[action]);
    if (!reply.ok) {
      window.alert(reply.error || "That didn't work.");
      button.disabled = false;
      return;
    }
    // Done / End go to the next task's page (or the summary); Pause /
    // Resume just reload this page with the new state
    if (reply.url) window.location.href = reply.url;
    else window.location.reload();
  });


  // --- 4. The flow panel, and to-dos ---------------------------------------------------------
  const panel = document.getElementById("flow-panel");
  function showPanel(open) {
    if (!panel) return;
    panel.hidden = !open;
    document.querySelectorAll("[data-flow-toggle][aria-expanded]").forEach((b) => b.setAttribute("aria-expanded", open));
    // Remembered on this computer (try/catch: storage can be switched off)
    try { window.localStorage.setItem("session-flow-open", open ? "yes" : "no"); } catch (problem) { /* fine */ }
  }
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-flow-toggle]")) showPanel(panel && panel.hidden);
  });
  try { if (window.localStorage.getItem("session-flow-open") === "yes") showPanel(true); } catch (problem) { /* fine */ }

  // Ticking a to-do off (in the flow panel or on the Now screen)
  document.addEventListener("change", async function (event) {
    const box = event.target.closest("[data-todo]");
    if (!box) return;
    const reply = await post(box.dataset.todoUrl, { index: Number(box.dataset.todo), done: box.checked });
    if (!reply.ok) box.checked = !box.checked;   // not saved: put it back
    // Keep any other copy of the same to-do (panel / Now screen) in step
    document.querySelectorAll(`[data-todo="${box.dataset.todo}"][data-todo-url="${box.dataset.todoUrl}"]`)
      .forEach((other) => (other.checked = box.checked));
  });


  // --- 5. The arrival notice --------------------------------------------------------------
  const notice = document.getElementById("arrival-notice");
  if (notice) {
    const closeButton = notice.querySelector("[data-close-notice]");
    closeButton.focus();
    closeButton.addEventListener("click", function () {
      notice.remove();
      post(state.urls.notice);   // don't show it again for this task
    });
  }
})();
