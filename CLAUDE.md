# My Study Space

A Flask web app for studying: notes, flashcards, an error log, question practice,
study sessions and scheduling, all organised by Subject -> Topic -> Subtopic.
The owner is a beginner who is learning from this code.

**The full spec is in `docs/SPEC.md`. Read it before planning any step.**

**Guiding principle:** cohesiveness and staying on track by seeing things through to completion
(learn -> review -> retain). New features should connect to the rest of the app through
Subject -> Topic -> Subtopic and help the user finish what they started.

## Stack
- Python, Flask, SQLite
- Plain HTML templates (Jinja) and CSS
- Plain JavaScript (no frameworks) only where a feature needs it, e.g. autosave, timers, pop-ups, tabs

## Rules for working on this project
1. Build in small steps. Do one step at a time, then stop and wait for the user to say "next".
2. Show a plan for each step and wait for approval before writing code.
3. Comment ALL new and changed code, in plain language a beginner can follow. Every part of every file gets a comment saying what it does and why (Python, SQL, HTML templates, CSS and JavaScript). In templates, use Jinja `{# ... #}` comments so they aren't sent to the browser, and never type the closing pair (hash + curly bracket) inside a comment's text.
4. After each step, explain what each file does and why those choices were made.
5. Don't add features the user didn't ask for. Libraries ARE allowed without asking first, but always tell the user which library you're adding and why.
6. Keep API keys and secrets in a `.env` file, never in the code. `.env` must never be committed to git.
7. Everything the user creates must be autosaved, so no work goes missing.
8. Show dates as DD/MM/YYYY and times on the 24-hour clock, in UK time.
9. Keep the UI clean, simple and user friendly, with some colour but not too much. Reuse the colour variables and classes in static/style.css so every page looks consistent.

## Current state
- Phase 0 DONE.
  - Home (/) is "Choose a subject". Each subject has a home at /subjects/<id>; all sections live under /subjects/<id>/...
  - Tables: subjects -> topics (subject_id) -> subtopics (topic_id). Foreign keys are switched on in get_connection().
  - Topics tab (/subjects/<id>/topics): folders of topics; topic page (rename, add subtopic); subtopic page (rename, move). Topic and subtopic pages have a "Past work" placeholder, which becomes the Topic/Subtopic view in Phase 2.
  - database.py upgrades the OLD subtopics table (subject as text) into an "Unsorted" topic, once, keeping ids, tags and dates, after backing up the db.
  - Deleting topics/subtopics is NOT built yet (needs rules for what happens to linked work).
- dates.py: save times with now_for_saving() (UTC); show them with the uk_date / uk_datetime template filters; use today_uk() for "today".
- Progress tracker (/subjects/<id>/tracker) still shows the OLD Red/Amber/Green table (now with a Topic column). Per the spec it will become accuracy tracking, and the R/A/G table will move to Blurting / Subtopic review.
- Notes 1 DONE: notes table (each note has a required subtopic_id). Notes tab (/subjects/<id>/notes, ?topic= / ?subtopic=), editor page with autosave (static/js/note_editor.js -> POST .../notes/<id>/save as JSON), "View as one page" per subtopic (read-only, static/js/note_viewer.js). Editor = TipTap, bundled once with esbuild from tools/editor into static/vendor/tiptap/tiptap.js; shared extension list in static/js/editor_setup.js. Note content is HTML and is only ever passed to pages via `tojson` and drawn by TipTap (never `|safe`).
- Other sections are "Coming soon" placeholders (coming_soon.html).
- Phase 1 order (user's choice): Notes, then Error log, then Flashcards (FSRS), then Meta-questions.
  - Notes 2 DONE: toggles (TipTap Details, persist open state, new toggles start open), columns (our own extension in static/js/columns_extension.js: 2 or 3 columns, data-divider line/none, no nesting), maths (InlineMath/BlockMath + KaTeX, maths box with live preview and symbol buttons), images (upload route saves to uploads/note-images/ with random names; paste, drag, Insert menu; sizes small/medium/full). KaTeX CSS + woff2 fonts in static/vendor/katex. KaTeX is pinned to 0.18.x (the maths extension's limit).
  - Notes 3 DONE: uploaded files as notes (kind='file', stored in uploads/note-files/ with random names; types and limits in settings.py NOTE_FILE_TYPES / MAX_NOTE_FILE_MB; PDF/image/text shown in page, Word/PowerPoint download). note_file.html + static/js/note_file.js (title/folder autosave). Bin: notes.deleted_at (NULL = not binned) - EVERY notes query must filter `deleted_at IS NULL` unless it's the Bin. Restore / delete forever (also removes the file and unshared images) / empty Bin. "Bin is getting full" banner (BIN_REMINDER_* in settings.py; snooze saved in app_settings). confirm.js: forms with data-confirm ask first.
  - Error log 1 DONE: error_types table (shared by all subjects; defaults Knowledge gap / Application error / Accuracy error added ONCE, flag in app_settings) and error_entries table (subtopic_id, category exam|practice, error_type_id ON DELETE SET NULL, source, marks_scored/available, question/mark_scheme/model_answer as editor HTML, why_wrong, trigger_note, deleted_at). Error log tab with filters (?folder=topic-N|subtopic-N, ?type=N|none, ?category=), entry page with 3 mini editors + autosave (static/js/error_entry.js), Manage error types page, "Incomplete" until question + mark scheme + model answer + trigger are filled (missing_parts in app.py). STRICTLY exam/practice questions; blurting mistakes go to the Quiz, in a SEPARATE Blurting area.
  - Shared editor tools: static/js/editor_tools.js (maths box + image upload, used by notes AND error log); templates/math_dialog.html. save_uploaded_image() in app.py is shared; delete-forever checks notes AND error_entries before removing an image.
  - Error log 2 DONE (Bins): every section's deleted items have deleted_at set. Notes Bin (/notes/bin), Error log Bin (/errors/bin), and the OVERALL Bin (/subjects/<id>/bin, ?section=notes|errors) all show the same items. bin_status() returns notes/errors/count(total)/bytes/remind; the reminder and the header "🗑 Bin" badge (bin_total context processor) use the TOTAL. Delete-forever helpers: delete_forever (notes), delete_entry_forever (entries), remove_unused_images (checks notes AND entries). Forms send hidden back=notes|errors|all (back_to_bin). Shared banner: templates/bin_reminder.html. When adding a new section with deletable items, add it to bin_status, bin_all and the BIN_PAGES map.
  - Error log 3 DONE (retesting): scheduling.py holds ALL FSRS code (fsrs 6.x; ERROR_SCHEDULER with desired_retention=ERROR_LOG_RETENTION 0.95 and NO learning/relearning steps, so Incorrect brings it back next day). Only COMPLETE entries are scheduled (schedule_if_ready / schedule_ready_entries); first review = start of tomorrow UK. error_entries.fsrs_card (JSON), due_at (UTC), last_reviewed_at; error_reviews table (entry_id ON DELETE CASCADE, correct 0/1, reviewed_at, gap_days) = the attempt history (use it for Progress tracker accuracy). Buttons are ONLY Correct (= Rating.Good) / Incorrect (= Rating.Again). entry_status(): incomplete / due / learning / secured (+ overdue); Secured = last SECURED_CORRECT_IN_A_ROW correct AND gap > SECURED_MIN_GAP_DAYS. Review screen /errors/review (?entry=N) + static/js/error_review.js; answers POST to /errors/<id>/review. due_entries(subject_id) gives the due list (use it for the sessions "Upcoming tasks" count).
  - Quiz 1 DONE (making cards): quiz_cards (subtopic_id, area flashcards|blurting|meta, card_type basic|reversed|cloze, front, back, deleted_at) = what you write; quiz_items (card_id ON DELETE CASCADE, variant forward|reverse|c1|c2..., fsrs_card, due_at, last_reviewed_at) = the things reviewed, kept in step by sync_items() on every save. Cloze blanks = ClozeMark (static/js/cloze_extension.js) saved as <span data-cloze="N">; card_missing / card_variants / cloze_numbers in app.py. Quiz tab with area tabs (?area=), filters (?folder=, ?type=), search (?q=, plain text). Card page quiz_card.html + static/js/quiz_card.js (autosave, type-specific labels, New/Same/Remove blank, Add another). Quiz Bin + overall Bin "Quiz" tab (bin_status has "quiz"). Areas are ALWAYS reviewed separately; Blurting is never mixed into Flashcards reviews.
  - Quiz 2 DONE (reviewing): QUIZ_SCHEDULER in scheduling.py (QUIZ_RETENTION 0.90, Anki-style 10-minute learning/relearning steps, so a wrong card comes back in the SAME review). quiz_review / quiz_preview / seconds_text / quiz_item_status (new/due/learning/known; known = gap >= QUIZ_KNOWN_DAYS 21). quiz_items.introduced_at counts new cards started today; NEW_CARDS_PER_DAY {"flashcards": 20, "blurting": 10}. quiz_queue(subject, area) = (due first, then limited new). quiz_reviews table (item_id CASCADE, correct, reviewed_at, gap_seconds). Review screen /quiz/review?area= + static/js/quiz_review.js (cloze hides ONLY the tested blank, others shown as plain text; reversed asks back->front; again_soon items are re-queued at the end). Card statuses + Status filter on the Quiz tab; card page shows each item's status and the answer history.
  - Quiz 3 DONE (progress): /quiz/progress?area=&range=30|90|all, quiz_progress_data() in app.py. Tiles: reviewed today, TRUE retention (only answers where the previous answer set a gap >= 1 day), due tomorrow, known/total, streak (counts from yesterday if not reviewed yet today). Charts drawn by static/js/quiz_progress.js with Chart.js 4.6.1 (static/vendor/chartjs, MIT): reviews per day (stacked), weekly retention + dashed target, cards by status, 30-day forecast; every chart has a "Show as a table" <details>; plus a By topic/subtopic table. Chart colours are CSS vars --series-1 blue (#2a78d6) / --series-2 orange (#eb6834), validated colour-blind safe (green vs red FAILS - never use it for correct/incorrect in charts). zip() is a template global.
  - Error log progress DONE: /errors/progress?range=30|90|all (📊 Progress button on the Error log), error_progress_data() in app.py. Tiles: due today, secured of complete, retest accuracy (every retest in the range counts), to finish (incomplete), logged. Charts: retests per day (correct/incorrect), questions by status, mistakes by error type (entries LOGGED in the range, most common first); By topic table (questions, secured %, accuracy, most common error). static/js/charts.js = shared ChartKit (colours, axes, draw, correctIncorrect, singleBars, pageData) used by quiz_progress.js AND error_progress.js; reuse it for any new chart.
  - NEXT: Meta-questions (plan first; read docs/SPEC.md). Includes the meta-questions area on notes.
- Flashcards will use FSRS via the `fsrs` library (decided).

## Build order (see docs/SPEC.md for details)
0. Foundations: subjects, topics, subtopics; choose a subject on entry; UK date/time formatting
1. Core content: notes, meta-questions, error log, flashcards with spaced repetition
2. Overview: progress tracker (accuracy), resource directory, topic/subtopic views, search
3. Training ground (Journey 1)
4. Learning ground
5. Sessions and schedule
Later: blurting, photo scan (ON HOLD: ask which API first), more fun quiz modes
