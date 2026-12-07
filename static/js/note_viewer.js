// note_viewer.js
// ------------------------------------------------------------------
// Used by the "View as one page" page (notes_combined.html) and the
// Compare step of blurting (blurt_subtopic.html).
// Shows each note READ-ONLY, using the same editor library and settings
// as the note editor, so notes look exactly the same as when you wrote them.
// A box with data-box="3" gets item 3 of the list; boxes without it are
// filled in order (the first box gets item 0, and so on).
// ------------------------------------------------------------------

(function () {
  // The notes' contents, put in the page by the template as JSON.
  const contents = JSON.parse(document.getElementById("notes-data").textContent);

  // Every box with the class "note-content" gets one note.
  // forEach goes through them; "index" is 0 for the first box, 1 for the next...
  document.querySelectorAll(".note-content").forEach(function (box, index) {
    new TipTap.Editor({
      element: box,
      editable: false,                         // read-only: no typing
      extensions: noteEditorExtensions(true),  // from editor_setup.js
      // data-box says which item to show (blurting); otherwise its place in order
      content: contents[box.dataset.box !== undefined ? Number(box.dataset.box) : index],
    });
  });
})();
