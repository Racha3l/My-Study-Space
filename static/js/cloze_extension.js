// cloze_extension.js
// ------------------------------------------------------------------
// Cloze ("fill in the blank") for Quiz cards.
//
// A blank is a "mark" on some text, the same idea as bold: the text stays
// in the card, but it's marked as "blank number N". Saved in the card's
// HTML like this:
//     Mitosis produces <span data-cloze="1">two</span> identical cells.
//
// Each blank NUMBER becomes its own item to review (like Anki): when
// reviewing blank 1, its text is hidden as [...]; other blanks are shown.
// Several bits of text can share a number, to be hidden together.
// ------------------------------------------------------------------

const ClozeMark = TipTap.Mark.create({
  name: "cloze",

  // A blank can't be inside another blank of a different number.
  excludes: "cloze",

  // The blank's number, saved as data-cloze="1", "2"...
  addAttributes() {
    return {
      number: {
        default: 1,
        parseHTML: (element) => Number(element.getAttribute("data-cloze")) || 1,
        renderHTML: (attributes) => ({ "data-cloze": attributes.number }),
      },
    };
  },

  // Loading: any <span data-cloze="..."> is a blank.
  parseHTML() {
    return [{ tag: "span[data-cloze]" }];
  },

  // Saving: a <span> with the number (the CSS draws the number badge).
  renderHTML({ HTMLAttributes }) {
    return ["span", TipTap.mergeAttributes(HTMLAttributes, { class: "cloze" }), 0];
  },

  addCommands() {
    return {
      // Turn the selected text into blank number N.
      setCloze:
        (number) =>
        ({ commands }) =>
          commands.setMark(this.name, { number: number }),
      // Turn a blank back into normal text.
      unsetCloze:
        () =>
        ({ commands }) =>
          commands.unsetMark(this.name, { extendEmptyMarkRange: true }),
    };
  },
});


// The highest blank number used so far in an editor (0 if there are none).
// "New blank" uses this + 1; "Same blank" uses this number.
function highestClozeNumber(editor) {
  let highest = 0;
  // descendants() visits every piece of the card's content.
  editor.state.doc.descendants(function (node) {
    node.marks.forEach(function (mark) {
      if (mark.type.name === "cloze") {
        highest = Math.max(highest, mark.attrs.number);
      }
    });
  });
  return highest;
}
