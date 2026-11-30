// training_work.js
// ------------------------------------------------------------------
// Runs the Training ground's working screen (training_work.html):
//   1. loads the PDFs with PDF.js (Mozilla's PDF library, in
//      static/vendor/pdfjs) and draws ONLY the pages of the chosen question,
//   2. the question tabs, Prev / Next and the ← → keys,
//   3. hides each answer until "Reveal answer" (it stays revealed for the
//      rest of this visit),
//   4. zoom, "Whole PDF" and "⇄ Swap sides" (remembered on this computer),
//   5. the cover box on the answer side: covers everything below its top
//      edge, which you drag up or down. It stays put while you scroll.
// This is a "module" script (see the template), so it can use "await" and
// "import" at the top level.
// ------------------------------------------------------------------

const data = JSON.parse(document.getElementById("work-data").textContent);

// --- 1. PDF.js ---------------------------------------------------------------
// import(...) loads the library file. GlobalWorkerOptions.workerSrc tells it
// where its "worker" is: the part that reads PDFs in the background, so the
// page doesn't freeze while a big PDF loads.
const pdfjsLib = await import(data.pdfjs);
pdfjsLib.GlobalWorkerOptions.workerSrc = data.pdfjs_worker;

// Open one PDF. The extra folders are for fonts and scanned images that
// some PDFs need (see static/vendor/pdfjs/README.txt).
function openPdf(url) {
  return pdfjsLib.getDocument({
    url: url,
    cMapUrl: data.pdfjs_folder + "cmaps/",
    cMapPacked: true,
    standardFontDataUrl: data.pdfjs_folder + "standard_fonts/",
    wasmUrl: data.pdfjs_folder + "wasm/",
    iccUrl: data.pdfjs_folder + "iccs/",
  }).promise;
}

// The two PDFs, opened once. (If the answers are in the questions PDF,
// both addresses are the same, so it's only opened once.)
const pdfs = {};
pdfs.question = openPdf(data.questions_url);
pdfs.answer = data.answers_url === data.questions_url ? pdfs.question
            : data.answers_url ? openPdf(data.answers_url) : null;


// --- The two sides -----------------------------------------------------------------
// Everything about one side, kept together.
function makeSide(which) {
  const element = document.querySelector(`[data-side="${which}"]`);
  return {
    which: which,                                   // "question" or "answer"
    element: element,
    pages: element.querySelector("[data-pages]"),   // where the pages are drawn
    title: element.querySelector("[data-side-title]"),
    message: element.querySelector("[data-message]"),
    whole: element.querySelector("[data-whole]"),   // the "Whole PDF" switch
    zoom: 1,                                        // 1 = fit the width of the side
    drawing: 0,                                     // see draw(): stops old drawings
  };
}
const sides = { question: makeSide("question"), answer: makeSide("answer") };

let current = 0;                 // which question (its place in the list)
const revealed = new Set();      // the questions whose answer has been revealed

// Show a message in a side instead of pages (e.g. "PDF missing").
function showMessage(side, text) {
  side.message.hidden = !text;
  side.message.textContent = text || "";
}

// Draw a side: its question's pages (or the whole PDF).
async function draw(side) {
  const question = data.questions[current];
  const from = side.which === "question" ? question.q_from : question.a_from;
  const to = side.which === "question" ? question.q_to : question.a_to;
  side.title.textContent = side.which === "question"
    ? `Question ${question.label} · ${question.marks} mark${question.marks === 1 ? "" : "s"}`
    : `Answer ${question.label}`;

  // A new drawing has started: any older one still running stops itself
  // (it checks this number), so quick clicks never mix up pages.
  const drawingNumber = ++side.drawing;
  side.pages.textContent = "";
  showMessage(side, "");

  // The answer side stays empty until Reveal (part 3).
  if (side.which === "answer") {
    const isRevealed = revealed.has(question.id);
    side.element.querySelector("[data-reveal-panel]").hidden = isRevealed;
    updateCover();
    if (!isRevealed) return;
  }
  if (!pdfs[side.which]) {
    showMessage(side, "The answers PDF is missing. Choose one on the set-up page.");
    return;
  }

  let pdf;
  try {
    pdf = await pdfs[side.which];
  } catch (error) {
    showMessage(side, "This PDF couldn't be opened.");
    return;
  }
  // Which pages: just the question's, or all of them. Math.min stops a page
  // number past the end of the PDF from causing an error.
  const last = Math.min(to, pdf.numPages);
  const first = Math.min(from, pdf.numPages);
  const pageNumbers = [];
  for (let n = side.whole.checked ? 1 : first; n <= (side.whole.checked ? pdf.numPages : last); n++) {
    pageNumbers.push(n);
  }
  if (from > pdf.numPages) {
    showMessage(side, `This PDF only has ${pdf.numPages} pages, but the set-up says page ${from}.`);
    return;
  }

  for (const n of pageNumbers) {
    const page = await pdf.getPage(n);
    if (drawingNumber !== side.drawing) return;   // a newer drawing has started
    // Fit the page to the side's width, times the zoom.
    const plain = page.getViewport({ scale: 1 });
    const scale = ((side.pages.clientWidth - 24) / plain.width) * side.zoom;
    const viewport = page.getViewport({ scale: scale });
    // A canvas is a drawing surface. On sharp (high-resolution) screens,
    // draw it at extra detail (devicePixelRatio) so the text isn't blurry.
    const canvas = document.createElement("canvas");
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.floor(viewport.width * ratio);
    canvas.height = Math.floor(viewport.height * ratio);
    canvas.style.width = Math.floor(viewport.width) + "px";
    canvas.style.height = Math.floor(viewport.height) + "px";
    canvas.className = "pdf-page";
    canvas.dataset.page = n;
    canvas.setAttribute("aria-label", `Page ${n}`);
    side.pages.append(canvas);
    await page.render({
      canvas: canvas,
      canvasContext: canvas.getContext("2d"),
      viewport: viewport,
      transform: ratio !== 1 ? [ratio, 0, 0, ratio, 0, 0] : null,
    }).promise;
    if (drawingNumber !== side.drawing) return;
  }
  // In "Whole PDF", start at the question's first page.
  if (side.whole.checked) {
    const start = side.pages.querySelector(`[data-page="${first}"]`);
    if (start) side.pages.scrollTop = start.offsetTop - side.pages.offsetTop;
  } else {
    side.pages.scrollTop = 0;
  }
}


// --- 2. Choosing a question -----------------------------------------------------------
const tabs = document.querySelectorAll("[data-tab]");

function showQuestion(index) {
  // Stay within the list (the first and last questions are the limits).
  current = Math.max(0, Math.min(index, data.questions.length - 1));
  tabs.forEach(function (tab) {
    const isCurrent = Number(tab.dataset.tab) === current;
    tab.classList.toggle("active", isCurrent);
    // aria-current tells screen readers which tab is chosen
    if (isCurrent) tab.setAttribute("aria-current", "true"); else tab.removeAttribute("aria-current");
    // Questions whose answer you've seen get a small tick
    tab.classList.toggle("seen", revealed.has(data.questions[Number(tab.dataset.tab)].id));
  });
  document.querySelector("[data-tab].active").scrollIntoView({ block: "nearest", inline: "nearest" });
  document.getElementById("prev-question").disabled = current === 0;
  document.getElementById("next-question").disabled = current === data.questions.length - 1;
  draw(sides.question);
  draw(sides.answer);
}

tabs.forEach((tab) => tab.addEventListener("click", () => showQuestion(Number(tab.dataset.tab))));
document.getElementById("prev-question").addEventListener("click", () => showQuestion(current - 1));
document.getElementById("next-question").addEventListener("click", () => showQuestion(current + 1));

// The ← and → keys, unless you're TYPING (in a text box, a dropdown or an
// editor), where the arrows move the cursor instead. Switches (checkboxes)
// and buttons don't count, so the arrows still work after clicking one.
document.addEventListener("keydown", function (event) {
  const typingBox = event.target.closest(
    'textarea, select, [contenteditable="true"], input:not([type="checkbox"]):not([type="radio"]):not([type="button"])');
  if (typingBox) return;
  if (event.key === "ArrowLeft") showQuestion(current - 1);
  if (event.key === "ArrowRight") showQuestion(current + 1);
});


// --- 3. Reveal ---------------------------------------------------------------------------
document.querySelector("[data-reveal]").addEventListener("click", function () {
  revealed.add(data.questions[current].id);
  showQuestion(current);   // redraws, now with the answer
});


// --- 4. Zoom, Whole PDF, Swap sides --------------------------------------------------
Object.values(sides).forEach(function (side) {
  side.element.querySelectorAll("[data-zoom]").forEach(function (button) {
    button.addEventListener("click", function () {
      // Each press makes it 20% bigger or smaller, between 50% and 300%.
      side.zoom = Math.max(0.5, Math.min(3, side.zoom + Number(button.dataset.zoom) * 0.2));
      draw(side);
    });
  });
  side.whole.addEventListener("change", () => draw(side));
});

// Swap sides. localStorage remembers it on this computer. (It can be
// switched off in some browsers, so "try" makes sure that never breaks the page.)
const layout = document.getElementById("work-layout");
function readSaved(name) {
  try { return window.localStorage.getItem(name); } catch (error) { return null; }
}
function saveChoice(name, value) {
  try { window.localStorage.setItem(name, value); } catch (error) { /* not saved: that's fine */ }
}
layout.classList.toggle("answers-first", readSaved("training-answers-first") === "yes");
document.getElementById("swap-sides").addEventListener("click", function () {
  const answersFirst = layout.classList.toggle("answers-first");
  saveChoice("training-answers-first", answersFirst ? "yes" : "no");
});

// If the window changes size, redraw so the pages fit again. (It waits until
// you've stopped resizing for a moment, so it doesn't redraw constantly.)
let resizeTimer = null;
window.addEventListener("resize", function () {
  clearTimeout(resizeTimer);
  resizeTimer = setTimeout(() => { draw(sides.question); draw(sides.answer); }, 300);
});


// --- 5. The cover box ----------------------------------------------------------------------
// It covers the answer side from its top edge down to the bottom. The edge
// is kept as a fraction of the frame's height (0 = top, 1 = bottom), so it
// stays in the same place when the window is resized.
const coverBox = document.querySelector("[data-cover-box]");
const coverHandle = document.querySelector("[data-cover-handle]");
const coverSwitch = document.querySelector("[data-cover]");
const frame = sides.answer.element.querySelector(".work-frame");
let coverEdge = 0.35;

// Show the box (only once the answer is revealed and the switch is on),
// with its top edge in the right place.
function updateCover() {
  const isRevealed = revealed.has(data.questions[current].id);
  coverBox.hidden = !(isRevealed && coverSwitch.checked);
  coverBox.style.top = (coverEdge * 100) + "%";
  coverHandle.setAttribute("aria-valuenow", Math.round(coverEdge * 100));
}
coverSwitch.addEventListener("change", updateCover);

// Dragging the handle. "Pointer" events work for a mouse, a pen and a
// finger. setPointerCapture keeps the drag going even if the pointer moves
// off the handle.
coverHandle.addEventListener("pointerdown", function (event) {
  event.preventDefault();
  coverHandle.setPointerCapture(event.pointerId);
  coverHandle.classList.add("dragging");
});
coverHandle.addEventListener("pointermove", function (event) {
  if (!coverHandle.hasPointerCapture(event.pointerId)) return;   // not dragging
  // Where the pointer is, as a fraction of the frame's height, kept between
  // 0 and 0.95 (so the handle can't disappear off the bottom).
  const box = frame.getBoundingClientRect();
  coverEdge = Math.max(0, Math.min(0.95, (event.clientY - box.top) / box.height));
  updateCover();
});
coverHandle.addEventListener("pointerup", function (event) {
  coverHandle.releasePointerCapture(event.pointerId);
  coverHandle.classList.remove("dragging");
});
// The keyboard can move it too (for people who don't use a mouse).
coverHandle.addEventListener("keydown", function (event) {
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    event.stopPropagation();   // don't also change question
    coverEdge = Math.max(0, Math.min(0.95, coverEdge + (event.key === "ArrowDown" ? 0.05 : -0.05)));
    updateCover();
  }
});


// --- Start on the first question ---
showQuestion(0);
