// blurt_compare.js
// ------------------------------------------------------------------
// Blurting's step 3 (blurt_subtopic.html): before Red / Amber / Green is
// sent, any card still being typed in "Missed something?" is saved first
// (note_cards.js puts its "finish saving" job in window.beforeLeaving),
// so the summary counts it and nothing is lost.
// ------------------------------------------------------------------

(function () {
  const form = document.getElementById("blurt-choose");
  if (!form) return;
  let sending = false;   // true once we've waited: then let it go

  form.addEventListener("submit", async function (event) {
    if (sending) return;
    event.preventDefault();
    // Which button was pressed (Red, Amber or Green): its name and value
    // aren't sent by form.submit(), so they're added as a hidden box
    const pressed = event.submitter;
    for (const finish of window.beforeLeaving || []) await finish();
    if (pressed) {
      const hidden = document.createElement("input");
      hidden.type = "hidden";
      hidden.name = pressed.name;
      hidden.value = pressed.value;
      form.append(hidden);
    }
    sending = true;
    form.submit();
  });
})();
