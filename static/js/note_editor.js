// note_editor.js
// ------------------------------------------------------------------
// Runs the note editor page (note.html):
//   1. creates the editor and fills it with the saved note,
//   2. makes the toolbar buttons work,
//   3. AUTOSAVES: after you stop typing for 1 second, it sends the note
//      to the server in the background, without reloading the page.
//   4. (Notes 2) the Insert menu: toggles, columns, maths and images,
//      plus the extra buttons for columns and images. The maths box and
//      image uploading live in editor_tools.js (shared with the error log).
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
    // From editor_setup.js. Clicking a formula opens the maths box
    // (from editor_tools.js) so you can edit it.
    extensions: noteEditorExtensions(false, (kind, node, pos) => EditorTools.openMathBox(editor, kind, node, pos)),
    content: noteData.content,                     // the saved note (HTML)
    // In the Learning ground's 📖 Read view the note can't be typed in
    editable: !noteData.read_only,
    // editorProps: extra behaviour for the editing area itself.
    editorProps: {
      // handleDOMEvents lets us react to normal browser events in the note.
      handleDOMEvents: {
        // Clicking the EMPTY space in a column (below its last line) would
        // normally put the cursor below the whole row of columns. Instead,
        // put it at the end of that column's last line.
        mousedown: function (view, event) {
          // Only when the click landed on the column box itself, not on text.
          if (!event.target.matches('.ProseMirror [data-type="column"]')) return false;
          event.preventDefault();
          // posAtDOM finds the place in the note at the end of the column;
          // -1 steps back inside its last line, so you can type straight away.
          const endOfColumn = view.posAtDOM(event.target, event.target.childNodes.length);
          editor.chain().focus().setTextSelection(endOfColumn - 1).run();
          return true;
        },
      },
      // Pasting: if what you pasted includes images (e.g. a screenshot),
      // upload them instead. "return true" means "we've handled it".
      handlePaste: function (view, event) {
        const images = EditorTools.imagesIn(event.clipboardData);
        if (images.length === 0) return false;   // not images: paste normally
        images.forEach((file) => uploadImage(file, null));
        return true;
      },
      // Dragging a picture file onto the note: upload it where it was dropped.
      // "moved" is true when you're dragging something already IN the note.
      handleDrop: function (view, event, slice, moved) {
        const images = EditorTools.imagesIn(event.dataTransfer);
        if (moved || images.length === 0) return false;
        event.preventDefault();
        // posAtCoords turns the mouse position into a place in the note.
        const dropPlace = view.posAtCoords({ left: event.clientX, top: event.clientY });
        images.forEach((file) => uploadImage(file, dropPlace ? dropPlace.pos : null));
        return true;
      },
    },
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
      // 📚 Taken from (LG4): inside the Learning ground, the resource showing
      // on the other side. app.py saves it as a source if this save changed
      // something. (Elsewhere there's no Learning ground, so it's null.)
      from_resource: learningGroundResource(),
    };
  }

  // Which resource the Learning ground is showing, or null. The Learning
  // ground is the page AROUND this one (window.parent); learn.js gives it
  // learnActiveResource(). try/catch: if anything is odd, just say null.
  function learningGroundResource() {
    try {
      if (window.parent !== window && window.parent.learnActiveResource) {
        return window.parent.learnActiveResource();
      }
    } catch (problem) {
      // not inside the Learning ground
    }
    return null;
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
      // A new source was just linked (📚 Taken from): tell note_sources.js
      // so the line under the title shows it straight away
      if (reply.sources) {
        document.dispatchEvent(new CustomEvent("note-sources", { detail: reply.sources }));
      }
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

  // The Learning ground shows this page in a frame. Before it swaps the
  // note for another page (e.g. ✏️ Write -> 📖 Read), it runs everything in
  // window.beforeLeaving and waits, so the next page shows your latest
  // words. This one keeps saving until every change is saved (giving up
  // after 5 seconds, e.g. if the app has stopped).
  window.beforeLeaving = window.beforeLeaving || [];
  window.beforeLeaving.push(async function () {
    const giveUp = Date.now() + 5000;
    while (changeCount !== savedCount && Date.now() < giveUp) {
      if (!saving) await saveNow();
      // A short wait before checking again (a save may still be on its way)
      if (changeCount !== savedCount) await new Promise((done) => setTimeout(done, 150));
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
      // focus("start") puts the cursor at the start of the note, but TipTap
      // only moves the keyboard there on the next screen refresh, so fast
      // typing could still land in the title. view.focus() moves the
      // keyboard into the note immediately.
      editor.commands.focus("start");
      editor.view.focus();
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
    } else if (select.dataset.action === "insert") {
      insertBlock(value);
      select.value = "";   // set the menu back to "+ Insert"
    }
  });

  // --- 4. The Insert menu (Notes 2) -------------------------------------
  function insertBlock(choice) {
    if (choice === "toggle") {
      insertToggle();
    } else if (choice === "columns2" || choice === "columns3") {
      // insertColumns comes from our columns_extension.js.
      editor.chain().focus().insertColumns(choice === "columns2" ? 2 : 3).run();
      // After inserting, TipTap leaves the cursor at the END of the new row
      // (the last column). Move it to the start of the FIRST column instead.
      // findColumns (also from columns_extension.js) finds the row the cursor
      // is in; +3 steps into columns > first column > its first line.
      const row = findColumns(editor.state);
      if (row) {
        editor.commands.setTextSelection(row.pos + 3);
      }
    } else if (choice === "mathInline") {
      EditorTools.openMathBox(editor, "inline");
    } else if (choice === "mathBlock") {
      EditorTools.openMathBox(editor, "block");
    } else if (choice === "image") {
      // Click the hidden "choose a file" box for you.
      imagePicker.click();
    }
  }


  // Toggles:
  //   - lines selected  -> put them inside a new toggle
  //   - an empty line   -> turn it into a new toggle
  //   - a line of text  -> add a new empty toggle BELOW it
  // Either way, the cursor ends up in the toggle's heading, ready to type.
  function insertToggle() {
    const { selection } = editor.state;
    const $from = selection.$from;
    const lineIsEmpty = $from.parent.content.size === 0;

    if (!selection.empty || lineIsEmpty) {
      // setDetails is TipTap's command: wrap the line(s) in a toggle.
      // Then open it (open: true), so pressing Enter in the heading goes
      // INTO the toggle, like Notion. The open/closed setting is saved.
      editor.chain().focus().setDetails().updateAttributes("details", { open: true }).run();
      return;
    }
    // $from.after() is the position just after the current line.
    const afterLine = $from.after();
    const newToggle = {
      type: "details",
      attrs: { open: true },   // start open, so Enter in the heading goes inside
      content: [
        { type: "detailsSummary" },                                  // the heading
        { type: "detailsContent", content: [{ type: "paragraph" }] }, // the hidden part
      ],
    };
    // +2 steps into: details (1) > its heading (2).
    editor.chain().focus().insertContentAt(afterLine, newToggle).setTextSelection(afterLine + 2).run();
  }


  // --- Images -----------------------------------------------------------
  const imagePicker = document.getElementById("image-picker");

  // When a file is chosen in the file picker, upload it.
  imagePicker.addEventListener("change", function () {
    if (imagePicker.files.length > 0) {
      uploadImage(imagePicker.files[0], null);
    }
    imagePicker.value = "";   // reset, so the same file can be chosen again
  });

  // Upload an image into this note. The real work is done by
  // EditorTools.uploadImage (in editor_tools.js, shared with the error log).
  // position: where to put it (a place in the note), or null for "at the cursor".
  function uploadImage(file, position) {
    return EditorTools.uploadImage({
      editor: editor,
      url: noteData.image_upload_url,
      file: file,
      position: position,
      setStatus: setStatus,
    });
  }


  // --- Extra buttons for columns and images ---------------------------
  const contextBar = document.getElementById("context-bar");

  // What each extra button does.
  const contextActions = {
    "divider-line": () => editor.chain().focus().setColumnsDivider("line").run(),
    "divider-none": () => editor.chain().focus().setColumnsDivider("none").run(),
    "remove-columns": () => editor.chain().focus().removeColumns().run(),
    // updateAttributes changes a setting of the selected block (here, the image).
    "size-small": () => editor.chain().focus().updateAttributes("image", { size: "small" }).run(),
    "size-medium": () => editor.chain().focus().updateAttributes("image", { size: "medium" }).run(),
    "size-full": () => editor.chain().focus().updateAttributes("image", { size: "full" }).run(),
  };

  contextBar.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-context]");
    if (button) contextActions[button.dataset.context]();
  });
  // Like the toolbar: don't take the cursor out of the note when pressed.
  contextBar.addEventListener("mousedown", (event) => event.preventDefault());

  // Show the right extra buttons for where the cursor is. Called from updateToolbar.
  // It finds the elements itself each time (instead of using the variables
  // above) because the editor can call it while it's still starting up,
  // before the lines above have run.
  function updateContextBar() {
    const contextBar = document.getElementById("context-bar");
    const columnsControls = document.getElementById("columns-controls");
    const imageControls = document.getElementById("image-controls");
    const inColumns = editor.isActive("columns");
    const onImage = editor.isActive("image");
    // .hidden = true hides an element; false shows it.
    columnsControls.hidden = !inColumns;
    imageControls.hidden = !onImage;
    contextBar.hidden = !inColumns && !onImage;

    // Show which divider / size is currently chosen, as a pressed button.
    const divider = editor.getAttributes("columns").divider;
    const size = editor.getAttributes("image").size;
    contextBar.querySelectorAll("button[data-context]").forEach(function (button) {
      const name = button.dataset.context;
      const pressed = name === "divider-" + divider || name === "size-" + size;
      button.setAttribute("aria-pressed", pressed ? "true" : "false");
    });
  }


  // (The maths box used to be here. It's now in editor_tools.js, so the
  //  error log's editors can use it too.)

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

    // And the extra buttons for columns and images.
    updateContextBar();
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
