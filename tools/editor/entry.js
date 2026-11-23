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
