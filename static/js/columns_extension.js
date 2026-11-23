// columns_extension.js
// ------------------------------------------------------------------
// Our own editor block: COLUMNS, so you can write side by side, like Notion.
//
// A note is a tree of "nodes" (blocks). A columns block looks like this:
//
//   columns   (the whole row; remembers whether the divider is a line)
//   ├── column   (the left side; holds normal blocks: paragraphs, lists...)
//   └── column   (the right side)
//
// TipTap.Node.create makes a new kind of node. For each one we say:
//   - what it's allowed to contain        (content)
//   - how to save it as HTML               (renderHTML)
//   - how to recognise it when loading HTML (parseHTML)
// and for the columns block, some "commands" the toolbar can run.
// ------------------------------------------------------------------

// --- One column ---------------------------------------------------------
const Column = TipTap.Node.create({
  name: "column",

  // "block+" means: one or more normal blocks (paragraph, heading, list...).
  // So a column always has at least one line to type in.
  content: "block+",

  // isolating: pressing Backspace at the start of a column won't merge it
  // with the column next to it, which would break the layout.
  isolating: true,

  // Saved in the note's HTML as: <div data-type="column">...</div>
  // The 0 means "the column's contents go here".
  renderHTML({ HTMLAttributes }) {
    return ["div", TipTap.mergeAttributes(HTMLAttributes, { "data-type": "column" }), 0];
  },

  // When a saved note is loaded, any <div data-type="column"> becomes a column.
  parseHTML() {
    return [{ tag: 'div[data-type="column"]' }];
  },
});


// --- The row of columns ---------------------------------------------------
const Columns = TipTap.Node.create({
  name: "columns",

  // It sits among the note's normal blocks...
  group: "block",

  // ...and holds 2 or 3 columns ({2,3} means "between 2 and 3").
  content: "column{2,3}",

  // isolating + defining: treat the row as one solid unit when editing.
  isolating: true,
  defining: true,

  // Attributes are extra settings saved with the block.
  // divider: "line" shows a thin line between the columns, "none" hides it.
  addAttributes() {
    return {
      divider: {
        default: "line",
        // Loading: read data-divider="..." from the saved HTML.
        parseHTML: (element) => element.getAttribute("data-divider") || "line",
        // Saving: write it back as data-divider="...". The CSS uses it.
        renderHTML: (attributes) => ({ "data-divider": attributes.divider }),
      },
    };
  },

  // Saved as: <div data-type="columns" data-divider="line">...columns...</div>
  renderHTML({ HTMLAttributes }) {
    return ["div", TipTap.mergeAttributes(HTMLAttributes, { "data-type": "columns" }), 0];
  },

  parseHTML() {
    return [{ tag: 'div[data-type="columns"]' }];
  },

  // Commands: actions the toolbar can ask the editor to do.
  addCommands() {
    return {
      // Insert a new row of 2 or 3 empty columns where the cursor is.
      // If the cursor is already INSIDE columns, the new row goes just
      // after that row instead (columns inside columns would get confusing).
      insertColumns:
        (count) =>
        ({ state, chain }) => {
          // Array.from({ length: count }, ...) makes a list of "count" columns,
          // each starting with one empty paragraph.
          const emptyColumns = Array.from({ length: count }, () => ({
            type: "column",
            content: [{ type: "paragraph" }],
          }));
          const newRow = { type: "columns", attrs: { divider: "line" }, content: emptyColumns };

          const found = findColumns(state);
          if (!found) {
            // Not in columns: insert at the cursor as normal.
            return chain().insertContent(newRow).run();
          }
          // In columns: insert straight after the current row, then put the
          // cursor in the new row's first column. The +3 steps into
          // columns (1) > column (2) > paragraph (3).
          const afterRow = found.pos + found.node.nodeSize;
          return chain().insertContentAt(afterRow, newRow).setTextSelection(afterRow + 3).run();
        },

      // Show or hide the line between the columns the cursor is in.
      setColumnsDivider:
        (divider) =>
        ({ state, tr }) => {
          const found = findColumns(state);
          if (!found) return false;
          // setNodeMarkup changes a block's settings without touching its content.
          tr.setNodeMarkup(found.pos, undefined, { ...found.node.attrs, divider: divider });
          return true;
        },

      // Turn the columns back into normal text: every block from the first
      // column, then every block from the second, and so on. Nothing is lost.
      removeColumns:
        () =>
        ({ state, tr }) => {
          const found = findColumns(state);
          if (!found) return false;
          const blocks = [];
          // forEach goes through each column, then each block inside it.
          found.node.forEach((column) => {
            column.forEach((block) => blocks.push(block));
          });
          // Replace the whole columns block with those blocks.
          tr.replaceWith(found.pos, found.pos + found.node.nodeSize, blocks);
          return true;
        },
    };
  },
});


// Find the columns block that the cursor is inside (if any).
// The cursor sits deep inside the tree (e.g. columns > column > paragraph),
// so we look at each level above it, from the closest outwards.
// Returns { node, pos } (the block, and where it starts), or null if the
// cursor isn't inside columns.
function findColumns(state) {
  const $from = state.selection.$from;
  // depth = how many levels deep the cursor is. Level 0 is the whole note.
  for (let depth = $from.depth; depth > 0; depth--) {
    const node = $from.node(depth);
    if (node.type.name === "columns") {
      return { node: node, pos: $from.before(depth) };
    }
  }
  return null;
}

// Make both blocks available to editor_setup.js as one list.
const ColumnsExtension = [Columns, Column];
