// error_progress.js
// ------------------------------------------------------------------
// Draws the three charts on the Error log Progress page, using the
// shared helpers in charts.js (loaded first). The numbers come from
// the page (app.py's error_progress_data). Charts that aren't on the
// page (e.g. no retests yet) are skipped automatically.
// ------------------------------------------------------------------

(function () {
  const data = ChartKit.pageData();
  if (!data) return;

  // 1. Retests per day: correct (blue) and incorrect (orange), stacked
  ChartKit.correctIncorrect("chart-retests", data.days, data.correct, data.incorrect);

  // 2. Questions by status
  ChartKit.singleBars("chart-status", data.statuses, data.status_counts, "Questions");

  // 3. Mistakes by error type, most common first
  ChartKit.singleBars("chart-types", data.types, data.type_counts, "Mistakes");
})();
