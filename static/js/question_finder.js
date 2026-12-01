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
//   Q        "Q1.", "Q12", "Q3(a)" (Physics & Maths Tutor and other
//            collections of questions) -> q: true
function readLabel(text) {
  let m;
  // "Q1." / "Q 1" / "Q3(a)": a question number with a Q in front
  if ((m = text.match(/^Q\s?(\d{1,2})\.?(?:\s?\(([a-z])\))?(?:\s?\(([ivx]{1,4})\))?(?=\s|$)/))) {
    return { num: Number(m[1]), letter: m[2], roman: m[3], style: "lettered", q: true, length: m[0].length };
  }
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
    // (A numeral can also come straight under a number, with no letter,
    // e.g. Q10 (i) and (ii).)
    const romanFits = asRoman && found.inner === nextRoman(cur.roman);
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
  if (a.part === undefined && a.letter === undefined && a.roman === undefined) {
    return b.part !== undefined || b.letter !== undefined || b.roman !== undefined;
  }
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

// "(Total for Question 3 = 8 marks)" / "Total for question 3 is 8 marks", or
// with no number, "(Total for question = 8 marks)": then num is null and it
// belongs to the question it comes after.
function readTotal(line) {
  const m = line.text.match(/total for question\s*(\d{1,2})?\s*(?:=|is|:)\s*(\d{1,3})\s*marks?/i);
  return m ? { num: m[1] ? Number(m[1]) : null, marks: Number(m[2]) } : null;
}

// --- 1. The question paper -------------------------------------------------------

// Find every question on the paper. lines = from readLines(). Gives
//   {questions: [...], endAt: the line the questions end at (or null)}
function findQuestions(lines) {
  const starts = [];      // every label accepted, in order (questions AND stems)
  const totals = {};      // question number -> its "Total for Question" marks
  let current = null;
  let endAt = null;       // where "END OF QUESTIONS" / "Mark Scheme" is, if anywhere
  const coverPages = new Set(lines.filter((l) => isCoverPage(lines, l.page)).map((l) => l.page));
  // Does this paper number its questions "Q1.", "Q2."...? Then ONLY those
  // count as question numbers, so a small raised number at the margin (the
  // "2" of x², which PDFs often store as its own line) can't be taken for one.
  const qStyle = lines.some((l) => !coverPages.has(l.page) && l.x < 0.22 && /^Q\s?\d{1,2}\.?(\s|$)/.test(l.text));

  for (const line of lines) {
    if (coverPages.has(line.page) || isFurniture(line)) continue;
    if (END_MARK.test(line.text)) {
      endAt = line;
      break;
    }
    const total = readTotal(line);
    if (total) {
      const num = total.num || (current && current.num);
      if (num) totals[num] = total.marks;
      continue;
    }
    // A label must be at the left margin (within the left 22% of the page)
    let found = line.x < 0.22 ? readLabel(line.text) : null;
    if (found && qStyle && found.num !== undefined && !found.q) found = null;
    const label = found && fullLabel(found, current, true);
    if (label) {
      current = label;
      starts.push({ label: label, line: line, marks: 0, marksLine: null });
    }
    const marks = readMarks(line);
    if (marks !== null && starts.length) {
      const last = starts[starts.length - 1];
      last.marks += marks;
      last.marksLine = line;   // where its marks are: the END of its question
    }
  }

  // Content lines (not furniture), for working out where each question ends
  const content = lines.filter((l) => !coverPages.has(l.page) && !isFurniture(l) && !(endAt && !isBefore(l, endAt)));

  // --- The questions: labels with nothing inside them (e.g. 1.1, 1.2: not
  // "0 1", which is just the opening information for them) ---
  const leaves = [];
  starts.forEach(function (start, index) {
    const next = starts[index + 1];
    if (!isInside(next && next.label, start.label)) leaves.push({ start: start, index: index });
  });

  // --- Numerals that share their marks become ONE question. E.g. "(c) (i)
  // … (ii) … (2)": the 2 marks are for (c) as a whole, so it's question
  // 2(c). (When (i) and (ii) each have their own marks, they stay separate.)
  const items = [];
  for (let i = 0; i < leaves.length; ) {
    const first = leaves[i].start.label;
    let j = i;
    if (first.roman) {
      while (j + 1 < leaves.length && leaves[j + 1].start.label.roman &&
             leaves[j + 1].start.label.num === first.num && leaves[j + 1].start.label.letter === first.letter) j++;
    }
    const group = leaves.slice(i, j + 1);
    if (group.length > 1 && group.some((g) => !g.start.marks)) {
      // The letter (or number) they're inside, e.g. "(c)" or "Q10."
      const parent = starts.slice(0, group[0].index).reverse().find((s) => s.label.num === first.num &&
        s.label.letter === first.letter && !s.label.roman && s.label.part === undefined);
      items.push({
        label: { num: first.num, letter: first.letter, style: first.style },
        line: parent ? parent.line : group[0].start.line,
        index: parent ? starts.indexOf(parent) : group[0].index,
        last: group[group.length - 1].index,
        marks: group.reduce((sum, g) => sum + g.start.marks, 0),
        marksLine: group[group.length - 1].start.marksLine,
      });
    } else {
      group.forEach((g) => items.push({ label: g.start.label, line: g.start.line, index: g.index, last: g.index,
                                        marks: g.start.marks, marksLine: g.start.marksLine }));
    }
    i = j + 1;
  }

  // The part of a page between two lines, as strips {page, top, bottom}
  // (one per page it covers). includeFirst = start AT line a (for the
  // question's opening information), otherwise just below it.
  function between(a, b, includeFirst) {
    const strips = [];
    for (let page = a.page; page <= b.page; page++) {
      const top = page === a.page ? (includeFirst ? a.top - 0.015 : a.top + 0.012) : 0.05;
      const bottom = page === b.page ? b.top - 0.012 : 0.95;
      if (bottom - top > 0.015) strips.push({ page: page, top: Math.max(0, top), bottom: Math.min(1, bottom) });
    }
    return strips;
  }
  // Is there anything in a strip? (some text, or room for a figure)
  const hasSomething = (strip) => strip.bottom - strip.top >= 0.08 ||
    content.some((l) => l.page === strip.page && l.top > strip.top && l.top < strip.bottom);

  const questions = items.map(function (item, n) {
    const next = starts[item.last + 1];
    // Its last page: the page of the last line before the next label starts
    const before = content.filter((l) => isBefore(l, next ? next.line : null) && !isBefore(l, item.line));
    const lastLine = before[before.length - 1] || item.line;
    // The question NUMBER it's a part of, if its number has its own opening
    // information (e.g. "Q2." then the story, then "(a)")
    const numberStart = starts.find((s) => s.label.num === item.label.num && s.label.part === undefined &&
                                           s.label.letter === undefined && s.label.roman === undefined);
    const isPart = numberStart && starts.indexOf(numberStart) < item.index;
    const sameNumber = items.filter((other) => other.label.num === item.label.num);
    const firstPart = isPart && sameNumber[0] === item;

    // 📌 Context (TG6b): everything printed BEFORE this part that it needs,
    // but not the earlier parts' questions themselves:
    //   - the question's opening information (number -> its first part),
    //   - anything printed between an earlier part's marks and the next
    //     part (e.g. "Given that the profit was more than £80 000", or a
    //     figure), up to and including just before THIS part.
    let strips = [];
    if (isPart) {
      strips = between(numberStart.line, sameNumber[0].line, true);
      sameNumber.slice(1, sameNumber.indexOf(item) + 1).forEach(function (part) {
        const previous = sameNumber[sameNumber.indexOf(part) - 1];
        if (previous.marksLine) strips.push(...between(previous.marksLine, part.line, false).filter(hasSomething));
      });
    }
    return {
      label: labelText(item.label),
      key: labelKey(item.label),
      labelObj: item.label,
      group: isPart ? String(item.label.num) : "",
      marks: item.marks || null,
      // The first part starts from its question's opening information, so
      // you can read it in the Training ground
      q_from: firstPart ? numberStart.line.page : item.line.page,
      q_to: lastLine.page,
      strips: strips.slice(0, 8),
      flags: item.marks ? [] : ["no marks found"],
      notes: [],
    };
  });

  // Check each question number's parts add up to its "Total for Question"
  Object.entries(totals).forEach(function ([num, total]) {
    const parts = questions.filter((q) => String(q.labelObj.num) === num);
    const sum = parts.reduce((s, q) => s + (q.marks || 0), 0);
    if (parts.length && sum !== total) {
      parts.forEach((q) => q.flags.push(`the marks (${sum}) don't add up to the question's total (${total})`));
    }
  });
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
  // The PDF's last page (for the last question's answer)
  const lastPage = Math.max(...lines.map((l) => l.page));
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
    const wholeKey = labelKey({ num: question.labelObj.num });
    let index = starts.findIndex((s) => s.label.num === question.labelObj.num && labelKey(s.label) === question.key);
    let next = starts[index + 1];
    if (index === -1 && question.key !== wholeKey) {
      // The mark scheme may only label whole questions ("Q3." then a table
      // whose rows are pictures): then this part's answers are among its
      // whole question's answers, so use those pages.
      index = starts.findIndex((s) => labelKey(s.label) === wholeKey);
      if (index !== -1) {
        question.notes.push("answer pages are for the whole question (the mark scheme doesn't label its parts)");
        next = starts.slice(index + 1).find((s) => s.label.num !== question.labelObj.num);
      }
    }
    if (index === -1) {
      question.flags.push("answer not found in the mark scheme");
      return;
    }
    const start = starts[index];
    const rows = usable.filter((l) => !isBefore(l, start.line) && isBefore(l, next ? next.line : null));
    question.a_from = start.line.page;
    // Its last page. Pages that are only pictures (common in mark schemes)
    // have no text, so don't stop at the last TEXT: the answer carries on
    // until the next question's answer starts (the page before, if that
    // starts at the top of a page), or to the end of the PDF.
    const lastText = (rows[rows.length - 1] || start.line).page;
    const untilNext = next ? (next.line.top < 0.15 ? next.line.page - 1 : next.line.page) : lastPage;
    question.a_to = Math.max(question.a_from, lastText, untilNext);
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
    return { error: "This PDF looks scanned (its pages are pictures, with no text to read), so its questions can't be found automatically. Try 🤖 Set up with a chatbot, or set them up by hand below." };
  }
  const found = findQuestions(paper.lines);
  if (!found.questions.length) {
    return { error: "No questions were found in this PDF. Its layout may be one the finder doesn't know yet: try 🤖 Set up with a chatbot, or set them up by hand below." };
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
// fromChatbot = true when the rows came from 🤖 Set up with a chatbot: then
// a reminder says the app can't tell if the chatbot's pages are wrong.
let previewFromChatbot = false;
function showPreview(questions, fromChatbot) {
  previewFromChatbot = Boolean(fromChatbot);
  document.getElementById("finder-chatbot-note").hidden = !previewFromChatbot;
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
    // ⚠ = needs checking (amber); a plain note is just for your information
    const note = already ? "already in the table (skipped)"
      : q.flags.length ? "⚠ " + q.flags.join("; ")
      : "✓" + (q.notes.length ? " " + q.notes.join("; ") : "");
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

// One found question, as app.py saves it
function forSaving(q) {
  return {
    label: q.label,
    marks: q.marks,
    q_from: q.q_from,
    q_to: q.q_to,
    a_from: q.a_from || null,
    a_to: q.a_to || null,
    group_label: q.group,
    // 📌 Context: where everything printed before this part is
    strips: q.strips,
    answer_text: q.answer_text || "",
    // 🤖 from a chatbot: the information needed, as text
    context_text: q.context_text || "",
  };
}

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
        questions: fresh.map(forSaving),
      }),
    });
    const reply = await response.json();
    if (!response.ok) throw new Error(reply.error || "They couldn't be added.");
    // The chatbot's reply has been used: it doesn't need keeping any more
    if (previewFromChatbot) forgetReply();
    window.location.reload();
  } catch (problem) {
    statusLine.textContent = problem.message;
    statusLine.classList.add("save-error");
    this.disabled = false;
  }
});

// --- 5. One-click start ------------------------------------------------------------
// A NEW set opens here with ?auto=1 (and an empty table). Find the questions
// straight away; add the ones the finder is sure about (nothing to check),
// leave out the rest (their labels are saved, so the working screen can say
// "⚠ 2 questions need checking"), then go straight to the working screen.
// If it can't (a scan, nothing found, or nothing it's sure about), stay here
// and show why / the preview.
async function autoStart() {
  // Take ?auto=1 out of the address, so reloading the page doesn't run it again
  history.replaceState(null, "", window.location.pathname);
  button.disabled = true;
  statusLine.classList.remove("save-error");
  try {
    const result = await findAll((message) => (statusLine.textContent = "🔍 " + message));
    if (result.error) {
      statusLine.textContent = result.error;
      statusLine.classList.add("save-error");
      return;
    }
    const sure = result.questions.filter((q) => !q.flags.length && q.a_from);
    const check = result.questions.filter((q) => !sure.includes(q));
    lastResult = result.questions;
    if (!sure.length) {
      // Nothing it's sure about: show the preview to check here instead
      statusLine.textContent = "None of the questions could be added automatically: check them below.";
      showPreview(lastResult);
      return;
    }
    statusLine.textContent = `Found ${sure.length} questions. Opening the first one…`;
    const response = await fetch(data.found_url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ questions: sure.map(forSaving), checking: check.map((q) => q.label) }),
    });
    if (!response.ok) throw new Error("They couldn't be added.");
    window.location.href = data.work_url;
  } catch (problem) {
    statusLine.textContent = "The questions couldn't be found automatically: " + problem.message;
    statusLine.classList.add("save-error");
  } finally {
    button.disabled = false;
  }
}
if (data.auto) autoStart();

// --- 6. 🤖 Set up with a chatbot -----------------------------------------------------
// For papers the finder can't read (scans, unusual layouts): copy a prompt,
// give it to ANY chatbot with the PDF(s), paste its reply back. No API key
// and nothing to pay: you use the chatbot yourself. Its reply goes into the
// SAME preview as the finder's, so nothing is saved until "✓ Use these".

const chatbotPanel = document.getElementById("chatbot-panel");
const chatbotOpen = document.getElementById("chatbot-open");
const replyBox = document.getElementById("chatbot-reply");

// The prompt, written for THIS set (same PDF or a separate mark scheme)
function chatbotPrompt() {
  const answersWhere = data.answers_same
    ? "the same PDF (the mark scheme is in it, after the questions)"
    : "the mark scheme PDF";
  return [
    "I'm setting up a set of exam questions in my study app. I've attached " +
      (data.answers_same ? "the question paper (its mark scheme is at the end of the same PDF)."
                         : "the question paper and its mark scheme (two PDFs)."),
    "Please read them and reply with ONLY a JSON object in exactly this format, with nothing before or after it:",
    "",
    '{"questions": [',
    '  {"label": "1", "marks": 4, "question_pages": "1", "answer_pages": "12", "answer": "k = 0 or 0 < k < 3/4", "info": ""},',
    '  {"label": "2(a)", "marks": 2, "question_pages": "2", "answer_pages": "12-13", "answer": "...", "info": "..."}',
    "]}",
    "",
    "Rules:",
    "- One entry for every question PART that has its own marks, in the order they appear. Write labels like 1, 2(a), 2(b)(i), or 1.1 for papers numbered 01.1.",
    "- If parts such as (c)(i) and (c)(ii) share one mark total, make them ONE entry, e.g. \"2(c)\".",
    "- \"marks\": the marks for that part, as a number.",
    "- PAGE NUMBERS: count the pages of the PDF FILE itself, the first page of the file being 1. Do NOT use the page numbers printed on the paper. Write one page as \"3\" and several as \"3-4\".",
    "- \"question_pages\": the pages the part's question is on.",
    "- \"answer_pages\": the pages of " + answersWhere + " that have this part's answer.",
    "- \"answer\": only the final answer(s) from the mark scheme for that part, as plain text. Leave out marking notes such as M1, A1, \"1 mark for\" or \"award\". Write maths as plain text, e.g. x = 2 ± √6.",
    "- \"info\": for each part of a question with several parts, the information printed BEFORE that part that is needed to answer it: the question's opening text, and anything printed between earlier parts (e.g. \"Given that…\"), but NOT the earlier parts' questions themselves. Describe any figure in one short sentence. Use \"\" for a question without parts.",
  ].join("\n");
}
document.getElementById("chatbot-prompt").textContent = chatbotPrompt();

// Open / close the panel
chatbotOpen.addEventListener("click", function () {
  chatbotPanel.hidden = !chatbotPanel.hidden;
  chatbotOpen.setAttribute("aria-expanded", !chatbotPanel.hidden);
  if (!chatbotPanel.hidden) chatbotPanel.scrollIntoView({ behavior: "smooth", block: "start" });
});

// 📋 Copy the prompt. If the browser won't copy for us, the prompt is
// shown and selected, ready for Ctrl+C.
document.getElementById("chatbot-copy").addEventListener("click", async function () {
  const said = document.getElementById("chatbot-copied");
  try {
    await navigator.clipboard.writeText(chatbotPrompt());
    said.textContent = "Copied ✓ Now paste it into the chatbot.";
  } catch (problem) {
    const shown = document.getElementById("chatbot-prompt");
    shown.closest("details").open = true;
    window.getSelection().selectAllChildren(shown);
    said.textContent = "Press Ctrl+C (or ⌘+C) to copy the selected prompt.";
  }
});

// The pasted reply is kept on this computer while you work (so a long paste
// isn't lost if you click away), and forgotten once it's been used.
// (try/catch: some browsers switch this storage off; that's fine.)
const REPLY_KEY = "chatbot-reply:" + data.set_id;
try { replyBox.value = window.localStorage.getItem(REPLY_KEY) || ""; } catch (problem) { /* nothing kept */ }
replyBox.addEventListener("input", function () {
  try { window.localStorage.setItem(REPLY_KEY, replyBox.value); } catch (problem) { /* not kept: fine */ }
});
function forgetReply() {
  try { window.localStorage.removeItem(REPLY_KEY); } catch (problem) { /* fine */ }
}

// Read the chatbot's reply: its list of questions. Chatbots often wrap the
// JSON in ``` code boxes or add a sentence before/after it, so only the
// part from the first { or [ to the last } or ] is read.
function readReply(text) {
  const cleaned = text.replace(/```(?:json)?/gi, "");
  const start = cleaned.search(/[[{]/);
  const end = Math.max(cleaned.lastIndexOf("}"), cleaned.lastIndexOf("]"));
  if (start === -1 || end < start) throw new Error("There's no list of questions in that reply. Paste the chatbot's whole reply.");
  let parsed;
  try {
    parsed = JSON.parse(cleaned.slice(start, end + 1));
  } catch (problem) {
    throw new Error("That reply couldn't be read (it isn't in the format the prompt asked for). Ask the chatbot to reply with ONLY the JSON, then paste it again.");
  }
  const list = Array.isArray(parsed) ? parsed : parsed && parsed.questions;
  if (!Array.isArray(list) || !list.length) throw new Error("The reply has no questions in it.");
  return list;
}

// Pages written as 3, "3", "3-4", "3–4", "3 to 4" or [3, 4] -> {from, to}
// (null if there aren't any)
function pageRange(value) {
  if (Array.isArray(value)) value = value.join("-");
  const m = String(value === undefined || value === null ? "" : value).match(/(\d{1,4})(?:\s*(?:-|–|—|to)\s*(\d{1,4}))?/);
  if (!m) return null;
  return { from: Number(m[1]), to: Number(m[2] || m[1]) };
}

// How many pages a PDF has (to catch pages past its end)
async function pageCount(url) {
  const pdfjs = await loadPdfJs();
  const pdf = await pdfjs.getDocument({ url: url }).promise;
  return pdf.numPages;
}

// Turn the chatbot's entries into the preview's rows, checking each one
async function checkReply(list) {
  const questionPages = await pageCount(data.questions_url);
  const answerPages = data.answers_url ? await pageCount(data.answers_url) : questionPages;
  const seen = new Set();
  return list.map(function (item) {
    item = item && typeof item === "object" ? item : {};
    const flags = [];
    // The label as the app writes it: no "Q", no full stop, no spaces
    let label = String(item.label === undefined ? "" : item.label).trim().replace(/^Q\s*/i, "").replace(/\.$/, "").replace(/\s+/g, "");
    if (!label) {
      label = "?";
      flags.push("no label");
    }
    if (seen.has(sameLabel(label))) flags.push("this label is in the reply twice");
    seen.add(sameLabel(label));
    const marks = parseInt(item.marks, 10);
    if (!(marks >= 1)) flags.push("no marks");
    // Pages: there, the right way round, and not past the end of the PDF
    function pages(value, total, which) {
      const range = pageRange(value);
      if (!range) {
        flags.push(`${which} pages missing`);
        return { from: null, to: null };
      }
      if (range.to < range.from) flags.push(`${which} pages are back to front`);
      if (Math.max(range.from, range.to) > total) {
        flags.push(`${which} page ${Math.max(range.from, range.to)} is past the end of the PDF (${total} pages)`);
        // An impossible page isn't saved: the table will say it's needed
        return { from: null, to: null };
      }
      return range;
    }
    const q = pages(item.question_pages, questionPages, "question");
    const a = pages(item.answer_pages, answerPages, "answer");
    // A PART of a question (e.g. 2(a) or 1.2) belongs to its number, for the
    // 📌 Context box; a whole question (e.g. 3) doesn't
    const number = label.match(/^0?(\d{1,2})/);
    const isPart = /^\d{1,2}[.(]/.test(label);
    const asText = (value) => (Array.isArray(value) ? value.join("\n") : String(value === undefined || value === null ? "" : value)).trim();
    return {
      label: label,
      marks: marks >= 1 ? marks : null,
      q_from: q.from, q_to: q.to,
      a_from: a.from, a_to: a.to,
      group: isPart && number ? String(Number(number[1])) : "",
      strips: [],
      answer_text: asText(item.answer).slice(0, 3000),
      context_text: isPart ? asText(item.info).slice(0, 3000) : "",
      flags: flags,
      notes: [],
    };
  });
}

// Check: read the reply, check it, and show the preview
document.getElementById("chatbot-check").addEventListener("click", async function () {
  statusLine.classList.remove("save-error");
  statusLine.textContent = "";
  try {
    lastResult = await checkReply(readReply(replyBox.value));
    showPreview(lastResult, true);
  } catch (problem) {
    statusLine.textContent = problem.message;
    statusLine.classList.add("save-error");
    preview.hidden = true;
  }
});

// Cancel: close the preview, nothing is changed
document.getElementById("finder-cancel").addEventListener("click", function () {
  preview.hidden = true;
});
