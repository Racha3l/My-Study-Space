// ------------------------------------------------------------------
// question_finder.js: "🔍 Find questions" on a question set's set-up page
// (TG6a). It READS the question paper and the mark scheme (typed PDFs, not
// scans) with PDF.js, and works out every question by itself:
//   - where each question starts (its label at the left margin: AQA's
//     "0 1 . 1" style, or "1 (a) (i)" / "(b)" / "(ii)" style),
//   - its marks ("[2 marks]", "[2]" or "(2)" at the right),
//   - its question pages, and its answer pages in the mark scheme (found by
//     looking for the same label there).
// Parts like 1.1 and 1.2 are each their own question (the user's choice).
// Nothing is saved until you press "✓ Use these" in the preview.
// It also keeps, for each part, where its question's opening information
// ("stem") is on the page and the text of its row in the mark scheme. Those
// are for the 📌 Context box in the Error log (the next step, TG6b).
//
// This is a MODULE script (type="module"), like training_work.js, because
// PDF.js is a module. The rules are in plain functions near the top; the
// buttons and the preview are at the bottom.
// ------------------------------------------------------------------

const data = JSON.parse(document.getElementById("setup-data").textContent);

// --- Reading a PDF ----------------------------------------------------------

// Load PDF.js only when it's needed (the first time you press the button).
let pdfjsLib = null;
async function loadPdfJs() {
  if (!pdfjsLib) {
    pdfjsLib = await import(data.pdfjs);
    pdfjsLib.GlobalWorkerOptions.workerSrc = data.pdfjs_worker;
  }
  return pdfjsLib;
}

// Read every page of a PDF into LINES of text. Each line is
//   {page: 1, top: 0.12, x: 0.07, text: "0 1 . 1 Name the …",
//    items: [{text, x, right}]}
// where top is how far down the page it is (0 = top, 1 = bottom) and x is
// how far across (0 = left edge, 1 = right edge). onPage(n, total) is told
// how far it has got, for the "Reading page 3 of 20…" message.
async function readLines(url, onPage) {
  const pdfjs = await loadPdfJs();
  const pdf = await pdfjs.getDocument({
    url: url,
    cMapUrl: data.pdfjs_folder + "cmaps/",
    cMapPacked: true,
    standardFontDataUrl: data.pdfjs_folder + "standard_fonts/",
    wasmUrl: data.pdfjs_folder + "wasm/",
    iccUrl: data.pdfjs_folder + "iccs/",
  }).promise;
  const lines = [];
  let characters = 0;   // how much text there is (none at all = a scan)
  for (let number = 1; number <= pdf.numPages; number++) {
    if (onPage) onPage(number, pdf.numPages);
    const page = await pdf.getPage(number);
    const size = page.getViewport({ scale: 1 });
    const content = await page.getTextContent();
    // Each "item" is a run of text. transform[4] and [5] are where it
    // starts (x across, y UP from the bottom); transform[1] isn't 0 for
    // sideways text (e.g. "DO NOT WRITE IN THIS AREA" down the margin),
    // which is skipped.
    const items = content.items
      .filter((item) => item.str && item.str.trim() && Math.abs(item.transform[1]) < 0.01)
      .map((item) => ({
        text: item.str,
        x: item.transform[4] / size.width,
        right: (item.transform[4] + item.width) / size.width,
        top: 1 - item.transform[5] / size.height,
      }));
    items.forEach((item) => (characters += item.text.trim().length));
    lines.push(...groupIntoLines(items, number));
  }
  return { lines: lines, pages: pdf.numPages, characters: characters };
}

// Put text items that sit at the same height into one line, left to right.
// Items less than 0.4% of the page apart in height count as the same line.
function groupIntoLines(items, pageNumber) {
  const sorted = [...items].sort((a, b) => a.top - b.top || a.x - b.x);
  const lines = [];
  sorted.forEach(function (item) {
    const line = lines.find((l) => Math.abs(l.top - item.top) < 0.004);
    if (line) line.items.push(item);
    else lines.push({ page: pageNumber, top: item.top, items: [item] });
  });
  lines.forEach(function (line) {
    line.items.sort((a, b) => a.x - b.x);
    line.x = line.items[0].x;
    line.right = Math.max(...line.items.map((i) => i.right));
    // Join the items; a gap between them becomes a space
    line.text = line.items.map((i) => i.text.trim()).join(" ").replace(/\s+/g, " ").trim();
  });
  return lines.sort((a, b) => a.top - b.top);
}

// --- Things to ignore ---------------------------------------------------------

// Lines that aren't part of any question: page numbers and notes at the very
// top / bottom of a page, "Turn over", "BLANK PAGE", margin notes.
function isFurniture(line) {
  if (line.top < 0.05 || line.top > 0.95) return true;
  if (/^(turn over|blank page|do not write|there are no questions|copyright|\*)/i.test(line.text)) return true;
  // A mark scheme's table heading, repeated at the top of each page
  // ("Question  Marking guidance  Mark  AO", "Question Number  Answer  Mark")
  return /^question( number)?\s+(marking guidance|answer|acceptable answers|mark)\b/i.test(line.text);
}

// A cover page (instructions, "For Examiner's Use" table): its numbered rows
// mustn't be taken for questions.
function isCoverPage(lines, page) {
  return lines.some((l) => l.page === page && /instructions|examiner.s use|information for candidates/i.test(l.text));
}

// "END OF QUESTIONS" and similar, or a "Mark scheme" / "Answers" heading
// (when the answers are in the same PDF): nothing after it is a question.
const END_MARK = /^(end of questions|end of paper|end of (the )?examination)|^(mark scheme|marking scheme|answers)\s*$/i;

// --- Question labels -----------------------------------------------------------

const ROMANS = ["i", "ii", "iii", "iv", "v", "vi", "vii", "viii", "ix", "x"];

// Read a label at the START of a line, or null if it doesn't start with one.
// Gives {num, part, letter, roman, length} (only the parts it has). Styles:
//   AQA      "0 1 . 1" / "01.1" -> num 1, part 1     "0 1" -> num 1
//   dotted   "1.1"              -> num 1, part 1
//   lettered "1 (a) (i)", "1(a)", "(b)", "(ii)", "2"
function readLabel(text) {
  let m;
  // AQA: two digits (in boxes, so maybe with spaces), then maybe . and a part
  if ((m = text.match(/^(\d)\s?(\d)\s?\.\s?(\d{1,2})(?![\d.])/))) {
    return { num: Number(m[1] + m[2]), part: Number(m[3]), style: "dotted", length: m[0].length };
  }
  if ((m = text.match(/^0\s?(\d)(?=\s|$)/)) || (m = text.match(/^(\d\s\d)(?=\s|$)/))) {
    // "0 1" (or "1 0", two boxed digits with a space) on its own: a whole
    // AQA question. (Plain "11" is left for the "1 (a)" style below.)
    return { num: Number(m[1].replace(/\s/g, "")), style: "dotted", length: m[0].length };
  }
  // "1.1" without the leading zero
  if ((m = text.match(/^(\d{1,2})\s?\.\s?(\d{1,2})(?![\d.])(?=\s|$)/))) {
    return { num: Number(m[1]), part: Number(m[2]), style: "dotted", length: m[0].length };
  }
  // "1", "1 (a)", "1(a)(i)", with letters / numerals in brackets. Not when
  // it's really a number of marks, e.g. "1 mark for each point".
  if ((m = text.match(/^(\d{1,2})(?:\s?\(([a-z])\))?(?:\s?\(([ivx]{1,4})\))?(?=\s|$)(?!\s+[Mm]arks?\b)/))) {
    return { num: Number(m[1]), letter: m[2], roman: m[3], style: "lettered", length: m[0].length };
  }
  // "(b)" or "(b) (i)" or "(ii)" on its own
  if ((m = text.match(/^\(([a-z]|[ivx]{1,4})\)(?:\s?\(([ivx]{1,4})\))?(?=\s|$)/))) {
    return { inner: m[1], roman: m[2], style: "lettered", length: m[0].length };
  }
  return null;
}

// The next letter / Roman numeral after one (e.g. "b" -> "c", "ii" -> "iii")
const nextLetter = (letter) => (letter ? String.fromCharCode(letter.charCodeAt(0) + 1) : "a");
const nextRoman = (roman) => (roman ? ROMANS[ROMANS.indexOf(roman) + 1] : "i");

// Turn a label read from the page into a FULL label, using where we are
// ("current" = the last label accepted), or null if it doesn't fit.
// strict = true for the question paper: labels must come in order (1, then
// 1(a), then 1(b)... or 01.1, 01.2, then 02.1), which stops numbers that
// just happen to start a line ("3 students measured…") being taken for
// questions. The mark scheme is less strict (strict = false).
function fullLabel(found, current, strict) {
  const cur = current || {};
  if (found.inner !== undefined) {
    // "(b)" or "(ii)": belongs to the current question number
    if (!cur.num) return null;
    const asRoman = ROMANS.includes(found.inner);
    const letterFits = found.inner.length === 1 && found.inner === nextLetter(cur.letter);
    const romanFits = asRoman && cur.letter && found.inner === nextRoman(cur.roman);
    // "(i)" could be the letter i or the numeral i: prefer whichever comes next
    if (romanFits && !(letterFits && !cur.roman && cur.letter === "h")) {
      return { num: cur.num, letter: cur.letter, roman: found.inner, style: "lettered" };
    }
    if (letterFits || (!strict && found.inner.length === 1)) {
      if (found.roman && found.roman !== "i" && strict) return null;
      return { num: cur.num, letter: found.inner, roman: found.roman, style: "lettered" };
    }
    if (!strict && asRoman && cur.letter) return { num: cur.num, letter: cur.letter, roman: found.inner, style: "lettered" };
    return null;
  }
  if (!strict) return found;
  // On the question paper, in order:
  const firstNum = !cur.num && found.num === 1;
  if (found.style === "dotted") {
    if (found.part === undefined) return firstNum || found.num === (cur.num || 0) + 1 ? found : null;
    const nextPart = found.num === cur.num && found.part === (cur.part || 0) + 1;
    const newNum = (firstNum || found.num === (cur.num || 0) + 1) && found.part === 1;
    return nextPart || newNum ? found : null;
  }
  // "1 (a) (i)" style: a new number (with (a) / (i) if given), or the next
  // letter of the same number written in full, e.g. "1(b)"
  const newNum = firstNum || found.num === (cur.num || 0) + 1;
  if (newNum && (!found.letter || found.letter === "a") && (!found.roman || found.roman === "i")) return found;
  if (found.num === cur.num && found.letter && found.letter === nextLetter(cur.letter)) return found;
  return null;
}

// How a label is shown, e.g. "1.1", "3", "2(a)(ii)"
function labelText(l) {
  if (l.style === "dotted") return l.part ? `${l.num}.${l.part}` : `${l.num}`;
  return `${l.num}${l.letter ? `(${l.letter})` : ""}${l.roman ? `(${l.roman})` : ""}`;
}

// A key for matching the paper with the mark scheme (both styles of the
// same question give the same key)
function labelKey(l) {
  return [l.num, l.part || "", l.letter || "", l.roman || ""].join("|");
}

// Is label b INSIDE label a? (e.g. 1(a) is inside 1; 1(a)(ii) inside 1(a))
function isInside(b, a) {
  if (!b || b.num !== a.num) return false;
  if (a.part === undefined && a.letter === undefined) return b.part !== undefined || b.letter !== undefined;
  if (a.letter && !a.roman) return b.letter === a.letter && b.roman !== undefined;
  return false;
}

// --- Marks ---------------------------------------------------------------------

// "[2 marks]", "[2]", "(2)", "(2 marks)" at the END of a line, on the right
// of the page. Gives the number, or null.
function readMarks(line) {
  if (line.right < 0.55) return null;
  const m = line.text.match(/[[(]\s*(\d{1,2})\s*(?:marks?)?\s*[\])]\s*$/i);
  return m ? Number(m[1]) : null;
}

// "(Total for Question 3 = 8 marks)" / "Total for question 3 is 8 marks"
function readTotal(line) {
  const m = line.text.match(/total for question\s*(\d{1,2})\s*(?:=|is|:)?\s*(\d{1,3})\s*marks?/i);
  return m ? { num: Number(m[1]), marks: Number(m[2]) } : null;
}

// --- 1. The question paper -------------------------------------------------------

// Find every question on the paper. lines = from readLines(). lastPage =
// the last page to look at (for a PDF with the answers at the end: up to
// where they start; otherwise all of it).
function findQuestions(lines) {
  const starts = [];      // every label accepted, in order (questions AND stems)
  const totals = {};      // question number -> its "Total for Question" marks
  let current = null;
  let endAt = null;       // where "END OF QUESTIONS" is, if anywhere
  const coverPages = new Set(lines.filter((l) => isCoverPage(lines, l.page)).map((l) => l.page));

  for (const line of lines) {
    if (coverPages.has(line.page) || isFurniture(line)) continue;
    if (END_MARK.test(line.text)) {
      endAt = line;
      break;
    }
    const total = readTotal(line);
    if (total) {
      totals[total.num] = total.marks;
      continue;
    }
    // A label must be at the left margin (within the left 22% of the page)
    const found = line.x < 0.22 ? readLabel(line.text) : null;
    const label = found && fullLabel(found, current, true);
    if (label) {
      current = label;
      starts.push({ label: label, line: line, marks: 0 });
    }
    const marks = readMarks(line);
    if (marks !== null && starts.length) starts[starts.length - 1].marks += marks;
  }

  // Content lines (not furniture), for working out where each question ends
  const content = lines.filter((l) => !coverPages.has(l.page) && !isFurniture(l) && !(endAt && !isBefore(l, endAt)));

  // The QUESTIONS are the labels with nothing inside them (e.g. 1.1, 1.2:
  // not "0 1", which is just the opening information for them).
  const questions = [];
  starts.forEach(function (start, index) {
    const next = starts[index + 1];
    if (isInside(next && next.label, start.label)) return;   // a stem, not a question
    // Its last page: the page of the last line before the next label starts
    const before = content.filter((l) => isBefore(l, next ? next.line : null) && !isBefore(l, start.line));
    const lastLine = before[before.length - 1] || start.line;
    // Its first page: if it's the FIRST part of a question, start from the
    // question's opening information (so you can read it in the Training
    // ground); otherwise from where the part itself starts.
    const parent = starts.slice(0, index).reverse().find((s) => isInside(start.label, s.label));
    const firstPart = parent && starts[starts.indexOf(parent) + 1] === start;
    // The question's opening information, for the 📌 Context box (TG6b):
    // from its number to its first part, on the number's page.
    const group = starts.slice(0, index + 1).reverse().find((s) => s.label.num === start.label.num && s !== start && isInside(start.label, s.label) && s.label.part === undefined && s.label.letter === undefined);
    let stem = null;
    if (group) {
      const firstChild = starts[starts.indexOf(group) + 1];
      stem = {
        page: group.line.page,
        top: Math.max(0, group.line.top - 0.015),
        bottom: firstChild.line.page === group.line.page ? firstChild.line.top - 0.01 : 0.95,
      };
    }
    questions.push({
      label: labelText(start.label),
      key: labelKey(start.label),
      labelObj: start.label,
      group: String(start.label.num),
      marks: start.marks || null,
      q_from: firstPart ? parent.line.page : start.line.page,
      q_to: lastLine.page,
      stem: stem,
      flags: start.marks ? [] : ["no marks found"],
    });
  });

  // Check each question number's parts add up to its "Total for Question"
  Object.entries(totals).forEach(function ([num, total]) {
    const parts = questions.filter((q) => q.group === num);
    const sum = parts.reduce((s, q) => s + (q.marks || 0), 0);
    if (parts.length && sum !== total) {
      parts.forEach((q) => q.flags.push(`the parts' marks (${sum}) don't add up to the total (${total})`));
    }
  });
  // endAt: where the questions end (null = at the end of the PDF)
  return { questions: questions, endAt: endAt };
}

// Is line a before line b in reading order? (b null = the end)
function isBefore(a, b) {
  if (!b) return true;
  return a.page < b.page || (a.page === b.page && a.top < b.top - 0.001);
}
const isAfter = (a, b) => isBefore(b, a);

// --- 2. The mark scheme --------------------------------------------------------------

// Find each question's answer pages (and its row of text) in the mark
// scheme, by looking for its label in the left-hand column. after = the line
// the questions end at, when the answers are in the same PDF (null = look
// through the whole PDF).
function findAnswers(lines, questions, after) {
  const starts = [];
  let current = null;
  const coverPages = new Set(lines.filter((l) => isCoverPage(lines, l.page)).map((l) => l.page));
  const usable = lines.filter((l) => (!after || isAfter(l, after)) && !coverPages.has(l.page) && !isFurniture(l));
  // Only labels the PAPER has count (its questions, and the numbers / parts
  // they're inside), so a line like "1 mark for…" isn't taken for question 1.
  const wanted = new Set();
  questions.forEach(function (q) {
    const l = q.labelObj;
    wanted.add(q.key);
    // The bare number too, but only in the "1 (a)" style, where a mark
    // scheme may have a "1" row with "(a)", "(b)" under it. (AQA's always
    // write the full "01.1".)
    if (l.style === "lettered") wanted.add(labelKey({ num: l.num }));
    if (l.letter) wanted.add(labelKey({ num: l.num, letter: l.letter }));
  });
  for (const line of usable) {
    const found = line.x < 0.25 ? readLabel(line.text) : null;
    const label = found && fullLabel(found, current, false);
    if (!label || !wanted.has(labelKey(label))) continue;
    // Each label only counts once, in order (a later repeat is ignored)
    if (starts.some((s) => labelKey(s.label) === labelKey(label))) continue;
    if (current && label.num < current.num) continue;
    current = label;
    starts.push({ label: label, line: line, length: found.length });
  }

  questions.forEach(function (question) {
    const index = starts.findIndex((s) => s.label.num === question.labelObj.num && labelKey(s.label) === question.key);
    if (index === -1) {
      question.flags.push("answer not found in the mark scheme");
      return;
    }
    const start = starts[index];
    const next = starts[index + 1];
    const rows = usable.filter((l) => !isBefore(l, start.line) && isBefore(l, next ? next.line : null));
    question.a_from = start.line.page;
    question.a_to = (rows[rows.length - 1] || start.line).page;
    // Its row's text (for the 📌 Context box): the answer column only (left
    // of the "Mark" / "AO" columns), without the label itself.
    question.answer_text = rows
      .map(function (row, n) {
        const words = row.items.filter((i) => i.x < 0.72).map((i) => i.text.trim()).join(" ");
        return n === 0 ? words.replace(/\s+/g, " ").trim().slice(start.length).trim() : words.trim();
      })
      .filter(Boolean)
      .join("\n")
      .slice(0, 3000);
  });
}

// --- 3. Putting it together ----------------------------------------------------------

// Read both PDFs and find the questions and answers. Gives
//   {questions: [...]} or {error: "a message to show"}
async function findAll(onProgress) {
  const paper = await readLines(data.questions_url, (n, total) => onProgress(`Reading the question paper: page ${n} of ${total}…`));
  if (paper.characters < 40 * paper.pages) {
    return { error: "This PDF looks scanned (its pages are pictures, with no text to read), so its questions can't be found automatically. Set them up by hand below." };
  }
  const found = findQuestions(paper.lines);
  if (!found.questions.length) {
    return { error: "No questions were found in this PDF. Its layout may be one the finder doesn't know yet: set them up by hand below." };
  }
  if (data.answers_url) {
    // A separate mark scheme
    const scheme = await readLines(data.answers_url, (n, total) => onProgress(`Reading the mark scheme: page ${n} of ${total}…`));
    if (scheme.characters < 40 * scheme.pages) {
      found.questions.forEach((q) => q.flags.push("the mark scheme looks scanned, so answer pages weren't found"));
    } else {
      findAnswers(scheme.lines, found.questions, null);   // the whole mark scheme
    }
  } else if (found.endAt) {
    // The answers are in the same PDF, after the questions
    findAnswers(paper.lines, found.questions, found.endAt);
  } else {
    found.questions.forEach((q) => q.flags.push("couldn't tell where the answers start in this PDF"));
  }
  return { questions: found.questions };
}

// So the rules can be checked on their own (e.g. by a test page)
window.QuestionFinder = { readLabel, fullLabel, findQuestions, findAnswers, groupIntoLines, readMarks };

// --- 4. The button and the preview ----------------------------------------------------

const button = document.getElementById("find-questions");
const preview = document.getElementById("finder-preview");
const statusLine = document.getElementById("finder-status");
let lastResult = [];

// What's already in the table, so those labels are skipped (never changed).
// Compared without spaces or capitals, so "1 (a)" and "1(a)" match.
const sameLabel = (text) => text.replace(/\s+/g, "").toLowerCase();
function existingLabels() {
  return new Set([...document.querySelectorAll('#question-list [data-q="label"]')].map((box) => sameLabel(box.value)));
}

// Show the preview: one row per question. Rows that need checking are
// amber, with the reason; rows already in the table are greyed out.
// Built with textContent (never as HTML), so nothing in a PDF can break the page.
function showPreview(questions) {
  const existing = existingLabels();
  const body = preview.querySelector("tbody");
  body.textContent = "";
  let toAdd = 0;
  let toCheck = 0;
  questions.forEach(function (q) {
    const already = existing.has(sameLabel(q.label));
    const row = document.createElement("tr");
    if (already) row.className = "finder-skip";
    else if (q.flags.length) row.className = "finder-check";
    const pages = (from, to) => (from ? (to && to !== from ? `${from}–${to}` : `${from}`) : "–");
    const note = already ? "already in the table (skipped)" : q.flags.length ? "⚠ " + q.flags.join("; ") : "✓";
    [q.label, q.marks || "–", pages(q.q_from, q.q_to), pages(q.a_from, q.a_to), note].forEach(function (value) {
      const cell = document.createElement("td");
      cell.textContent = value;
      row.append(cell);
    });
    body.append(row);
    if (!already) {
      toAdd += 1;
      if (q.flags.length) toCheck += 1;
    }
  });
  preview.querySelector("#finder-summary").textContent =
    `Found ${questions.length} question${questions.length === 1 ? "" : "s"}` +
    (toCheck ? ` · ${toCheck} need${toCheck === 1 ? "s" : ""} checking` : "") +
    (questions.length - toAdd ? ` · ${questions.length - toAdd} already in the table` : "");
  const useButton = document.getElementById("finder-use");
  useButton.textContent = `✓ Use these (${toAdd})`;
  useButton.disabled = toAdd === 0;
  preview.hidden = false;
  preview.scrollIntoView({ behavior: "smooth", block: "start" });
}

button.addEventListener("click", async function () {
  button.disabled = true;
  preview.hidden = true;
  statusLine.classList.remove("save-error");
  try {
    const result = await findAll((message) => (statusLine.textContent = message));
    if (result.error) {
      statusLine.textContent = result.error;
      statusLine.classList.add("save-error");
      return;
    }
    statusLine.textContent = "";
    lastResult = result.questions;
    showPreview(lastResult);
  } catch (problem) {
    statusLine.textContent = "The PDF couldn't be read: " + problem.message;
    statusLine.classList.add("save-error");
  } finally {
    button.disabled = false;
  }
});

// "✓ Use these": send the new ones to app.py, which adds them to the table
// (skipping any label that's already there), then reload to show them.
document.getElementById("finder-use").addEventListener("click", async function () {
  const existing = existingLabels();
  const fresh = lastResult.filter((q) => !existing.has(sameLabel(q.label)));
  this.disabled = true;
  try {
    const response = await fetch(data.found_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        questions: fresh.map((q) => ({
          label: q.label,
          marks: q.marks,
          q_from: q.q_from,
          q_to: q.q_to,
          a_from: q.a_from || null,
          a_to: q.a_to || null,
          group_label: q.group,
          stem: q.stem,
          answer_text: q.answer_text || "",
        })),
      }),
    });
    const reply = await response.json();
    if (!response.ok) throw new Error(reply.error || "They couldn't be added.");
    window.location.reload();
  } catch (problem) {
    statusLine.textContent = problem.message;
    statusLine.classList.add("save-error");
    this.disabled = false;
  }
});

// Cancel: close the preview, nothing is changed
document.getElementById("finder-cancel").addEventListener("click", function () {
  preview.hidden = true;
});
