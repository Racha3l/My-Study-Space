// editor_tools.js
// ------------------------------------------------------------------
// Tools shared by every page that has editors on it:
//   - the note editor (note_editor.js)
//   - an error log entry, which has THREE editors (error_entry.js)
// Keeping them here means there's one copy to read and fix.
//
//   EditorTools.imagesIn(data)       - picks out image files from a paste or drop
//   EditorTools.uploadImage({...})   - uploads an image and puts it in an editor
//   EditorTools.openMathBox(...)     - opens the maths box for an editor
//
// The maths box itself (the pop-up) is in templates/math_dialog.html,
// which each page includes once.
// ------------------------------------------------------------------

// Everything is built inside a function that runs straight away, and only
// the three tools are handed out (at the bottom), as "EditorTools".
const EditorTools = (function () {

  // --- Images -----------------------------------------------------------

  // From pasted or dropped data, keep only the image files.
  // Array.from turns the browser's file list into a normal list.
  function imagesIn(data) {
    if (!data || !data.files) return [];
    return Array.from(data.files).filter((file) => file.type.startsWith("image/"));
  }

  // Send an image to the server, then put it in the editor.
  // It takes one object with named parts, so it's clear what each one is:
  //   editor    - which editor to put the image in
  //   url       - the address to upload to
  //   file      - the image file
  //   position  - where in the editor, or null for "at the cursor"
  //   setStatus - the page's function for showing messages
  async function uploadImage({ editor, url, file, position, setStatus }) {
    const maxBytes = 10 * 1024 * 1024;   // 10 MB, the same limit as settings.py
    if (file.size > maxBytes) {
      setStatus("That image is too big (the limit is 10 MB).", true);
      return;
    }
    setStatus("Uploading image…");
    // FormData packages a file the same way a normal HTML form would.
    const form = new FormData();
    form.append("image", file);
    try {
      const response = await fetch(url, { method: "POST", body: form });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Upload failed");
      // The image block, pointing at the address the server gave back.
      const imageBlock = { type: "image", attrs: { src: reply.url, size: "medium" } };
      if (position === null) {
        editor.chain().focus().insertContent(imageBlock).run();
      } else {
        editor.chain().focus().insertContentAt(position, imageBlock).run();
      }
      // Inserting changes the editor, so the page's autosave takes it from here.
    } catch (error) {
      setStatus("Couldn't add the image: " + error.message, true);
    }
  }


  // --- The maths box ------------------------------------------------------
  // The parts of the pop-up (from math_dialog.html). If a page doesn't
  // include it, mathBox is null and the maths tools just do nothing.
  const mathBox = document.getElementById("math-dialog");
  const mathInput = document.getElementById("math-input");
  const mathPreview = document.getElementById("math-preview");
  const mathSave = document.getElementById("math-save");
  const mathDelete = document.getElementById("math-delete");

  // What the box is being used for right now:
  //   mathEditor - which editor the formula goes in (a page can have several)
  //   mathKind   - "inline" or "block"
  //   editingPos - where the formula being edited is, or null for a new one
  let mathEditor = null;
  let mathKind = "inline";
  let editingPos = null;

  // Open the box. For a new formula, only editor and kind are given.
  // When you click an existing formula, its node and position are passed too.
  function openMathBox(editor, kind, node, pos) {
    if (!mathBox) return;
    mathEditor = editor;
    mathKind = kind;
    editingPos = node ? pos : null;
    mathInput.value = node ? node.attrs.latex : "";
    document.getElementById("math-dialog-title").textContent =
      (node ? "Edit " : "Insert ") + (kind === "inline" ? "maths (in a line)" : "maths (own line)");
    mathSave.textContent = node ? "Save" : "Insert";
    mathDelete.hidden = !node;          // only show Delete when editing
    updateMathPreview();
    mathBox.showModal();                // open as a pop-up; the page behind is greyed out
    mathInput.focus();
  }

  // Draw the formula in the preview area as you type, using KaTeX.
  function updateMathPreview() {
    if (mathInput.value.trim() === "") {
      mathPreview.textContent = "Type a formula above, or use the buttons.";
      return;
    }
    TipTap.katex.render(mathInput.value, mathPreview, {
      throwOnError: false,               // show mistakes in red instead of failing
      displayMode: mathKind === "block", // bigger and centred for "own line"
    });
  }

  // Insert or Save.
  function saveMath() {
    const latex = mathInput.value.trim();
    if (latex === "") return;
    // The command names depend on the kind, e.g. insertInlineMath / updateBlockMath.
    const kindName = mathKind === "inline" ? "InlineMath" : "BlockMath";
    if (editingPos === null) {
      mathEditor.chain().focus()["insert" + kindName]({ latex: latex }).run();
    } else {
      mathEditor.chain().focus()["update" + kindName]({ latex: latex, pos: editingPos }).run();
    }
    mathBox.close();
  }

  // Set up the box's buttons once, when the page loads (only if it's there).
  if (mathBox) {
    mathInput.addEventListener("input", updateMathPreview);

    // Symbol buttons: add their LaTeX where the cursor is in the formula box.
    mathBox.querySelector(".symbol-buttons").addEventListener("click", function (event) {
      const button = event.target.closest("button[data-latex]");
      if (!button) return;
      // selectionStart/End: where the cursor (or selected text) is in the box.
      const start = mathInput.selectionStart;
      const end = mathInput.selectionEnd;
      const text = mathInput.value;
      let symbol = button.dataset.latex;
      // A command ending in letters (e.g. \pi or \times) needs a space after
      // it, or the next letter you type joins on: "\pir" isn't a command,
      // but "\pi r" is pi times r. The pattern /\\[a-zA-Z]+$/ means
      // "a backslash then letters, at the very end".
      if (/\\[a-zA-Z]+$/.test(symbol)) {
        symbol += " ";
      }
      mathInput.value = text.slice(0, start) + symbol + text.slice(end);
      const after = start + symbol.length;
      mathInput.focus();
      mathInput.setSelectionRange(after, after);   // put the cursor after it
      updateMathPreview();
    });

    mathSave.addEventListener("click", saveMath);
    // Pressing Enter in the formula box also saves.
    mathInput.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
        saveMath();
      }
    });

    mathDelete.addEventListener("click", function () {
      const kindName = mathKind === "inline" ? "InlineMath" : "BlockMath";
      mathEditor.chain().focus()["delete" + kindName]({ pos: editingPos }).run();
      mathBox.close();
    });

    document.getElementById("math-cancel").addEventListener("click", () => mathBox.close());
  }

  // Hand out the three tools.
  return { imagesIn: imagesIn, uploadImage: uploadImage, openMathBox: openMathBox };
})();
