// ------------------------------------------------------------------
// note_cards.js: the tabs under a note (❓ Meta-questions / 🃏 Flashcards)
// and the 🃏 Flashcards area (LG3), on note.html.
//   - "+ New card" asks app.py to make a real quiz card straight away, then
//     opens it in the box, which autosaves through the normal card save
//     address. So nothing you type is ever lost, and the card is in the
//     Quiz from the start ("Incomplete" until both sides are written).
//   - ONE box: "Edit here" on a card in the list swaps it into the box
//     (saving the one that was there first).
//   - "🧩 Cloze card ↗" makes a cloze card and opens its full page in a
//     new tab (blanks are made there).
// Uses the same editor setup as meta-questions (editor_setup.js and
// editor_tools.js, loaded earlier on the page).
// Also used on blurting's Compare step ("Missed something?", Phase 7 B2).
// There the box has no Deck or Subtopic lists (always the Blurting deck
// and the subtopic being blurted: data.area and data.subtopic_id), and
// there are no tabs or meta-questions, so those parts are skipped.
// ------------------------------------------------------------------

(function () {
  const data = JSON.parse(document.getElementById("note-cards-data").textContent);
  const cards = data.cards;      // every card from this note (kept up to date)
  const box = document.getElementById("card-box");
  const list = document.getElementById("cards-list");
  const emptyMessage = document.getElementById("cards-empty");
  const readyText = document.getElementById("card-ready");
  const statusText = document.getElementById("card-status");
  const addStatus = document.getElementById("card-add-status");
  const typeSelect = document.getElementById("card-type");
  const areaSelect = document.getElementById("card-area");
  const subtopicSelect = document.getElementById("card-subtopic");

  // --- The two tabs under the note ------------------------------------------
  // Each button has data-extras-tab="meta" or "cards"; the matching area has
  // data-extras-panel. Only the chosen one is shown.
  // (Blurting has no tabs: then there are no buttons and nothing happens.)
  const tabButtons = document.querySelectorAll(".note-extras-tabs [data-extras-tab]");
  tabButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      tabButtons.forEach((b) => b.classList.toggle("active", b === button));
      document.querySelectorAll("[data-extras-panel]").forEach(function (panel) {
        panel.hidden = panel.dataset.extrasPanel !== button.dataset.extrasTab;
      });
    });
  });

  // The number in "❓ Meta-questions (n)": meta_questions.js adds and removes
  // boxes, so count them whenever the list changes. (Watching ONLY the list,
  // not the whole page, so this can never set itself off.)
  const metaList = document.getElementById("meta-list");
  const metaCount = document.getElementById("meta-count");
  if (metaList && metaCount) {   // only under a note
    new MutationObserver(function () {
      metaCount.textContent = metaList.querySelectorAll(".meta-box").length;
    }).observe(metaList, { childList: true });
  }

  // The deck and subtopic: chosen in the lists under a note, or fixed on
  // blurting (where the lists aren't there)
  function chosenArea() {
    return areaSelect ? areaSelect.value : data.area;
  }
  function chosenSubtopic() {
    return subtopicSelect ? Number(subtopicSelect.value) : data.subtopic_id;
  }

  // --- The card being written --------------------------------------------------
  let current = null;       // the card in the box (one of "cards"), or null
  let changeCount = 0;      // changes made to it...
  let savedCount = 0;       // ...and how many of those are saved
  let saving = false;       // a save is on its way
  let saveAgain = false;    // more changes came in during that save
  let timer = null;         // the 1-second wait before saving
  let loading = false;      // true while a card is being put INTO the editors

  const hints = { front: "The question or prompt…", back: "The answer…" };
  const editors = {};

  // The same buttons as meta-questions' small toolbars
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

  ["front", "back"].forEach(function (side) {
    editors[side] = new TipTap.Editor({
      element: box.querySelector('[data-card-editor="' + side + '"]'),
      extensions: noteEditorExtensions(
        false,
        (kind, node, pos) => EditorTools.openMathBox(editors[side], kind, node, pos),
        hints[side]
      ),
      content: "",
      editorProps: {
        // Pasting or dropping a picture uploads it (like everywhere else)
        handlePaste: function (view, event) {
          const images = EditorTools.imagesIn(event.clipboardData);
          if (images.length === 0) return false;
          images.forEach((file) => uploadImage(side, file, null));
          return true;
        },
        handleDrop: function (view, event, slice, moved) {
          const images = EditorTools.imagesIn(event.dataTransfer);
          if (moved || images.length === 0) return false;
          event.preventDefault();
          const place = view.posAtCoords({ left: event.clientX, top: event.clientY });
          images.forEach((file) => uploadImage(side, file, place ? place.pos : null));
          return true;
        },
      },
      // Typing: save soon (but not while a card is being loaded in)
      onUpdate: () => {
        if (!loading) scheduleSave();
      },
    });
  });

  // The small toolbars, and "Aa Formatting" to open / close them
  box.querySelectorAll(".mini-toolbar").forEach(function (toolbar) {
    const side = toolbar.dataset.for;
    toolbar.addEventListener("click", function (event) {
      const button = event.target.closest("button[data-command]");
      if (!button) return;
      if (button.dataset.command === "image") {
        imageSide = side;
        imagePicker.click();
      } else {
        editors[side].view.focus();   // keep the cursor in the editor
        commands[button.dataset.command](editors[side]);
      }
    });
    // Pressing a button doesn't take the cursor out of the editor
    toolbar.addEventListener("mousedown", function (event) {
      if (event.target.closest("button")) event.preventDefault();
    });
  });
  box.querySelectorAll("[data-format-toggle]").forEach(function (button) {
    button.addEventListener("mousedown", (event) => event.preventDefault());
    button.addEventListener("click", function () {
      const toolbar = box.querySelector('.mini-toolbar[data-for="' + button.dataset.formatToggle + '"]');
      toolbar.hidden = !toolbar.hidden;
      button.setAttribute("aria-expanded", toolbar.hidden ? "false" : "true");
      button.querySelector("span").textContent = toolbar.hidden ? "▸" : "▾";
    });
  });

  // --- Pictures ------------------------------------------------------------------
  const imagePicker = document.getElementById("card-image-picker");
  let imageSide = "front";
  imagePicker.addEventListener("change", function () {
    if (imagePicker.files.length > 0) uploadImage(imageSide, imagePicker.files[0], null);
    imagePicker.value = "";   // so choosing the same file again still works
  });
  function uploadImage(side, file, position) {
    if (!current) return;
    return EditorTools.uploadImage({
      editor: editors[side],
      url: current.image_url,
      file: file,
      position: position,
      setStatus: (message, isError) => setStatus(message, isError),
    });
  }

  // --- Showing things -------------------------------------------------------------
  function setStatus(message, isError) {
    statusText.textContent = message;
    statusText.classList.toggle("save-error", Boolean(isError));
  }

  // "Incomplete: needs a back" (amber) or "✓ Ready: in the Quiz" (green)
  function showReady(card) {
    const ready = card.missing.length === 0;
    readyText.textContent = ready ? "✓ Ready: in the Quiz" : "Incomplete: needs a " + card.missing.join(" and a ");
    readyText.className = ready ? "status status-secured" : "incomplete";
  }

  // The list of this note's cards. Built with textContent (never as HTML),
  // so a card's words can't break the page.
  function drawList() {
    list.textContent = "";
    cards.forEach(function (card) {
      const row = document.createElement("li");
      if (current && card.id === current.id) row.classList.add("is-current");
      const words = document.createElement("span");
      words.className = "note-card-words";
      words.textContent = card.label || "(no front yet)";
      const deck = document.createElement("span");
      deck.className = "chip";
      deck.textContent = (data.areas[card.area] || card.area) +
        (card.card_type === "reversed" ? " · reversed" : card.card_type === "cloze" ? " · cloze" : "");
      const state = document.createElement("span");
      state.className = card.missing.length ? "incomplete small" : "status status-secured small";
      state.textContent = card.missing.length ? "Incomplete" : "Ready";
      row.append(words, " ", deck, " ", state, " ");
      // Basic / reversed cards can be edited right here; cloze on its own page
      if (card.card_type !== "cloze" && !(current && card.id === current.id)) {
        const edit = document.createElement("button");
        edit.type = "button";
        edit.className = "link-button small";
        edit.textContent = "Edit here";
        edit.addEventListener("click", () => openCard(card));
        row.append(edit, " · ");
      }
      const open = document.createElement("a");
      open.href = card.url;
      open.target = "_blank";
      open.rel = "noopener";
      open.className = "small";
      open.textContent = "Open ↗";
      row.append(open);
      list.append(row);
    });
    emptyMessage.hidden = cards.length > 0;
    const count = document.getElementById("cards-count");
    if (count) count.textContent = cards.length;
  }

  // Put a card into the box. The card that was there is saved first.
  async function openCard(card) {
    await finishSaving();
    current = card;
    loading = true;   // putting text in isn't "typing", so don't save it again
    editors.front.commands.setContent(card.front || "");
    editors.back.commands.setContent(card.back || "");
    loading = false;
    changeCount = savedCount = 0;
    typeSelect.value = card.card_type;
    if (areaSelect) areaSelect.value = card.area;
    if (subtopicSelect) subtopicSelect.value = String(card.subtopic_id);
    document.getElementById("card-open").href = card.url;
    box.hidden = false;
    setStatus("");
    showReady(card);
    drawList();
  }

  // --- Autosave ---------------------------------------------------------------------
  function scheduleSave() {
    if (!current) return;
    changeCount += 1;
    setStatus("Unsaved changes…");
    clearTimeout(timer);
    timer = setTimeout(saveNow, 1000);
  }

  // Everything about the card as it is now
  function currentCard() {
    return {
      front: editors.front.getHTML(),
      back: editors.back.getHTML(),
      card_type: typeSelect.value,
      area: chosenArea(),
      subtopic_id: chosenSubtopic(),
    };
  }

  async function saveNow() {
    clearTimeout(timer);
    if (!current) return;
    if (saving) {
      saveAgain = true;     // save again once this one has finished
      return;
    }
    saving = true;
    const card = current;              // the card this save is for
    const sendingCount = changeCount;
    const body = currentCard();
    setStatus("Saving…");
    try {
      const response = await fetch(card.save_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      // Keep our copy of the card in step, for the list
      Object.assign(card, body, { missing: reply.missing, label: plainText(body.front) });
      if (card === current) {
        savedCount = sendingCount;
        if (savedCount === changeCount) setStatus("Saved " + reply.saved_at);
        showReady(card);
      }
      drawList();
    } catch (error) {
      setStatus("Couldn't save. Trying again…", true);
      timer = setTimeout(saveNow, 3000);
    } finally {
      saving = false;
      // More changes came in while saving? Save those too.
      if (saveAgain) {
        saveAgain = false;
        saveNow();
      }
    }
  }

  // The front's words without formatting, for the list (cut to 70 letters)
  function plainText(html) {
    const holder = document.createElement("div");
    holder.innerHTML = html;   // only used to READ the text; never shown
    const text = holder.textContent.trim();
    return text.length > 70 ? text.slice(0, 69) + "…" : text;
  }

  // Keep saving until everything is saved (up to 5 seconds)
  async function finishSaving() {
    const giveUp = Date.now() + 5000;
    while (current && changeCount !== savedCount && Date.now() < giveUp) {
      if (!saving) await saveNow();
      if (changeCount !== savedCount) await new Promise((done) => setTimeout(done, 150));
    }
  }

  // Type, deck and subtopic save straight away
  // (filter leaves out the lists that aren't on the page, on blurting)
  [typeSelect, areaSelect, subtopicSelect].filter(Boolean).forEach(function (select) {
    select.addEventListener("change", function () {
      scheduleSave();
      saveNow();
    });
  });

  // The Learning ground waits for this before showing another page (see
  // note_editor.js), and leaving the page sends anything waiting.
  window.beforeLeaving = window.beforeLeaving || [];
  window.beforeLeaving.push(finishSaving);
  window.addEventListener("pagehide", function () {
    if (current && changeCount !== savedCount) {
      navigator.sendBeacon(current.save_url, new Blob([JSON.stringify(currentCard())], { type: "application/json" }));
    }
  });

  // --- Making cards ----------------------------------------------------------------
  // Ask app.py for a new card. It starts with the same type, deck and
  // subtopic as the card in the box (or Basic, Flashcards and the note's
  // subtopic for the first one).
  async function makeCard(cardType) {
    addStatus.textContent = "";
    await finishSaving();
    const response = await fetch(data.new_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        card_type: cardType,
        area: current ? chosenArea() : data.area || "flashcards",
        subtopic_id: current ? chosenSubtopic() : data.subtopic_id,
      }),
    });
    const reply = await response.json();
    if (!response.ok) throw new Error(reply.error || "Couldn't make a card");
    cards.push(reply.card);
    return reply.card;
  }

  // + New card: opens it in the box, cursor on the front
  document.getElementById("card-new").addEventListener("click", async function (event) {
    const button = event.currentTarget;
    button.disabled = true;   // stop double-clicks making two
    try {
      const card = await makeCard(current ? typeSelect.value : "basic");
      await openCard(card);
      editors.front.commands.focus();
    } catch (error) {
      addStatus.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });

  // 🧩 Cloze card: made here (linked to the note), finished on its own page.
  // The new tab is opened BEFORE asking app.py, because browsers block tabs
  // opened later (after waiting); then it's sent to the card's address.
  document.getElementById("card-cloze").addEventListener("click", async function () {
    const tab = window.open("", "_blank");
    try {
      const card = await makeCard("cloze");
      if (tab) tab.location.href = card.url;
      drawList();
    } catch (error) {
      if (tab) tab.close();
      addStatus.textContent = error.message;
    }
  });

  // Starting up: list the cards already made from this note
  drawList();
})();
