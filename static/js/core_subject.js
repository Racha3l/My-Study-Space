// core_subject.js
// ------------------------------------------------------------------
// The subject form (subject_form.html, Phase 6 A2): shows only the boxes
// that fit what you've chosen.
//   - Course type "Other" -> a box to type your own course type
//   - The awarding body depends on the course type:
//       University -> type the university's name
//       SATs       -> always the College Board (nothing to choose)
//       anything else -> an exam board from the list ("Other" -> type it)
// Without JavaScript every box shows; app.py checks the form either way.
// ------------------------------------------------------------------

(function () {
  const form = document.getElementById("subject-form");
  if (!form) return;
  const courseType = form.querySelector("#course-type");
  const board = form.querySelector("#board");

  function update() {
    const course = courseType.value;
    // The "type your own course" box: only for Other
    const courseOther = form.querySelector('[data-field="course"]');
    courseOther.hidden = course !== "Other";
    courseOther.required = course === "Other";
    // Which awarding body part shows
    const part = course === "University" || course === "SATs" ? course : "board";
    form.querySelectorAll("[data-body]").forEach(function (box) {
      box.hidden = box.dataset.body !== part;
    });
    // Only boxes you can see are required (so hidden ones never block saving)
    board.required = part === "board";
    form.querySelector('[name="university"]').required = part === "University";
    const boardOther = form.querySelector('[data-field="board"]');
    boardOther.hidden = part !== "board" || board.value !== "Other";
    boardOther.required = !boardOther.hidden;
  }
  courseType.addEventListener("change", update);
  board.addEventListener("change", update);
  update();
})();
