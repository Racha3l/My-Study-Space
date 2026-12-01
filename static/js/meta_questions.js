// meta_questions.js
// ------------------------------------------------------------------
// Runs the meta-question boxes (templates/meta_box.html), on the
// Meta-questions tab AND in the meta-questions area on each note:
//   1. turns each box's two empty areas into small editors (question and
//      answer), with working toolbars, image pasting and maths,
//   2. AUTOSAVES each box on its own, 1 second after you stop typing
//      (the same idea as notes: see note_editor.js for more detail),
//   3. "+ Add meta-question" makes a new box without reloading the page,
//   4. "Move to Bin" removes a box and offers "Undo",
//   5. (Meta-questions 2) copies a meta-question into the Quiz as a card:
//      "🃏 Add to Flashcards" the first time, then "Copy again…" to choose
//      any area and subtopic.
// It needs tiptap.js, editor_setup.js and editor_tools.js loaded first.
// ------------------------------------------------------------------

(function () {
  // The data block from meta_setup.html: the meta-questions on the page,
  // the address for adding new ones, and (on a note page) the note's id.
  const pageData = JSON.parse(document.getElementById("meta-data").textContent);
  // The list the boxes are in, and where new boxes are added. (A page can
  // also have SEVERAL lists, e.g. the Training ground has one for each
  // question and side: then each "+ Add" button names its own list with
  // data-list="...", and its own empty message with data-empty="...".)
  const list = document.getElementById("meta-list");
  // The blank box that gets copied for each new meta-question.
  const template = document.getElementById("meta-box-template");
  // "No meta-questions yet" (hidden once there's one).
  const emptyMessage = document.getElementById("meta-empty");

  // The grey hint shown in each editor while it's empty.
  const hints = {
    question: "Type a meta-question… e.g. Why does this happen?",
    answer: "Answer it now, or come back to it later…",
  };

  // What each toolbar button does, for a given editor (as in error_entry.js).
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

  // Every box on the page that's set up, so we can save them all when
  // you leave the page. Each one is a "state" object (see setUpBox).
  const allBoxes = [];


  // --- 1. Setting up a box ------------------------------------------------
  // box  = the <article> element
  // item = its saved data (question, answer...) from app.py
  function setUpBox(box, item) {
    // Everything this box needs to remember, kept together in one object.
    const state = {
      box: box,
      editors: {},          // editors.question and editors.answer
      changeCount: 0,       // how many changes have been made...
      savedCount: 0,        // ...and how many of those are saved
      timer: null,          // the 1-second wait before saving
      saving: false,        // a save is on its way right now
      saveAgain: false,     // more changes came in during that save
      subtopicId: item.subtopic_id,   // its own subtopic (the default for copies)
      copies: item.copies || [],      // the quiz cards copied from it
    };

    ["question", "answer"].forEach(function (part) {
      state.editors[part] = new TipTap.Editor({
        element: box.querySelector('[data-editor="' + part + '"]'),
        // The same features as notes (editor_setup.js). Clicking a
        // formula opens the maths box for THIS editor.
        extensions: noteEditorExtensions(
          false,
          (kind, node, pos) => EditorTools.openMathBox(state.editors[part], kind, node, pos),
          hints[part]
        ),
        content: item[part],
        editorProps: {
          // Pasting or dropping images uploads them (like notes).
          handlePaste: function (view, event) {
            const images = EditorTools.imagesIn(event.clipboardData);
            if (images.length === 0) return false;
            images.forEach((file) => uploadImage(state, part, file, null));
            return true;
          },
          handleDrop: function (view, event, slice, moved) {
            const images = EditorTools.imagesIn(event.dataTransfer);
            if (moved || images.length === 0) return false;
            event.preventDefault();
            const place = view.posAtCoords({ left: event.clientX, top: event.clientY });
            images.forEach((file) => uploadImage(state, part, file, place ? place.pos : null));
            return true;
          },
        },
        // Each change: save soon, and check whether it can be copied yet.
        onUpdate: () => {
          scheduleSave(state);
          updateCopyButtons(state);
        },
        // After any change (even moving the cursor), update this editor's
        // toolbar so buttons like Bold look pressed when they're on.
        onTransaction: () => updateToolbar(state, part),
      });
    });

    // The two toolbars in this box. data-for says which editor each controls.
    box.querySelectorAll(".mini-toolbar").forEach(function (toolbar) {
      const part = toolbar.dataset.for;
      toolbar.addEventListener("click", function (event) {
        const button = event.target.closest("button[data-command]");
        if (!button) return;
        if (button.dataset.command === "image") {
          chooseImage(state, part);
        } else {
          // Cursor back in the editor straight away (see training_work.js)
          state.editors[part].view.focus();
          commands[button.dataset.command](state.editors[part]);
        }
      });
      // Don't take the cursor out of the editor when a button is pressed.
      toolbar.addEventListener("mousedown", function (event) {
        if (event.target.closest("button")) event.preventDefault();
      });
    });

    // "Aa Formatting": open or close the toolbar above that editor.
    // The arrow turns from ▸ (closed) to ▾ (open).
    box.querySelectorAll("[data-format-toggle]").forEach(function (button) {
      // Clicking it doesn't take the cursor out of the editor you're in.
      button.addEventListener("mousedown", (event) => event.preventDefault());
      button.addEventListener("click", function () {
        const toolbar = box.querySelector('.mini-toolbar[data-for="' + button.dataset.formatToggle + '"]');
        toolbar.hidden = !toolbar.hidden;
        button.setAttribute("aria-expanded", toolbar.hidden ? "false" : "true");
        button.querySelector("span").textContent = toolbar.hidden ? "▸" : "▾";
      });
    });

    box.querySelector("[data-meta-bin]").addEventListener("click", () => moveToBin(state));

    // Copying into the Quiz (part 5, below).
    box.querySelector("[data-copy-first]").addEventListener("click", () => copyToQuiz(state, {}));
    box.querySelector("[data-copy-again]").addEventListener("click", () => openChooser(state));
    showCopies(state);

    allBoxes.push(state);
    return state;
  }

  // Make one editor's toolbar buttons look pressed when they're switched on.
  function updateToolbar(state, part) {
    const editor = state.editors[part];
    if (!editor) return;   // still starting up
    const toolbar = state.box.querySelector('.mini-toolbar[data-for="' + part + '"]');
    ["bold", "italic", "underline", "highlight", "bulletList", "orderedList"].forEach(function (name) {
      const button = toolbar.querySelector('[data-command="' + name + '"]');
      button.setAttribute("aria-pressed", editor.isActive(name) ? "true" : "false");
    });
  }

  // Show a message in a box's status area. isError turns it red.
  function setStatus(state, message, isError) {
    const status = state.box.querySelector(".meta-status");
    status.textContent = message;
    status.classList.toggle("save-error", Boolean(isError));
  }


  // --- Images ---------------------------------------------------------------
  // One hidden file picker is shared by every 🖼 Image button on the page.
  // imageTarget remembers which box and editor the chosen image goes in.
  const imagePicker = document.getElementById("meta-image-picker");
  let imageTarget = null;

  function chooseImage(state, part) {
    imageTarget = { state: state, part: part };
    imagePicker.click();
  }

  imagePicker.addEventListener("change", function () {
    if (imagePicker.files.length > 0 && imageTarget) {
      uploadImage(imageTarget.state, imageTarget.part, imagePicker.files[0], null);
    }
    imagePicker.value = "";   // so choosing the same file again still works
  });

  // Upload an image into one editor (the work is in editor_tools.js).
  function uploadImage(state, part, file, position) {
    return EditorTools.uploadImage({
      editor: state.editors[part],
      url: state.box.dataset.imageUrl,
      file: file,
      position: position,
      setStatus: (message, isError) => setStatus(state, message, isError),
    });
  }


  // --- 2. Autosave (each box saves on its own) -------------------------------
  function currentContent(state) {
    return {
      question: state.editors.question.getHTML(),
      answer: state.editors.answer.getHTML(),
    };
  }

  function scheduleSave(state) {
    state.changeCount += 1;
    setStatus(state, "Unsaved changes…");
    clearTimeout(state.timer);
    state.timer = setTimeout(() => saveNow(state), 1000);
  }

  // "async" lets us "await" the reply without freezing the page.
  async function saveNow(state) {
    clearTimeout(state.timer);
    if (state.saving) {
      state.saveAgain = true;     // save again once this one finishes
      return;
    }
    state.saving = true;
    const sendingCount = state.changeCount;
    setStatus(state, "Saving…");
    try {
      const response = await fetch(state.box.dataset.saveUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(currentContent(state)),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      state.savedCount = sendingCount;
      showDates(state.box, reply);
      // Answered now? Then the orange "Still needs an answer" goes away.
      state.box.classList.toggle("unanswered", !reply.answered);
      if (state.savedCount === state.changeCount) setStatus(state, "Saved " + reply.saved_at);
    } catch (error) {
      setStatus(state, "Couldn't save. Trying again…", true);
      state.timer = setTimeout(() => saveNow(state), 3000);
    } finally {
      state.saving = false;
      if (state.saveAgain) {
        state.saveAgain = false;
        saveNow(state);
      }
    }
  }

  // Show a box's "Question edited" and "Answer edited" times. A part
  // that hasn't been written yet has no time, so its line stays hidden.
  function showDates(box, item) {
    ["question", "answer"].forEach(function (part) {
      const when = item[part + "_edited"];
      box.querySelector('[data-date="' + part + '"]').textContent = when;
      box.querySelector('[data-date-row="' + part + '"]').hidden = !when;
    });
  }

  // Leaving the page with changes still waiting: send them straight away.
  // sendBeacon still delivers them even though the page is closing.
  window.addEventListener("pagehide", function () {
    allBoxes.forEach(function (state) {
      if (state.changeCount !== state.savedCount) {
        const body = new Blob([JSON.stringify(currentContent(state))], { type: "application/json" });
        navigator.sendBeacon(state.box.dataset.saveUrl, body);
      }
    });
  });

  // The Learning ground asks the page to finish saving before it shows
  // another page in its frame (see learn.js and note_editor.js): keep
  // saving every box with changes until they're all saved (up to 5 seconds).
  window.beforeLeaving = window.beforeLeaving || [];
  window.beforeLeaving.push(async function () {
    const giveUp = Date.now() + 5000;
    const unsaved = () => allBoxes.filter((state) => state.changeCount !== state.savedCount);
    while (unsaved().length && Date.now() < giveUp) {
      await Promise.all(unsaved().filter((state) => !state.saving).map((state) => saveNow(state)));
      if (unsaved().length) await new Promise((done) => setTimeout(done, 150));
    }
  });

  // Ctrl+S saves every box with unsaved changes, straight away.
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "s") {
      event.preventDefault();
      allBoxes.forEach(function (state) {
        if (state.changeCount !== state.savedCount) saveNow(state);
      });
    }
  });


  // --- 3. Adding a meta-question ---------------------------------------------
  // Make a new box from the blank copy, and fill in its details.
  function makeBox(item) {
    const box = template.content.querySelector(".meta-box").cloneNode(true);
    box.dataset.id = item.id;
    box.dataset.saveUrl = item.save_url;
    box.dataset.deleteUrl = item.delete_url;
    box.dataset.restoreUrl = item.restore_url;
    box.dataset.imageUrl = item.image_url;
    box.dataset.copyUrl = item.copy_url;
    box.classList.toggle("unanswered", !item.answered);
    // Where it is (only on the tab; on a note page these aren't in the box).
    const where = box.querySelector("[data-where]");
    if (where) where.textContent = item.where;
    // The Training ground question it's on (only on the Meta-questions tab)
    const questionRow = box.querySelector("[data-on-question]");
    if (questionRow) {
      questionRow.hidden = !item.question_title;
      const link = questionRow.querySelector("a");
      link.textContent = item.question_title;
      link.href = item.question_url;
    }
    const noteRow = box.querySelector("[data-note]");
    if (noteRow) {
      noteRow.hidden = !item.note_title;
      const link = noteRow.querySelector("[data-note-link]");
      link.textContent = item.note_title;
      link.href = item.note_url;
    }
    box.querySelector('[data-date="created"]').textContent = item.created;
    showDates(box, item);
    return box;
  }

  // Each "+ Add meta-question" button. On a note, the new one belongs to
  // the note. On the tab, it goes in the subtopic you're viewing
  // (data-subtopic-id on the button) or the one chosen in the dropdown.
  document.querySelectorAll("[data-meta-add]").forEach(function (button) {
    button.addEventListener("click", async function () {
      // This button's own message area and list (or the page's only ones).
      const message = document.getElementById(button.dataset.status || "meta-add-status");
      const chooser = document.getElementById("meta-new-subtopic");
      const targetList = button.dataset.list ? document.getElementById(button.dataset.list) : list;
      const targetEmpty = button.dataset.empty ? document.getElementById(button.dataset.empty) : emptyMessage;
      let request;
      if (button.dataset.setQuestionId) {
        // On a Training ground question: which question, and which side
        request = { set_question_id: Number(button.dataset.setQuestionId), side: button.dataset.side };
      } else if (pageData.note_id) {
        request = { note_id: pageData.note_id };
      } else {
        const subtopicId = button.dataset.subtopicId || (chooser && chooser.value);
        if (!subtopicId) {
          message.textContent = "Choose a subtopic first.";
          return;
        }
        request = { subtopic_id: Number(subtopicId) };
      }
      button.disabled = true;   // stop double-clicks making two
      try {
        const response = await fetch(pageData.add_url, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(request),
        });
        const reply = await response.json();
        if (!response.ok || !reply.saved) throw new Error(reply.error || "Couldn't add it");
        if (message) message.textContent = "";
        const box = makeBox(reply.item);
        // data-prepend on the button (the Learning ground's "Meta-questions
        // only" list, newest first) puts the new box at the TOP instead
        if (button.dataset.prepend) targetList.prepend(box);
        else targetList.append(box);
        if (targetEmpty) targetEmpty.hidden = true;
        const state = setUpBox(box, reply.item);
        // Scroll to the new box and put the cursor in its question.
        box.scrollIntoView({ behavior: "smooth", block: "center" });
        state.editors.question.commands.focus();
      } catch (error) {
        if (message) message.textContent = "Couldn't add a meta-question: " + error.message;
      } finally {
        button.disabled = false;
      }
    });
  });


  // --- 4. Move to Bin, and Undo -------------------------------------------------
  async function moveToBin(state) {
    // Save anything that's still waiting first, so nothing is lost.
    if (state.changeCount !== state.savedCount) await saveNow(state);
    try {
      const response = await fetch(state.box.dataset.deleteUrl, { method: "POST" });
      if (!response.ok) throw new Error("Bin failed");
    } catch (error) {
      setStatus(state, "Couldn't move it to the Bin. Please try again.", true);
      return;
    }
    // If the "Copy into" chooser is open in this box, close it and keep it
    // on the page (it's shared by every box).
    if (chooserState === state) closeChooser();
    // Remove its editors and stop tracking it.
    state.editors.question.destroy();
    state.editors.answer.destroy();
    allBoxes.splice(allBoxes.indexOf(state), 1);

    // Put a small "Moved to the Bin · Undo" message where the box was.
    const notice = document.createElement("div");
    notice.className = "notice meta-binned";
    notice.innerHTML = '<span>Meta-question moved to the Bin.</span>' +
      '<button type="button" class="button button-secondary button-small">Undo</button>';
    const restoreUrl = state.box.dataset.restoreUrl;
    state.box.replaceWith(notice);

    notice.querySelector("button").addEventListener("click", async function () {
      try {
        // Sending JSON tells app.py to reply with the meta-question.
        const response = await fetch(restoreUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: "{}",
        });
        const reply = await response.json();
        if (!response.ok || !reply.restored) throw new Error("Restore failed");
        // Put a fresh box back exactly where the message is.
        const box = makeBox(reply.item);
        notice.replaceWith(box);
        setUpBox(box, reply.item);
      } catch (error) {
        notice.querySelector("span").textContent = "Couldn't restore it. You can still restore it from the Bin.";
      }
    });
  }


  // --- 5. Copying into the Quiz -----------------------------------------------
  // A copy needs both a question and an answer (a card needs a back).
  // isEmpty is TipTap's own check; an image or formula counts as content.
  function isReady(state) {
    return !state.editors.question.isEmpty && !state.editors.answer.isEmpty;
  }

  // Show the right buttons for this box (see meta_box.html):
  //   no copies yet -> "Add to Flashcards" (greyed out + hint until ready)
  //   copies        -> the list of copies and "Copy again…"
  function updateCopyButtons(state) {
    if (!state.editors.answer) return;   // still starting up
    const ready = isReady(state);
    const hasCopies = state.copies.length > 0;
    const first = state.box.querySelector("[data-copy-first]");
    const again = state.box.querySelector("[data-copy-again]");
    first.hidden = hasCopies;
    first.disabled = !ready;
    again.hidden = !hasCopies;
    again.disabled = !ready;
    state.box.querySelector("[data-copy-hint]").hidden = ready;
  }

  // List the copies, e.g. "✓ In Flashcards › Mitosis · Blurting › Meiosis",
  // each one a link to that card. Built with createElement (not by typing
  // HTML) so a subtopic name can never be mistaken for page code.
  function showCopies(state) {
    const place = state.box.querySelector("[data-copies]");
    place.textContent = "";
    if (state.copies.length > 0) place.append("✓ In ");
    state.copies.forEach(function (copy, index) {
      if (index > 0) place.append(" · ");
      const link = document.createElement("a");
      link.href = copy.url;
      link.textContent = copy.label;
      place.append(link);
    });
    updateCopyButtons(state);
  }

  // Make a copy. choice is {} for the first copy (Flashcards, same
  // subtopic), or {area: ..., subtopic_id: ...} from the chooser.
  async function copyToQuiz(state, choice) {
    // Save first, so the copy has your latest words.
    if (state.changeCount !== state.savedCount) await saveNow(state);
    setStatus(state, "Copying…");
    try {
      const response = await fetch(state.box.dataset.copyUrl, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(choice),
      });
      const reply = await response.json();
      if (!response.ok || !reply.copied) throw new Error(reply.error || "Copy failed");
      state.copies = reply.copies;
      showCopies(state);
      setStatus(state, "Copied to " + reply.label);
    } catch (error) {
      setStatus(state, "Couldn't copy it: " + error.message, true);
    }
  }

  // The "Copy into" chooser. There's one on the page, moved into the box
  // you're copying from. chooserState remembers which box that is.
  const chooser = document.getElementById("meta-copy-chooser");
  const chooserArea = document.getElementById("meta-copy-area");
  const chooserSubtopic = document.getElementById("meta-copy-subtopic");
  let chooserState = null;

  function openChooser(state) {
    chooserState = state;
    // Start on Flashcards and the meta-question's own subtopic.
    chooserArea.value = "flashcards";
    chooserSubtopic.value = String(state.subtopicId);
    state.box.querySelector(".meta-copy").after(chooser);   // put it under the buttons
    chooser.hidden = false;
    chooserArea.focus();
  }

  function closeChooser() {
    chooser.hidden = true;
    chooserState = null;
    document.body.append(chooser);   // keep it safe on the page, out of any box
  }

  document.getElementById("meta-copy-go").addEventListener("click", function () {
    const state = chooserState;
    const choice = { area: chooserArea.value, subtopic_id: Number(chooserSubtopic.value) };
    closeChooser();
    copyToQuiz(state, choice);
  });
  document.getElementById("meta-copy-cancel").addEventListener("click", closeChooser);


  // --- Start: set up every box that's already on the page ---------------------
  // Each item's id matches a box's data-id.
  pageData.items.forEach(function (item) {
    // (Searched for in the whole page, as there may be several lists.)
    const box = document.querySelector('.meta-box[data-id="' + item.id + '"]');
    if (box) setUpBox(box, item);
  });
})();
