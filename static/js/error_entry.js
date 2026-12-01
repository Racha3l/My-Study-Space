// error_entry.js
// ------------------------------------------------------------------
// Runs an error log entry's page (error_entry.html):
//   1. creates the three small editors (question, mark scheme answer,
//      model answer) and makes their toolbars work,
//   2. AUTOSAVES every field on the page, 1 second after you stop typing
//      (the same idea as notes: see note_editor.js for more detail),
//   3. ticks off the "To finish this entry" checklist after each save.
// ------------------------------------------------------------------

(function () {
  const statusText = document.getElementById("save-status");
  const lastEditedText = document.getElementById("last-edited");
  // The data block app.py put in the page (saved contents and addresses).
  const entryData = JSON.parse(document.getElementById("entry-data").textContent);

  // 📌 Context (TG6b), if the entry has one: shown READ-ONLY (editable:
  // false), with the same editor library, so pictures and line breaks look
  // right. It's never saved from here.
  const contextBox = document.getElementById("view-context");
  if (contextBox) {
    new TipTap.Editor({
      element: contextBox,
      editable: false,
      extensions: noteEditorExtensions(true),
      content: entryData.context,
    });
  }

  // The grey hint shown in each editor while it's empty.
  const hints = {
    question: "Type or paste the question…",
    mark_scheme: "Type or paste the mark scheme answer…",
    model_answer: "Write your model answer…",
  };

  // Show a message in the status area. isError turns it red.
  function setStatus(message, isError) {
    statusText.textContent = message;
    statusText.classList.toggle("save-error", Boolean(isError));
  }


  // --- 1. The three editors ------------------------------------------
  // editors will hold each editor by its field name, e.g. editors.question.
  const editors = {};

  // Object.keys(hints) is ["question", "mark_scheme", "model_answer"].
  Object.keys(hints).forEach(function (field) {
    editors[field] = new TipTap.Editor({
      element: document.getElementById("editor-" + field),
      // The same features as notes (editor_setup.js). Clicking a formula
      // opens the maths box for THIS editor.
      extensions: noteEditorExtensions(
        false,
        (kind, node, pos) => EditorTools.openMathBox(editors[field], kind, node, pos),
        hints[field]
      ),
      content: entryData[field],
      editorProps: {
        // Pasting or dropping images uploads them (like notes).
        handlePaste: function (view, event) {
          const images = EditorTools.imagesIn(event.clipboardData);
          if (images.length === 0) return false;
          images.forEach((file) => uploadImage(field, file, null));
          return true;
        },
        handleDrop: function (view, event, slice, moved) {
          const images = EditorTools.imagesIn(event.dataTransfer);
          if (moved || images.length === 0) return false;
          event.preventDefault();
          const place = view.posAtCoords({ left: event.clientX, top: event.clientY });
          images.forEach((file) => uploadImage(field, file, place ? place.pos : null));
          return true;
        },
      },
      onUpdate: scheduleSave,
      // After any change (even moving the cursor), update this editor's
      // toolbar so buttons like Bold look pressed when they're on.
      onTransaction: () => updateToolbar(field),
    });
  });

  // Upload an image into one of the editors (the work is in editor_tools.js).
  function uploadImage(field, file, position) {
    return EditorTools.uploadImage({
      editor: editors[field],
      url: entryData.image_upload_url,
      file: file,
      position: position,
      setStatus: setStatus,
    });
  }

  // The hidden file picker, shared by all three 🖼 Image buttons.
  // imageTarget remembers which editor the chosen image should go in.
  const imagePicker = document.getElementById("image-picker");
  let imageTarget = "question";
  imagePicker.addEventListener("change", function () {
    if (imagePicker.files.length > 0) uploadImage(imageTarget, imagePicker.files[0], null);
    imagePicker.value = "";
  });

  // What each toolbar button does, for a given editor.
  const commands = {
    bold: (editor) => editor.chain().focus().toggleBold().run(),
    italic: (editor) => editor.chain().focus().toggleItalic().run(),
    underline: (editor) => editor.chain().focus().toggleUnderline().run(),
    highlight: (editor) => editor.chain().focus().toggleHighlight({ color: "#fff3a3" }).run(),
    bulletList: (editor) => editor.chain().focus().toggleBulletList().run(),
    orderedList: (editor) => editor.chain().focus().toggleOrderedList().run(),
    mathInline: (editor) => EditorTools.openMathBox(editor, "inline"),
    mathBlock: (editor) => EditorTools.openMathBox(editor, "block"),
  };

  // Each toolbar has data-for="question" (etc.): the editor it controls.
  document.querySelectorAll(".mini-toolbar").forEach(function (toolbar) {
    const field = toolbar.dataset.for;
    toolbar.addEventListener("click", function (event) {
      const button = event.target.closest("button[data-command]");
      if (!button) return;
      if (button.dataset.command === "image") {
        imageTarget = field;
        imagePicker.click();
      } else {
        commands[button.dataset.command](editors[field]);
      }
    });
    // Don't take the cursor out of the editor when a button is pressed.
    toolbar.addEventListener("mousedown", function (event) {
      if (event.target.closest("button")) event.preventDefault();
    });
  });

  // Make one editor's toolbar buttons look pressed when they're switched on.
  function updateToolbar(field) {
    const editor = editors[field];
    if (!editor) return;   // still starting up
    const toolbar = document.querySelector('.mini-toolbar[data-for="' + field + '"]');
    ["bold", "italic", "underline", "highlight", "bulletList", "orderedList"].forEach(function (name) {
      const button = toolbar.querySelector('[data-command="' + name + '"]');
      button.setAttribute("aria-pressed", editor.isActive(name) ? "true" : "false");
    });
  }


  // --- 2. Autosave --------------------------------------------------------
  // Every other field on the page has data-field="..." naming the column
  // it saves to, e.g. data-field="trigger_note".
  const fields = document.querySelectorAll("[data-field]");

  // Turn a box's text into a whole number, or null if it's empty or not a number.
  function numberOrNull(text) {
    const number = parseInt(text, 10);
    return Number.isNaN(number) ? null : number;
  }

  // Collect everything on the page into one object, ready to send.
  function currentEntry() {
    const data = {
      question: editors.question.getHTML(),
      mark_scheme: editors.mark_scheme.getHTML(),
      model_answer: editors.model_answer.getHTML(),
    };
    fields.forEach(function (box) {
      const name = box.dataset.field;
      if (name === "subtopic_id") {
        data[name] = Number(box.value);
      } else if (name === "error_type_id") {
        data[name] = box.value === "" ? null : Number(box.value);   // "" = no type
      } else if (name === "marks_scored" || name === "marks_available") {
        data[name] = numberOrNull(box.value);
      } else {
        data[name] = box.value;
      }
    });
    return data;
  }

  // The same "is everything saved?" counting as note_editor.js.
  let changeCount = 0;
  let savedCount = 0;
  let saveTimer = null;
  let saving = false;
  let saveAgain = false;

  function scheduleSave() {
    changeCount += 1;
    setStatus("Unsaved changes…");
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveNow, 1000);
  }

  async function saveNow() {
    clearTimeout(saveTimer);
    if (saving) {
      saveAgain = true;
      return;
    }
    saving = true;
    const sendingCount = changeCount;
    setStatus("Saving…");
    try {
      const response = await fetch(entryData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentEntry()),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      savedCount = sendingCount;
      lastEditedText.textContent = reply.last_edited;
      updateChecklist(reply.missing);
      // Once complete, show when its first/next retest is.
      if (reply.next_review) {
        document.getElementById("next-review-note").textContent = "(next review " + reply.next_review + ")";
      }
      if (savedCount === changeCount) setStatus("Saved " + reply.saved_at);
    } catch (error) {
      setStatus("Couldn't save. Trying again…", true);
      saveTimer = setTimeout(saveNow, 3000);
    } finally {
      saving = false;
      if (saveAgain) {
        saveAgain = false;
        saveNow();
      }
    }
  }

  // Typing in any box, or changing any dropdown, schedules a save.
  fields.forEach(function (box) {
    box.addEventListener("input", scheduleSave);
    box.addEventListener("change", scheduleSave);
  });

  // Moving to another subtopic: update the breadcrumb, then save at once.
  const folderSelect = document.getElementById("entry-folder");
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

  // Leaving the page with changes still waiting: send them straight away.
  window.addEventListener("pagehide", function () {
    if (changeCount !== savedCount) {
      const body = new Blob([JSON.stringify(currentEntry())], { type: "application/json" });
      navigator.sendBeacon(entryData.save_url, body);
    }
  });

  // Ctrl+S saves immediately.
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "s") {
      event.preventDefault();
      saveNow();
    }
  });


  // --- 3. The checklist -------------------------------------------------
  // missing is the list app.py sends back, e.g. ["model answer", "trigger"].
  function updateChecklist(missing) {
    const card = document.getElementById("checklist");
    card.querySelectorAll("li[data-part]").forEach(function (item) {
      // A part is "done" (ticked) if it's not in the missing list.
      item.classList.toggle("done", !missing.includes(item.dataset.part));
    });
    const complete = missing.length === 0;
    card.classList.toggle("is-complete", complete);
    card.querySelector(".checklist-done").hidden = !complete;
    card.querySelector(".checklist-todo").hidden = complete;
  }

  // A brand-new entry starts with the cursor in the question.
  if (editors.question.isEmpty) {
    editors.question.commands.focus();
  }
})();
