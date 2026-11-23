// note_editor.js
// ------------------------------------------------------------------
// Runs the note editor page (note.html):
//   1. creates the editor and fills it with the saved note,
//   2. makes the toolbar buttons work,
//   3. AUTOSAVES: after you stop typing for 1 second, it sends the note
//      to the server in the background, without reloading the page.
// ------------------------------------------------------------------

// Everything is wrapped in (function () { ... })(); so our variable names
// stay inside this file and can't clash with other scripts on the page.
(function () {
  // --- Find the parts of the page we need -----------------------------
  // document.getElementById finds the element with that id="..." in the HTML.
  // "const" makes a variable that won't be pointed at anything else later.
  const titleInput = document.getElementById("note-title");
  const folderSelect = document.getElementById("note-folder");
  const statusText = document.getElementById("save-status");
  const lastEditedText = document.getElementById("last-edited");
  const toolbar = document.getElementById("toolbar");

  // The data block app.py put in the page: the saved content and the
  // address to send saves to. JSON.parse turns the JSON text into an object.
  const noteData = JSON.parse(document.getElementById("note-data").textContent);

  // --- 1. Create the editor ------------------------------------------
  const editor = new TipTap.Editor({
    element: document.getElementById("editor"),   // where the editor goes
    extensions: noteEditorExtensions(false),       // from editor_setup.js
    content: noteData.content,                     // the saved note (HTML)
    // onUpdate runs every time the text changes: schedule a save.
    onUpdate: scheduleSave,
    // onTransaction runs after ANY change, including just moving the
    // cursor: update the toolbar so it shows what's bold, etc. here.
    onTransaction: updateToolbar,
  });

  // --- 3. Autosave ----------------------------------------------------
  // How we know whether everything is saved:
  //   changeCount goes up by 1 every time you change something.
  //   savedCount is the changeCount of the last successful save.
  // If they're equal, everything is saved.
  // ("let" makes a variable that CAN be changed later.)
  let changeCount = 0;
  let savedCount = 0;
  let saveTimer = null;       // the 1-second countdown before saving
  let saving = false;         // true while a save is on its way
  let saveAgain = false;      // true if more changes arrived during a save

  // Collect the current note into one object, ready to send.
  function currentNote() {
    return {
      title: titleInput.value,
      content: editor.getHTML(),                 // the note as HTML
      subtopic_id: Number(folderSelect.value),   // the folder, as a number
    };
  }

  // Show a message in the status area. isError turns it red.
  function setStatus(message, isError) {
    statusText.textContent = message;
    statusText.classList.toggle("save-error", Boolean(isError));
  }

  // Called after every change: restart the 1-second countdown.
  // If you keep typing, the countdown keeps restarting, so we only
  // save once you pause. This is called "debouncing".
  function scheduleSave() {
    changeCount += 1;
    setStatus("Unsaved changes…");
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveNow, 1000);   // 1000 milliseconds = 1 second
  }

  // Send the note to the server now.
  // "async" lets us use "await": wait for the server's reply without
  // freezing the page.
  async function saveNow() {
    clearTimeout(saveTimer);
    // If a save is already on its way, save again once it's finished.
    if (saving) {
      saveAgain = true;
      return;
    }
    saving = true;
    const sendingCount = changeCount;   // which changes this save includes
    setStatus("Saving…");

    // try/catch: if anything inside "try" fails (e.g. the app isn't
    // running), jump to "catch" instead of crashing.
    try {
      // fetch sends a request to the server in the background.
      const response = await fetch(noteData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentNote()),   // turn the object into JSON text
      });
      const reply = await response.json();     // the JSON app.py sent back
      if (!response.ok || !reply.saved) {
        throw new Error(reply.error || "Save failed");
      }
      savedCount = sendingCount;
      lastEditedText.textContent = reply.last_edited;
      // Only say "Saved" if nothing else changed while this was saving.
      if (savedCount === changeCount) {
        setStatus("Saved " + reply.saved_at);
      }
    } catch (error) {
      // Couldn't save: say so, and try again in 3 seconds.
      // Your writing stays in the editor, so nothing is lost meanwhile.
      setStatus("Couldn't save. Trying again…", true);
      saveTimer = setTimeout(saveNow, 3000);
    } finally {
      // "finally" always runs, whether the save worked or not.
      saving = false;
      if (saveAgain) {
        saveAgain = false;
        saveNow();
      }
    }
  }

  // If you leave the page (close the tab, click a link) while a save is
  // still waiting, send it straight away. sendBeacon is made for this:
  // the browser finishes sending it even after the page has closed.
  window.addEventListener("pagehide", function () {
    if (changeCount !== savedCount) {
      const body = new Blob([JSON.stringify(currentNote())], { type: "application/json" });
      navigator.sendBeacon(noteData.save_url, body);
    }
  });

  // Ctrl+S (or Cmd+S on a Mac) saves immediately, instead of the
  // browser's "Save page" box.
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "s") {
      event.preventDefault();
      saveNow();
    }
  });

  // --- The title ------------------------------------------------------
  // "input" fires on every key typed in the title box.
  titleInput.addEventListener("input", scheduleSave);
  // Pressing Enter in the title jumps down into the note.
  titleInput.addEventListener("keydown", function (event) {
    if (event.key === "Enter") {
      event.preventDefault();
      editor.commands.focus("start");
    }
  });

  // --- The folder (moving the note) -------------------------------------
  folderSelect.addEventListener("change", function () {
    // Update the breadcrumb to the new folder, using the names and links
    // stored on the chosen <option> (its data-... attributes).
    const chosen = folderSelect.selectedOptions[0];
    const crumbTopic = document.getElementById("crumb-topic");
    const crumbSubtopic = document.getElementById("crumb-subtopic");
    crumbTopic.textContent = chosen.dataset.topicName;
    crumbTopic.href = chosen.dataset.topicUrl;
    crumbSubtopic.textContent = chosen.textContent;
    crumbSubtopic.href = chosen.dataset.subtopicUrl;
    // Save the move straight away, without waiting.
    scheduleSave();
    saveNow();
  });

  // --- 2. The toolbar ---------------------------------------------------
  // What each button does. editor.chain() lets us run several commands in
  // a row: .focus() puts the cursor back in the note, then the command,
  // then .run() does it all.
  const buttonActions = {
    bold: () => editor.chain().focus().toggleBold().run(),
    italic: () => editor.chain().focus().toggleItalic().run(),
    underline: () => editor.chain().focus().toggleUnderline().run(),
    strike: () => editor.chain().focus().toggleStrike().run(),
    bulletList: () => editor.chain().focus().toggleBulletList().run(),
    orderedList: () => editor.chain().focus().toggleOrderedList().run(),
    blockquote: () => editor.chain().focus().toggleBlockquote().run(),
    horizontalRule: () => editor.chain().focus().setHorizontalRule().run(),
    undo: () => editor.chain().focus().undo().run(),
    redo: () => editor.chain().focus().redo().run(),
    link: addOrRemoveLink,
  };

  // Links: if the selected text is already a link, remove it.
  // Otherwise ask for the web address and add it.
  function addOrRemoveLink() {
    if (editor.isActive("link")) {
      editor.chain().focus().unsetLink().run();
      return;
    }
    const address = window.prompt("Link address (e.g. https://www.bbc.co.uk/bitesize)");
    if (address) {
      editor.chain().focus().setLink({ href: address }).run();
    }
  }

  // One "click" listener for the whole toolbar. closest() finds the button
  // that was clicked, even if you clicked the <strong> inside it.
  toolbar.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-action]");
    if (button) {
      buttonActions[button.dataset.action]();
    }
  });

  // Stop toolbar buttons taking the cursor away from the note when pressed,
  // so the selected text stays selected.
  toolbar.addEventListener("mousedown", function (event) {
    if (event.target.closest("button")) {
      event.preventDefault();
    }
  });

  // The dropdowns in the toolbar: text style, colour and highlight.
  toolbar.addEventListener("change", function (event) {
    const select = event.target;
    const value = select.value;
    const chain = editor.chain().focus();

    if (select.dataset.action === "block") {
      if (value === "paragraph") {
        chain.setParagraph().run();
      } else {
        chain.setHeading({ level: Number(value) }).run();
      }
    } else if (select.dataset.action === "color") {
      // An empty value means "Text colour" (no colour): remove it.
      value ? chain.setColor(value).run() : chain.unsetColor().run();
    } else if (select.dataset.action === "highlight") {
      value ? chain.setHighlight({ color: value }).run() : chain.unsetHighlight().run();
    }
  });

  // Make the toolbar match where the cursor is: buttons for things that
  // are switched on (e.g. bold) look pressed, and the dropdowns show the
  // current style and colours.
  function updateToolbar() {
    toolbar.querySelectorAll("button[data-action]").forEach(function (button) {
      const action = button.dataset.action;
      // isActive answers questions like "is the text at the cursor bold?"
      const on = ["undo", "redo", "horizontalRule"].includes(action) ? false : editor.isActive(action);
      // aria-pressed tells screen readers (and our CSS) the button is "on".
      button.setAttribute("aria-pressed", on ? "true" : "false");
    });

    const blockSelect = toolbar.querySelector('[data-action="block"]');
    blockSelect.value = "paragraph";
    [1, 2, 3].forEach(function (level) {
      if (editor.isActive("heading", { level: level })) {
        blockSelect.value = String(level);
      }
    });

    // getAttributes reads the colour at the cursor ("" if there isn't one).
    toolbar.querySelector('[data-action="color"]').value =
      editor.getAttributes("textStyle").color || "";
    toolbar.querySelector('[data-action="highlight"]').value =
      editor.getAttributes("highlight").color || "";
  }

  updateToolbar();

  // A brand-new note starts with the title selected, ready to type over
  // "Untitled note". Otherwise, put the cursor at the end of the note.
  if (titleInput.value === "Untitled note" && editor.isEmpty) {
    titleInput.select();
  } else {
    editor.commands.focus("end");
  }
})();
