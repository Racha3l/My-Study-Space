# Blurting Study Tracker

A Flask web app for tracking "blurting" study sessions with spaced repetition.
The owner is a beginner who is learning from this code.

## Stack
- Python, Flask, SQLite
- Plain HTML templates (Jinja) and basic CSS
- No JavaScript for now

## Rules for working on this project
1. Build in small steps. Do one step at a time, then stop and wait for the user to say "next".
2. Show a plan for each step and wait for approval before writing code.
3. Comment ALL new and changed code, in plain language a beginner can follow. Every part of every file gets a comment saying what it does and why (Python, SQL, HTML templates and CSS). In templates, use Jinja `{# ... #}` comments so they aren't sent to the browser.
4. After each step, explain what each file does and why those choices were made.
5. Never add libraries or features the user didn't ask for.
6. Keep API keys and secrets in a `.env` file, never in the code. `.env` must never be committed to git.

## App structure
The home page (/) is a navigation hub linking to each section.
Subtopics are organised as Subject -> Topic -> Subtopic (e.g. Biology -> Cells -> Mitosis).
The "topic" level isn't in the database yet; add it when a section needs it.

## Sections (build ONE at a time: plan first, wait for approval)
- Progress tracker (/tracker): DONE. Add subtopics (name, subject, R/A/G tag) and view them with last-blurted and next review dates. New subtopics are due the next day (FIRST_REVIEW_GAP); after that, review gaps (Red 1, Amber 3, Green 7 days) come from REVIEW_GAPS in settings.py.
- Subtopic review (/review): placeholder. List subtopics due today or earlier.
- Blurting (/blurt): placeholder. The user blurts on a physical whiteboard, NOT in the app. The app shows the subtopic's notes to compare against manually, then the user picks a new R/A/G tag, which recalculates the next review date.
- Notes (/notes): placeholder. Upload note files, organised by subject, topic and subtopic.
- Error log (/errors): placeholder. Mainly exam/practice questions the user got wrong, for retesting so the same mistakes don't happen again. Can also hold mistakes found while blurting.
- Quiz (/quiz): placeholder. Details to be decided with the user later.
- Photo scan (AI marking of a whiteboard photo): ON HOLD. Do not build until the user asks. Ask which API to use first.
