// note_viewer.js
// ------------------------------------------------------------------
// Used by the "View as one page" page (notes_combined.html).
// Shows each note READ-ONLY, using the same editor library and settings
// as the note editor, so notes look exactly the same as when you wrote them.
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
      content: contents[index],
    });
  });
})();
