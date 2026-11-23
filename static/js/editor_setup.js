// editor_setup.js
// ------------------------------------------------------------------
// The list of features ("extensions") the note editor uses.
// It's in its own file because TWO pages use it:
//   - the note editor (note_editor.js), where you can type, and
//   - the "View as one page" page (note_viewer.js), which is read-only.
// Keeping one list means both pages always show notes the same way.
// When we add toggles, columns, maths and images (Notes 2), they go here.
// ------------------------------------------------------------------

// "function" creates a named set of instructions, like "def" in Python.
// readOnly is true on the viewer page and false in the editor.
function noteEditorExtensions(readOnly) {
  // TipTap is the library loaded from static/vendor/tiptap/tiptap.js.
  // TipTap.StarterKit, TipTap.Color etc. are the features it contains.
  const extensions = [
    // The basics: paragraphs, headings, bold, italic, underline, lists,
    // quotes, dividing lines, links, undo/redo.
    TipTap.StarterKit.configure({
      // Links: in the editor, clicking a link shouldn't open it (you're
      // probably trying to edit it). On the read-only page it should.
      link: { openOnClick: readOnly, autolink: true },
    }),
    // Text colour. TextStyle is needed underneath Color to hold the colour.
    TipTap.TextStyle,
    TipTap.Color,
    // Highlighter. multicolor lets each highlight have its own colour.
    TipTap.Highlight.configure({ multicolor: true }),
  ];

  // Grey hint text shown while the note is empty, but only in the editor
  // (there's nothing to "start writing" on the read-only page).
  if (!readOnly) {
    extensions.push(TipTap.Placeholder.configure({ placeholder: "Start writing your notes…" }));
  }
  return extensions;
}
