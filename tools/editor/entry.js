// entry.js
// ------------------------------------------------------------------
// The list of editor pieces bundled into static/vendor/tiptap/tiptap.js.
// esbuild (see package.json) joins these pieces, and everything they need,
// into ONE file that the browser can load with a normal script tag.
// Everything exported here becomes available in the browser as
// TipTap.<name>, e.g. TipTap.Editor.
//
// You don't need to run this to use the app: the finished file is
// already saved in static/vendor/tiptap/. Only re-run it (npm install,
// then npm run build) if you change the list below.
// ------------------------------------------------------------------

// The editor itself.
export { Editor } from "@tiptap/core";

// StarterKit: the basics. Paragraphs, headings, bold, italic, underline,
// strikethrough, bullet and numbered lists, quotes, code, links,
// dividing lines, undo/redo.
export { StarterKit } from "@tiptap/starter-kit";

// TextStyle + Color: text colour.
export { TextStyle, Color } from "@tiptap/extension-text-style";

// Highlight: a coloured background behind text, like a highlighter pen.
export { Highlight } from "@tiptap/extension-highlight";

// Placeholder: grey "Start writing..." text shown while a note is empty.
export { Placeholder } from "@tiptap/extensions";

// --- Added in Notes 2 ---------------------------------------------------

// Node and mergeAttributes: the building blocks for making our OWN editor
// blocks. Our columns block (static/js/columns_extension.js) uses them.
export { Node, mergeAttributes } from "@tiptap/core";

// Mark: the building block for marking a piece of TEXT (the way bold or a
// highlight does). Our cloze blanks (static/js/cloze_extension.js) use it.
export { Mark } from "@tiptap/core";

// Details: Notion-style toggles (click the arrow to show/hide the content).
// A toggle is made of three parts: the whole toggle (Details), the line you
// always see (DetailsSummary), and the part that hides (DetailsContent).
export { Details, DetailsSummary, DetailsContent } from "@tiptap/extension-details";

// Maths formulas, drawn by KaTeX: formulas in a line (InlineMath) and on
// their own line (BlockMath). They're set up separately in editor_setup.js
// so each can have its own drawing settings.
export { InlineMath, BlockMath } from "@tiptap/extension-mathematics";

// Image: pictures inside notes.
export { Image } from "@tiptap/extension-image";

// katex: also used directly, to show the live preview in the maths box.
export { default as katex } from "katex";
