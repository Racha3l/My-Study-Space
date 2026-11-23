// notes_upload.js
// ------------------------------------------------------------------
// Makes the "Upload files" buttons on the Notes tab work.
// Each button sits inside a form that normally creates a new note. When
// you click "Upload files":
//   1. the hidden file picker opens,
//   2. once you've chosen files, they're checked (type and size),
//   3. the form is sent to the UPLOAD address instead of "new note".
// ------------------------------------------------------------------

(function () {
  // The same rules as settings.py: allowed endings, and 50 MB per file.
  const allowedEndings = ["pdf", "doc", "docx", "ppt", "pptx", "png", "jpg", "jpeg", "gif", "webp", "txt"];
  const maxBytes = 50 * 1024 * 1024;

  // Set up every "Upload files" button on the page (there can be more than one).
  document.querySelectorAll(".upload-button").forEach(function (button) {
    const form = button.closest("form");               // the form it's in
    const picker = form.querySelector(".upload-input"); // that form's hidden file picker

    // 1. Clicking the button opens the file picker.
    button.addEventListener("click", function () {
      // The "New note or file in" form has a subtopic dropdown that must be
      // chosen first. reportValidity() shows the browser's "please select"
      // message if it isn't, and returns false.
      if (!form.reportValidity()) return;
      picker.click();
    });

    // 2. When files have been chosen...
    picker.addEventListener("change", function () {
      const files = Array.from(picker.files);
      if (files.length === 0) return;   // the picker was cancelled

      // Find any files that aren't allowed, to warn about them now rather
      // than after a long upload. (app.py checks again, to be safe.)
      const problems = files.filter(function (file) {
        const ending = file.name.split(".").pop().toLowerCase();
        return !allowedEndings.includes(ending) || file.size > maxBytes;
      });
      if (problems.length > 0) {
        const names = problems.map((file) => file.name).join(", ");
        const carryOn = window.confirm(
          "These files can't be uploaded (wrong type, or over 50 MB) and will be skipped:\n" +
          names + "\n\nUpload the others?"
        );
        if (!carryOn || problems.length === files.length) {
          picker.value = "";   // clear the choice
          return;
        }
      }

      // 3. Send the form to the upload address. The button's text changes
      //    so you know something's happening while big files upload.
      button.textContent = "Uploading…";
      button.disabled = true;
      form.action = form.dataset.uploadUrl;
      form.submit();
    });
  });
})();
