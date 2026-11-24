// day_strip.js
// ------------------------------------------------------------------
// The strip of days in "Past work" (templates/past_work.html):
//   1. when the page opens, scroll the strip so the chosen day is in the
//      middle (otherwise you'd always start at the oldest day),
//   2. make the ◀ ▶ buttons scroll the strip sideways.
// The strip still scrolls without this file (swipe or trackpad); this
// just makes it easier.
// ------------------------------------------------------------------

(function () {
  const strip = document.getElementById("day-strip");
  if (!strip) return;   // no strip on this page

  // 1. Put the chosen day in the middle of the strip.
  // offsetLeft = how far the tile is from the strip's left edge.
  const chosen = strip.querySelector(".day-tile.active");
  // behavior "instant": jump straight there (no sliding past every day).
  if (chosen) {
    strip.scrollTo({
      left: chosen.offsetLeft - strip.clientWidth / 2 + chosen.clientWidth / 2,
      behavior: "instant",
    });
  }

  // 2. ◀ ▶: scroll by most of the strip's width each press.
  // data-strip-move is -1 (left, earlier) or 1 (right, later).
  document.querySelectorAll("[data-strip-move]").forEach(function (button) {
    button.addEventListener("click", function () {
      const direction = Number(button.dataset.stripMove);
      strip.scrollBy({ left: direction * strip.clientWidth * 0.8, behavior: "smooth" });
    });
  });
})();
