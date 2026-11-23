// confirm.js
// ------------------------------------------------------------------
// Used on every page. Any form with a data-confirm="..." setting asks
// "Are you sure?" (showing that text) before it's sent. If you press
// Cancel, nothing happens. Used for things that can't be undone, like
// "Delete forever" and "Empty Bin".
// ------------------------------------------------------------------

// "submit" happens just before ANY form on the page is sent. Listening on
// the whole document means one listener covers every form.
document.addEventListener("submit", function (event) {
  const form = event.target;
  // Forms without data-confirm are sent as normal.
  if (!form.dataset.confirm) return;
  // window.confirm shows a box with OK and Cancel; it returns true for OK.
  if (!window.confirm(form.dataset.confirm)) {
    event.preventDefault();   // Cancel: stop the form being sent
  }
});
