// charts.js
// ------------------------------------------------------------------
// Shared chart settings and helpers, used by every progress page
// (quiz_progress.js and error_progress.js), so all charts in the app
// look the same and follow the same rules:
//   - bars are thin (at most 24px) with slightly rounded tops
//   - lines are 2px; points have a white ring
//   - grid lines are faint, solid hairlines
//   - correct = blue, incorrect = orange (NOT green/red, which many
//     colour-blind people can't tell apart); a legend names them
//   - hovering a bar or point shows its exact number
// Needs Chart.js loaded first (static/vendor/chartjs/chart.umd.min.js).
// Everything is handed out as "ChartKit", e.g. ChartKit.singleBars(...).
// ------------------------------------------------------------------

const ChartKit = (function () {
  // Read our colours from style.css, so charts match the rest of the app.
  const css = getComputedStyle(document.documentElement);
  const colour = (name) => css.getPropertyValue(name).trim();
  const colours = {
    blue: colour("--series-1"),
    orange: colour("--series-2"),
    muted: colour("--muted"),
    grid: colour("--border"),
    surface: colour("--surface"),
  };

  // Settings shared by every chart.
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = colours.muted;         // axis and legend text
  Chart.defaults.maintainAspectRatio = false;   // fill the .chart-box height

  // Axes: faint solid grid lines across, none down; whole numbers only.
  // yExtra lets a chart add its own settings to the y axis (e.g. 0-100%).
  function axes(yExtra) {
    return {
      x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
      y: Object.assign({
        beginAtZero: true,
        grid: { color: colours.grid },
        border: { display: false },
        ticks: { precision: 0 },
      }, yExtra || {}),
    };
  }

  // A bar's rounded corners: only the top (the "data end"), not the baseline.
  const roundTop = { topLeft: 4, topRight: 4, bottomLeft: 0, bottomRight: 0 };

  // Draw a chart on the canvas with this id, but only if it's on the page
  // (e.g. there are no charts when there's no history yet).
  function draw(id, config) {
    const canvas = document.getElementById(id);
    if (canvas) new Chart(canvas, config);
  }

  // A legend in the top-left, with small square keys.
  const legend = { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 12 } };

  // Correct (blue) and incorrect (orange) stacked in one bar per label,
  // e.g. answers per day.
  function correctIncorrect(id, labels, correct, incorrect) {
    const x = axes();
    draw(id, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [
          { label: "Correct", data: correct, backgroundColor: colours.blue, maxBarThickness: 24, borderRadius: 0 },
          {
            // The top segment: rounded top, and a 2px white gap underneath
            // so the two colours don't touch.
            label: "Incorrect", data: incorrect, backgroundColor: colours.orange,
            maxBarThickness: 24, borderRadius: roundTop, borderSkipped: false,
            borderColor: colours.surface, borderWidth: { bottom: 2, top: 0, left: 0, right: 0 },
          },
        ],
      },
      options: {
        scales: { x: Object.assign(x.x, { stacked: true }), y: Object.assign(x.y, { stacked: true }) },
        plugins: { legend: legend },
        // Hovering anywhere over a label shows both numbers for it.
        interaction: { mode: "index", intersect: false },
      },
    });
  }

  // One series of blue bars (so no legend: the chart's title names it).
  function singleBars(id, labels, values, name) {
    draw(id, {
      type: "bar",
      data: {
        labels: labels,
        datasets: [{
          label: name, data: values, backgroundColor: colours.blue,
          maxBarThickness: 24, borderRadius: roundTop, borderSkipped: "bottom",
        }],
      },
      options: { scales: axes(), plugins: { legend: { display: false } } },
    });
  }

  // Read the chart numbers the page put in <script id="chart-data">,
  // or null if there aren't any.
  function pageData() {
    const holder = document.getElementById("chart-data");
    return holder ? JSON.parse(holder.textContent) : null;
  }

  return { colours, axes, draw, legend, correctIncorrect, singleBars, pageData };
})();
