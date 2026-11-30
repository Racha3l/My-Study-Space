// tracker.js
// ------------------------------------------------------------------
// Draws the Progress tracker's "Marks % by week" chart (tracker.html),
// using Chart.js and the shared settings in charts.js (ChartKit):
//   - bars (pale) for how many first attempts each week, on the right axis
//   - a line (blue) for that week's PLAIN marks %, on the left axis (0-100%)
// Weeks with no first attempts have a gap in the line.
// ------------------------------------------------------------------

(function () {
  const numbers = ChartKit.pageData();
  if (!numbers) return;
  const c = ChartKit.colours;
  ChartKit.draw("chart-mastery", {
    data: {
      labels: numbers.weeks,
      datasets: [
        {
          type: "line",
          label: "Marks %",
          data: numbers.mastery,
          borderColor: c.blue,
          backgroundColor: c.blue,
          pointRadius: 3,
          spanGaps: false,          // a gap where a week has no attempts
          yAxisID: "y",
        },
        {
          type: "bar",
          label: "First attempts",
          data: numbers.counts,
          backgroundColor: c.grid,  // pale, so the line stands out
          borderRadius: 4,
          yAxisID: "count",
        },
      ],
    },
    options: {
      plugins: { legend: ChartKit.legend },
      scales: Object.assign(ChartKit.axes({ max: 100, ticks: { callback: (v) => v + "%" } }), {
        // The right-hand axis, for the number of first attempts
        count: { position: "right", beginAtZero: true, grid: { display: false }, ticks: { precision: 0 } },
      }),
    },
  });
})();
