// quiz_progress.js
// ------------------------------------------------------------------
// Draws the four charts on the Quiz Progress page, using Chart.js
// (static/vendor/chartjs/chart.umd.min.js, which makes "Chart" available).
// The numbers come from the page (app.py's quiz_progress_data).
//
// Design rules followed (so the charts are clear and colour-blind safe):
//   - bars are thin (at most 24px) with slightly rounded tops
//   - lines are 2px; points have a white ring
//   - grid lines are faint, solid hairlines
//   - correct = blue, incorrect = orange (NOT green/red, which many
//     colour-blind people can't tell apart); a legend names them
//   - hovering a bar or point shows its exact number
// ------------------------------------------------------------------

(function () {
  const holder = document.getElementById("chart-data");
  // No charts on the page (e.g. no reviews yet): nothing to draw.
  if (!holder || typeof Chart === "undefined") return;
  const data = JSON.parse(holder.textContent);

  // Read our colours from style.css, so charts match the rest of the app.
  const css = getComputedStyle(document.documentElement);
  const colour = (name) => css.getPropertyValue(name).trim();
  const blue = colour("--series-1");
  const orange = colour("--series-2");
  const muted = colour("--muted");
  const grid = colour("--border");
  const surface = colour("--surface");

  // Settings shared by every chart.
  Chart.defaults.font.family = getComputedStyle(document.body).fontFamily;
  Chart.defaults.color = muted;                // axis and legend text
  Chart.defaults.maintainAspectRatio = false;  // fill the .chart-box height

  // Axes: faint solid grid lines across, none down; whole numbers only.
  function axes(yExtra) {
    return {
      x: { grid: { display: false }, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
      y: Object.assign({
        beginAtZero: true,
        grid: { color: grid },
        border: { display: false },
        ticks: { precision: 0 },
      }, yExtra || {}),
    };
  }

  // Draw a chart on the canvas with this id, but only if it's on the page
  // (e.g. there are no charts when an area has no reviews yet).
  function draw(id, config) {
    const canvas = document.getElementById(id);
    if (canvas) new Chart(canvas, config);
  }

  // A bar's rounded corners: only the top (the "data end"), not the baseline.
  const roundTop = { topLeft: 4, topRight: 4, bottomLeft: 0, bottomRight: 0 };


  // --- 1. Reviews per day: correct and incorrect, stacked ---
  draw("chart-reviews", {
    type: "bar",
    data: {
      labels: data.days,
      datasets: [
        {
          label: "Correct", data: data.correct, backgroundColor: blue,
          maxBarThickness: 24, borderRadius: 0,
        },
        {
          // The top segment: rounded top, and a 2px white gap underneath
          // so the two colours don't touch.
          label: "Incorrect", data: data.incorrect, backgroundColor: orange,
          maxBarThickness: 24, borderRadius: roundTop, borderSkipped: false,
          borderColor: surface, borderWidth: { bottom: 2, top: 0, left: 0, right: 0 },
        },
      ],
    },
    options: {
      scales: Object.assign(axes(), { x: Object.assign(axes().x, { stacked: true }), y: Object.assign(axes().y, { stacked: true }) }),
      plugins: { legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 12 } } },
      // Hovering anywhere over a day shows both numbers for that day.
      interaction: { mode: "index", intersect: false },
    },
  });


  // --- 2. Retention by week, with the target line ---
  {
    draw("chart-retention", {
      type: "line",
      data: {
        labels: data.weeks,
        datasets: [
          {
            label: "Your retention", data: data.weekly_retention,
            borderColor: blue, backgroundColor: blue, borderWidth: 2,
            pointRadius: 4, pointBorderColor: surface, pointBorderWidth: 2,
            borderCapStyle: "round", borderJoinStyle: "round", tension: 0,
          },
          {
            // The target: a dashed grey line (dashed means "a goal", not data).
            label: "Target (" + data.target + "%)",
            data: data.weeks.map(() => data.target),
            borderColor: muted, borderWidth: 1.5, borderDash: [6, 4],
            pointRadius: 0, pointHoverRadius: 0,
          },
        ],
      },
      options: {
        scales: axes({ min: 0, max: 100, ticks: { callback: (v) => v + "%", stepSize: 25 } }),
        plugins: {
          legend: { position: "top", align: "start", labels: { boxWidth: 12, boxHeight: 2 } },
          tooltip: { callbacks: { label: (ctx) => ctx.dataset.label + ": " + ctx.parsed.y + "%" } },
        },
        interaction: { mode: "index", intersect: false },
      },
    });
  }


  // --- 3. Cards by status (one series, so one colour and no legend) ---
  draw("chart-status", {
    type: "bar",
    data: {
      labels: data.statuses,
      datasets: [{
        label: "Cards", data: data.status_counts, backgroundColor: blue,
        maxBarThickness: 24, borderRadius: roundTop, borderSkipped: "bottom",
      }],
    },
    options: { scales: axes(), plugins: { legend: { display: false } } },
  });


  // --- 4. Coming up: cards due each day for the next 30 days ---
  draw("chart-forecast", {
    type: "bar",
    data: {
      labels: data.forecast_days,
      datasets: [{
        label: "Due", data: data.forecast, backgroundColor: blue,
        maxBarThickness: 24, borderRadius: roundTop, borderSkipped: "bottom",
      }],
    },
    options: { scales: axes(), plugins: { legend: { display: false } } },
  });
})();
