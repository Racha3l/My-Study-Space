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

## Feature roadmap (build only the current step)
- Step 1: Tracker. Add subtopics (name, subject, R/A/G tag) and view them in a table with last-blurted date and next review date. Review gaps (Red 1 day, Amber 3 days, Green 7 days) live in one settings place.
- Step 2: "Due today" page. Log a new blurt, pick a new R/A/G tag, and recalculate the next review date.
- Step 3: Notes. A notes area per subtopic, stored in the database.
- Step 4: Photo scan. Upload a photo of a handwritten blurt, compare it with saved notes using a vision AI API, and turn the percentage into R/A/G. Ask the user which API to use before building.
