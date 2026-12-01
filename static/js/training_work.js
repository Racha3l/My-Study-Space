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
//   6. (TG3) marking: the mark buttons, saving each attempt, snapshots of
//      the pages for the Error log, "Change mark", and "mark it before
//      moving on".
//   7. (TG4a) the Notes and Meta-questions tabs under each side: one notes
//      editor per side (its text swapped when you change question, saved
//      automatically), and the current question's meta-question lists.
//      (The meta-question boxes themselves are run by meta_questions.js.)
//   (TG5) 📖 Review mode (sitting.review): only questions you've marked,
//   answers shown, no marking bar and no rules; notes, meta-questions and
//   cues still work. Nothing about the sitting is saved.
//   8. (TG4b) the sitting (carry on where you left off), the Model answer
//      and Cues tabs, and your spec's "can't move on until" rules, with a
//      "To move on:" checklist and the browser's "Leave page?" warning.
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
// This sitting (TG4b): the answers already revealed in it and its marks,
// so "Continue where you left off" brings them back.
const sitting = data.sitting;
const revealed = new Set(sitting.revealed);   // the questions whose answer has been revealed
const marked = new Map();        // this sitting's results: question id -> result
Object.entries(sitting.marked).forEach(([id, result]) => marked.set(Number(id), result));
let changing = false;            // true while "Change mark" is open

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
  index = Math.max(0, Math.min(index, data.questions.length - 1));
  // Your spec's rule: once an answer is revealed, mark it before moving on.
  const here = data.questions[current];
  const needs = stillNeeds(here);
  if (index !== current && needs.length) {
    setMarkStatus("Before moving on: " + needs.join(", ") + ".", true);
    markBar.scrollIntoView({ behavior: "smooth", block: "nearest" });
    return;
  }
  if (index !== current) {
    changing = false;
    // Remember where you are, so "Continue where you left off" comes back here.
    postJson(sitting.current_url, { question_id: data.questions[index].id });
  }
  current = index;
  tabs.forEach(function (tab) {
    const isCurrent = Number(tab.dataset.tab) === current;
    tab.classList.toggle("active", isCurrent);
    // aria-current tells screen readers which tab is chosen
    if (isCurrent) tab.setAttribute("aria-current", "true"); else tab.removeAttribute("aria-current");
  });
  showTabResults();
  updateMarkBar();
  showExtras();
  updateMoveOn();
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
  const question = data.questions[current];
  revealed.add(question.id);
  // Saved in the sitting: seeing the answer means your next mark for this
  // question won't count as a first attempt if you leave without marking.
  postJson(sitting.reveal_url, { question_id: question.id });
  showQuestion(current);   // redraws, now with the answer
});

// Send JSON to the server in the background (used for small things like
// "which question am I on"). Problems are ignored: they don't lose any work.
function postJson(url, body) {
  if (!url) return Promise.resolve(null);   // review mode: nothing to save
  return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
    .catch(() => null);
}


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

// The PDF area's height: drag the handle under either frame (both sides
// change together, so the question and answer stay level). It's kept as a
// share of the screen's height ("vh"), so it suits the screen, and
// remembered on this computer like Swap sides. The pages are drawn to fit
// the frame's WIDTH, so nothing needs redrawing.
const MIN_HEIGHT_VH = 20;   // never smaller than a fifth of the screen
const MAX_HEIGHT_VH = 90;
function setFrameHeight(vh) {
  const height = Math.min(MAX_HEIGHT_VH, Math.max(MIN_HEIGHT_VH, vh));
  layout.style.setProperty("--frame-height", height + "vh");
  return height;
}
// The height you chose last time (if any)
const savedHeight = Number(readSaved("training-frame-height"));
if (savedHeight) setFrameHeight(savedHeight);

document.querySelectorAll("[data-frame-resize]").forEach(function (handle) {
  // The frame just above this handle (they're the same height on both sides)
  const frame = handle.previousElementSibling;
  let startY = 0;
  let startVh = 0;
  let height = 0;

  // Dragging with a mouse, finger or pen. setPointerCapture keeps the drag
  // going even when the pointer moves faster than the handle.
  handle.addEventListener("pointerdown", function (event) {
    handle.setPointerCapture(event.pointerId);
    handle.classList.add("dragging");
    startY = event.clientY;
    startVh = (frame.getBoundingClientRect().height / window.innerHeight) * 100;
    height = startVh;
  });
  handle.addEventListener("pointermove", function (event) {
    if (!handle.classList.contains("dragging")) return;
    // How far the pointer has moved, as a share of the screen's height
    height = setFrameHeight(startVh + ((event.clientY - startY) / window.innerHeight) * 100);
  });
  function endDrag() {
    if (!handle.classList.contains("dragging")) return;
    handle.classList.remove("dragging");
    saveChoice("training-frame-height", Math.round(height));
  }
  handle.addEventListener("pointerup", endDrag);
  handle.addEventListener("pointercancel", endDrag);

  // Double-click: back to the normal height
  handle.addEventListener("dblclick", function () {
    layout.style.removeProperty("--frame-height");
    saveChoice("training-frame-height", "");
  });

  // The keyboard: ↑ makes it shorter, ↓ taller (5% of the screen each press).
  // stopPropagation: these keys mustn't also move the cover box or the page.
  handle.addEventListener("keydown", function (event) {
    if (event.key !== "ArrowUp" && event.key !== "ArrowDown") return;
    event.preventDefault();
    event.stopPropagation();
    const now = (frame.getBoundingClientRect().height / window.innerHeight) * 100;
    saveChoice("training-frame-height", Math.round(setFrameHeight(now + (event.key === "ArrowUp" ? -5 : 5))));
  });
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


// --- 6. Marking (TG3) ---------------------------------------------------------------
const markBar = document.querySelector("[data-mark-bar]");
const markChoose = markBar.querySelector("[data-mark-choose]");
const markButtons = markBar.querySelector("[data-mark-buttons]");
const markResult = markBar.querySelector("[data-mark-result]");
const markStatus = markBar.querySelector("[data-mark-status]");
const entryLink = markBar.querySelector("[data-entry-link]");
let saving = false;   // true while a mark is being saved (stops double-clicks)

function setMarkStatus(message, isError) {
  markStatus.textContent = message;
  markStatus.classList.toggle("save-error", Boolean(isError));
}

// The result to show for a question: this sitting's, or else your last one.
function resultFor(question) {
  return marked.get(question.id) || question.last;
}

// Each tab shows ✓ or ✗ for its result (data-result is styled in style.css).
// The hover text says when, e.g. "Last time: 1/4 on 28/11/2026 14:05".
function showTabResults() {
  tabs.forEach(function (tab) {
    const question = data.questions[Number(tab.dataset.tab)];
    const result = resultFor(question);
    if (result) {
      tab.dataset.result = result.correct ? "correct" : "wrong";
      tab.title = (marked.has(question.id) ? "This sitting: " : "Last time: ")
        + result.marks_scored + "/" + result.marks_available
        + (marked.has(question.id) ? "" : " on " + result.when);
    } else {
      delete tab.dataset.result;
      tab.title = "Not marked yet";
    }
  });
}

// "This sitting: 7 / 12 marks · 3 of 4 questions marked"
function showScore() {
  if (sitting.review) {
    document.getElementById("sitting-score").textContent =
      `📖 Review mode: the answers to the ${data.questions.length} question${data.questions.length === 1 ? "" : "s"} you've marked. Nothing here is marked or counted.`;
    return;
  }
  const results = [...marked.values()];
  const scored = results.reduce((total, r) => total + r.marks_scored, 0);
  const available = results.reduce((total, r) => total + r.marks_available, 0);
  document.getElementById("sitting-score").textContent = results.length
    ? `This sitting: ${scored} / ${available} marks · ${results.length} of ${data.questions.length} questions marked`
    : "Nothing marked yet this sitting.";
}

// Show the right part of the marking bar for the question you're on.
function updateMarkBar() {
  const question = data.questions[current];
  markBar.hidden = !revealed.has(question.id) || sitting.review;   // no marking in review mode
  setMarkStatus("");
  const result = marked.get(question.id);
  const choosing = !result || changing;
  markChoose.hidden = !choosing;
  markResult.hidden = choosing;
  if (choosing) {
    drawMarkButtons(question, result);
  } else {
    // e.g. "✓ 4/4 · First attempt" or "✗ 1/4"
    markResult.querySelector("[data-result-text]").innerHTML = "";
    const text = document.createElement("strong");
    text.className = result.correct ? "result-tick" : "result-cross";
    text.textContent = (result.correct ? "✓ " : "✗ ") + result.marks_scored + "/" + result.marks_available;
    markResult.querySelector("[data-result-text]").append(text,
      result.is_first ? " · your first attempt" : "");
    entryLink.hidden = !result.entry_url;
    if (result.entry_url) entryLink.href = result.entry_url;
  }
}

// The mark buttons: 0 up to the question's marks (one press saves). Over
// 15 marks there would be too many buttons, so it's a number box instead.
function drawMarkButtons(question, result) {
  markButtons.textContent = "";
  if (question.marks <= 15) {
    for (let mark = 0; mark <= question.marks; mark++) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "mark-button";
      button.textContent = mark;
      // When changing, the current mark is highlighted
      if (result && result.marks_scored === mark) button.classList.add("current");
      button.addEventListener("click", () => saveMark(mark));
      markButtons.append(button);
    }
    markButtons.append(` out of ${question.marks}`);
  } else {
    const box = document.createElement("input");
    box.type = "number";
    box.min = 0;
    box.max = question.marks;
    box.className = "mark-box";
    box.setAttribute("aria-label", "Marks scored");
    if (result) box.value = result.marks_scored;
    const save = document.createElement("button");
    save.type = "button";
    save.className = "button button-small";
    save.textContent = "Save mark";
    save.addEventListener("click", () => saveMark(Number(box.value)));
    // Pressing Enter in the box saves too
    box.addEventListener("keydown", (event) => { if (event.key === "Enter") saveMark(Number(box.value)); });
    markButtons.append(box, ` out of ${question.marks} `, save);
  }
}

// Snapshots for the Error log: draw each page into a picture (JPEG, to keep
// it small) and upload it. Gives the pictures' addresses. If something goes
// wrong, it gives what it managed: the entry still gets the page numbers.
async function snapshots(which, from, to, uploadUrl) {
  const addresses = [];
  try {
    const pdf = await pdfs[which];
    for (let n = from; n <= Math.min(to, pdf.numPages); n++) {
      const page = await pdf.getPage(n);
      const plain = page.getViewport({ scale: 1 });
      const viewport = page.getViewport({ scale: 1100 / plain.width });   // 1100 pixels wide
      const canvas = document.createElement("canvas");
      canvas.width = Math.floor(viewport.width);
      canvas.height = Math.floor(viewport.height);
      await page.render({ canvas: canvas, canvasContext: canvas.getContext("2d"), viewport: viewport }).promise;
      // toBlob turns the drawing into a picture file (0.85 = good quality, small size)
      const blob = await new Promise((done) => canvas.toBlob(done, "image/jpeg", 0.85));
      const form = new FormData();
      form.append("image", blob, "snapshot.jpg");
      const response = await fetch(uploadUrl, { method: "POST", body: form });
      const reply = await response.json();
      if (response.ok && reply.saved) addresses.push(reply.url);
    }
  } catch (error) {
    // Carry on without (more) pictures
  }
  return addresses;
}

// The 📌 Context picture (TG6b): everything printed before a part that it
// needs (found by 🔍 Find questions), cut out of the paper. strips = a list
// of {page, top, bottom} (top / bottom as fractions of the page's height),
// stacked one under another in ONE picture. Gives the picture's address,
// or null if it couldn't be made.
async function stemSnapshot(strips, uploadUrl) {
  try {
    const pdf = await pdfs.question;
    const pieces = [];
    const drawn = {};   // each page is drawn once, even if it has several strips
    for (const strip of strips) {
      if (!drawn[strip.page]) {
        const page = await pdf.getPage(strip.page);
        const plain = page.getViewport({ scale: 1 });
        const viewport = page.getViewport({ scale: 1100 / plain.width });   // 1100 pixels wide
        const whole = document.createElement("canvas");
        whole.width = Math.floor(viewport.width);
        whole.height = Math.floor(viewport.height);
        await page.render({ canvas: whole, canvasContext: whole.getContext("2d"), viewport: viewport }).promise;
        drawn[strip.page] = whole;
      }
      const whole = drawn[strip.page];
      pieces.push({ whole: whole, top: Math.floor(strip.top * whole.height),
                    height: Math.max(20, Math.floor((strip.bottom - strip.top) * whole.height)) });
    }
    // One picture with every strip, a small white gap between them
    const gap = 16;
    const picture = document.createElement("canvas");
    picture.width = 1100;
    picture.height = pieces.reduce((sum, p) => sum + p.height, 0) + gap * (pieces.length - 1);
    const pen = picture.getContext("2d");
    pen.fillStyle = "#ffffff";
    pen.fillRect(0, 0, picture.width, picture.height);
    let y = 0;
    pieces.forEach(function (p) {
      pen.drawImage(p.whole, 0, p.top, p.whole.width, p.height, 0, y, picture.width, p.height);
      y += p.height + gap;
    });
    const blob = await new Promise((done) => picture.toBlob(done, "image/jpeg", 0.85));
    const form = new FormData();
    form.append("image", blob, "context.jpg");
    const response = await fetch(uploadUrl, { method: "POST", body: form });
    const reply = await response.json();
    return response.ok && reply.saved ? reply.url : null;
  } catch (error) {
    return null;   // the entry is still made, just without this picture
  }
}

// Save a mark (a new attempt, or a change to this sitting's one).
async function saveMark(mark) {
  const question = data.questions[current];
  if (saving) return;
  if (!Number.isInteger(mark) || mark < 0 || mark > question.marks) {
    setMarkStatus(`Choose a mark from 0 to ${question.marks}.`, true);
    return;
  }
  saving = true;
  const result = marked.get(question.id);
  const body = { marks_scored: mark, sitting_id: sitting.id };
  try {
    // A cross needs an Error log entry with pictures of the pages, unless
    // this attempt already has one.
    if (mark < question.marks && !(result && result.entry_url)) {
      setMarkStatus("Saving, and adding pictures of the pages to the Error log…");
      body.question_images = await snapshots("question", question.q_from, question.q_to, question.image_url);
      body.answer_images = pdfs.answer ? await snapshots("answer", question.a_from, question.a_to, question.image_url) : [];
      // A part of a question (found by 🔍 Find questions): a picture of its
      // opening information, for the entry's 📌 Context box
      if (question.strips && question.strips.length) body.stem_image = await stemSnapshot(question.strips, question.image_url);
    } else {
      setMarkStatus("Saving…");
    }
    const response = await fetch(result ? result.change_url : question.attempt_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const reply = await response.json();
    if (!response.ok || !reply.saved) throw new Error(reply.error || "Couldn't save the mark.");
    marked.set(question.id, reply.result);
    changing = false;
    showTabResults();
    showScore();
    updateMarkBar();
    showExtras();
    updateMoveOn();
    if (reply.entry_created) setMarkStatus("Added to the Error log, with pictures of the question and mark scheme.");
    // A cross: open the Model answer tab, as that's what's needed next.
    if (!reply.result.correct) openExtrasTab("answer", "model");
  } catch (error) {
    setMarkStatus(error.message + " Please try again.", true);
  } finally {
    saving = false;
  }
}

// "Change mark": show the buttons again, with your mark highlighted.
markBar.querySelector("[data-change]").addEventListener("click", function () {
  changing = true;
  updateMarkBar();
});


// --- 7. Notes and meta-questions (TG4a) -------------------------------------------------
const extrasFor = {
  question: document.querySelector('[data-extras="question"]'),
  answer: document.querySelector('[data-extras="answer"]'),
};

// The tabs above each side's extras: "📝 Notes" and "❓ Meta-questions".
Object.values(extrasFor).forEach(function (extras) {
  extras.querySelectorAll("[data-extras-tab]").forEach(function (tab) {
    tab.addEventListener("click", function () {
      extras.querySelectorAll("[data-extras-tab]").forEach((t) => t.classList.toggle("active", t === tab));
      extras.querySelectorAll("[data-extras-panel]").forEach(function (panel) {
        panel.hidden = panel.dataset.extrasPanel !== tab.dataset.extrasTab;
      });
    });
  });
});

// Show the current question's meta-question lists (and hide the others),
// and the answer side's extras only once the answer is revealed.
function showExtras() {
  const question = data.questions[current];
  extrasFor.answer.hidden = !revealed.has(question.id);
  document.querySelectorAll("[data-for-question]").forEach(function (box) {
    box.hidden = Number(box.dataset.forQuestion) !== question.id;
  });
  updateMetaCounts();
  loadNotes(question);
  loadModel(question);
  loadCues(question);
}

// "❓ Meta-questions (2)": how many boxes are in the current question's list.
function updateMetaCounts() {
  const question = data.questions[current];
  Object.values(extrasFor).forEach(function (extras) {
    const list = extras.querySelector(`[data-for-question="${question.id}"] .meta-list`);
    const count = list ? list.querySelectorAll(".meta-box").length : 0;
    extras.querySelector("[data-meta-count]").textContent = count ? `(${count})` : "";
  });
}
// Keep the counts right when meta-questions are added or binned: a
// MutationObserver calls updateMetaCounts whenever a list's contents change.
const listWatcher = new MutationObserver(updateMetaCounts);
document.querySelectorAll(".work-extras .meta-list").forEach((list) => listWatcher.observe(list, { childList: true }));


// --- The two notes editors (one per side) ---
// The same small editor as the Error log (editor_setup.js), with the
// formatting toolbar closed until "Aa Formatting" is pressed.
const noteCommands = {
  bold: (editor) => editor.chain().focus().toggleBold().run(),
  italic: (editor) => editor.chain().focus().toggleItalic().run(),
  underline: (editor) => editor.chain().focus().toggleUnderline().run(),
  highlight: (editor) => editor.chain().focus().toggleHighlight({ color: "#fff3a3" }).run(),
  bulletList: (editor) => editor.chain().focus().toggleBulletList().run(),
  orderedList: (editor) => editor.chain().focus().toggleOrderedList().run(),
  mathInline: (editor) => EditorTools.openMathBox(editor, "inline"),
  mathBlock: (editor) => EditorTools.openMathBox(editor, "block"),
};
const notesPicker = document.getElementById("notes-image-picker");
let pickerTarget = null;   // which side's notes the chosen image goes in

function makeNotes(which) {
  const extras = extrasFor[which];
  const field = which === "question" ? "question_notes" : "answer_notes";
  const notes = {
    which: which,
    field: field,                       // "question_notes" or "answer_notes"
    question: null,                     // the question whose notes are showing
    loading: false,                     // true while swapping the text in
    unsaved: false,
    timer: null,
    status: extras.querySelector("[data-notes-status]"),
    edited: extras.querySelector("[data-notes-edited]"),
  };
  notes.editor = new TipTap.Editor({
    element: extras.querySelector("[data-notes-editor]"),
    extensions: noteEditorExtensions(false,
      (kind, node, pos) => EditorTools.openMathBox(notes.editor, kind, node, pos),
      which === "question" ? "Notes on this question…" : "Notes on the mark scheme answer…"),
    content: "",
    editorProps: {
      // Pasting or dropping images uploads them (like notes)
      handlePaste: function (view, event) {
        const images = EditorTools.imagesIn(event.clipboardData);
        if (images.length === 0) return false;
        images.forEach((file) => uploadNoteImage(notes, file));
        return true;
      },
    },
    onUpdate: function () {
      if (notes.loading) return;   // swapping questions isn't a change
      notes.unsaved = true;
      notes.status.textContent = "· Unsaved changes…";
      clearTimeout(notes.timer);
      notes.timer = setTimeout(() => saveNotes(notes), 1000);
    },
  });
  // Its toolbar, and the "Aa Formatting" button that opens and closes it.
  const toolbar = extras.querySelector(".mini-toolbar");
  toolbar.addEventListener("mousedown", (event) => { if (event.target.closest("button")) event.preventDefault(); });
  toolbar.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-command]");
    if (!button) return;
    if (button.dataset.command === "image") {
      pickerTarget = notes;
      notesPicker.click();
    } else {
      // Put the cursor back in the editor straight away (the editor's own
      // focus waits a moment, and fast typing could land elsewhere).
      notes.editor.view.focus();
      noteCommands[button.dataset.command](notes.editor);
    }
  });
  const toggle = extras.querySelector('[data-format-toggle="notes"]');
  // Clicking "Aa Formatting" doesn't take the cursor out of the editor.
  toggle.addEventListener("mousedown", (event) => event.preventDefault());
  toggle.addEventListener("click", function () {
    toolbar.hidden = !toolbar.hidden;
    toggle.setAttribute("aria-expanded", toolbar.hidden ? "false" : "true");
    toggle.querySelector("span").textContent = toolbar.hidden ? "▸" : "▾";
  });
  return notes;
}

const notesFor = { question: makeNotes("question"), answer: makeNotes("answer") };

notesPicker.addEventListener("change", function () {
  if (notesPicker.files.length > 0 && pickerTarget) {
    // pickerTarget is a notes editor, or {custom: an upload function}
    // (the model answer and cue editors, part 8).
    if (pickerTarget.custom) pickerTarget.custom(notesPicker.files[0]);
    else uploadNoteImage(pickerTarget, notesPicker.files[0]);
  }
  notesPicker.value = "";
});

function uploadNoteImage(notes, file) {
  return EditorTools.uploadImage({
    editor: notes.editor,
    url: notes.question.image_url,
    file: file,
    position: null,
    setStatus: (message) => { notes.status.textContent = "· " + message; },
  });
}

// Save one side's notes for the question they belong to.
async function saveNotes(notes) {
  clearTimeout(notes.timer);
  if (!notes.question || !notes.unsaved) return;
  const question = notes.question;
  const html = notes.editor.getHTML();
  question[notes.field] = html;   // remember it here too, for switching back
  notes.status.textContent = "· Saving…";
  try {
    const response = await fetch(question.notes_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ [notes.field]: html }),
    });
    const reply = await response.json();
    if (!response.ok || !reply.saved) throw new Error("Save failed");
    notes.unsaved = false;
    question.notes_edited = reply.edited;
    if (notes.question === question) {
      notes.status.textContent = "· Saved " + reply.saved_at;
      notes.edited.textContent = reply.edited ? "Last edited " + reply.edited : "";
    }
  } catch (error) {
    notes.status.textContent = "· Couldn't save. Trying again…";
    notes.timer = setTimeout(() => saveNotes(notes), 3000);
  }
}

// Show a question's notes in both editors (saving the previous ones first).
function loadNotes(question) {
  Object.values(notesFor).forEach(function (notes) {
    if (notes.question === question) return;
    if (notes.unsaved) saveNotes(notes);
    notes.question = question;
    notes.loading = true;
    notes.editor.commands.setContent(question[notes.field] || "");
    notes.loading = false;
    notes.status.textContent = "";
    notes.edited.textContent = question.notes_edited ? "Last edited " + question.notes_edited : "";
  });
}

// Leaving the page with notes still waiting: send them straight away.
window.addEventListener("pagehide", function () {
  Object.values(notesFor).forEach(function (notes) {
    if (notes.unsaved && notes.question) {
      navigator.sendBeacon(notes.question.notes_url,
        new Blob([JSON.stringify({ [notes.field]: notes.editor.getHTML() })], { type: "application/json" }));
    }
  });
});


// --- 8. The rules, the model answer, cues and finishing (TG4b) --------------------------

// What a question still needs before you can move on (your spec's rules).
// Only for questions revealed in this sitting: unrevealed ones can be skipped.
function stillNeeds(question) {
  if (sitting.review || !revealed.has(question.id)) return [];
  const result = marked.get(question.id);
  if (!result) return ["mark it"];
  const needs = [];
  // Meta-questions on BOTH sides need answers (the box has the class
  // "unanswered" until its answer is written: see meta_questions.js).
  const unanswered = document.querySelectorAll(
    `[data-for-question="${question.id}"] .meta-box.unanswered`).length;
  if (unanswered) needs.push(`answer ${unanswered} meta-question${unanswered === 1 ? "" : "s"}`);
  if (!result.correct) {
    if (!question.cues.length) needs.push("add a cue");
    if (!hasWords(result.model_answer)) needs.push("write the model answer");
  }
  return needs;
}

// True if some editor HTML has anything in it (text, a picture or maths).
function hasWords(html) {
  if (!html) return false;
  if (html.includes("<img") || html.includes("data-latex")) return true;
  const box = document.createElement("div");
  box.innerHTML = html;
  return box.textContent.trim() !== "";
}

// The "To move on:" checklist under the marking bar, ticked off as you go.
const moveOn = document.querySelector("[data-move-on]");
function updateMoveOn() {
  const question = data.questions[current];
  const result = marked.get(question.id);
  if (!revealed.has(question.id) || !result) {
    moveOn.hidden = true;
    return;
  }
  const needs = stillNeeds(question);
  // Every rule for this question, ticked (✓) if it's met.
  const unanswered = needs.find((n) => n.startsWith("answer"));
  const rules = [["Marked", true], [unanswered ? unanswered[0].toUpperCase() + unanswered.slice(1) : "Meta-questions answered", !unanswered]];
  if (!result.correct) {
    rules.push(["Add a cue", question.cues.length > 0]);
    rules.push(["Write the model answer", hasWords(result.model_answer)]);
  }
  const list = moveOn.querySelector("[data-move-on-list]");
  list.textContent = "";
  rules.forEach(function ([text, done]) {
    const item = document.createElement("li");
    item.className = done ? "done" : "";
    item.textContent = (done ? "✓ " : "☐ ") + text;
    list.append(item);
  });
  moveOn.hidden = false;
  moveOn.classList.toggle("all-done", needs.length === 0);
  // Once everything's done, the red "Before moving on…" message goes away.
  if (needs.length === 0 && markStatus.textContent.startsWith("Before moving on")) setMarkStatus("");
  checkFinished();
}

// Meta-question boxes change (added, binned, answered): update the checklist.
// attributeFilter "class": a box gains / loses "unanswered" when it's saved.
// It watches ONLY the meta-question panels (watching the checklist too
// would make each update trigger another, forever).
const metaWatcher = new MutationObserver(updateMoveOn);
document.querySelectorAll('.work-extras [data-extras-panel="meta"]').forEach(function (panel) {
  metaWatcher.observe(panel, { subtree: true, childList: true, attributes: true, attributeFilter: ["class"] });
});

// Open one of a side's tabs, e.g. openExtrasTab("answer", "model").
function openExtrasTab(which, name) {
  const tab = extrasFor[which].querySelector(`[data-extras-tab="${name}"]`);
  if (tab) tab.click();
}

// When every question has been marked in this sitting and meets the rules,
// tell the server the sitting is finished (it checks too).
let finished = false;
async function checkFinished() {
  if (finished || sitting.review) return;
  const allDone = data.questions.every((q) => marked.has(q.id) && stillNeeds(q).length === 0);
  if (!allDone) return;
  const response = await postJson(sitting.finish_url, {});
  if (!response) return;
  const reply = await response.json();
  if (reply.finished) {
    finished = true;
    document.getElementById("sitting-score").textContent += " · 🎉 Sitting complete";
  }
}

// The browser's own "Leave page?" warning, if a revealed question isn't done.
// (Everything is saved anyway, and "Continue where you left off" brings you
// back; this just stops you leaving by accident.)
window.addEventListener("beforeunload", function (event) {
  if (data.questions.some((q) => stillNeeds(q).length)) {
    event.preventDefault();
    event.returnValue = "";   // older browsers need this as well
  }
});


// --- The Model answer tab: one editor, swapped per question ---
// The result whose Error log entry it belongs to: this sitting's mark, or
// in review mode your last one.
function modelResult(question) {
  return marked.get(question.id) || (sitting.review ? question.last : null);
}
const modelBox = document.querySelector("[data-model-box]");
const modelNone = document.querySelector("[data-model-none]");
const modelTrigger = document.querySelector("[data-model-trigger]");
const modelStatus = document.querySelector("[data-model-status]");
const model = { question: null, loading: false, timer: null, unsaved: false };

model.editor = new TipTap.Editor({
  element: document.querySelector("[data-model-editor]"),
  extensions: noteEditorExtensions(false,
    (kind, node, pos) => EditorTools.openMathBox(model.editor, kind, node, pos),
    "The answer that would get full marks…"),
  content: "",
  editorProps: {
    handlePaste: function (view, event) {
      const images = EditorTools.imagesIn(event.clipboardData);
      if (images.length === 0) return false;
      images.forEach((file) => uploadModelImage(file));
      return true;
    },
  },
  onUpdate: function () {
    if (model.loading) return;
    scheduleModelSave();
    // The checklist updates as soon as you start typing
    const result = modelResult(model.question);
    if (result) { result.model_answer = model.editor.getHTML(); updateMoveOn(); }
  },
});
modelTrigger.addEventListener("input", scheduleModelSave);
wireToolbar(extrasFor.answer, "model", () => model.editor, (file) => uploadModelImage(file));

function uploadModelImage(file) {
  const result = modelResult(model.question);
  return EditorTools.uploadImage({ editor: model.editor, url: result.entry_image_url, file: file, position: null,
                                   setStatus: (message) => { modelStatus.textContent = "· " + message; } });
}

function scheduleModelSave() {
  if (model.loading) return;
  model.unsaved = true;
  modelStatus.textContent = "· Unsaved changes…";
  clearTimeout(model.timer);
  model.timer = setTimeout(saveModel, 1000);
}

// Saved into the Error log entry (the same save as the entry's own page).
async function saveModel() {
  clearTimeout(model.timer);
  const question = model.question;
  const result = question && modelResult(question);
  if (!result || !result.entry_save_url || !model.unsaved) return;
  result.model_answer = model.editor.getHTML();
  result.trigger_note = modelTrigger.value;
  modelStatus.textContent = "· Saving…";
  try {
    const response = await fetch(result.entry_save_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ model_answer: result.model_answer, trigger_note: result.trigger_note }),
    });
    const reply = await response.json();
    if (!response.ok || !reply.saved) throw new Error("Save failed");
    model.unsaved = false;
    modelStatus.textContent = "· Saved " + reply.saved_at +
      (reply.missing.length ? "" : " · the entry is complete and will be retested");
    updateMoveOn();
  } catch (error) {
    modelStatus.textContent = "· Couldn't save. Trying again…";
    model.timer = setTimeout(saveModel, 3000);
  }
}

// Show the current question's model answer (only for a cross with an entry).
function loadModel(question) {
  if (model.question !== question && model.unsaved) saveModel();
  const result = modelResult(question);
  const show = Boolean(result && !result.correct && result.entry_save_url);
  modelBox.hidden = !show;
  modelNone.hidden = show;
  if (!show || model.question === question) { model.question = question; return; }
  model.question = question;
  model.loading = true;
  model.editor.commands.setContent(result.model_answer || "");
  modelTrigger.value = result.trigger_note || "";
  model.loading = false;
  modelStatus.textContent = "";
  document.querySelector("[data-model-entry]").href = result.entry_url || "#";
}


// --- The Cues tab: two editors (front and back) and the deck ---
const cueEditors = {};
["front", "back"].forEach(function (part) {
  cueEditors[part] = new TipTap.Editor({
    element: document.querySelector(`[data-cue-editor="${part}"]`),
    extensions: noteEditorExtensions(false,
      (kind, node, pos) => EditorTools.openMathBox(cueEditors[part], kind, node, pos),
      part === "front" ? "e.g. What must you name when asked for a limiting factor?" : "The answer…"),
    content: "",
  });
  wireToolbar(extrasFor.answer, "cue-" + part, () => cueEditors[part], function (file) {
    return EditorTools.uploadImage({ editor: cueEditors[part], url: data.questions[current].cue_image_url,
                                     file: file, position: null, setStatus: (m) => { cueStatus.textContent = m; } });
  });
});
const cueStatus = document.querySelector("[data-cue-status]");
const cueArea = document.querySelector("[data-cue-area]");
const cueSubtopic = document.querySelector("[data-cue-subtopic]");

// Show the current question's cues, and set the deck to its subtopic.
function loadCues(question) {
  cueSubtopic.value = String(question.subtopic_id);
  const list = document.querySelector("[data-cue-list]");
  list.textContent = "";
  question.cues.forEach(function (cue) {
    const item = document.createElement("li");
    const link = document.createElement("a");
    link.href = cue.url;
    link.textContent = "✓ " + cue.label;
    item.append(link);
    list.append(item);
  });
  extrasFor.answer.querySelector("[data-cue-count]").textContent = question.cues.length ? `(${question.cues.length})` : "";
}

document.querySelector("[data-cue-add]").addEventListener("click", async function (event) {
  const button = event.currentTarget;
  const question = data.questions[current];
  if (cueEditors.front.isEmpty || cueEditors.back.isEmpty) {
    cueStatus.textContent = "Write the front and the back first.";
    return;
  }
  button.disabled = true;
  cueStatus.textContent = "Adding…";
  try {
    const response = await fetch(question.cue_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ front: cueEditors.front.getHTML(), back: cueEditors.back.getHTML(),
                             area: cueArea.value, subtopic_id: Number(cueSubtopic.value) }),
    });
    const reply = await response.json();
    if (!response.ok || !reply.saved) throw new Error(reply.error || "Couldn't add it.");
    question.cues = reply.cues;
    cueEditors.front.commands.clearContent();
    cueEditors.back.commands.clearContent();
    cueStatus.textContent = "Added to the Quiz.";
    loadCues(question);
    updateMoveOn();
  } catch (error) {
    cueStatus.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});


// The formatting toolbar for one editor in a side's extras, plus its
// "Aa Formatting" button (the same as the notes toolbars in part 7).
//   name     - the toolbar's data-for, e.g. "model" or "cue-front"
//   editorOf - gives the editor; upload - what the 🖼 Image button does
function wireToolbar(extras, name, editorOf, upload) {
  const toolbar = extras.querySelector(`.mini-toolbar[data-for="${name}"]`);
  const picker = document.getElementById("notes-image-picker");
  toolbar.addEventListener("mousedown", (event) => { if (event.target.closest("button")) event.preventDefault(); });
  toolbar.addEventListener("click", function (event) {
    const button = event.target.closest("button[data-command]");
    if (!button) return;
    if (button.dataset.command === "image") {
      // The shared hidden picker: send the chosen file to this editor
      pickerTarget = { custom: upload };
      picker.click();
    } else {
      editorOf().view.focus();
      noteCommands[button.dataset.command](editorOf());
    }
  });
  const toggle = extras.querySelector(`[data-format-toggle="${name}"]`);
  toggle.addEventListener("mousedown", (event) => event.preventDefault());
  toggle.addEventListener("click", function () {
    toolbar.hidden = !toolbar.hidden;
    toggle.setAttribute("aria-expanded", toolbar.hidden ? "false" : "true");
    toggle.querySelector("span").textContent = toolbar.hidden ? "▸" : "▾";
  });
}

// Leaving the page with the model answer still waiting: send it now.
window.addEventListener("pagehide", function () {
  const result = model.question && modelResult(model.question);
  if (model.unsaved && result && result.entry_save_url) {
    navigator.sendBeacon(result.entry_save_url, new Blob([JSON.stringify(
      { model_answer: model.editor.getHTML(), trigger_note: modelTrigger.value })], { type: "application/json" }));
  }
});


// --- Start: where you left off (or the first question) ---
showScore();
showQuestion(sitting.start);
