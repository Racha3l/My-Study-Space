// resource.js
// ------------------------------------------------------------------
// Runs a resource's page (resource.html): AUTOSAVES every box with
// data-field="..." (title, category, filed in, web address, description),
// 1 second after you stop typing, or straight away when a dropdown
// changes. The same idea as notes (see note_editor.js for more detail).
// ------------------------------------------------------------------

(function () {
  const statusText = document.getElementById("save-status");
  const lastEditedText = document.getElementById("last-edited");
  const pageData = JSON.parse(document.getElementById("resource-data").textContent);
  // Every box that saves. data-field says which detail it is.
  const fields = document.querySelectorAll("[data-field]");

  let saveTimer = null;   // the 1-second wait before saving
  let unsaved = false;    // true while there are changes not yet saved

  // Show a message in the status area. isError turns it red.
  function setStatus(message, isError) {
    statusText.textContent = message;
    statusText.classList.toggle("save-error", Boolean(isError));
  }

  // Collect every box into one object, e.g. {title: "...", category: "textbook"}.
  function currentDetails() {
    const details = {};
    fields.forEach((box) => { details[box.dataset.field] = box.value; });
    return details;
  }

  function scheduleSave() {
    unsaved = true;
    setStatus("Unsaved changes…");
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveNow, 1000);
  }

  async function saveNow() {
    clearTimeout(saveTimer);
    setStatus("Saving…");
    try {
      const response = await fetch(pageData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentDetails()),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) {
        // A problem the user can fix (e.g. not a web address): say what it is
        // and DON'T keep retrying, until they change it.
        unsaved = false;
        setStatus(reply.error || "Couldn't save.", true);
        return;
      }
      unsaved = false;
      setStatus("Saved " + reply.saved_at);
      lastEditedText.textContent = reply.last_edited;
      // The address changed between a YouTube video and a website: reload,
      // so the page shows the player (or the link) instead.
      if (reply.reload) window.location.reload();
    } catch (error) {
      // No connection: try again in 3 seconds; your changes stay on the page.
      setStatus("Couldn't save. Trying again…", true);
      saveTimer = setTimeout(saveNow, 3000);
    }
  }

  fields.forEach(function (box) {
    // Typing: save after a 1-second pause. Dropdowns: save straight away.
    box.addEventListener("input", box.tagName === "SELECT" ? saveNow : scheduleSave);
  });

  // Leaving the page with changes still waiting: send them straight away.
  window.addEventListener("pagehide", function () {
    if (unsaved) {
      const body = new Blob([JSON.stringify(currentDetails())], { type: "application/json" });
      navigator.sendBeacon(pageData.save_url, body);
    }
  });
})();
