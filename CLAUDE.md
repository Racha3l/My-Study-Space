# My Study Space

A Flask web app for studying: notes, flashcards, an error log, question practice,
study sessions and scheduling, all organised by Subject -> Topic -> Subtopic.
The owner is a beginner who is learning from this code.

**The full spec is in `docs/SPEC.md`. Read it before planning any step.**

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
- Other sections are "Coming soon" placeholders (coming_soon.html).
- NEXT: Phase 1 (core content). Ask the user which section to start with.
- Flashcards will use FSRS via the `fsrs` library (decided).

## Build order (see docs/SPEC.md for details)
0. Foundations: subjects, topics, subtopics; choose a subject on entry; UK date/time formatting
1. Core content: notes, meta-questions, error log, flashcards with spaced repetition
2. Overview: progress tracker (accuracy), resource directory, topic/subtopic views, search
3. Training ground (Journey 1)
4. Learning ground
5. Sessions and schedule
Later: blurting, photo scan (ON HOLD: ask which API first), more fun quiz modes
