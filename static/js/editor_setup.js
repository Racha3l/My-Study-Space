// editor_setup.js
// ------------------------------------------------------------------
// The list of features ("extensions") the note editor uses.
// It's in its own file because TWO pages use it:
//   - the note editor (note_editor.js), where you can type, and
//   - the "View as one page" page (note_viewer.js), which is read-only.
// Keeping one list means both pages always show notes the same way.
// ------------------------------------------------------------------

// Images, with our own extra setting: "size" (small, medium or full width).
// .extend() makes a copy of TipTap's Image block with changes.
// this.parent() gives Image's normal settings (src, alt, ...), and the
// "..." copies them in, so we only ADD size rather than replacing them.
const NoteImage = TipTap.Image.extend({
  addAttributes() {
    return {
      ...this.parent(),
      size: {
        default: "medium",
        // Saved in the HTML as data-size="small" etc. The CSS sets the width.
        parseHTML: (element) => element.getAttribute("data-size") || "medium",
        renderHTML: (attributes) => ({ "data-size": attributes.size }),
      },
    };
  },
});


// "function" creates a named set of instructions, like "def" in Python.
//   readOnly    - true on the one-page view, false in the editor
//   onMathClick - (editor only) what to do when a formula is clicked:
//                 the page opens the maths box so you can edit it
//   emptyHint   - (optional) the grey hint shown while the editor is empty.
//                 If it's not given, it's "Start writing your notes…".
function noteEditorExtensions(readOnly, onMathClick, emptyHint) {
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

    // --- Notes 2 ---
    // Toggles. persist: true saves whether each toggle is open or closed.
    TipTap.Details.configure({ persist: true }),
    TipTap.DetailsSummary,
    TipTap.DetailsContent,

    // Columns: our own block, from columns_extension.js.
    ...ColumnsExtension,

    // Maths formulas, in a line and on their own line.
    //   throwOnError: false - a mistyped formula shows in red instead of
    //                         breaking the note
    //   displayMode: true   - draw "own line" formulas bigger and centred
    //   onClick             - opens the maths box to edit the formula
    //                         (only in the editor, when onMathClick is given)
    TipTap.InlineMath.configure({
      katexOptions: { throwOnError: false },
      onClick: onMathClick ? (node, pos) => onMathClick("inline", node, pos) : undefined,
    }),
    TipTap.BlockMath.configure({
      katexOptions: { throwOnError: false, displayMode: true },
      onClick: onMathClick ? (node, pos) => onMathClick("block", node, pos) : undefined,
    }),

    // Images (with our size setting, above).
    NoteImage,
  ];

  // Grey hint text in empty lines, but only in the editor (there's nothing
  // to "start writing" on the read-only page). The hint depends on the line:
  //   - an empty toggle heading says "Toggle heading"
  //   - an empty note says "Start writing your notes…"
  //   - other empty lines show nothing ("").
  // includeChildren: also check lines inside toggles and columns.
  // showOnlyCurrent: only show the hint on the line the cursor is in.
  if (!readOnly) {
    extensions.push(TipTap.Placeholder.configure({
      includeChildren: true,
      showOnlyCurrent: true,
      placeholder: ({ editor, node }) => {
        if (node.type.name === "detailsSummary") return "Toggle heading";
        // "||" means "or": use emptyHint if it was given, otherwise the default.
        return editor.isEmpty ? (emptyHint || "Start writing your notes…") : "";
      },
    }));
  }
  return extensions;
}
