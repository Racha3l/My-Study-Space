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
//   5. the arrival notice ("Let's go" closes it, once per task),
//   6. (S4) the pop-ups: "Upcoming:" 5 minutes before the end, "Time's up:
//      ready to move on?" (Yes / No -> Save and leave, Extra time, Pause),
//      Save and leave (also the ×) with its "in progress" screen, ⏭ Skip
//      (with a reason), and ↩ going back to a skipped or done task.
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
  // The timer's target: planned minutes + any extra time. null for a DONE
  // task you went back to: its timer counts the extra time up instead.
  const target = current.target;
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
    if (target === null) {
      // A done task you went back to: "+6:12 (ET)" counting up
      const et = `+${clock(Math.max(0, spent - current.revisit_from))} (ET)`;
      document.querySelectorAll("[data-time]").forEach((place) => (place.textContent = et));
      const bigEt = document.getElementById("now-clock");
      if (bigEt) bigEt.textContent = et;
      return;
    }
    const left = target - spent;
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
    if (state.status === "running") popUps(left);
  }
  // --- 6. The pop-ups (S4) ---------------------------------------------------------------
  const toast = document.getElementById("upcoming-toast");
  const timeup = document.getElementById("timeup");
  let timeupShown = false;
  // Remember (for this browser tab) that a notice was shown, so it shows once
  function onceOnly(key) {
    try {
      if (window.sessionStorage.getItem(key)) return false;
      window.sessionStorage.setItem(key, "1");
    } catch (problem) { /* can't remember: show it anyway */ }
    return true;
  }
  function popUps(left) {
    // ⏰ "Upcoming:" in the last 5 minutes (once per task and target)
    if (toast && left > 0 && left <= 300 && toast.hidden && onceOnly(`upcoming-${current.id}-${target}`)) {
      toast.hidden = false;
      setTimeout(() => (toast.hidden = true), 15000);   // gone after 15 seconds
    }
    // ⏱ Time's up: "Ready to move on?"
    if (timeup && left <= 0 && !timeupShown) {
      timeupShown = true;
      if (toast) toast.hidden = true;
      timeup.hidden = false;
      timeup.querySelector("[data-action='next']").focus();
    }
  }
  document.addEventListener("click", function (event) {
    if (event.target.closest("[data-close-toast]")) toast.hidden = true;
    // "No": show the three choices instead
    if (event.target.closest("[data-timeup-no]")) {
      timeup.querySelector("[data-timeup-ask]").hidden = true;
      timeup.querySelector("[data-timeup-options]").hidden = false;
    }
  });

  // Extra time: +5, +10 or your own number of minutes
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-extra], [data-extra-custom]");
    if (!button) return;
    const minutes = button.dataset.extra ? Number(button.dataset.extra)
                                         : Number(document.getElementById("extra-custom").value);
    const reply = await post(state.urls.extra, { minutes: minutes });
    if (reply.ok) window.location.reload();
    else window.alert(reply.error || "The extra time couldn't be added.");
  });

  // ⏭ Skip: ask why (a reason is required), then on to the next task
  const skipDialog = document.getElementById("skip-dialog");
  document.addEventListener("click", async function (event) {
    if (event.target.closest("[data-skip-open]")) {
      skipDialog.hidden = false;
      document.getElementById("skip-reason").focus();
    }
    if (event.target.closest("[data-skip-cancel]")) skipDialog.hidden = true;
    if (event.target.closest("[data-skip-confirm]")) {
      const reason = document.getElementById("skip-reason").value.trim();
      if (!reason) {
        document.getElementById("skip-error").textContent = "Write why you're skipping it first.";
        return;
      }
      const reply = await post(state.urls.skip, { reason: reason });
      if (reply.ok) window.location.href = reply.url;
      else document.getElementById("skip-error").textContent = reply.error || "That didn't work.";
    }
  });

  // ↩ Go back to a skipped or done task (from the flow panel)
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-revisit]");
    if (!button) return;
    const reply = await post(button.dataset.revisit);
    if (reply.ok) window.location.href = reply.url;
    else window.alert(reply.error || "That didn't work.");
  });

  tick();
  setInterval(tick, 1000);


  // --- 3. Pause, Resume, Done / next, End ------------------------------------------------
  document.addEventListener("click", async function (event) {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const action = button.dataset.action;
    if (action === "leave") {
      // 💾 Save and leave (or the pop-ups' ×): show "in progress" for a
      // moment so you know it's happening, end the session (everything's
      // saved), then show its summary
      document.getElementById("leaving-screen").hidden = false;
      const [reply] = await Promise.all([post(state.urls.end), new Promise((done) => setTimeout(done, 1800))]);
      window.location.href = reply.url || window.location.href;
      return;
    }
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
  // The panel starts just BELOW the session bar, so the bar's ☰ Flow and
  // ⏸ Pause buttons are never covered. (The bar sticks to the top as you
  // scroll, so its bottom edge moves: this runs again on scroll and resize.)
  function placePanel() {
    const bar = document.getElementById("session-bar");
    if (panel && bar) panel.style.top = `${Math.max(0, bar.getBoundingClientRect().bottom)}px`;
  }
  window.addEventListener("scroll", placePanel, { passive: true });
  window.addEventListener("resize", placePanel);
  function showPanel(open) {
    if (!panel) return;
    panel.hidden = !open;
    placePanel();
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
