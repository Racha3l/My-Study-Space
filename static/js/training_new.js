// training_new.js
// ------------------------------------------------------------------
// Small helpers for the "New question set" form (training_new.html):
//   1. choosing "Upload a new PDF…" shows that dropdown's file picker,
//   2. choosing "In the same PDF" hides the Answers PDF choice.
// ------------------------------------------------------------------

(function () {
  // 1. Each PDF dropdown has data-pdf-choice="questions" or "answers",
  //    and a file picker with the id "questions-file" / "answers-file".
  document.querySelectorAll("[data-pdf-choice]").forEach(function (select) {
    const picker = document.getElementById(select.dataset.pdfChoice + "-file");
    select.addEventListener("change", function () {
      picker.hidden = select.value !== "upload";
      if (!picker.hidden) picker.click();   // open the file picker straight away
    });
  });

  // 2. The answers choice only matters for "In a separate PDF".
  const answersBox = document.getElementById("answers-pdf");
  document.querySelectorAll('input[name="answers_mode"]').forEach(function (radio) {
    radio.addEventListener("change", function () {
      answersBox.hidden = radio.value === "same" && radio.checked;
    });
  });
})();
