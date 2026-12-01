// training_setup.js
// ------------------------------------------------------------------
// Runs the question set's set-up page (training_setup.html):
//   1. AUTOSAVES the set's details (name, type, main subtopic, PDFs),
//   2. AUTOSAVES each question row on its own, and shows what each row
//      still needs (e.g. "Needs: marks"),
//   3. "+ Add question" adds a row without reloading; "✕ Remove" removes one,
//   4. the PDF on the left jumps to the page you're typing in a page box.
// The same autosave idea as notes (see note_editor.js for more detail).
// ------------------------------------------------------------------

(function () {
  const pageData = JSON.parse(document.getElementById("setup-data").textContent);
  const statusText = document.getElementById("save-status");
  const list = document.getElementById("question-list");
  const template = document.getElementById("question-template");

  function setStatus(element, message, isError) {
    element.textContent = message;
    element.classList.toggle("save-error", Boolean(isError));
  }


  // --- 1. The set's details ---------------------------------------------------
  // Each box has data-set="title" (etc.). Numbers are sent as numbers; the
  // Answers choice "" means "in the questions PDF" and is sent as null.
  const detailBoxes = document.querySelectorAll("[data-set]");
  let detailTimer = null;
  let detailsUnsaved = false;

  function currentDetails() {
    const details = {};
    detailBoxes.forEach(function (box) {
      const name = box.dataset.set;
      if (name === "title" || name === "category") {
        details[name] = box.value;
      } else if (box.value === "missing") {
        // The answers PDF is missing and nothing new is chosen: send
        // nothing, so it stays as it is
      } else if (box.value === "") {
        if (name === "answers_resource_id") details[name] = null;   // same PDF
        // an empty questions PDF choice ("Missing") isn't sent at all
      } else {
        details[name] = Number(box.value);
      }
    });
    return details;
  }

  async function saveDetails() {
    clearTimeout(detailTimer);
    setStatus(statusText, "Saving…");
    try {
      const response = await fetch(pageData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentDetails()),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) {
        detailsUnsaved = false;
        setStatus(statusText, reply.error || "Couldn't save.", true);
        return;
      }
      detailsUnsaved = false;
      setStatus(statusText, "Saved " + reply.saved_at);
      // A different PDF was chosen: reload, so the viewer shows it.
      if (reply.reload) window.location.reload();
    } catch (error) {
      setStatus(statusText, "Couldn't save. Trying again…", true);
      detailTimer = setTimeout(saveDetails, 3000);
    }
  }

  detailBoxes.forEach(function (box) {
    box.addEventListener("input", function () {
      detailsUnsaved = true;
      setStatus(statusText, "Unsaved changes…");
      clearTimeout(detailTimer);
      // Dropdowns save straight away; typing waits for a 1-second pause.
      detailTimer = setTimeout(saveDetails, box.tagName === "SELECT" ? 0 : 1000);
    });
  });


  // --- 2. Each question row ------------------------------------------------------
  // rows: every row's "state" (its element, and its own save timer), so
  // they can all be saved when you leave the page.
  const rows = [];

  function rowValues(row) {
    // Pages and marks are sent as typed; app.py turns them into numbers
    // (or empty, if they aren't whole numbers of 1 or more).
    const values = {};
    row.element.querySelectorAll("[data-q]").forEach(function (box) {
      values[box.dataset.q] = box.dataset.q === "subtopic_id" ? Number(box.value) : box.value;
    });
    return values;
  }

  // Show "⚠ Needs: ..." or "✓ Ready" for a row, and update the count.
  function showMissing(row, missing) {
    const needs = row.element.querySelector("[data-missing]");
    needs.hidden = missing.length === 0;
    needs.textContent = "⚠ Needs: " + missing.join(", ");
    row.element.querySelector("[data-ready]").hidden = missing.length > 0;
    updateReadyCount();
  }

  function updateReadyCount() {
    const all = list.querySelectorAll(".question-row").length;
    const ready = list.querySelectorAll(".question-row [data-ready]:not([hidden])").length;
    document.getElementById("ready-count").textContent =
      all ? ready + " of " + all + " ready" : "";
    document.getElementById("no-questions").hidden = all > 0;
    // "▶ Start" shows as soon as at least one question is ready
    document.getElementById("start-set").hidden = ready === 0;
  }

  async function saveRow(row) {
    clearTimeout(row.timer);
    const status = row.element.querySelector("[data-status]");
    setStatus(status, "Saving…");
    try {
      const response = await fetch(row.element.dataset.saveUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(rowValues(row)),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      row.unsaved = false;
      setStatus(status, "Saved " + reply.saved_at);
      showMissing(row, reply.missing);
    } catch (error) {
      setStatus(status, "Couldn't save. Trying again…", true);
      row.timer = setTimeout(() => saveRow(row), 3000);
    }
  }

  function setUpRow(element) {
    const row = { element: element, timer: null, unsaved: false };
    element.querySelectorAll("[data-q]").forEach(function (box) {
      box.addEventListener("input", function () {
        row.unsaved = true;
        clearTimeout(row.timer);
        row.timer = setTimeout(() => saveRow(row), box.tagName === "SELECT" ? 0 : 800);
      });
    });
    // Page boxes: show that page in the PDF on the left (part 4).
    element.querySelectorAll("[data-pdf]").forEach(function (box) {
      box.addEventListener("focus", () => showPage(box.dataset.pdf, box.value));
      box.addEventListener("input", () => showPage(box.dataset.pdf, box.value));
    });
    element.querySelector("[data-remove]").addEventListener("click", () => removeRow(row));
    rows.push(row);
    return row;
  }

  list.querySelectorAll(".question-row").forEach(setUpRow);
  updateReadyCount();


  // --- 3. Adding and removing rows ---------------------------------------------------
  document.getElementById("add-question").addEventListener("click", async function (event) {
    const button = event.currentTarget;
    const message = document.getElementById("add-status");
    button.disabled = true;   // stop a double-click adding two
    try {
      // The new row copies the LAST SAVED row, so save any rows with
      // changes still waiting first (e.g. you typed a page a moment ago).
      // Promise.all waits for all of those saves to finish.
      await Promise.all(rows.filter((row) => row.unsaved).map(saveRow));
      const response = await fetch(pageData.add_url, { method: "POST" });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error("Couldn't add it");
      message.textContent = "";
      // Copy the blank row, then fill in what app.py sent back.
      const element = template.content.querySelector(".question-row").cloneNode(true);
      const item = reply.item;
      element.dataset.id = item.id;
      element.dataset.saveUrl = item.save_url;
      element.dataset.deleteUrl = item.delete_url;
      element.querySelectorAll("[data-q]").forEach(function (box) {
        const value = item[box.dataset.q];
        box.value = value === null || value === undefined ? "" : value;
      });
      list.append(element);
      const row = setUpRow(element);
      showMissing(row, item.missing);
      element.querySelector('[data-q="label"]').focus();
    } catch (error) {
      message.textContent = "Couldn't add a question. Please try again.";
    } finally {
      button.disabled = false;
    }
  });

  async function removeRow(row) {
    const label = row.element.querySelector('[data-q="label"]').value || "this question";
    // If it's been marked, say that those marks will be deleted too.
    const attempts = Number(row.element.dataset.attempts || 0);
    const warning = attempts
      ? "\n\nIt has been marked " + attempts + " time" + (attempts === 1 ? "" : "s") + ": those marks will be deleted too."
      : "";
    if (!window.confirm("Remove " + label + " from the set?" + warning)) return;
    try {
      const response = await fetch(row.element.dataset.deleteUrl, { method: "POST" });
      if (!response.ok) throw new Error("Remove failed");
      clearTimeout(row.timer);
      rows.splice(rows.indexOf(row), 1);
      row.element.remove();
      updateReadyCount();
    } catch (error) {
      setStatus(row.element.querySelector("[data-status]"), "Couldn't remove it. Please try again.", true);
    }
  }


  // --- 4. The PDF on the left --------------------------------------------------------
  const viewer = document.getElementById("setup-pdf");
  let shownPdf = "questions";
  let shownPage = null;

  // Show one of the PDFs ("questions" or "answers") at a page. If the
  // answers are in the questions PDF, "answers" pages are in that one.
  // "#page=3" tells the browser's PDF viewer which page to open at; the
  // "?p=3" part makes the browser see a new address, so it really moves.
  function showPage(which, page) {
    if (!viewer) return;
    const url = which === "answers" && pageData.answers_url ? pageData.answers_url : pageData.questions_url;
    const number = parseInt(page, 10);
    const pdfName = url === pageData.answers_url ? "answers" : "questions";
    if (pdfName === shownPdf && (!number || number === shownPage)) return;   // already there
    shownPdf = pdfName;
    shownPage = number || null;
    viewer.src = number ? url + "?p=" + number + "#page=" + number : url;
    // Light up the matching button above the viewer.
    document.querySelectorAll("[data-show-pdf]").forEach(function (button) {
      button.classList.toggle("active", button.dataset.showPdf === pdfName);
    });
  }

  // The "Questions PDF" / "Answers PDF" buttons.
  document.querySelectorAll("[data-show-pdf]").forEach(function (button) {
    button.addEventListener("click", () => showPage(button.dataset.showPdf, null));
  });


  // --- Leaving the page with changes still waiting: send them straight away ---
  window.addEventListener("pagehide", function () {
    if (detailsUnsaved) {
      navigator.sendBeacon(pageData.save_url, new Blob([JSON.stringify(currentDetails())], { type: "application/json" }));
    }
    rows.forEach(function (row) {
      if (row.unsaved) {
        navigator.sendBeacon(row.element.dataset.saveUrl,
          new Blob([JSON.stringify(rowValues(row))], { type: "application/json" }));
      }
    });
  });
})();
