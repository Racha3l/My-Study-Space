// quiz_progress.js
// ------------------------------------------------------------------
// Draws the four charts on the Quiz Progress page. The shared chart
// settings and helpers (colours, thin bars, grid lines) are in charts.js,
// which is loaded first; this file just says WHICH charts to draw.
// The numbers come from the page (app.py's quiz_progress_data).
// ------------------------------------------------------------------

(function () {
  const data = ChartKit.pageData();
  if (!data) return;   // no reviews yet: no charts on the page
  const c = ChartKit.colours;

  // 1. Reviews per day: correct and incorrect, stacked
  ChartKit.correctIncorrect("chart-reviews", data.days, data.correct, data.incorrect);

  // 2. Retention by week, with the target as a dashed grey line
  //    (dashed means "a goal", not data).
  ChartKit.draw("chart-retention", {
    type: "line",
    data: {
      labels: data.weeks,
      datasets: [
        {
          label: "Your retention", data: data.weekly_retention,
          borderColor: c.blue, backgroundColor: c.blue, borderWidth: 2,
          pointRadius: 4, pointBorderColor: c.surface, pointBorderWidth: 2,
          borderCapStyle: "round", borderJoinStyle: "round", tension: 0,
        },
        {
          label: "Target (" + data.target + "%)",
          data: data.weeks.map(() => data.target),
          borderColor: c.muted, borderWidth: 1.5, borderDash: [6, 4],
          pointRadius: 0, pointHoverRadius: 0,
        },
      ],
    },
    options: {
      scales: ChartKit.axes({ min: 0, max: 100, ticks: { callback: (v) => v + "%", stepSize: 25 } }),
      plugins: {
        legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 2 } },
        tooltip: { callbacks: { label: (ctx) => ctx.dataset.label + ": " + ctx.parsed.y + "%" } },
      },
      interaction: { mode: "index", intersect: false },
    },
  });

  // 3. Cards by status
  ChartKit.singleBars("chart-status", data.statuses, data.status_counts, "Cards");

  // 4. Coming up: cards due each day for the next 30 days
  ChartKit.singleBars("chart-forecast", data.forecast_days, data.forecast, "Due");
})();
