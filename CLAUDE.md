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

## Current state
- Home page (/) links to each section. Sections other than the progress tracker are "Coming soon" placeholders.
- Progress tracker (/tracker) currently shows the OLD Red/Amber/Green subtopic table. Per the spec, the progress tracker will become accuracy tracking, and the R/A/G table will move to Blurting / Subtopic review.
- Subjects, topics and the "choose a subject first" flow are NOT built yet (Phase 0).

## Build order (see docs/SPEC.md for details)
0. Foundations: subjects, topics, subtopics; choose a subject on entry; UK date/time formatting
1. Core content: notes, meta-questions, error log, flashcards with spaced repetition
2. Overview: progress tracker (accuracy), resource directory, topic/subtopic views, search
3. Training ground (Journey 1)
4. Learning ground
5. Sessions and schedule
Later: blurting, photo scan (ON HOLD: ask which API first), more fun quiz modes
