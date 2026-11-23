// note_file.js
// ------------------------------------------------------------------
// Runs the page for an UPLOADED file note (note_file.html).
// There's no editor here, but the title and the folder still autosave,
// exactly like on a written note: rename by typing in the title, move
// with the Folder dropdown. (It uses the same save address as written
// notes; app.py keeps the note's content as it is.)
// ------------------------------------------------------------------

(function () {
  const titleInput = document.getElementById("note-title");
  const folderSelect = document.getElementById("note-folder");
  const statusText = document.getElementById("save-status");
  const lastEditedText = document.getElementById("last-edited");
  const noteData = JSON.parse(document.getElementById("note-data").textContent);

  let saveTimer = null;    // the 1-second wait before saving
  let unsaved = false;     // true while there are changes not yet saved

  // Show a message in the status area. isError turns it red.
  function setStatus(message, isError) {
    statusText.textContent = message;
    statusText.classList.toggle("save-error", Boolean(isError));
  }

  // The title and folder, ready to send.
  function currentNote() {
    return { title: titleInput.value, subtopic_id: Number(folderSelect.value) };
  }

  // After a change, wait 1 second, then save (see note_editor.js for more
  // about this "debouncing").
  function scheduleSave() {
    unsaved = true;
    setStatus("Unsaved changes…");
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveNow, 1000);
  }

  // Send the title and folder to the server in the background.
  async function saveNow() {
    clearTimeout(saveTimer);
    setStatus("Saving…");
    try {
      const response = await fetch(noteData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentNote()),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      unsaved = false;
      setStatus("Saved " + reply.saved_at);
      lastEditedText.textContent = reply.last_edited;
    } catch (error) {
      // Try again in 3 seconds; the title stays in the box meanwhile.
      setStatus("Couldn't save. Trying again…", true);
      saveTimer = setTimeout(saveNow, 3000);
    }
  }

  titleInput.addEventListener("input", scheduleSave);

  // Moving: update the breadcrumb, then save straight away.
  folderSelect.addEventListener("change", function () {
    const chosen = folderSelect.selectedOptions[0];
    const crumbTopic = document.getElementById("crumb-topic");
    const crumbSubtopic = document.getElementById("crumb-subtopic");
    crumbTopic.textContent = chosen.dataset.topicName;
    crumbTopic.href = chosen.dataset.topicUrl;
    crumbSubtopic.textContent = chosen.textContent;
    crumbSubtopic.href = chosen.dataset.subtopicUrl;
    saveNow();
  });

  // Leaving the page with a change still waiting: send it straight away.
  window.addEventListener("pagehide", function () {
    if (unsaved) {
      const body = new Blob([JSON.stringify(currentNote())], { type: "application/json" });
      navigator.sendBeacon(noteData.save_url, body);
    }
  });
})();
