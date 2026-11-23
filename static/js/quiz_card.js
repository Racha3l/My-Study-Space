// quiz_card.js
// ------------------------------------------------------------------
// Runs the quiz card page (quiz_card.html):
//   1. the Front and Back editors (with cloze blanks for cloze cards),
//   2. changing the labels and buttons to suit the card type,
//   3. AUTOSAVE of everything, 1 second after you stop (like notes),
//   4. the "Ready / Still needs" box and "Add another".
// ------------------------------------------------------------------

(function () {
  const $ = (id) => document.getElementById(id);
  const cardData = JSON.parse($("card-data").textContent);
  const typeSelect = $("card-type");

  // Show a message in the status area. isError turns it red.
  function setStatus(message, isError) {
    $("save-status").textContent = message;
    $("save-status").classList.toggle("save-error", Boolean(isError));
  }


  // --- 1. The two editors ---------------------------------------------
  const editors = {};
  ["front", "back"].forEach(function (field) {
    // The same features as notes, PLUS cloze blanks (ClozeMark, from
    // cloze_extension.js). concat joins two lists together.
    const extensions = noteEditorExtensions(
      false,
      (kind, node, pos) => EditorTools.openMathBox(editors[field], kind, node, pos),
      field === "front" ? "Type the front of the card…" : "Type the back of the card…"
    ).concat([ClozeMark]);

    editors[field] = new TipTap.Editor({
      element: $("editor-" + field),
      extensions: extensions,
      content: cardData[field],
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
      onTransaction: () => updateToolbar(field),
    });
  });

  function uploadImage(field, file, position) {
    return EditorTools.uploadImage({
      editor: editors[field], url: cardData.image_upload_url,
      file: file, position: position, setStatus: setStatus,
    });
  }

  const imagePicker = $("image-picker");
  let imageTarget = "front";   // which editor the chosen image goes in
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
    // Cloze: a NEW blank gets the next number (its own card to review)...
    newBlank: (editor) => makeBlank(editor, highestClozeNumber(editor) + 1),
    // ...the SAME blank reuses the last number (hidden together).
    sameBlank: (editor) => makeBlank(editor, Math.max(highestClozeNumber(editor), 1)),
    removeBlank: (editor) => editor.chain().focus().unsetCloze().run(),
  };

  // Turn the selected words into blank number N. If nothing is selected,
  // say so (a blank needs some words to hide).
  function makeBlank(editor, number) {
    if (editor.state.selection.empty) {
      setStatus("Select the words to hide first.", true);
      return;
    }
    editor.chain().focus().setCloze(number).run();
  }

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
    toolbar.addEventListener("mousedown", function (event) {
      if (event.target.closest("button")) event.preventDefault();
    });
  });

  // Make toolbar buttons look pressed when they're switched on.
  function updateToolbar(field) {
    const editor = editors[field];
    if (!editor) return;
    const toolbar = document.querySelector('.mini-toolbar[data-for="' + field + '"]');
    ["bold", "italic", "underline", "highlight", "bulletList", "orderedList"].forEach(function (name) {
      toolbar.querySelector('[data-command="' + name + '"]')
        .setAttribute("aria-pressed", editor.isActive(name) ? "true" : "false");
    });
  }


  // --- 2. Labels and buttons for each card type --------------------------
  const typeInfo = {
    basic: {
      front: "Front", back: "Back",
      help: "You'll see the front and try to remember the back.",
    },
    reversed: {
      front: "Front", back: "Back",
      help: "Makes two cards: front → back, AND back → front.",
    },
    cloze: {
      front: "Text", back: "Extra (optional)",
      help: "Select words in the text and click “New blank” to hide them. Each blank number makes its own card; use “Same blank” to hide words together.",
    },
  };

  function showType() {
    const info = typeInfo[typeSelect.value];
    $("front-label").textContent = info.front;
    $("back-label").textContent = info.back;
    $("type-help").textContent = info.help;
    // The cloze buttons only show for cloze cards.
    document.querySelector(".cloze-buttons").hidden = typeSelect.value !== "cloze";
  }
  showType();


  // --- 3. Autosave ---------------------------------------------------------
  const fields = document.querySelectorAll("[data-field]");

  function currentCard() {
    const data = { front: editors.front.getHTML(), back: editors.back.getHTML() };
    fields.forEach(function (box) {
      data[box.dataset.field] = box.dataset.field === "subtopic_id" ? Number(box.value) : box.value;
    });
    return data;
  }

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
    if (saving) { saveAgain = true; return; }
    saving = true;
    const sendingCount = changeCount;
    setStatus("Saving…");
    try {
      const response = await fetch(cardData.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentCard()),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      savedCount = sendingCount;
      $("last-edited").textContent = reply.last_edited;
      updateReady(reply.missing, reply.items);
      if (savedCount === changeCount) setStatus("Saved " + reply.saved_at);
    } catch (error) {
      setStatus("Couldn't save. Trying again…", true);
      saveTimer = setTimeout(saveNow, 3000);
    } finally {
      saving = false;
      if (saveAgain) { saveAgain = false; saveNow(); }
    }
  }

  // Typing in any box or changing any dropdown schedules a save.
  fields.forEach(function (box) {
    box.addEventListener("change", function () {
      if (box.dataset.field === "card_type") showType();
      if (box.dataset.field === "subtopic_id") {
        // Update the breadcrumb to the new folder.
        const chosen = box.selectedOptions[0];
        $("crumb-folder").textContent = chosen.dataset.topicName + " › " + chosen.textContent;
      }
      if (box.dataset.field === "area") {
        const label = box.selectedOptions[0].textContent;
        $("crumb-area").textContent = "Quiz · " + label;
        $("crumb-area").href = cardData.quiz_url + "?area=" + box.value;
      }
      scheduleSave();
      saveNow();   // dropdown changes save straight away
    });
  });

  window.addEventListener("pagehide", function () {
    if (changeCount !== savedCount) {
      const body = new Blob([JSON.stringify(currentCard())], { type: "application/json" });
      navigator.sendBeacon(cardData.save_url, body);
    }
  });

  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "s") {
      event.preventDefault();
      saveNow();
    }
  });


  // --- 4. "Ready" box and "Add another" --------------------------------------
  // missing: e.g. ["back"] or [] when ready; items: how many cards it makes.
  function updateReady(missing, items) {
    const box = $("card-ready");
    const ready = missing.length === 0;
    box.classList.toggle("is-complete", ready);
    box.querySelector(".checklist-done").hidden = !ready;
    box.querySelector(".checklist-todo").hidden = ready;
    $("missing-text").textContent = missing.join(", ");
    $("item-count").textContent = items;
    $("item-plural").textContent = items === 1 ? "" : "s";
  }

  // "Add another": copy the CURRENT folder, area and type into the form.
  $("add-another").addEventListener("submit", function (event) {
    const form = event.currentTarget;
    form.subtopic_id.value = $("card-folder").value;
    form.area.value = $("card-area").value;
    form.card_type.value = typeSelect.value;
  });

  // A new, empty card starts with the cursor on the front.
  if (editors.front.isEmpty) editors.front.commands.focus();
})();
