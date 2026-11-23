// quiz_review.js
// ------------------------------------------------------------------
// Runs the Quiz review screen (quiz_review.html).
//   - Shows each card's question side, then its answer on "Show answer".
//   - Basic: front, then back. Reversed "Back → front": back, then front.
//     Cloze: the text with ONLY this card's blank hidden as [...], then
//     the text with that blank revealed, plus the Extra.
//   - Correct / Incorrect are saved straight away. A card you get wrong
//     (due again within a day) goes back to the END of this review, like
//     Anki, until you get it right.
// ------------------------------------------------------------------

(function () {
  const $ = (id) => document.getElementById(id);

  // The cards to review (due first, then new). This list can GROW during
  // the review, when a wrong card is put back at the end.
  const queue = JSON.parse($("review-data").textContent);
  let index = 0;          // which card in the queue we're on
  let answered = 0;       // how many answers given
  let correctCount = 0;   // how many of them were correct
  const firstQueueLength = queue.length;

  // Two read-only editors: the question side and the answer side. They
  // include ClozeMark so cloze blanks keep their highlighting.
  function makeViewer(id) {
    return new TipTap.Editor({
      element: $(id),
      editable: false,
      extensions: noteEditorExtensions(true).concat([ClozeMark]),
      content: "",
    });
  }
  const promptViewer = makeViewer("view-prompt");
  const answerViewer = makeViewer("view-answer");

  // Make a cloze card's HTML for blank number n:
  //   reveal = false -> that blank's words become [...] (the question)
  //   reveal = true  -> that blank's words show, highlighted (the answer)
  // Every OTHER blank is turned back into plain text, so only one blank
  // stands out. A <template> is a safe place to edit HTML in memory.
  function clozeHTML(html, n, reveal) {
    const holder = document.createElement("template");
    holder.innerHTML = html;
    holder.content.querySelectorAll("span[data-cloze]").forEach(function (blank) {
      if (blank.dataset.cloze === String(n)) {
        if (!reveal) blank.textContent = "[...]";
      } else {
        // replaceWith(...childNodes): swap the blank for its own contents
        blank.replaceWith(...blank.childNodes);
      }
    });
    return holder.innerHTML;
  }

  // What to show for an item: { prompt, answer, answerHeading }
  function sides(item) {
    if (item.card_type === "cloze") {
      const n = item.variant.slice(1);   // "c2" -> "2"
      return {
        prompt: clozeHTML(item.front, n, false),
        revealed: clozeHTML(item.front, n, true),
        answer: item.back,               // the Extra (may be empty)
        answerHeading: "Extra",
      };
    }
    if (item.variant === "reverse") {
      return { prompt: item.back, answer: item.front, answerHeading: "Answer" };
    }
    return { prompt: item.front, answer: item.back, answerHeading: "Answer" };
  }

  function show() {
    const item = queue[index];
    const s = sides(item);
    $("card-meta").textContent = item.where + " · " + item.label + (item.is_new ? " · New" : "");
    promptViewer.commands.setContent(s.prompt);
    answerViewer.commands.setContent(s.answer || "");
    $("answer-heading").textContent = s.answerHeading;
    // For cloze, hide the answer box entirely if there's no Extra.
    $("answer-heading").hidden = item.card_type === "cloze" && !hasText(s.answer);
    $("view-answer").hidden = item.card_type === "cloze" && !hasText(s.answer);

    $("answer-area").hidden = true;
    $("show-answer").hidden = false;
    $("review-status").hidden = true;
    $("rate-incorrect").textContent = "✗ Incorrect · " + item.if_incorrect;
    $("rate-correct").textContent = "✓ Correct · " + item.if_correct;
    setButtonsEnabled(true);

    const left = queue.length - index;
    $("progress-text").textContent = left + " card" + (left === 1 ? "" : "s") + " left";
    $("progress-bar").max = queue.length;
    $("progress-bar").value = index;
    window.scrollTo(0, 0);
  }

  // True if some HTML has any text, image or formula in it.
  function hasText(html) {
    if (!html) return false;
    const holder = document.createElement("template");
    holder.innerHTML = html;
    return holder.content.textContent.trim() !== "" || /<img|data-latex/.test(html);
  }

  function setButtonsEnabled(enabled) {
    $("rate-incorrect").disabled = !enabled;
    $("rate-correct").disabled = !enabled;
  }

  // "Show answer": for cloze, reveal the blank in the text itself.
  $("show-answer").addEventListener("click", function () {
    const item = queue[index];
    if (item.card_type === "cloze") {
      promptViewer.commands.setContent(sides(item).revealed);
    }
    $("answer-area").hidden = false;
    $("show-answer").hidden = true;
  });

  async function rate(correct) {
    const item = queue[index];
    setButtonsEnabled(false);
    try {
      const response = await fetch(item.review_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ correct: correct }),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      answered += 1;
      if (correct) correctCount += 1;
      // Due again soon (e.g. 10 minutes after a wrong answer)? Put a copy
      // at the end of the queue, with its new button previews. The "..."
      // copies all of item's details into a new object.
      if (reply.again_soon) {
        queue.push({ ...item, is_new: false, if_correct: reply.if_correct, if_incorrect: reply.if_incorrect });
      }
      next();
    } catch (error) {
      $("review-status").textContent = "Couldn't save that answer. Please try again.";
      $("review-status").hidden = false;
      setButtonsEnabled(true);
    }
  }
  $("rate-incorrect").addEventListener("click", () => rate(false));
  $("rate-correct").addEventListener("click", () => rate(true));

  function next() {
    index += 1;
    if (index < queue.length) {
      show();
    } else {
      $("review-area").hidden = true;
      $("summary").hidden = false;
      $("summary-text").textContent =
        "You reviewed " + firstQueueLength + " card" + (firstQueueLength === 1 ? "" : "s") +
        " (" + answered + " answers, " + correctCount + " correct). Each one has its next review date.";
    }
  }

  show();
})();
