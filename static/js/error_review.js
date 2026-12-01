// error_review.js
// ------------------------------------------------------------------
// Runs the review screen (error_review.html): shows the due questions
// one at a time, reveals the trigger and the answer when asked, and sends
// Correct / Incorrect to the server. Each answer is saved straight away.
// ------------------------------------------------------------------

(function () {
  // The due questions, from the page (most overdue first).
  const questions = JSON.parse(document.getElementById("review-data").textContent);

  let index = 0;          // which question we're on (0 = the first)
  let correctCount = 0;   // how many have been answered correctly

  // Shortcut: find an element by its id.
  const $ = (id) => document.getElementById(id);

  // Three READ-ONLY editors, to show the question, mark scheme and model
  // answer exactly as they were written (images, maths and all). They're
  // made once, and their content is swapped for each question.
  function makeViewer(id) {
    return new TipTap.Editor({
      element: $(id),
      editable: false,
      extensions: noteEditorExtensions(true),
      content: "",
    });
  }
  const viewers = {
    question: makeViewer("view-question"),
    mark_scheme: makeViewer("view-mark_scheme"),
    model_answer: makeViewer("view-model_answer"),
    context: makeViewer("view-context"),   // 📌 Context (TG6b)
  };

  // Show question number i.
  function show(i) {
    const q = questions[i];
    // Where it's from, e.g. "Cells › Mitosis · 2023 Paper 1 Q4 · 4 marks".
    // filter(Boolean) drops the parts that are empty.
    $("question-meta").textContent = [
      q.where,
      q.source,
      // "1 mark" or "2 marks"
      q.marks_available !== null ? q.marks_available + (q.marks_available === 1 ? " mark" : " marks") : "",
    ].filter(Boolean).join(" · ");

    // 📌 Context: shown above the question, only if this one has it
    viewers.context.commands.setContent(q.context || "");
    $("context-block").hidden = !q.context;
    viewers.question.commands.setContent(q.question);
    viewers.mark_scheme.commands.setContent(q.mark_scheme);
    viewers.model_answer.commands.setContent(q.model_answer);
    $("why-wrong").textContent = q.why_wrong;
    $("why-wrong-block").hidden = !q.why_wrong.trim();   // hide if there isn't one

    // Start each question with the trigger and answer hidden again.
    $("trigger-text").textContent = q.trigger;
    $("trigger-text").hidden = true;
    $("show-trigger").hidden = false;
    $("answer-area").hidden = true;
    $("show-answer").hidden = false;
    $("review-status").hidden = true;

    // The buttons say when you'd see it next.
    $("rate-incorrect").textContent = "✗ Incorrect · " + q.if_incorrect;
    $("rate-correct").textContent = "✓ Correct · " + q.if_correct;
    setButtonsEnabled(true);

    // Progress: "Question 2 of 6", and the bar.
    $("progress-text").textContent = "Question " + (i + 1) + " of " + questions.length;
    $("progress-bar").value = i;
    window.scrollTo(0, 0);
  }

  function setButtonsEnabled(enabled) {
    $("rate-incorrect").disabled = !enabled;
    $("rate-correct").disabled = !enabled;
  }

  // "Show trigger": reveal your cue.
  $("show-trigger").addEventListener("click", function () {
    $("trigger-text").hidden = false;
    $("show-trigger").hidden = true;
  });

  // "Show answer": reveal the answer and the two buttons.
  $("show-answer").addEventListener("click", function () {
    $("answer-area").hidden = false;
    $("show-answer").hidden = true;
    $("answer-area").scrollIntoView({ behavior: "smooth", block: "start" });
  });

  // Correct / Incorrect: save the answer, then move on.
  async function rate(correct) {
    const q = questions[index];
    setButtonsEnabled(false);   // stop double clicks while saving
    try {
      const response = await fetch(q.review_url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ correct: correct }),
      });
      const reply = await response.json();
      if (!response.ok || !reply.saved) throw new Error(reply.error || "Save failed");
      if (correct) correctCount += 1;
      if (reply.secured) flashSecured();
      next();
    } catch (error) {
      // Couldn't save: say so, and let them try again.
      $("review-status").textContent = "Couldn't save that answer. Please try again.";
      $("review-status").hidden = false;
      setButtonsEnabled(true);
    }
  }
  $("rate-incorrect").addEventListener("click", () => rate(false));
  $("rate-correct").addEventListener("click", () => rate(true));

  // Go to the next question, or show the summary after the last one.
  function next() {
    index += 1;
    if (index < questions.length) {
      show(index);
    } else {
      finish();
    }
  }

  function finish() {
    $("review-area").hidden = true;
    $("summary").hidden = false;
    $("summary-text").textContent =
      "You retested " + questions.length + " question" + (questions.length === 1 ? "" : "s") +
      " and got " + correctCount + " right. Each one has its next review date.";
  }

  // A brief "Secured!" message for 2.5 seconds.
  function flashSecured() {
    const toast = $("secured-toast");
    toast.hidden = false;
    setTimeout(() => { toast.hidden = true; }, 2500);
  }

  show(0);
})();
