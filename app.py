# app.py
# ------------------------------------------------------------------
# This is the main file: the one you run with  py app.py
# It creates the web app and decides what each web address (URL) shows.
# ------------------------------------------------------------------

# --- Imports: load the tools this file needs -----------------------

# timedelta = an amount of time, e.g. "1 day", which we can add to a date.
# datetime and timezone are used to work out "7 days from now".
from datetime import date, datetime, timedelta, timezone

# html turns codes like &amp; back into normal characters.
# os.path helps build file paths; re finds patterns in text (used to find
# image addresses inside a note); uuid makes long random names, which we
# use to name uploaded files so two files can never have the same name.
import html
import itertools   # groupby: puts sorted rows into groups (the Blurting table)
# json: turns Python lists/dictionaries into text and back (the Learning
# ground saves what's open this way).
import json
# mimetypes: says what kind of file each file ending is (e.g. ".js" =
# JavaScript), so the browser is told correctly when we send a file.
import mimetypes
import os
import re
import uuid

# Tools from Flask:
#   Flask           - creates the web app
#   abort           - stops and shows an error page, e.g. "404 Not Found"
#   render_template - fills in an HTML file from the "templates" folder
#   request         - holds what the browser sent us (e.g. form answers)
#   redirect        - sends the browser to a different page
#   url_for         - works out the web address of one of our pages
#   jsonify         - turns Python data into JSON, a text format JavaScript understands
#   send_from_directory - sends a file from a folder to the browser, safely
from flask import (Flask, abort, jsonify, redirect, render_template, request,
                   send_from_directory, url_for)
# markupsafe comes with Flask (it's how templates keep pages safe):
#   escape - turns text into safe text for a page, e.g. "<b>" becomes "&lt;b&gt;"
#   Markup - marks text as already safe, so the template shows it as it is
#   (used by search, to highlight matching words without any risk)
from markupsafe import Markup, escape

# Our own functions and settings, from our other files.
from database import create_table, get_connection, next_subject_colour
from dates import (now_for_saving, today_uk, uk_date, uk_datetime, uk_day_date, uk_parts, uk_time,
                   uk_to_utc, UK)
# Our scheduling helpers (FSRS), from scheduling.py.
import scheduling
from settings import (BIN_REMINDER_MB, BIN_REMINDER_NOTES, BIN_REMINDER_SNOOZE_DAYS,
                      FIRST_REVIEW_GAP, MAX_NOTE_FILE_MB, MAX_REQUEST_MB, MAX_UPLOAD_MB,
                      MASTERY_CHANGE_DAYS, MASTERY_MIN_QUESTIONS, MASTERY_PRIOR_MARKS, MASTERY_PRIOR_PERCENT, NEW_CARDS_PER_DAY, NOTE_FILE_TYPES, NOTE_IMAGE_TYPES, QUIZ_RETENTION,
                      RESOURCE_CATEGORIES, REVIEW_GAPS, UPLOAD_FOLDER,
                      CARD_MINUTES_AT_LEAST, CARD_SECONDS_EACH, ERROR_MINUTES_EACH, OWN_TASK_MINUTES,
                      REVIEW_TASK_MINUTES, SCHEDULE_FIRST_HOUR, COURSE_TYPES, EXAM_BOARDS, SAT_AWARDING_BODY, SCHEDULE_LAST_HOUR, SUBJECT_COLOURS)


# --- Set up the app -------------------------------------------------

# Create the web app. __name__ tells Flask where this file is,
# so it can find the "templates" and "static" folders next to it.
app = Flask(__name__)

# Register our date helpers as template "filters".
# A filter changes a value as it's printed into a page, using a | (pipe):
#   {{ subject["created_at"] | uk_datetime }}  shows  23/11/2026 14:05
app.add_template_filter(uk_date)
app.add_template_filter(uk_datetime)
# uk_time shows just the time, e.g. 14:05 (used by the Past work timeline)
app.add_template_filter(uk_time)
# e.g. {{ session["planned_start"] | uk_day_date }} -> "Tue 02/12/2026"
app.add_template_filter(uk_day_date)

# The biggest upload Flask will accept in one go, in bytes
# (1 MB = 1024 * 1024 bytes). Anything bigger is refused before it's saved.
# Each kind of upload also checks its own, smaller limit per file.
app.config["MAX_CONTENT_LENGTH"] = MAX_REQUEST_MB * 1024 * 1024


def readable_size(size):
    """Turn a number of bytes into something readable, e.g. "2.3 MB".
    Used in templates like this:  {{ note["file_size"] | readable_size }}
    """
    if not size:
        return ""
    if size < 1024 * 1024:
        # // divides and drops the decimals; max(..., 1) never shows "0 KB"
        return f"{max(size // 1024, 1)} KB"
    # :.1f shows one decimal place, e.g. 2.3
    return f"{size / (1024 * 1024):.1f} MB"


def file_type(file_name):
    """Look up a file's type from the end of its name, using NOTE_FILE_TYPES
    in settings.py. Returns (name, icon, can_show_in_page), e.g.
    ("PDF", "📕", True). Unknown types get a plain file icon."""
    ending = (file_name or "").rsplit(".", 1)[-1].lower()
    return NOTE_FILE_TYPES.get(ending, ("File", "📄", False))


app.add_template_filter(readable_size)
# add_template_global makes a function usable inside every template,
# e.g.  {{ file_type(note["file_name"])[1] }}  gives the file's icon.
app.add_template_global(file_type)

# PDF.js (static/vendor/pdfjs) uses ".mjs" (JavaScript modules) and ".wasm"
# files. Some computers (often Windows) don't know these endings, and then
# the browser refuses to run them. This tells Python what they are, for sure.
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("application/wasm", ".wasm")

# Make sure the database tables exist before anyone loads a page.
create_table()


# If an upload is too big, Flask stops with error 413 ("too large").
# This sends a clear message back instead. Images in notes are sent by
# JavaScript, which expects JSON; other uploads get a normal page.
@app.errorhandler(413)
def upload_too_large(error):
    message = "That upload is too big."
    if request.path.endswith("/images"):
        return jsonify(saved=False, error=f"That file is too big (the limit is {MAX_UPLOAD_MB} MB)."), 413
    return render_template(
        "message.html",
        title="Upload too big",
        message=f"{message} Each file can be up to {MAX_NOTE_FILE_MB} MB, and one upload "
                f"can be up to {MAX_REQUEST_MB} MB in total. Try fewer files at once.",
        back_url=request.referrer,
    ), 413


# --- Helper ---------------------------------------------------------

def get_subject(subject_id):
    """Find one subject by its id number, or show a "404 Not Found" page.

    Almost every page belongs to a subject, so they all start by calling this.
    If someone types an address with a subject number that doesn't exist
    (e.g. /subjects/999), abort(404) stops and shows Flask's "Not Found" page
    instead of crashing.
    """
    connection = get_connection()
    # The ? is filled in safely with subject_id (see "SQL injection" below).
    # .fetchone() gets just one row, or None if there's no match.
    subject = connection.execute(
        "SELECT * FROM subjects WHERE id = ?", (subject_id,)
    ).fetchone()
    connection.close()
    if subject is None:
        abort(404)
    return subject


# --- Home page: choose or add a subject -------------------------------

# This page handles both:
# --- Phase 6, A1: arriving in the app ------------------------------------
# Three pages, one after another:
#   1. /welcome     "What's your name?" (only until a name is saved)
#   2. /            "Hello, Rachael" (every time you open the app)
#   3. /frameworks  choose how to learn: Core, Skill or Explore

# The learning frameworks: their key -> (icon, name, description, examples).
# Core is being built now; Skill and Explore show "Coming soon" for now.
FRAMEWORKS = {
    "core": ("🎓", "Core", "Formal study to build foundations.", "e.g. A-levels, SATs, university courses"),
    "skill": ("🛠️", "Skill", "Learning a skill to build capability.", "e.g. programming, electronics, languages"),
    "explore": ("🧭", "Explore", "The pursuit of knowledge by following interest and curiosity.",
                "e.g. game theory, blockchain, economics, philosophy, history"),
}


@app.route("/")
def greeting():
    """Page 2: "Hello, <name>". With no name saved yet, page 1 comes first."""
    name = app_setting("user_name")
    if not name:
        return redirect(url_for("welcome"))
    return render_template("greeting.html", name=name)


@app.route("/welcome", methods=["GET", "POST"])
def welcome():
    """Page 1: ask for your name and save it, then on to the greeting."""
    error = None
    if request.method == "POST":
        # .strip() removes spaces at the ends; [:60] keeps it a sensible length
        name = request.form.get("name", "").strip()[:60]
        if name:
            save_app_setting("user_name", name)
            return redirect(url_for("greeting"))
        error = "Please type your name."
    return render_template("welcome.html", error=error)


@app.route("/frameworks")
def frameworks():
    """Page 3: choose a learning framework (Core, Skill or Explore)."""
    return render_template("frameworks.html", frameworks=FRAMEWORKS)


@app.route("/skill")
@app.route("/explore")
def framework_soon():
    """Skill and Explore each have their own page; for now, "Coming soon".
    request.path is the address that was opened ("/skill" or "/explore")."""
    key = request.path.strip("/")
    return render_template("framework_soon.html", framework=FRAMEWORKS[key])


# --- Phase 6, A2: the Core page and its subjects ---------------------------
# Page 1: /core lists your Core subjects ("subjects" is its function name,
# used by links all over the app). Page 2: /core/new adds one, with its
# course type and awarding body. Subjects made before A2 have neither, so
# /subjects/<id>/details asks for them (once) the first time you open one.

@app.route("/core")
def subjects():
    """The Core page: a short description and your Core subjects."""
    connection = get_connection()
    all_subjects = connection.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    connection.close()
    return render_template("subjects.html", subjects=all_subjects)


def read_course_details(form, subject_id=None):
    """Read and check the subject form (adding a subject, or filling in an
    older subject's details). Gives (details, error): details is a
    dictionary {name, course_type, awarding_body}; error is a message, or
    None if everything is filled in properly.
    subject_id: the subject being edited (so its own name isn't a "clash")."""
    name = form.get("name", "").strip()[:100]
    # Course type: one from the list, or your own words for "Other"
    course_type = form.get("course_type", "")
    if course_type == "Other":
        course_type = form.get("course_other", "").strip()[:60]
    elif course_type not in COURSE_TYPES:
        course_type = ""
    # Awarding body: depends on the course type
    if course_type == "SATs":
        body = SAT_AWARDING_BODY          # SATs only have one
    elif course_type == "University":
        body = form.get("university", "").strip()[:100]
    else:
        body = form.get("board", "")
        if body == "Other":
            body = form.get("board_other", "").strip()[:100]
        elif body not in EXAM_BOARDS:
            body = ""
    details = {"name": name, "course_type": course_type, "awarding_body": body}
    # Check everything is filled in (all three are required)
    if not name:
        return details, "Please type the subject's name."
    connection = get_connection()
    # COLLATE NOCASE on the name column: "biology" and "Biology" clash
    clash = connection.execute("SELECT id FROM subjects WHERE name = ? AND id IS NOT ?",
                               (name, subject_id)).fetchone()
    connection.close()
    if clash:
        return details, f"You already have a subject called {name}."
    if not course_type:
        return details, "Please choose the course type (or type your own under Other)."
    if not body:
        return details, ("Please type the university's name." if course_type == "University"
                         else "Please choose the awarding body (or type your own under Other).")
    return details, None


@app.route("/core/new", methods=["GET", "POST"])
def new_subject():
    """Page 2 of Core set-up: add a subject with its course details."""
    details, error = {}, None
    if request.method == "POST":
        details, error = read_course_details(request.form)
        if not error:
            connection = get_connection()
            cursor = connection.execute(
                # S6: each new subject also gets its own colour for the Schedule
                "INSERT INTO subjects (name, course_type, awarding_body, created_at, colour) VALUES (?, ?, ?, ?, ?)",
                (details["name"], details["course_type"], details["awarding_body"], now_for_saving(),
                 next_subject_colour(connection)))
            connection.commit()
            subject_id = cursor.lastrowid
            connection.close()
            # Into the new subject: subject_home first asks for its colour theme (A3)
            return redirect(url_for("subject_home", subject_id=subject_id))
    return render_template("subject_form.html", editing=None, details=details, error=error)


@app.route("/subjects/<int:subject_id>/details", methods=["GET", "POST"])
def subject_details(subject_id):
    """A subject's course details: asked once for subjects made before
    they existed, and changeable later (✏️ Details on the Core page)."""
    current = get_subject(subject_id)
    details, error = dict(current), None
    if request.method == "POST":
        details, error = read_course_details(request.form, subject_id)
        if not error:
            connection = get_connection()
            connection.execute("UPDATE subjects SET name = ?, course_type = ?, awarding_body = ? WHERE id = ?",
                               (details["name"], details["course_type"], details["awarding_body"], subject_id))
            connection.commit()
            connection.close()
            return redirect(url_for("subject_home", subject_id=subject_id))
    # editing= rather than subject=: base.html would otherwise show this
    # subject's header and menu, which would let you skip the details
    return render_template("subject_form.html", editing=current, details=details, error=error)


def course_text(subject):
    """A subject's course details in words, e.g. "A-Levels · AQA" ("" if
    they haven't been filled in yet)."""
    if not subject["course_type"]:
        return ""
    return f"{subject['course_type']} · {subject['awarding_body']}"
app.add_template_global(course_text)
# The choices for the subject form's dropdowns
app.jinja_env.globals.update(course_types=COURSE_TYPES, exam_boards=EXAM_BOARDS,
                             sat_awarding_body=SAT_AWARDING_BODY)


# --- Subject home: the hub for one subject ----------------------------

# <int:subject_id> is a "variable" part of the address. For /subjects/3,
# Flask runs subject_home(subject_id=3). "int" means it must be a number.
@app.route("/subjects/<int:subject_id>")
def subject_home(subject_id):
    """Show one subject's home page, with links to all its sections."""
    subject = get_subject(subject_id)
    # A2: a subject made before course details existed asks for them first
    if not subject["course_type"]:
        return redirect(url_for("subject_details", subject_id=subject_id))
    # A3: then (once) its colour theme
    if not subject["theme_chosen"]:
        return redirect(url_for("subject_theme", subject_id=subject_id))
    return render_template("subject_home.html", subject=subject)


# --- Phase 6, A3: a colour theme per subject -----------------------------------
# Each subject's pages use its own colour for buttons, links, tabs and
# highlights. The 8 themes are the 8 SUBJECT_COLOURS in settings.py, so a
# subject's theme and its colour on the Schedule are always the same.
# Only the "accent" colours change (--accent, --accent-dark, --accent-soft
# in style.css); the charts keep their own blue and orange.

def hex_to_rgb(code):
    """"#2a78d6" -> (42, 120, 214): the red, green and blue amounts (0-255)."""
    return tuple(int(code[i:i + 2], 16) for i in (1, 3, 5))


def rgb_to_hex(rgb):
    """(42, 120, 214) -> "#2a78d6"."""
    return "#" + "".join(f"{round(part):02x}" for part in rgb)


def mix(rgb, other, amount):
    """Mix two colours: amount 0 = all rgb, 1 = all other."""
    return tuple(a + (b - a) * amount for a, b in zip(rgb, other))


def luminance(rgb):
    """How bright a colour looks (0 = black, 1 = white), worked out the
    standard way used for checking text contrast (WCAG)."""
    def channel(value):
        value = value / 255
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (channel(value) for value in rgb)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first, second):
    """The contrast between two colours, from 1 (the same) to 21 (black on
    white). Normal text needs at least 4.5 to be easy to read."""
    lighter, darker = sorted((luminance(first), luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


WHITE, BLACK = (255, 255, 255), (0, 0, 0)


def theme_colours(key):
    """The three accent colours for a theme, e.g. theme_colours("orange"):
         accent       buttons (white text on it) and links (on white and on
                      the soft colour). Some colours (orange, gold, teal)
                      are too light for that, so they're made a little
                      darker, bit by bit, until the contrast is at least 4.5.
         accent_dark  a darker shade, for hovered buttons and chip text
         accent_soft  a very pale tint, for highlights and chips
    """
    base = hex_to_rgb(SUBJECT_COLOURS.get(key, SUBJECT_COLOURS["blue"])[1])
    soft = mix(base, WHITE, 0.9)   # 90% white: a very pale version
    accent = base
    while contrast(accent, WHITE) < 4.5 or contrast(accent, soft) < 4.5:
        accent = mix(accent, BLACK, 0.05)   # 5% darker each time round
    return {"accent": rgb_to_hex(accent), "accent_dark": rgb_to_hex(mix(accent, BLACK, 0.18)),
            "accent_soft": rgb_to_hex(soft)}


# Worked out once when the app starts (the colours never change while it runs)
THEMES = {key: theme_colours(key) for key in SUBJECT_COLOURS}
app.jinja_env.globals["themes"] = THEMES


@app.route("/subjects/<int:subject_id>/theme", methods=["GET", "POST"])
def subject_theme(subject_id):
    """Choose a subject's colour theme: the first time it's opened (then
    "Start learning →"), or later from 🎨 Theme in the subject's header."""
    subject = get_subject(subject_id)
    # The details come first (they're asked for before anything else)
    if not subject["course_type"]:
        return redirect(url_for("subject_details", subject_id=subject_id))
    if request.method == "POST":
        colour = request.form.get("colour", "")
        if colour in SUBJECT_COLOURS:
            connection = get_connection()
            connection.execute("UPDATE subjects SET colour = ?, theme_chosen = 1 WHERE id = ?",
                               (colour, subject_id))
            connection.commit()
            connection.close()
            return redirect(url_for("subject_home", subject_id=subject_id))
    # first = the first time (no header menu, so it can't be skipped, like
    # the details page); otherwise the subject's header and menu show as usual
    first = not subject["theme_chosen"]
    return render_template("subject_theme.html", subject=None if first else subject,
                           choosing=subject, first=first)


# --- More helpers: find a topic or subtopic -----------------------------

def get_topic(subject_id, topic_id):
    """Find a topic, but only if it's in this subject. Otherwise show "404 Not Found".

    Checking the subject too stops an address like /subjects/1/topics/7
    showing a topic that actually belongs to a different subject.
    """
    connection = get_connection()
    topic = connection.execute(
        "SELECT * FROM topics WHERE id = ? AND subject_id = ?",
        (topic_id, subject_id),
    ).fetchone()
    connection.close()
    if topic is None:
        abort(404)
    return topic


def get_subtopic(subject_id, subtopic_id):
    """Find a subtopic (plus its topic's name), but only if it's in this subject.

    JOIN combines rows from two tables that match: here, each subtopic with
    the topic whose id equals the subtopic's topic_id. "AS topic_name" gives
    the topic's name column a different name, so it doesn't clash with the
    subtopic's own "name" column.
    """
    connection = get_connection()
    subtopic = connection.execute(
        "SELECT subtopics.*, topics.name AS topic_name "
        "FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE subtopics.id = ? AND topics.subject_id = ?",
        (subtopic_id, subject_id),
    ).fetchone()
    connection.close()
    if subtopic is None:
        abort(404)
    return subtopic


def name_taken(table, parent_column, parent_id, name, ignore_id=None):
    """Return True if a topic/subtopic with this name already exists
    in the same parent (the same subject for topics, the same topic for
    subtopics). ignore_id skips one row: the one being renamed, so renaming
    "Cells" to "cells" (just changing capitals) is allowed.

    table and parent_column are always typed by us in this file (never by
    the user), so it's safe to put them into the SQL text with an f-string.
    Values the user typed (name) always go through ? placeholders.
    """
    connection = get_connection()
    row = connection.execute(
        f"SELECT id FROM {table} WHERE {parent_column} = ? AND name = ? AND id != ?",
        (parent_id, name, ignore_id or 0),
    ).fetchone()
    connection.close()
    return row is not None


# --- Progress tracker -------------------------------------------------
# NOTE: this is still the OLD Red/Amber/Green subtopic table, now with a
# Topic column. Per the spec, it will become accuracy tracking later.

@app.route("/subjects/<int:subject_id>/tracker")
def tracker(subject_id):
    """The Progress tracker: MASTERY (marks on first attempts), by topic and
    subtopic. ?range=30|90|all and ?kind=exam|practice (empty = both)."""
    subject = get_subject(subject_id)
    range_key = request.args.get("range", "30")
    if range_key not in PROGRESS_RANGES:
        range_key = "30"
    kind = request.args.get("kind", "")
    if kind not in MASTERY_KINDS:
        kind = ""
    return render_template("tracker.html", subject=subject, range_key=range_key, kind=kind,
                           kinds=MASTERY_KINDS, data=mastery_data(subject_id, range_key, kind),
                           memory=memory_data(subject_id, range_key))


# --- Topics page: all topics in a subject, as folders ------------------

# GET shows the page; POST is the "Add topic" form.
@app.route("/subjects/<int:subject_id>/topics", methods=["GET", "POST"])
def topics(subject_id):
    """Show the subject's topics (with their subtopics) and add new topics."""
    subject = get_subject(subject_id)
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            error = "Please type a topic name."
        elif name_taken("topics", "subject_id", subject_id, name):
            error = f"{subject['name']} already has a topic called {name}."
        else:
            connection = get_connection()
            connection.execute(
                "INSERT INTO topics (subject_id, name, created_at) VALUES (?, ?, ?)",
                (subject_id, name, now_for_saving()),
            )
            connection.commit()
            connection.close()
            # Redirect so refreshing the page doesn't add the topic twice.
            return redirect(url_for("topics", subject_id=subject_id))

    connection = get_connection()
    # All this subject's topics, in alphabetical order.
    all_topics = connection.execute(
        "SELECT * FROM topics WHERE subject_id = ? ORDER BY name", (subject_id,)
    ).fetchall()
    # All this subject's subtopics, in alphabetical order.
    all_subtopics = connection.execute(
        "SELECT subtopics.* FROM subtopics "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? ORDER BY subtopics.name",
        (subject_id,),
    ).fetchall()
    connection.close()

    # Sort the subtopics into groups, one group per topic, so the template
    # can show each topic's subtopics inside its folder.
    # subtopics_by_topic is a dictionary: { topic id: [its subtopics] }.
    subtopics_by_topic = {topic["id"]: [] for topic in all_topics}
    for subtopic in all_subtopics:
        subtopics_by_topic[subtopic["topic_id"]].append(subtopic)

    return render_template(
        "topics.html",
        subject=subject,
        topics=all_topics,
        subtopics_by_topic=subtopics_by_topic,
        error=error,
    )


# --- Topic page: one topic, its subtopics, rename, add a subtopic -------

# This page has TWO forms (rename the topic, add a subtopic). Each form
# sends a hidden "action" value, so we know which one was sent.
@app.route("/subjects/<int:subject_id>/topics/<int:topic_id>", methods=["GET", "POST"])
def topic_page(subject_id, topic_id):
    """Show one topic, rename it, or add a subtopic to it."""
    subject = get_subject(subject_id)
    topic = get_topic(subject_id, topic_id)
    tags = list(REVIEW_GAPS.keys())   # ["Red", "Amber", "Green"]

    # error = the message to show; error_form = which form it belongs to,
    # so the message appears next to the right form.
    error = None
    error_form = None

    if request.method == "POST":
        action = request.form.get("action")
        name = request.form.get("name", "").strip()

        if action == "rename":
            if not name:
                error = "Please type a topic name."
            elif name_taken("topics", "subject_id", subject_id, name, ignore_id=topic_id):
                error = f"{subject['name']} already has a topic called {name}."
            else:
                connection = get_connection()
                # UPDATE changes an existing row. SET says which column,
                # WHERE says which row (only this topic).
                connection.execute(
                    "UPDATE topics SET name = ? WHERE id = ?", (name, topic_id)
                )
                connection.commit()
                connection.close()
                return redirect(url_for("topic_page", subject_id=subject_id, topic_id=topic_id))
            error_form = "rename"

        elif action == "add_subtopic":
            tag = request.form.get("tag", "")
            if not name or tag not in tags:
                error = "Please type a subtopic name and choose a tag."
            elif name_taken("subtopics", "topic_id", topic_id, name):
                error = f"{topic['name']} already has a subtopic called {name}."
            else:
                # Same dates as before: today counts as your first blurt,
                # and the first review is FIRST_REVIEW_GAP days later.
                today = today_uk()
                next_review = today + timedelta(days=FIRST_REVIEW_GAP)
                connection = get_connection()
                connection.execute(
                    "INSERT INTO subtopics "
                    "(topic_id, name, tag, last_blurted, next_review, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (topic_id, name, tag, today.isoformat(),
                     next_review.isoformat(), now_for_saving()),
                )
                connection.commit()
                connection.close()
                return redirect(url_for("topic_page", subject_id=subject_id, topic_id=topic_id))
            error_form = "add_subtopic"

    # This topic's subtopics, in alphabetical order.
    connection = get_connection()
    subtopics = connection.execute(
        "SELECT * FROM subtopics WHERE topic_id = ? ORDER BY name", (topic_id,)
    ).fetchall()
    connection.close()

    return render_template(
        "topic.html",
        subject=subject,
        topic=topic,
        subtopics=subtopics,
        # "Past work" and "To finish" for this topic (see past_work_view)
        view=past_work_view(subject_id, topic_id=topic_id),
        # Its resources: filed in the topic or any of its subtopics
        resources=resources_in(subject_id, topic_id=topic_id),
        tags=tags,
        error=error,
        error_form=error_form,
    )


# --- Subtopic page: details, rename, move to another topic --------------

@app.route("/subjects/<int:subject_id>/subtopics/<int:subtopic_id>", methods=["GET", "POST"])
def subtopic_page(subject_id, subtopic_id):
    """Show one subtopic, rename it, or move it to a different topic."""
    subject = get_subject(subject_id)
    subtopic = get_subtopic(subject_id, subtopic_id)
    error = None
    error_form = None

    if request.method == "POST":
        action = request.form.get("action")

        if action == "rename":
            name = request.form.get("name", "").strip()
            if not name:
                error = "Please type a subtopic name."
            elif name_taken("subtopics", "topic_id", subtopic["topic_id"], name,
                            ignore_id=subtopic_id):
                error = f"{subtopic['topic_name']} already has a subtopic called {name}."
            else:
                connection = get_connection()
                connection.execute(
                    "UPDATE subtopics SET name = ? WHERE id = ?", (name, subtopic_id)
                )
                connection.commit()
                connection.close()
                return redirect(url_for("subtopic_page", subject_id=subject_id,
                                        subtopic_id=subtopic_id))
            error_form = "rename"

        elif action == "move":
            # The dropdown sends the new topic's id as text, e.g. "4".
            # int() turns it into a number; if it isn't one, treat it as 0
            # (no topic has id 0, so get_topic below shows "Not Found").
            new_topic_id = request.form.get("topic_id", "0")
            new_topic_id = int(new_topic_id) if new_topic_id.isdigit() else 0
            # Make sure the new topic is in THIS subject.
            new_topic = get_topic(subject_id, new_topic_id)
            if name_taken("subtopics", "topic_id", new_topic_id, subtopic["name"],
                          ignore_id=subtopic_id):
                error = (f"{new_topic['name']} already has a subtopic called "
                         f"{subtopic['name']}. Rename one of them first.")
            else:
                connection = get_connection()
                connection.execute(
                    "UPDATE subtopics SET topic_id = ? WHERE id = ?",
                    (new_topic_id, subtopic_id),
                )
                connection.commit()
                connection.close()
                return redirect(url_for("subtopic_page", subject_id=subject_id,
                                        subtopic_id=subtopic_id))
            error_form = "move"

    # Every topic in this subject, for the "Move to" dropdown.
    connection = get_connection()
    all_topics = connection.execute(
        "SELECT * FROM topics WHERE subject_id = ? ORDER BY name", (subject_id,)
    ).fetchall()
    # This subtopic's quiz cards, newest first.
    subtopic_cards = connection.execute(
        "SELECT * FROM quiz_cards WHERE subtopic_id = ? AND deleted_at IS NULL "
        "ORDER BY created_at DESC, id DESC",
        (subtopic_id,),
    ).fetchall()
    # This subtopic's error log entries, newest first.
    subtopic_entries = connection.execute(
        "SELECT * FROM error_entries WHERE subtopic_id = ? AND deleted_at IS NULL "
        "ORDER BY created_at DESC, id DESC",
        (subtopic_id,),
    ).fetchall()
    # This subtopic's notes, most recently edited first.
    subtopic_notes = connection.execute(
        "SELECT * FROM notes WHERE subtopic_id = ? AND deleted_at IS NULL "
        "ORDER BY last_edited_at DESC",
        (subtopic_id,),
    ).fetchall()
    connection.close()

    return render_template(
        "subtopic.html",
        subject=subject,
        subtopic=subtopic,
        # "Past work" and "To finish" for this subtopic (see past_work_view)
        view=past_work_view(subject_id, subtopic_id=subtopic_id),
        # Its resources
        resources=resources_in(subject_id, subtopic_id=subtopic_id),
        # Its mastery (first attempts in the Training ground), for one line
        mastery=subtopic_mastery(subject_id, subtopic_id),
        topics=all_topics,
        notes=subtopic_notes,
        entries=subtopic_entries,
        cards=subtopic_cards,
        areas=QUIZ_AREAS,
        error=error,
        error_form=error_form,
    )


# --- Phase 7: Blurting -------------------------------------------------
# Blurting = writing down everything you remember about a subtopic on your
# whiteboard (not in the app), then checking it against your notes and
# choosing a new Red / Amber / Green tag. The tag sets the next review date
# (REVIEW_GAPS in settings.py: Red 1 day, Amber 3, Green 7).
#   The Blurting tab (/blurt): what's due today (and overdue), then every
#     subtopic grouped by topic with its tag and dates (this table used to
#     be the separate "Subtopic review" tab).
#   Blurting one subtopic (/blurt/<subtopic>): three steps on one page:
#     1 blurt (your notes stay hidden), 2 compare (notes and meta-questions
#     shown), 3 choose Red / Amber / Green.


# The review gaps, for the pages that explain them (e.g. "Red 1 day")
app.jinja_env.globals["review_gaps"] = REVIEW_GAPS


@app.route("/subjects/<int:subject_id>/review")
def review(subject_id):
    """The old "Subtopic review" tab: its table is in the Blurting tab now,
    so old links and bookmarks go there."""
    return redirect(url_for("blurt", subject_id=subject_id))


def blurt_subtopics(subject_id):
    """Every subtopic in this subject, with its topic's name, its tag and
    dates, and how many days late its review is (0 or less = not late).
    Sorted by topic, then subtopic, so the table can group them."""
    today = today_uk()
    connection = get_connection()
    rows = connection.execute(
        "SELECT subtopics.*, topics.name AS topic_name "
        "FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? "
        "ORDER BY topics.name COLLATE NOCASE, subtopics.name COLLATE NOCASE",
        (subject_id,),
    ).fetchall()
    connection.close()
    found = []
    for row in rows:
        sub = dict(row)
        # The review date as a real date (None if it's missing or unreadable)
        try:
            sub["due"] = date.fromisoformat(row["next_review"][:10]) if row["next_review"] else None
        except ValueError:
            sub["due"] = None
        sub["days_late"] = (today - sub["due"]).days if sub["due"] else None
        found.append(sub)
    return found


@app.route("/subjects/<int:subject_id>/blurt")
def blurt(subject_id):
    """The Blurting tab: due today (overdue first), then every subtopic."""
    subject = get_subject(subject_id)
    subtopics = blurt_subtopics(subject_id)
    # Due = review date today or earlier. Most overdue first.
    due = sorted((sub for sub in subtopics if sub["days_late"] is not None and sub["days_late"] >= 0),
                 key=lambda sub: -sub["days_late"])
    # The table: one group per topic. groupby works because the list is
    # already sorted by topic.
    groups = [{"topic": name, "subtopics": list(subs)}
              for name, subs in itertools.groupby(subtopics, key=lambda sub: sub["topic_name"])]
    return render_template("blurt.html", subject=subject, due=due, groups=groups)


def blurt_material(subtopic_id):
    """What step 2 (Compare) shows for a subtopic: its notes (oldest first)
    and its meta-questions (oldest first), none from the Bin.
    Written notes and meta-questions are editor HTML, drawn read-only by
    note_viewer.js. Each one that needs drawing gets a "box" number: its
    place in the "contents" list sent to the page as JSON."""
    connection = get_connection()
    notes = connection.execute(
        "SELECT * FROM notes WHERE subtopic_id = ? AND deleted_at IS NULL ORDER BY created_at",
        (subtopic_id,)).fetchall()
    metas = connection.execute(
        "SELECT * FROM meta_questions WHERE subtopic_id = ? AND deleted_at IS NULL ORDER BY created_at",
        (subtopic_id,)).fetchall()
    connection.close()
    contents = []

    def box(html_content):
        """Add one thing to draw, and give back its box number."""
        contents.append(html_content or "")
        return len(contents) - 1

    note_list = []
    for note in notes:
        item = dict(note)
        # Uploaded files have nothing to draw (they're shown as links)
        item["box"] = box(note["content"]) if note["kind"] == "text" else None
        note_list.append(item)
    meta_list = []
    for meta in metas:
        # An answer counts only if it has some writing (an empty editor
        # still saves "<p></p>")
        answered = bool(plain_text(meta["answer"] or "").strip())
        meta_list.append({"question": box(meta["question"]),
                          "answer": box(meta["answer"]) if answered else None})
    return note_list, meta_list, contents


def finish_session_review(subject_id, subtopic_id):
    """If a study session is running (or paused) and the task you're on is
    a "Subtopic review" of THIS subtopic, blurting it finishes that task:
    it's marked done and the next one starts, just like pressing
    "✓ Done, next task"."""
    session = running_session()
    if not session or session["subject_id"] != subject_id:
        return
    item = current_item(session)
    if not item or item["kind"] != "task" or item["destination"] != "review" or item["subtopic_id"] != subtopic_id:
        return
    connection = get_connection()
    finish_item(connection, item, "done")
    move_to_next(connection, subject_id, session)
    connection.commit()
    connection.close()


def open_blurt(subtopic_id):
    """The blurt of this subtopic that has been started (step 2) but not
    finished yet (no tag chosen), or None. There's only ever one: starting
    again carries on with it, so they can't pile up."""
    connection = get_connection()
    row = connection.execute("SELECT * FROM blurts WHERE subtopic_id = ? AND tag = '' ORDER BY id DESC LIMIT 1",
                             (subtopic_id,)).fetchone()
    connection.close()
    return row


def blurt_cards(subject_id, blurt_id):
    """The Blurting cards made in a blurt's "Missed something?" box (not in
    the Bin), oldest first, in the shape note_cards.js uses."""
    connection = get_connection()
    cards = connection.execute(
        "SELECT * FROM quiz_cards WHERE from_blurt_id = ? AND deleted_at IS NULL ORDER BY created_at, id",
        (blurt_id,)).fetchall()
    connection.close()
    return [note_card_item(subject_id, card) for card in cards]


@app.route("/subjects/<int:subject_id>/blurt/<int:subtopic_id>", methods=["GET", "POST"])
def blurt_subtopic(subject_id, subtopic_id):
    """Blurt one subtopic.
    GET: step 1, or (?step=compare, once the blurt has started) steps 2
         and 3; ?done=<blurt id> shows what was saved.
    POST action=start ("I've finished: show my notes"): starts the blurt
         (or carries on with one already started), then shows step 2.
    POST tag=Red|Amber|Green: finishes it and sets the next review date."""
    subject = get_subject(subject_id)
    subtopic = get_subtopic(subject_id, subtopic_id)

    if request.method == "POST" and request.form.get("action") == "start":
        connection = get_connection()
        if not open_blurt(subtopic_id):
            # tag and next_review stay "" until it's finished (see database.py)
            connection.execute("INSERT INTO blurts (subtopic_id, tag, blurted_at, next_review) VALUES (?, '', ?, '')",
                               (subtopic_id, now_for_saving()))
            connection.commit()
        connection.close()
        # Redirect, so refreshing the page doesn't send the form again
        return redirect(url_for("blurt_subtopic", subject_id=subject_id, subtopic_id=subtopic_id, step="compare"))

    if request.method == "POST":
        tag = request.form.get("tag", "")
        if tag not in REVIEW_GAPS:
            # Shouldn't happen (the buttons only send Red / Amber / Green)
            return redirect(url_for("blurt_subtopic", subject_id=subject_id, subtopic_id=subtopic_id, step="compare"))
        today = today_uk()
        next_review = today + timedelta(days=REVIEW_GAPS[tag])
        started = open_blurt(subtopic_id)
        connection = get_connection()
        # The subtopic keeps its LATEST tag and dates (the table, the
        # upcoming tasks list and the sessions all read these)...
        connection.execute("UPDATE subtopics SET tag = ?, last_blurted = ?, next_review = ? WHERE id = ?",
                           (tag, today.isoformat(), next_review.isoformat(), subtopic_id))
        # ...and the blurt itself is finished: its tag, the date it set, and
        # blurted_at = now (when it was finished)
        if started:
            blurt_id = started["id"]
            connection.execute("UPDATE blurts SET tag = ?, blurted_at = ?, next_review = ? WHERE id = ?",
                               (tag, now_for_saving(), next_review.isoformat(), blurt_id))
        else:
            # Not started on this page (e.g. an old tab): saved all the same
            blurt_id = connection.execute(
                "INSERT INTO blurts (subtopic_id, tag, blurted_at, next_review) VALUES (?, ?, ?, ?)",
                (subtopic_id, tag, now_for_saving(), next_review.isoformat())).lastrowid
        connection.commit()
        connection.close()
        finish_session_review(subject_id, subtopic_id)
        # Redirect (not a page straight away), so refreshing the page can't
        # save the blurt twice
        return redirect(url_for("blurt_subtopic", subject_id=subject_id, subtopic_id=subtopic_id, done=blurt_id))

    # ✓ Saved: the blurt you just finished (only one of THIS subtopic's,
    # and only a finished one)
    done = done_cards = None
    if request.args.get("done", "").isdigit():
        connection = get_connection()
        done = connection.execute("SELECT * FROM blurts WHERE id = ? AND subtopic_id = ? AND tag != ''",
                                  (int(request.args["done"]), subtopic_id)).fetchone()
        connection.close()
        if done:
            done_cards = blurt_cards(subject_id, done["id"])

    # Step 2 only once the blurt has started (otherwise back to step 1)
    started = open_blurt(subtopic_id)
    step = "compare" if request.args.get("step") == "compare" and started else "blurt"
    notes = metas = contents = cards = None
    if step == "compare" and not done:
        notes, metas, contents = blurt_material(subtopic_id)
        cards = blurt_cards(subject_id, started["id"])
    # How late (or not) its review is, for the line under the heading
    sub = next(s for s in blurt_subtopics(subject_id) if s["id"] == subtopic_id)
    return render_template("blurt_subtopic.html", subject=subject, subtopic=subtopic, sub=sub,
                           step=step, done=done, done_cards=done_cards, started=started,
                           notes=notes, metas=metas, contents=contents, cards=cards)


# "+ New card" and "🧩 Cloze card" in the "Missed something?" box (B2).
# note_cards.js sends {"card_type": "basic"|"reversed"|"cloze"}. The deck is
# always Blurting and the subtopic is the one being blurted.
@app.route("/subjects/<int:subject_id>/blurt/<int:subtopic_id>/cards", methods=["POST"])
def new_blurt_card(subject_id, subtopic_id):
    """Make an empty Blurting card that belongs to the blurt in progress."""
    get_subject(subject_id)
    get_subtopic(subject_id, subtopic_id)
    started = open_blurt(subtopic_id)
    if not started:
        return jsonify(error="This blurt has already been saved. Reload the page."), 400
    card_type = (request.get_json(silent=True) or {}).get("card_type", "basic")
    if card_type not in CARD_TYPES:
        return jsonify(error="Choose a card type."), 400
    now = now_for_saving()
    connection = get_connection()
    card_id = connection.execute(
        "INSERT INTO quiz_cards (subtopic_id, area, card_type, created_at, last_edited_at, from_blurt_id) "
        "VALUES (?, 'blurting', ?, ?, ?, ?)",
        (subtopic_id, card_type, now, now, started["id"])).lastrowid
    connection.commit()
    connection.close()
    # Empty for now: its items are made by sync_items once it's saved complete
    return jsonify(card=note_card_item(subject_id, get_quiz_card(subject_id, card_id)))


# --- Notes ---------------------------------------------------------------
# Every note is inside a subtopic. The Notes tab shows folders (topics,
# with their subtopics inside) on the left, and the notes in the chosen
# folder on the right.


def get_note(subject_id, note_id):
    """Find a note (plus its subtopic and topic names), but only if it's in
    this subject. Otherwise show "404 Not Found".

    The note only stores its subtopic_id, so we JOIN twice:
    note -> its subtopic -> that subtopic's topic (which has the subject_id).
    """
    connection = get_connection()
    note = connection.execute(
        "SELECT notes.*, subtopics.name AS subtopic_name, "
        "       topics.id AS topic_id, topics.name AS topic_name "
        "FROM notes "
        "JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE notes.id = ? AND topics.subject_id = ?",
        (note_id, subject_id),
    ).fetchone()
    connection.close()
    if note is None:
        abort(404)
    return note


def get_folder_tree(subject_id):
    """Return this subject's topics, each with its subtopics and how many
    notes are in them. Used for the folder list and the "Folder" dropdowns.

    The result is a list like:
      [ {"topic": <Cells>, "note_count": 3,
         "subtopics": [ {"id": 1, "name": "Mitosis", "note_count": 2}, ... ]},
        ... ]
    """
    connection = get_connection()
    topics = connection.execute(
        "SELECT * FROM topics WHERE subject_id = ? ORDER BY name", (subject_id,)
    ).fetchall()
    # LEFT JOIN keeps subtopics that have NO notes (a normal JOIN would
    # drop them). "deleted_at IS NULL" skips notes in the Bin.
    # COUNT(notes.id) counts each subtopic's notes, and GROUP BY makes one
    # result row per subtopic.
    subtopics = connection.execute(
        "SELECT subtopics.id, subtopics.name, subtopics.topic_id, "
        "       COUNT(notes.id) AS note_count "
        "FROM subtopics "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "LEFT JOIN notes ON notes.subtopic_id = subtopics.id AND notes.deleted_at IS NULL "
        "WHERE topics.subject_id = ? "
        "GROUP BY subtopics.id ORDER BY subtopics.name",
        (subject_id,),
    ).fetchall()
    connection.close()

    # Build the list described above. dict(...) turns a database row into
    # a normal Python dictionary, which we can add things to.
    tree = []
    for topic in topics:
        topic_subtopics = [dict(s) for s in subtopics if s["topic_id"] == topic["id"]]
        tree.append({
            "topic": topic,
            "subtopics": topic_subtopics,
            # sum(...) adds up the note counts of this topic's subtopics
            "note_count": sum(s["note_count"] for s in topic_subtopics),
        })
    return tree


# The Notes tab. Which folder to show comes from the end of the address:
#   /subjects/1/notes              -> all notes
#   /subjects/1/notes?topic=3      -> topic 3 (all its subtopics' notes)
#   /subjects/1/notes?subtopic=7   -> just subtopic 7
# The part after "?" is called a "query string". request.args reads it.
@app.route("/subjects/<int:subject_id>/notes")
def notes(subject_id):
    """Show the folder list and the notes in the chosen folder."""
    subject = get_subject(subject_id)
    tree = get_folder_tree(subject_id)

    # type=int turns "3" into the number 3 (or None if it's missing or not a number).
    topic_id = request.args.get("topic", type=int)
    subtopic_id = request.args.get("subtopic", type=int)

    # The basic question: every note in this subject, with its folder names.
    sql = (
        "SELECT notes.id, notes.title, notes.last_edited_at, notes.subtopic_id, "
        "       notes.kind, notes.file_name, "
        "       subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM notes "
        "JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND notes.deleted_at IS NULL "
    )
    values = [subject_id]
    # These say which folder is selected; only one is set at a time.
    selected_topic = None
    selected_subtopic = None

    if subtopic_id:
        # Check the subtopic is in this subject (404 if not), then narrow down.
        selected_subtopic = get_subtopic(subject_id, subtopic_id)
        sql += "AND subtopics.id = ? "
        values.append(subtopic_id)
    elif topic_id:
        selected_topic = get_topic(subject_id, topic_id)
        sql += "AND topics.id = ? "
        values.append(topic_id)

    # Most recently edited first.
    sql += "ORDER BY notes.last_edited_at DESC"

    connection = get_connection()
    note_rows = [dict(row) for row in connection.execute(sql, values).fetchall()]
    connection.close()

    # Messages to show at the top, passed in the address after a redirect:
    #   ?skipped=2  -> 2 uploaded files weren't allowed and were skipped
    #   ?binned=14  -> note 14 was just moved to the Bin (offer "Undo")
    skipped = request.args.get("skipped", type=int)
    binned_note = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        connection = get_connection()
        binned_note = connection.execute(
            "SELECT notes.id, notes.title FROM notes "
            "JOIN subtopics ON notes.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE notes.id = ? AND topics.subject_id = ? AND notes.deleted_at IS NOT NULL",
            (binned_id, subject_id),
        ).fetchone()
        connection.close()

    return render_template(
        "notes.html",
        subject=subject,
        tree=tree,
        notes=note_rows,
        selected_topic=selected_topic,
        selected_subtopic=selected_subtopic,
        skipped=skipped,
        binned_note=binned_note,
        bin=bin_status(subject_id),
        max_file_mb=MAX_NOTE_FILE_MB,
    )


# Only POST: this address is used by the "New note" button, never visited.
@app.route("/subjects/<int:subject_id>/notes/new", methods=["POST"])
def new_note(subject_id):
    """Create an empty note in the chosen subtopic, then open it."""
    get_subject(subject_id)
    # The subtopic comes from the form. get_subtopic checks it's in this
    # subject, and shows "Not Found" if not, so a note can never be unsorted.
    subtopic_id = request.form.get("subtopic_id", type=int) or 0
    get_subtopic(subject_id, subtopic_id)

    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO notes (subtopic_id, title, created_at, last_edited_at) "
        "VALUES (?, ?, ?, ?)",
        (subtopic_id, "Untitled note", now, now),
    )
    connection.commit()
    # .lastrowid is the id the database just gave the new note.
    note_id = cursor.lastrowid
    connection.close()

    return redirect(url_for("note_page", subject_id=subject_id, note_id=note_id))


@app.route("/subjects/<int:subject_id>/notes/<int:note_id>")
def note_page(subject_id, note_id):
    """Open a note: written notes in the editor, uploaded files in the file viewer."""
    subject = get_subject(subject_id)
    note = get_note(subject_id, note_id)

    # A note in the Bin can't be opened; show the Bin instead, where it
    # can be restored.
    if note["deleted_at"]:
        return redirect(url_for("notes_bin", subject_id=subject_id))

    # Remember when this note was opened BEFORE now, to show on the page,
    # then save "now" as the new last-opened time.
    previously_opened = note["last_opened_at"]
    connection = get_connection()
    connection.execute(
        "UPDATE notes SET last_opened_at = ? WHERE id = ?",
        (now_for_saving(), note_id),
    )
    connection.commit()
    connection.close()

    # Uploaded files use their own page (no editor), written notes the editor.
    template = "note_file.html" if note["kind"] == "file" else "note.html"
    # For text files, read the text so the page can show it. errors="replace"
    # swaps any characters that can't be read for a ? instead of crashing.
    # [:1_000_000] shows at most the first million characters.
    file_text = None
    if note["kind"] == "file" and file_type(note["file_name"])[0] == "Text":
        path = os.path.join(UPLOAD_FOLDER, note["stored_file"])
        if os.path.exists(path):
            with open(path, encoding="utf-8", errors="replace") as text_file:
                file_text = text_file.read(1_000_000)

    return render_template(
        template,
        subject=subject,
        note=note,
        tree=get_folder_tree(subject_id),
        previously_opened=previously_opened,
        file_text=file_text,
        # ?mode=read (from the Learning ground's 📖 Read switch): the note is
        # shown without the toolbar and can't be typed in
        read_only=request.args.get("mode") == "read",
        # The meta-questions written on this note (for its meta-questions area)
        meta_items=[meta_item(subject_id, m) for m in meta_rows(subject_id, note_id=note_id)],
        # The quiz cards made from this note (for its 🃏 Flashcards area, LG3)
        note_card_items=note_cards(subject_id, note_id) if note["kind"] == "text" else [],
        # 📚 Taken from (LG4): its sources, and every resource for "+ Add a source"
        sources=note_sources(subject_id, note_id),
        resource_groups=resource_groups(resource_rows(subject_id)),
    )


# The autosave address. note_editor.js sends the note here in the background
# (using fetch), as JSON, without reloading the page. JSON is a text format
# for data, e.g. {"title": "Cells", "content": "<p>...</p>", "subtopic_id": 7}.
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/save", methods=["POST"])
def save_note(subject_id, note_id):
    """Save a note's title, content and folder. Replies with JSON."""
    get_subject(subject_id)
    note = get_note(subject_id, note_id)

    # Read the JSON the browser sent. silent=True means "give None instead
    # of crashing if it isn't JSON"; "or {}" then uses an empty dictionary.
    data = request.get_json(silent=True) or {}

    # Use what was sent, or keep the current value if something is missing.
    # An empty title becomes "Untitled note"; [:200] cuts very long titles.
    title = str(data.get("title", note["title"])).strip()[:200] or "Untitled note"
    content = str(data.get("content", note["content"]))
    subtopic_id = data.get("subtopic_id", note["subtopic_id"])

    # The folder must be a real subtopic in this subject. If it isn't,
    # reply with an error (status 400 = "bad request") and save nothing.
    if not isinstance(subtopic_id, int):
        return jsonify(saved=False, error="Unknown folder."), 400
    connection = get_connection()
    valid_folder = connection.execute(
        "SELECT 1 FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE subtopics.id = ? AND topics.subject_id = ?",
        (subtopic_id, subject_id),
    ).fetchone()
    if not valid_folder:
        connection.close()
        return jsonify(saved=False, error="Unknown folder."), 400

    # Only update "last edited" if something actually changed.
    changed = (title != note["title"] or content != note["content"]
               or subtopic_id != note["subtopic_id"])
    last_edited = note["last_edited_at"]
    new_source = False
    if changed:
        last_edited = now_for_saving()
        connection.execute(
            "UPDATE notes SET title = ?, content = ?, subtopic_id = ?, "
            "last_edited_at = ? WHERE id = ?",
            (title, content, subtopic_id, last_edited, note_id),
        )
        # 📚 Taken from (LG4): written in the Learning ground while a resource
        # was showing? Then note.js sends that resource's id as
        # "from_resource", and it's saved as one of the note's sources. Only
        # when something actually CHANGED, so just reading a note beside a
        # resource doesn't link them. It must be a live resource in this subject.
        source = data.get("from_resource")
        if isinstance(source, int) and not isinstance(source, bool):
            live = connection.execute(
                "SELECT 1 FROM resources WHERE id = ? AND subject_id = ? AND deleted_at IS NULL",
                (source, subject_id)).fetchone()
            if live:
                # INSERT OR IGNORE: if it's already a source, nothing happens
                new_source = connection.execute(
                    "INSERT OR IGNORE INTO note_resources (note_id, resource_id, linked_at) VALUES (?, ?, ?)",
                    (note_id, source, now_for_saving())).rowcount == 1
        # S5: log the edit (at most once every 5 minutes per note), so the
        # session it happened in can show it later
        log_activity(connection, subject_id, "note_edit", note_id, gap_minutes=5)
        # Moving the note to another subtopic takes its meta-questions with it,
        # so they stay in the same folder as the note they belong to.
        if subtopic_id != note["subtopic_id"]:
            connection.execute(
                "UPDATE meta_questions SET subtopic_id = ? WHERE note_id = ?",
                (subtopic_id, note_id),
            )
        connection.commit()
    connection.close()

    # jsonify turns a Python dictionary into a JSON reply for the browser.
    # The page uses these to show "Saved 14:05" and the new "Last edited".
    return jsonify(
        saved=True,
        saved_at=uk_time(now_for_saving()),
        last_edited=uk_datetime(last_edited),
        # The note's sources, only if a new one was just added (so the
        # "📚 Taken from" line can update without reloading)
        sources=note_sources(subject_id, note_id) if new_source else None,
    )


# --- 📚 Taken from: a note's sources (LG4) ---------------------------------------

def note_sources(subject_id, note_id):
    """The resources a note was taken from (not in the Bin), oldest link
    first, each as {"id", "title", "icon", "url"}."""
    connection = get_connection()
    rows = connection.execute(
        # The usual resource question, joined to the links table
        RESOURCE_SELECT + "JOIN note_resources ON note_resources.resource_id = resources.id "
        "WHERE note_resources.note_id = ? AND resources.subject_id = ? AND resources.deleted_at IS NULL "
          "ORDER BY note_resources.linked_at, resources.id",
        (note_id, subject_id)).fetchall()
    connection.close()
    return [{"id": r["id"], "title": r["title"], "icon": resource_icon(r),
             "url": url_for("resource_page", subject_id=subject_id, resource_id=r["id"])} for r in rows]


# "+ Add a source" on a note: JSON {"resource_id": 4}.
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/sources", methods=["POST"])
def add_note_source(subject_id, note_id):
    """Link a resource to a note by hand. Replies with the note's sources."""
    get_subject(subject_id)
    get_note(subject_id, note_id)
    resource_id = (request.get_json(silent=True) or {}).get("resource_id")
    if not isinstance(resource_id, int):
        return jsonify(error="Choose a resource first."), 400
    resource = get_resource(subject_id, resource_id)   # 404 if not in this subject
    if resource["deleted_at"]:
        return jsonify(error="That resource is in the Bin."), 400
    connection = get_connection()
    connection.execute("INSERT OR IGNORE INTO note_resources (note_id, resource_id, linked_at) VALUES (?, ?, ?)",
                       (note_id, resource_id, now_for_saving()))
    connection.commit()
    connection.close()
    return jsonify(sources=note_sources(subject_id, note_id))


# The × next to a source: unlink it (the resource itself stays).
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/sources/<int:resource_id>/remove", methods=["POST"])
def remove_note_source(subject_id, note_id, resource_id):
    """Unlink a resource from a note. Replies with the note's sources."""
    get_subject(subject_id)
    get_note(subject_id, note_id)
    connection = get_connection()
    connection.execute("DELETE FROM note_resources WHERE note_id = ? AND resource_id = ?", (note_id, resource_id))
    connection.commit()
    connection.close()
    return jsonify(sources=note_sources(subject_id, note_id))


def resource_notes(subject_id, resource_id):
    """The notes (not in the Bin) taken from a resource, newest first."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT notes.id, notes.title, notes.last_edited_at, subtopics.name AS subtopic_name, "
        "       topics.name AS topic_name "
        "FROM note_resources JOIN notes ON note_resources.note_id = notes.id "
        "JOIN subtopics ON notes.subtopic_id = subtopics.id JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE note_resources.resource_id = ? AND topics.subject_id = ? AND notes.deleted_at IS NULL "
        "ORDER BY notes.last_edited_at DESC", (resource_id, subject_id)).fetchall()
    connection.close()
    return rows


# --- Images in notes ------------------------------------------------------

# note_editor.js sends an image here when you insert, paste or drag one in.
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/images", methods=["POST"])
def upload_note_image(subject_id, note_id):
    """Save an image for a note, and reply with the address to show it from."""
    get_subject(subject_id)
    get_note(subject_id, note_id)
    return save_uploaded_image()


def save_uploaded_image():
    """Check and save the image sent with this request, and reply (as JSON)
    with the address to show it from. Used for images in notes AND in error
    log entries, so both work exactly the same way."""
    # request.files holds files sent with the request. "image" is the name
    # editor_tools.js gives the file.
    image = request.files.get("image")
    if image is None or not image.filename:
        return jsonify(saved=False, error="No image was sent."), 400

    # The file's ending is the part of the name after the last dot, e.g. "png".
    # rsplit(".", 1) splits once, from the right; [-1] takes the last piece.
    ending = image.filename.rsplit(".", 1)[-1].lower()
    if ending not in NOTE_IMAGE_TYPES or not image.mimetype.startswith("image/"):
        return jsonify(saved=False, error="Please use a PNG, JPG, GIF or WebP image."), 400
    if file_size_of(image) > MAX_UPLOAD_MB * 1024 * 1024:
        return jsonify(saved=False, error=f"That file is too big (the limit is {MAX_UPLOAD_MB} MB)."), 413

    # Save it under a new random name (e.g. "3f9c...a1.png"), never the name
    # it came with. That way two images called "screenshot.png" can't
    # overwrite each other, and odd file names can't cause problems.
    stored_name = f"{uuid.uuid4().hex}.{ending}"
    folder = os.path.join(UPLOAD_FOLDER, "note-images")
    # exist_ok=True: create the folder if needed, and don't complain if it's there.
    os.makedirs(folder, exist_ok=True)
    image.save(os.path.join(folder, stored_name))

    return jsonify(saved=True, url=url_for("uploaded_file", filename=f"note-images/{stored_name}"))


# Shows an uploaded file, e.g. /uploads/note-images/3f9c...a1.png
# <path:filename> allows slashes in the name (for the sub-folder).
@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    """Send an uploaded file to the browser."""
    # send_from_directory only ever sends files from INSIDE the uploads
    # folder. A trick address like /uploads/../tracker.db is refused.
    return send_from_directory(UPLOAD_FOLDER, filename)


# --- Uploaded files as notes (Notes 3) -----------------------------------

def file_size_of(uploaded_file):
    """Return the size of an uploaded file in bytes, without reading it all.

    seek(0, 2) jumps to the END of the file; tell() says how far in we are
    (which is the size); seek(0) jumps back to the start so it can be saved.
    """
    uploaded_file.seek(0, 2)
    size = uploaded_file.tell()
    uploaded_file.seek(0)
    return size


# The "Upload file" button sends one or more files here, with the subtopic.
@app.route("/subjects/<int:subject_id>/notes/upload", methods=["POST"])
def upload_note_files(subject_id):
    """Save each uploaded file as a note in the chosen subtopic."""
    get_subject(subject_id)
    subtopic_id = request.form.get("subtopic_id", type=int) or 0
    get_subtopic(subject_id, subtopic_id)   # must be a real subtopic here

    # getlist gives ALL the files sent under the name "files".
    files = [f for f in request.files.getlist("files") if f and f.filename]
    folder = os.path.join(UPLOAD_FOLDER, "note-files")
    os.makedirs(folder, exist_ok=True)

    new_ids = []      # the ids of the notes we create
    skipped = 0       # how many files weren't allowed
    connection = get_connection()
    for uploaded in files:
        # os.path.basename removes any folder part a browser might send,
        # leaving just the name, e.g. "Cell biology.pdf".
        original_name = os.path.basename(uploaded.filename)
        ending = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
        size = file_size_of(uploaded)
        if ending not in NOTE_FILE_TYPES or size > MAX_NOTE_FILE_MB * 1024 * 1024:
            skipped += 1
            continue   # skip this file and carry on with the next

        # Saved under a random name (see upload_note_image for why).
        stored_name = f"note-files/{uuid.uuid4().hex}.{ending}"
        uploaded.save(os.path.join(UPLOAD_FOLDER, stored_name))

        # The note's title is the file name without its ending, e.g.
        # "Cell biology". rsplit(".", 1)[0] keeps everything before the last dot.
        title = original_name.rsplit(".", 1)[0][:200] or "Untitled file"
        now = now_for_saving()
        cursor = connection.execute(
            "INSERT INTO notes (subtopic_id, title, kind, file_name, stored_file, "
            "                   file_size, created_at, last_edited_at) "
            "VALUES (?, ?, 'file', ?, ?, ?, ?, ?)",
            (subtopic_id, title, original_name, stored_name, size, now, now),
        )
        new_ids.append(cursor.lastrowid)
    connection.commit()
    connection.close()

    # One file uploaded and nothing skipped: open it. Otherwise show the
    # subtopic's notes, with a message if any files were skipped.
    if len(new_ids) == 1 and skipped == 0:
        return redirect(url_for("note_page", subject_id=subject_id, note_id=new_ids[0]))
    return redirect(url_for("notes", subject_id=subject_id, subtopic=subtopic_id,
                            skipped=skipped or None))


# Sends an uploaded file note's file. Used by the PDF/image viewer on the
# file page, and by the Download button (which adds ?download=1).
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/file")
def note_file(subject_id, note_id):
    """Send the file of an uploaded file note."""
    get_subject(subject_id)
    note = get_note(subject_id, note_id)
    if note["kind"] != "file":
        abort(404)
    return send_from_directory(
        UPLOAD_FOLDER,
        note["stored_file"],
        # download_name: the name the file is saved as, i.e. its ORIGINAL name.
        download_name=note["file_name"],
        # as_attachment=True makes the browser download it instead of showing it.
        as_attachment=request.args.get("download") == "1",
    )


# --- The Bin -----------------------------------------------------------------
# Deleting something doesn't remove it straight away: its deleted_at is set,
# which puts it in the Bin. Each section has its own Bin page (Notes Bin,
# Error log Bin), and the OVERALL Bin shows everything deleted in a subject.
# They're all views of the same deleted items, so restoring or deleting from
# any of them does the same thing.

# The Bin pages, by the short name forms use for them (see back_to_bin).
BIN_PAGES = {"notes": "notes_bin", "errors": "error_bin", "quiz": "quiz_bin",
             "meta": "meta_bin", "resources": "resources_bin", "training": "training_bin",
             "sessions": "sessions_bin", "all": "bin_all"}


def bin_status(subject_id):
    """How full this subject's Bin is, and whether to show the reminder.

    Returns a dictionary like:
      {"notes": 3, "errors": 2, "quiz": 1, "meta": 1, "count": 7, "bytes": 180000000, "remind": False}
    "count" is everything in the Bin; the reminder is based on that total.
    """
    connection = get_connection()
    # COUNT(*) counts the notes; SUM(...) adds up their file sizes.
    # COALESCE(x, 0) means "x, or 0 if x is empty" (written notes have no size).
    notes_row = connection.execute(
        "SELECT COUNT(*) AS count, COALESCE(SUM(notes.file_size), 0) AS bytes "
        "FROM notes JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND notes.deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()
    errors_count = connection.execute(
        "SELECT COUNT(*) FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND error_entries.deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()[0]
    quiz_count = connection.execute(
        "SELECT COUNT(*) FROM quiz_cards "
        "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND quiz_cards.deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()[0]
    # Resources: how many, and the size of their files (they count towards
    # "the Bin is getting full", like uploaded notes).
    resources_row = connection.execute(
        "SELECT COUNT(*) AS count, COALESCE(SUM(file_size), 0) AS bytes FROM resources "
        "WHERE subject_id = ? AND deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()
    training_count = connection.execute(
        "SELECT COUNT(*) FROM question_sets WHERE subject_id = ? AND deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()[0]
    # Sessions AND your own tasks (both live in the Sessions area)
    sessions_count = connection.execute(
        "SELECT (SELECT COUNT(*) FROM study_sessions WHERE subject_id = ? AND deleted_at IS NOT NULL) "
        "     + (SELECT COUNT(*) FROM own_tasks WHERE subject_id = ? AND deleted_at IS NOT NULL)",
        (subject_id, subject_id),
    ).fetchone()[0]
    meta_count = connection.execute(
        "SELECT COUNT(*) FROM meta_questions "
        "JOIN subtopics ON meta_questions.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND meta_questions.deleted_at IS NOT NULL",
        (subject_id,),
    ).fetchone()[0]
    # When "Remind me later" was last pressed, it saved a time until which
    # the reminder stays hidden. Look it up (it may not exist).
    snoozed = connection.execute(
        "SELECT value FROM app_settings WHERE name = ?",
        (f"bin_reminder_snoozed_until:{subject_id}",),
    ).fetchone()
    connection.close()

    total = (notes_row["count"] + errors_count + quiz_count + meta_count + resources_row["count"]
             + training_count + sessions_count)
    total_bytes = notes_row["bytes"] + resources_row["bytes"]
    is_full = (total >= BIN_REMINDER_NOTES
               or total_bytes >= BIN_REMINDER_MB * 1024 * 1024)
    # Saved times are UTC text, which sorts in time order, so comparing the
    # text works: "is the snooze time still in the future?"
    is_snoozed = snoozed is not None and snoozed["value"] > now_for_saving()
    return {
        "notes": notes_row["count"],
        "errors": errors_count,
        "quiz": quiz_count,
        "meta": meta_count,
        "resources": resources_row["count"],
        "training": training_count,
        "sessions": sessions_count,
        "count": total,
        "bytes": total_bytes,
        "remind": is_full and not is_snoozed,
    }


# A "context processor" adds things to EVERY template. This one adds
# bin_total(subject_id), which base.html uses for the red badge on the
# Bin link in the header, on every page inside a subject.
@app.context_processor
def add_bin_total():
    return {"bin_total": lambda subject_id: bin_status(subject_id)["count"]}


# Pages shown INSIDE the Learning ground (in a frame on its notes side) have
# ?embed=1 at the end of their address. "embedded" tells every template, so
# base.html can leave out the header and menu (the Learning ground already
# has them) and pages can hide things that would leave the frame.
@app.context_processor
def add_embedded():
    return {"embedded": request.args.get("embed") == "1"}


def back_to_bin(subject_id, default):
    """After deleting or emptying, go back to whichever Bin page you were on.
    The forms send a hidden "back" value: "notes", "errors", "quiz", "meta",
    "resources", "training" or "all"."""
    page = BIN_PAGES.get(request.form.get("back"), BIN_PAGES[default])
    return redirect(url_for(page, subject_id=subject_id))


def binned_notes(subject_id):
    """The notes in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT notes.*, subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM notes JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND notes.deleted_at IS NOT NULL "
        "ORDER BY notes.deleted_at DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


def binned_entries(subject_id):
    """The error log entries in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT error_entries.*, subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM error_entries JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND error_entries.deleted_at IS NOT NULL "
        "ORDER BY error_entries.deleted_at DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


# --- Deleting for good (shared helpers) ---

def remove_upload(stored_name):
    """Delete one file from the uploads folder, if it's there.

    os.path.realpath works out the real, full path. Checking it starts with
    the uploads folder means a strange stored name can never delete a file
    anywhere else on your computer.
    """
    path = os.path.realpath(os.path.join(UPLOAD_FOLDER, stored_name))
    if path.startswith(os.path.realpath(UPLOAD_FOLDER) + os.sep) and os.path.isfile(path):
        os.remove(path)


def remove_unused_images(connection, content, note_id=0, entry_id=0, card_id=0, meta_id=0, question_id=0):
    """Delete the images inside some editor HTML, but only the ones that
    nothing else uses.

    note_id / entry_id / card_id / meta_id / question_id: the item being deleted, which doesn't
    count as "something else". (0 means "none": no real item has id 0.)
    """
    # re.findall finds every image address in the HTML, e.g.
    # "/uploads/note-images/3f9c...a1.png", and keeps the part in brackets:
    # "note-images/3f9c...a1.png". set(...) removes repeats.
    for image in set(re.findall(r"/uploads/(note-images/[0-9a-f]+\.\w+)", content or "")):
        pattern = f"%{image}%"   # LIKE '%x%' means "contains x"
        # Is it used by any OTHER note, error log entry, quiz card, meta-question,
        # or Training ground question's notes?
        # (Items in the Bin count too: they might be restored.)
        # UNION joins the answers to two questions into one.
        used_elsewhere = connection.execute(
            "SELECT 1 FROM notes WHERE id != ? AND content LIKE ? "
            "UNION SELECT 1 FROM error_entries WHERE id != ? "
            "  AND (question LIKE ? OR mark_scheme LIKE ? OR model_answer LIKE ? OR context LIKE ?) "
            "UNION SELECT 1 FROM quiz_cards WHERE id != ? AND (front LIKE ? OR back LIKE ?) "
            "UNION SELECT 1 FROM meta_questions WHERE id != ? AND (question LIKE ? OR answer LIKE ?) "
            "UNION SELECT 1 FROM set_questions WHERE id != ? AND (question_notes LIKE ? OR answer_notes LIKE ?)",
            (note_id, pattern, entry_id, pattern, pattern, pattern, pattern, card_id, pattern, pattern,
             meta_id, pattern, pattern, question_id, pattern, pattern),
        ).fetchone()
        if not used_elsewhere:
            remove_upload(image)


def delete_forever(connection, note):
    """Delete one note for good: its uploaded file, any images inside it that
    nothing else uses, and finally the note itself."""
    if note["stored_file"]:
        remove_upload(note["stored_file"])
    remove_unused_images(connection, note["content"], note_id=note["id"])
    connection.execute("DELETE FROM notes WHERE id = ?", (note["id"],))


def delete_entry_forever(connection, entry):
    """Delete one error log entry for good: any images in its three editors
    (and its 📌 Context) that nothing else uses, and then the entry itself."""
    for field in ("question", "mark_scheme", "model_answer", "context"):
        remove_unused_images(connection, entry[field], entry_id=entry["id"])
    connection.execute("DELETE FROM error_entries WHERE id = ?", (entry["id"],))


# --- The Notes Bin ---

@app.route("/subjects/<int:subject_id>/notes/bin")
def notes_bin(subject_id):
    """Show the notes in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("bin.html", subject=subject, notes=binned_notes(subject_id),
                           bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/delete", methods=["POST"])
def delete_note(subject_id, note_id):
    """Move a note to the Bin (it can be restored from there)."""
    get_subject(subject_id)
    note = get_note(subject_id, note_id)
    connection = get_connection()
    connection.execute(
        "UPDATE notes SET deleted_at = ? WHERE id = ?", (now_for_saving(), note_id)
    )
    connection.commit()
    connection.close()
    # Back to the folder it was in, with an "Undo" message at the top.
    return redirect(url_for("notes", subject_id=subject_id,
                            subtopic=note["subtopic_id"], binned=note_id))


@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/restore", methods=["POST"])
def restore_note(subject_id, note_id):
    """Take a note out of the Bin, back into its folder, then open it."""
    get_subject(subject_id)
    get_note(subject_id, note_id)
    connection = get_connection()
    # Setting deleted_at back to NULL (empty) is all it takes.
    connection.execute("UPDATE notes SET deleted_at = NULL WHERE id = ?", (note_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("note_page", subject_id=subject_id, note_id=note_id))


@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/delete-forever", methods=["POST"])
def delete_note_forever(subject_id, note_id):
    """Delete one note from the Bin for good."""
    get_subject(subject_id)
    note = get_note(subject_id, note_id)
    # Only notes already in the Bin can be deleted for good.
    if not note["deleted_at"]:
        abort(400)
    connection = get_connection()
    delete_forever(connection, note)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "notes")


@app.route("/subjects/<int:subject_id>/notes/bin/empty", methods=["POST"])
def empty_bin(subject_id):
    """Delete every NOTE in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for note in binned_notes(subject_id):
        delete_forever(connection, note)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "notes")


# --- The Error log Bin ---

@app.route("/subjects/<int:subject_id>/errors/bin")
def error_bin(subject_id):
    """Show the error log entries in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("error_bin.html", subject=subject,
                           entries=binned_entries(subject_id), bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/delete", methods=["POST"])
def delete_entry(subject_id, entry_id):
    """Move an error log entry to the Bin."""
    get_subject(subject_id)
    get_entry(subject_id, entry_id)
    connection = get_connection()
    connection.execute(
        "UPDATE error_entries SET deleted_at = ? WHERE id = ?", (now_for_saving(), entry_id)
    )
    connection.commit()
    connection.close()
    # Back to the Error log, with an "Undo" message at the top.
    return redirect(url_for("error_log", subject_id=subject_id, binned=entry_id))


@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/restore", methods=["POST"])
def restore_entry(subject_id, entry_id):
    """Take an error log entry out of the Bin, then open it."""
    get_subject(subject_id)
    get_entry(subject_id, entry_id)
    connection = get_connection()
    connection.execute("UPDATE error_entries SET deleted_at = NULL WHERE id = ?", (entry_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("error_entry", subject_id=subject_id, entry_id=entry_id))


@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/delete-forever", methods=["POST"])
def delete_entry_for_good(subject_id, entry_id):
    """Delete one error log entry from the Bin for good."""
    get_subject(subject_id)
    entry = get_entry(subject_id, entry_id)
    if not entry["deleted_at"]:
        abort(400)
    connection = get_connection()
    delete_entry_forever(connection, entry)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "errors")


@app.route("/subjects/<int:subject_id>/errors/bin/empty", methods=["POST"])
def empty_error_bin(subject_id):
    """Delete every ERROR LOG ENTRY in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for entry in binned_entries(subject_id):
        delete_entry_forever(connection, entry)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "errors")


# --- The overall Bin: everything deleted in the subject ---

@app.route("/subjects/<int:subject_id>/bin")
def bin_all(subject_id):
    """Show everything in this subject's Bin, newest first, labelled by section.
    ?section=notes, errors, quiz, meta, resources, training or sessions shows just one section."""
    subject = get_subject(subject_id)
    section = request.args.get("section", "")

    # Turn notes and entries into the same shape, so one list can show both.
    items = []
    if section in ("", "notes"):
        for note in binned_notes(subject_id):
            items.append({
                "section": "notes",
                "title": note["title"],
                "icon": file_type(note["file_name"])[1] if note["kind"] == "file" else "📝",
                "where": f"{note['topic_name']} › {note['subtopic_name']}",
                "deleted_at": note["deleted_at"],
                "size": note["file_size"],
                "restore_url": url_for("restore_note", subject_id=subject_id, note_id=note["id"]),
                "delete_url": url_for("delete_note_forever", subject_id=subject_id, note_id=note["id"]),
            })
    if section in ("", "errors"):
        for entry in binned_entries(subject_id):
            items.append({
                "section": "errors",
                "title": plain_text(entry["question"])[:120] or "(No question written)",
                "icon": "❌",
                "where": f"{entry['topic_name']} › {entry['subtopic_name']}",
                "deleted_at": entry["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_entry", subject_id=subject_id, entry_id=entry["id"]),
                "delete_url": url_for("delete_entry_for_good", subject_id=subject_id, entry_id=entry["id"]),
            })
    if section in ("", "quiz"):
        for card in binned_quiz_cards(subject_id):
            items.append({
                "section": "quiz",
                "title": plain_text(card["front"])[:120] or "(Empty card)",
                "icon": "🃏",
                "where": f"{card['topic_name']} › {card['subtopic_name']}",
                "deleted_at": card["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_quiz_card", subject_id=subject_id, card_id=card["id"]),
                "delete_url": url_for("delete_quiz_card_for_good", subject_id=subject_id, card_id=card["id"]),
            })
    if section in ("", "meta"):
        for meta in binned_meta(subject_id):
            items.append({
                "section": "meta",
                "title": plain_text(meta["question"])[:120] or "(No question written)",
                "icon": "❓",
                "where": f"{meta['topic_name']} › {meta['subtopic_name']}",
                "deleted_at": meta["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_meta", subject_id=subject_id, meta_id=meta["id"]),
                "delete_url": url_for("delete_meta_for_good", subject_id=subject_id, meta_id=meta["id"]),
            })
    if section in ("", "resources"):
        for resource in resource_rows(subject_id, deleted=True):
            items.append({
                "section": "resources",
                "title": resource["title"],
                "icon": resource_icon(resource),
                "where": resource_where(resource),
                "deleted_at": resource["deleted_at"],
                "size": resource["file_size"],
                "restore_url": url_for("restore_resource", subject_id=subject_id, resource_id=resource["id"]),
                "delete_url": url_for("delete_resource_for_good", subject_id=subject_id, resource_id=resource["id"]),
            })
    if section in ("", "training"):
        for qset in binned_sets(subject_id):
            items.append({
                "section": "training",
                "title": qset["title"],
                "icon": "🎯",
                "where": f"{qset['topic_name']} › {qset['subtopic_name']}",
                "deleted_at": qset["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_question_set", subject_id=subject_id, set_id=qset["id"]),
                "delete_url": url_for("delete_question_set_for_good", subject_id=subject_id, set_id=qset["id"]),
            })
    if section in ("", "sessions"):
        for session in binned_sessions(subject_id):
            items.append({
                "section": "sessions",
                "title": session["title"],
                "icon": "⏱",
                "where": f"Planned for {uk_datetime(session['planned_start'])}" if session["planned_start"] else "",
                "deleted_at": session["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_session", subject_id=subject_id, session_id=session["id"]),
                "delete_url": url_for("delete_session_for_good", subject_id=subject_id, session_id=session["id"]),
            })
        for task in binned_own_tasks(subject_id):
            items.append({
                "section": "sessions",
                "title": task["name"],
                "icon": "📋",
                "where": f"{own_task_where(task)} · due {uk_date(task['due_date'])}",
                "deleted_at": task["deleted_at"],
                "size": None,
                "restore_url": url_for("restore_own_task", subject_id=subject_id, task_id=task["id"]),
                "delete_url": url_for("delete_own_task_for_good", subject_id=subject_id, task_id=task["id"]),
            })
    # Newest deletions first, across all sections. key= says what to sort
    # by; reverse=True means biggest (latest) first.
    items.sort(key=lambda item: item["deleted_at"], reverse=True)

    return render_template("bin_all.html", subject=subject, items=items,
                           section=section, bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/bin/empty", methods=["POST"])
def empty_all_bins(subject_id):
    """Delete EVERYTHING in this subject's Bin for good (all sections)."""
    get_subject(subject_id)
    connection = get_connection()
    for note in binned_notes(subject_id):
        delete_forever(connection, note)
    for entry in binned_entries(subject_id):
        delete_entry_forever(connection, entry)
    for card in binned_quiz_cards(subject_id):
        delete_quiz_card_forever(connection, card)
    for meta in binned_meta(subject_id):
        delete_meta_forever(connection, meta)
    for resource in resource_rows(subject_id, deleted=True):
        delete_resource_forever(connection, resource)
    for qset in binned_sets(subject_id):
        delete_set_forever(connection, qset)
    # Sessions (their tasks go with them), and your own tasks
    connection.execute("DELETE FROM study_sessions WHERE subject_id = ? AND deleted_at IS NOT NULL", (subject_id,))
    connection.execute("DELETE FROM own_tasks WHERE subject_id = ? AND deleted_at IS NOT NULL", (subject_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("bin_all", subject_id=subject_id))


@app.route("/subjects/<int:subject_id>/bin/remind-later", methods=["POST"])
def snooze_bin_reminder(subject_id):
    """Hide the "Bin is getting full" reminder for a few days."""
    get_subject(subject_id)
    until = datetime.now(timezone.utc) + timedelta(days=BIN_REMINDER_SNOOZE_DAYS)
    connection = get_connection()
    # INSERT OR REPLACE: add the setting, or overwrite it if it's already there.
    connection.execute(
        "INSERT OR REPLACE INTO app_settings (name, value) VALUES (?, ?)",
        (f"bin_reminder_snoozed_until:{subject_id}", until.isoformat(timespec="seconds")),
    )
    connection.commit()
    connection.close()
    # Back to the page you pressed it on (request.referrer), or Notes.
    # Only if that page is part of THIS app (it starts with our own address,
    # request.host_url), so a link from another website can't redirect you
    # somewhere else.
    back = request.referrer or ""
    if not back.startswith(request.host_url):
        back = url_for("notes", subject_id=subject_id)
    return redirect(back)


@app.route("/subjects/<int:subject_id>/subtopics/<int:subtopic_id>/notes")
def notes_combined(subject_id, subtopic_id):
    """Show all of a subtopic's notes together, as one long page."""
    subject = get_subject(subject_id)
    subtopic = get_subtopic(subject_id, subtopic_id)

    connection = get_connection()
    # Oldest first, so the page reads in the order you wrote the notes.
    subtopic_notes = connection.execute(
        "SELECT * FROM notes WHERE subtopic_id = ? AND deleted_at IS NULL "
        "ORDER BY created_at",
        (subtopic_id,),
    ).fetchall()
    connection.close()

    return render_template(
        "notes_combined.html",
        subject=subject,
        subtopic=subtopic,
        notes=subtopic_notes,
    )


# --- Error log ---------------------------------------------------------------
# Exam and practice questions you got wrong. Each entry is in a subtopic
# (like notes) and has: category, error type, source, marks, the question,
# the mark scheme answer, your model answer, why you got it wrong, and a
# trigger. Retesting (with FSRS) comes in Error log 3.

# The two categories, and how to show them.
ERROR_CATEGORIES = {"exam": "Exam question", "practice": "Practice question"}


def get_entry(subject_id, entry_id):
    """Find an error log entry (plus its subtopic, topic and error type
    names), but only if it's in this subject. Otherwise "404 Not Found".

    LEFT JOIN for the error type, because an entry might not have one.
    """
    connection = get_connection()
    entry = connection.execute(
        "SELECT error_entries.*, subtopics.name AS subtopic_name, "
        "       topics.id AS topic_id, topics.name AS topic_name, "
        "       error_types.name AS type_name "
        "FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "LEFT JOIN error_types ON error_entries.error_type_id = error_types.id "
        "WHERE error_entries.id = ? AND topics.subject_id = ?",
        (entry_id, subject_id),
    ).fetchone()
    connection.close()
    if entry is None:
        abort(404)
    return entry


def plain_text(content):
    """Turn editor HTML into plain text, e.g. "<p>Explain <b>why</b></p>"
    becomes "Explain why". Used for previews in lists.

    re.sub(r"<[^>]+>", " ", ...) swaps every tag (anything between < and >)
    for a space. html.unescape turns codes like &amp; back into &.
    " ".join(text.split()) squashes runs of spaces into single spaces.
    """
    text = html.unescape(re.sub(r"<[^>]+>", " ", content or ""))
    return " ".join(text.split())


def has_content(content):
    """True if an editor field has something in it: text, an image or a formula."""
    return bool(plain_text(content)) or "<img" in (content or "") or "data-latex" in (content or "")


def missing_parts(entry):
    """The required parts an entry still needs, e.g. ["model answer", "trigger"].
    An empty list means the entry is complete (and can be retested later)."""
    missing = []
    if not has_content(entry["question"]):
        missing.append("question")
    if not has_content(entry["mark_scheme"]):
        missing.append("mark scheme answer")
    if not has_content(entry["model_answer"]):
        missing.append("model answer")
    if not entry["trigger_note"].strip():
        missing.append("trigger")
    return missing


def schedule_if_ready(connection, entry):
    """If an entry is complete but hasn't been scheduled yet, schedule it:
    give it a new FSRS card, first due tomorrow. (Incomplete entries are
    never scheduled, so you never retest a half-finished entry.)"""
    if entry["fsrs_card"] or missing_parts(entry):
        return
    card_json, due_at = scheduling.new_card()
    connection.execute(
        "UPDATE error_entries SET fsrs_card = ?, due_at = ? WHERE id = ?",
        (card_json, due_at, entry["id"]),
    )


def schedule_ready_entries(subject_id):
    """Schedule every complete-but-unscheduled entry in this subject.
    (Catches entries completed before retesting existed.)"""
    connection = get_connection()
    unscheduled = connection.execute(
        "SELECT error_entries.* FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND error_entries.fsrs_card IS NULL "
        "  AND error_entries.deleted_at IS NULL",
        (subject_id,),
    ).fetchall()
    for entry in unscheduled:
        schedule_if_ready(connection, entry)
    connection.commit()
    connection.close()


def review_results(entry_ids):
    """Every retest result for these entries, oldest first, as a dictionary:
    { entry id: [True, False, True, ...] }  (True = correct)."""
    if not entry_ids:
        return {}
    connection = get_connection()
    # One "?" for each id, e.g. "?, ?, ?" for three entries.
    placeholders = ", ".join("?" for _ in entry_ids)
    rows = connection.execute(
        f"SELECT entry_id, correct FROM error_reviews WHERE entry_id IN ({placeholders}) "
        "ORDER BY reviewed_at, id",
        list(entry_ids),
    ).fetchall()
    connection.close()
    results = {entry_id: [] for entry_id in entry_ids}
    for row in rows:
        results[row["entry_id"]].append(bool(row["correct"]))
    return results


def entry_status(entry, results):
    """Work out an entry's retest status. Returns a dictionary:
      key     - "incomplete", "due", "learning" or "secured"
      due     - True if it's due today or earlier
      secured - True if it counts as Secured (it can be secured AND due)
      overdue - True if it was due BEFORE today
    results: this entry's retest results, oldest first (True = correct).
    """
    if missing_parts(entry) or not entry["due_at"]:
        return {"key": "incomplete", "due": False, "secured": False, "overdue": False}
    due = scheduling.is_due(entry["due_at"])
    secured = bool(entry["last_reviewed_at"]) and scheduling.is_secured(
        results, entry["due_at"], entry["last_reviewed_at"])
    overdue = due and uk_date(entry["due_at"]) != uk_date(now_for_saving())
    # Due comes first: a secured question that's due still needs retesting.
    key = "due" if due else ("secured" if secured else "learning")
    return {"key": key, "due": due, "secured": secured, "overdue": overdue}


def all_error_types():
    """Every error type, in alphabetical order, with how many entries use it."""
    connection = get_connection()
    types = connection.execute(
        "SELECT error_types.*, COUNT(error_entries.id) AS uses "
        "FROM error_types "
        "LEFT JOIN error_entries ON error_entries.error_type_id = error_types.id "
        "     AND error_entries.deleted_at IS NULL "
        "GROUP BY error_types.id ORDER BY error_types.name"
    ).fetchall()
    connection.close()
    return types


# Make these usable in templates, e.g. {{ entry["question"] | plain_text }}
app.add_template_filter(plain_text)
app.add_template_global(missing_parts)


# The Error log tab. Filters come from the query string, e.g.
#   ?folder=topic-3   or   ?folder=subtopic-7   (which topic/subtopic)
#   ?type=2           (error type 2)   or   ?type=none   (no type)
#   ?category=exam    (exam or practice)
# The GET form at the top of the page builds these for you.
@app.route("/subjects/<int:subject_id>/errors")
def error_log(subject_id):
    """Show the error log entries, with filters."""
    subject = get_subject(subject_id)

    sql = (
        "SELECT error_entries.*, subtopics.name AS subtopic_name, topics.name AS topic_name, "
        "       error_types.name AS type_name "
        "FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "LEFT JOIN error_types ON error_entries.error_type_id = error_types.id "
        "WHERE topics.subject_id = ? AND error_entries.deleted_at IS NULL "
    )
    values = [subject_id]

    # The folder filter: "topic-3" or "subtopic-7". partition("-") splits at
    # the first dash: "topic-3" becomes "topic", "-", "3". The _ means
    # "we don't need this part" (the dash itself).
    folder = request.args.get("folder", "")
    kind, _, number = folder.partition("-")
    if kind == "topic" and number.isdigit():
        sql += "AND topics.id = ? "
        values.append(int(number))
    elif kind == "subtopic" and number.isdigit():
        sql += "AND subtopics.id = ? "
        values.append(int(number))

    # The error type filter.
    type_filter = request.args.get("type", "")
    if type_filter == "none":
        sql += "AND error_entries.error_type_id IS NULL "
    elif type_filter.isdigit():
        sql += "AND error_entries.error_type_id = ? "
        values.append(int(type_filter))

    # The category filter (only the two real categories are accepted).
    category = request.args.get("category", "")
    if category in ERROR_CATEGORIES:
        sql += "AND error_entries.category = ? "
        values.append(category)

    # Make sure every complete entry has been scheduled first.
    schedule_ready_entries(subject_id)

    # Newest first. If two were logged in the same second, the one created
    # later (higher id) comes first.
    sql += "ORDER BY error_entries.created_at DESC, error_entries.id DESC"

    connection = get_connection()
    rows = connection.execute(sql, values).fetchall()

    # Add each entry's status. dict(row) turns a database row into a normal
    # dictionary, so we can add "status" to it.
    results = review_results([row["id"] for row in rows])
    entries = []
    for row in rows:
        entry = dict(row)
        entry["status"] = entry_status(entry, results[row["id"]])
        entries.append(entry)

    # The status filter: ?status=due / learning / secured / incomplete.
    status_filter = request.args.get("status", "")
    if status_filter in ("due", "learning", "secured", "incomplete"):
        entries = [e for e in entries if e["status"]["key"] == status_filter
                   or (status_filter == "secured" and e["status"]["secured"])]

    # How many are due in the WHOLE subject (for the Start review button).
    due_count = len(due_entries(subject_id))

    # ?binned=5 means entry 5 was just moved to the Bin: offer "Undo".
    binned_entry = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        binned_entry = connection.execute(
            "SELECT error_entries.id, error_entries.question FROM error_entries "
            "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE error_entries.id = ? AND topics.subject_id = ? "
            "  AND error_entries.deleted_at IS NOT NULL",
            (binned_id, subject_id),
        ).fetchone()
    connection.close()

    return render_template(
        "error_log.html",
        binned_entry=binned_entry,
        bin=bin_status(subject_id),
        subject=subject,
        entries=entries,
        tree=get_folder_tree(subject_id),
        error_types=all_error_types(),
        categories=ERROR_CATEGORIES,
        # The current filters, so the dropdowns show what's chosen.
        filters={"folder": folder, "type": type_filter, "category": category,
                 "status": status_filter},
        due_count=due_count,
    )


# "+ Log a mistake": create an empty entry in the chosen subtopic, then open it.
@app.route("/subjects/<int:subject_id>/errors/new", methods=["POST"])
def new_error_entry(subject_id):
    """Create an empty error log entry and open it."""
    get_subject(subject_id)
    subtopic_id = request.form.get("subtopic_id", type=int) or 0
    get_subtopic(subject_id, subtopic_id)   # must be a real subtopic here

    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO error_entries (subtopic_id, created_at, last_edited_at) VALUES (?, ?, ?)",
        (subtopic_id, now, now),
    )
    connection.commit()
    entry_id = cursor.lastrowid
    connection.close()
    return redirect(url_for("error_entry", subject_id=subject_id, entry_id=entry_id))


@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>")
def error_entry(subject_id, entry_id):
    """Open an error log entry (everything on the page autosaves)."""
    subject = get_subject(subject_id)
    entry = get_entry(subject_id, entry_id)
    # An entry in the Bin can't be opened; show the Error log Bin instead.
    if entry["deleted_at"]:
        return redirect(url_for("error_bin", subject_id=subject_id))

    # Its retest history, newest first, and its current status.
    connection = get_connection()
    history = connection.execute(
        "SELECT * FROM error_reviews WHERE entry_id = ? ORDER BY reviewed_at DESC, id DESC",
        (entry_id,),
    ).fetchall()
    connection.close()
    # [::-1] reverses the list: entry_status wants the OLDEST first.
    status = entry_status(entry, [bool(h["correct"]) for h in history][::-1])

    return render_template(
        "error_entry.html",
        status=status,
        history=history,
        gap_text=scheduling.gap_text,
        subject=subject,
        entry=entry,
        tree=get_folder_tree(subject_id),
        error_types=all_error_types(),
        categories=ERROR_CATEGORIES,
    )


# The autosave address for entries. error_entry.js sends the fields here
# as JSON (only the ones that exist on the page), like notes do.
@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/save", methods=["POST"])
def save_error_entry(subject_id, entry_id):
    """Save an error log entry's fields. Replies with JSON."""
    get_subject(subject_id)
    entry = get_entry(subject_id, entry_id)
    data = request.get_json(silent=True) or {}

    # Start from what's saved now, then update each field that was sent.
    new = dict(entry)

    # Text fields: anything sent is turned into text. [:N] limits the length.
    for field, limit in [("question", 2_000_000), ("mark_scheme", 2_000_000),
                         ("model_answer", 2_000_000), ("why_wrong", 20_000),
                         ("trigger_note", 1_000), ("source", 200)]:
        if field in data:
            new[field] = str(data[field])[:limit]

    # Category: only "exam" or "practice".
    if "category" in data:
        if data["category"] not in ERROR_CATEGORIES:
            return jsonify(saved=False, error="Unknown category."), 400
        new["category"] = data["category"]

    # Error type: a real error type's id, or None (no type).
    if "error_type_id" in data:
        type_id = data["error_type_id"]
        if type_id is not None:
            connection = get_connection()
            exists = connection.execute("SELECT 1 FROM error_types WHERE id = ?", (type_id,)).fetchone()
            connection.close()
            if not isinstance(type_id, int) or not exists:
                return jsonify(saved=False, error="Unknown error type."), 400
        new["error_type_id"] = type_id

    # Marks: whole numbers from 0 upwards, or None (left empty).
    for field in ("marks_scored", "marks_available"):
        if field in data:
            value = data[field]
            if value is not None and (not isinstance(value, int) or value < 0 or value > 1000):
                return jsonify(saved=False, error="Marks must be whole numbers."), 400
            new[field] = value

    # Folder (subtopic): must be a real subtopic in this subject.
    if "subtopic_id" in data:
        subtopic_id = data["subtopic_id"]
        connection = get_connection()
        valid = isinstance(subtopic_id, int) and connection.execute(
            "SELECT 1 FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE subtopics.id = ? AND topics.subject_id = ?",
            (subtopic_id, subject_id),
        ).fetchone()
        connection.close()
        if not valid:
            return jsonify(saved=False, error="Unknown folder."), 400
        new["subtopic_id"] = subtopic_id

    # The columns we save. Only update "last edited" if something changed.
    columns = ["subtopic_id", "category", "error_type_id", "source", "marks_scored",
               "marks_available", "question", "mark_scheme", "model_answer",
               "why_wrong", "trigger_note"]
    changed = any(new[c] != entry[c] for c in columns)
    last_edited = entry["last_edited_at"]
    if changed:
        last_edited = now_for_saving()
        connection = get_connection()
        # Builds "subtopic_id = ?, category = ?, ..." from the list above.
        # The column names come from our own list, never from the user.
        assignments = ", ".join(f"{c} = ?" for c in columns)
        connection.execute(
            f"UPDATE error_entries SET {assignments}, last_edited_at = ? WHERE id = ?",
            [new[c] for c in columns] + [last_edited, entry_id],
        )
        connection.commit()
        connection.close()

    # If it's now complete, schedule its first retest (only the first time),
    # and note WHEN it became complete (for the Past work day view).
    connection = get_connection()
    schedule_if_ready(connection, get_entry(subject_id, entry_id))
    record_completion(connection, "error_entries", get_entry(subject_id, entry_id))
    connection.commit()
    connection.close()
    due_at = get_entry(subject_id, entry_id)["due_at"]

    return jsonify(
        saved=True,
        saved_at=uk_time(now_for_saving()),
        last_edited=uk_datetime(last_edited),
        # What's still missing, so the page can update its checklist.
        missing=missing_parts(new),
        # When it's first/next due, e.g. "25/11/2026" (or "" if not scheduled).
        next_review=uk_date(due_at),
    )


# Images in an entry's editors (question, mark scheme, model answer).
@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/images", methods=["POST"])
def upload_entry_image(subject_id, entry_id):
    """Save an image for an error log entry (the same way as for notes)."""
    get_subject(subject_id)
    get_entry(subject_id, entry_id)
    return save_uploaded_image()


# --- Retesting (Error log 3) -------------------------------------------------

def due_entries(subject_id):
    """Every entry in this subject that's due for a retest today or earlier,
    most overdue first. Only complete, scheduled entries outside the Bin."""
    schedule_ready_entries(subject_id)
    connection = get_connection()
    rows = connection.execute(
        "SELECT error_entries.*, subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND error_entries.deleted_at IS NULL "
        "  AND error_entries.due_at IS NOT NULL "
        "ORDER BY error_entries.due_at, error_entries.id",
        (subject_id,),
    ).fetchall()
    connection.close()
    # due_at is saved in UTC; is_due compares the UK DATE with today.
    return [row for row in rows if scheduling.is_due(row["due_at"]) and not missing_parts(row)]


# The review screen. It shows the due questions one at a time; the work of
# showing, revealing and moving on is done by static/js/error_review.js.
#   ?entry=5  retests just entry 5 (the "Retest now" button on an entry)
@app.route("/subjects/<int:subject_id>/errors/review")
def error_review(subject_id):
    """Start a review of everything due (or one entry)."""
    subject = get_subject(subject_id)
    queue = due_entries(subject_id)
    only = request.args.get("entry", type=int)
    if only:
        queue = [entry for entry in queue if entry["id"] == only]

    # Everything the page needs for each question, ready to turn into JSON.
    questions = []
    for entry in queue:
        gaps = scheduling.preview_gaps(entry["fsrs_card"])
        questions.append({
            "id": entry["id"],
            "question": entry["question"],
            # 📌 Context (TG6b): shown above the question, if there is one
            "context": entry["context"] or "",
            "mark_scheme": entry["mark_scheme"],
            "model_answer": entry["model_answer"],
            "why_wrong": entry["why_wrong"],
            "trigger": entry["trigger_note"],
            "where": f"{entry['topic_name']} › {entry['subtopic_name']}",
            "source": entry["source"],
            "marks_available": entry["marks_available"],
            # What each button will say, e.g. "3 days"
            "if_correct": scheduling.gap_text(gaps["correct"]),
            "if_incorrect": scheduling.gap_text(gaps["incorrect"]),
            "review_url": url_for("record_review", subject_id=subject_id, entry_id=entry["id"]),
            "entry_url": url_for("error_entry", subject_id=subject_id, entry_id=entry["id"]),
        })
    return render_template("error_review.html", subject=subject, questions=questions)


# The Correct / Incorrect buttons send the answer here (as JSON).
@app.route("/subjects/<int:subject_id>/errors/<int:entry_id>/review", methods=["POST"])
def record_review(subject_id, entry_id):
    """Save one retest: update the FSRS card and add it to the history."""
    get_subject(subject_id)
    entry = get_entry(subject_id, entry_id)
    data = request.get_json(silent=True) or {}
    correct = data.get("correct")
    # It must be a real true/false answer, and the entry must be scheduled
    # (complete) and not in the Bin.
    if not isinstance(correct, bool):
        return jsonify(saved=False, error="Missing answer."), 400
    if entry["deleted_at"] or not entry["fsrs_card"] or missing_parts(entry):
        return jsonify(saved=False, error="This entry isn't ready for retesting."), 400

    now = datetime.now(timezone.utc)
    card_json, due_at, gap_days = scheduling.review(entry["fsrs_card"], correct, now)
    reviewed_at = now.isoformat(timespec="seconds")

    connection = get_connection()
    connection.execute(
        "UPDATE error_entries SET fsrs_card = ?, due_at = ?, last_reviewed_at = ? WHERE id = ?",
        (card_json, due_at, reviewed_at, entry_id),
    )
    # int(correct) turns True/False into 1/0 for the database.
    connection.execute(
        "INSERT INTO error_reviews (entry_id, correct, reviewed_at, gap_days) VALUES (?, ?, ?, ?)",
        (entry_id, int(correct), reviewed_at, gap_days),
    )
    connection.commit()
    connection.close()

    # Is it now Secured? (Used for a "Secured!" message on the review screen.)
    updated = dict(get_entry(subject_id, entry_id))
    status = entry_status(updated, review_results([entry_id])[entry_id])
    return jsonify(saved=True, next_review=uk_date(due_at),
                   gap=scheduling.gap_text(gap_days), secured=status["secured"])


# --- Error log progress -------------------------------------------------------
# Numbers and charts for the Error log's Progress page, worked out from your
# entries and their retest history (error_reviews). Uses the same time
# ranges and UK-date helper as the Quiz progress page (PROGRESS_RANGES, uk_day).

def error_progress_data(subject_id, range_key):
    """Everything the Error log Progress page shows, for one time range."""
    today = today_uk()

    # Every entry in this subject (not in the Bin), with its error type.
    connection = get_connection()
    entries = connection.execute(
        "SELECT error_entries.*, subtopics.name AS subtopic_name, topics.name AS topic_name, "
        "       error_types.name AS type_name "
        "FROM error_entries "
        "JOIN subtopics ON error_entries.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "LEFT JOIN error_types ON error_entries.error_type_id = error_types.id "
        "WHERE topics.subject_id = ? AND error_entries.deleted_at IS NULL",
        (subject_id,),
    ).fetchall()
    connection.close()
    entry_ids = [e["id"] for e in entries]
    place = {e["id"]: (e["topic_name"], e["subtopic_name"]) for e in entries}

    # Every retest of those entries, oldest first.
    reviews = []
    if entry_ids:
        connection = get_connection()
        reviews = connection.execute(
            f"SELECT * FROM error_reviews WHERE entry_id IN ({', '.join('?' for _ in entry_ids)}) "
            "ORDER BY reviewed_at, id",
            entry_ids,
        ).fetchall()
        connection.close()

    # --- The time range (the same idea as the Quiz progress page) ---
    days = PROGRESS_RANGES.get(range_key, 30)
    if days is None:
        # "All time": from the first logged entry or retest.
        starts = [uk_day(e["created_at"]) for e in entries] + [uk_day(r["reviewed_at"]) for r in reviews]
        first_day = min(starts) if starts else today
    else:
        first_day = today - timedelta(days=days - 1)
    day_list = [first_day + timedelta(days=n) for n in range((today - first_day).days + 1)]
    in_range = lambda day: first_day <= day <= today

    # --- Each entry's status (Incomplete / Due / Learning / Secured) ---
    results = review_results(entry_ids)
    statuses = {e["id"]: entry_status(e, results[e["id"]]) for e in entries}
    status_counts = {"incomplete": 0, "due": 0, "learning": 0, "secured": 0}
    for status in statuses.values():
        status_counts[status["key"]] += 1
    secured = sum(1 for s in statuses.values() if s["secured"])
    complete = sum(1 for s in statuses.values() if s["key"] != "incomplete")

    # --- Retests per day, and accuracy in the range ---
    # Every retest counts (error log questions never come back within
    # minutes, so there are no short-term repeats to leave out).
    per_day = {day: [0, 0] for day in day_list}   # day -> [correct, incorrect]
    for r in reviews:
        day = uk_day(r["reviewed_at"])
        if day in per_day:
            per_day[day][0 if r["correct"] else 1] += 1
    in_range_reviews = [r for r in reviews if in_range(uk_day(r["reviewed_at"]))]
    right = sum(r["correct"] for r in in_range_reviews)
    accuracy = round(100 * right / len(in_range_reviews)) if in_range_reviews else None

    # --- Mistakes by error type (entries LOGGED in the range) ---
    logged = [e for e in entries if in_range(uk_day(e["created_at"]))]
    type_counts = {}
    for e in logged:
        name = e["type_name"] or "No error type"
        type_counts[name] = type_counts.get(name, 0) + 1
    # Most common first. key=... says what to sort by; reverse = biggest first.
    type_order = sorted(type_counts, key=lambda name: type_counts[name], reverse=True)

    # --- By topic and subtopic ---
    by_topic = {}
    def new_row():
        return {"entries": 0, "secured": 0, "right": 0, "counted": 0, "types": {}}
    for e in entries:
        topic, subtopic = place[e["id"]]
        row = by_topic.setdefault(topic, dict(new_row(), subtopics={}))
        sub = row["subtopics"].setdefault(subtopic, new_row())
        for target in (row, sub):
            target["entries"] += 1
            target["secured"] += int(statuses[e["id"]]["secured"])
            if e["type_name"]:
                target["types"][e["type_name"]] = target["types"].get(e["type_name"], 0) + 1
    for r in in_range_reviews:
        topic, subtopic = place[r["entry_id"]]
        for target in (by_topic[topic], by_topic[topic]["subtopics"][subtopic]):
            target["right"] += r["correct"]
            target["counted"] += 1
    # Each row's most common error type (or nothing if none are tagged).
    for row in by_topic.values():
        for target in [row] + list(row["subtopics"].values()):
            types = target["types"]
            target["top_type"] = max(types, key=types.get) if types else None

    return {
        "tiles": {
            "due": status_counts["due"],
            "secured": secured,
            "complete": complete,
            "accuracy": accuracy,
            "accuracy_count": len(in_range_reviews),
            "to_finish": status_counts["incomplete"],
            "logged": len(logged),
        },
        "charts": {
            "days": [d.strftime("%d/%m") for d in day_list],
            "correct": [per_day[d][0] for d in day_list],
            "incorrect": [per_day[d][1] for d in day_list],
            "statuses": ["Incomplete", "Due", "Learning", "Secured"],
            "status_counts": [status_counts[k] for k in ("incomplete", "due", "learning", "secured")],
            "types": type_order,
            "type_counts": [type_counts[name] for name in type_order],
        },
        "by_topic": by_topic,
        "has_entries": bool(entries),
        "has_reviews": bool(reviews),
    }


@app.route("/subjects/<int:subject_id>/errors/progress")
def error_progress(subject_id):
    """The Error log Progress page: ?range=30|90|all."""
    subject = get_subject(subject_id)
    range_key = request.args.get("range", "30")
    if range_key not in PROGRESS_RANGES:
        range_key = "30"
    return render_template("error_progress.html", subject=subject, range_key=range_key,
                           data=error_progress_data(subject_id, range_key))


# Manage error types: add, rename and delete. Shared by all subjects.
# Each form sends a hidden "action" saying which one it is.
@app.route("/subjects/<int:subject_id>/errors/types", methods=["GET", "POST"])
def error_types(subject_id):
    """Show the error types, and add / rename / delete them."""
    subject = get_subject(subject_id)
    error = None
    error_for = None   # which form the message belongs to ("add" or a type's id)

    if request.method == "POST":
        action = request.form.get("action")
        name = request.form.get("name", "").strip()[:60]
        type_id = request.form.get("type_id", type=int)
        connection = get_connection()

        # Is the name already used by a DIFFERENT type? (Capitals don't count.)
        taken = connection.execute(
            "SELECT 1 FROM error_types WHERE name = ? AND id != ?", (name, type_id or 0)
        ).fetchone()

        if action in ("add", "rename") and not name:
            error, error_for = "Please type a name.", action if action == "add" else type_id
        elif action in ("add", "rename") and taken:
            error, error_for = f"There's already an error type called {name}.", action if action == "add" else type_id
        elif action == "add":
            connection.execute(
                "INSERT INTO error_types (name, created_at) VALUES (?, ?)", (name, now_for_saving())
            )
        elif action == "rename" and type_id:
            connection.execute("UPDATE error_types SET name = ? WHERE id = ?", (name, type_id))
        elif action == "delete" and type_id:
            # Entries using it keep everything; their type just becomes empty
            # (ON DELETE SET NULL in database.py does that automatically).
            connection.execute("DELETE FROM error_types WHERE id = ?", (type_id,))

        connection.commit()
        connection.close()
        if error is None:
            return redirect(url_for("error_types", subject_id=subject_id))

    return render_template(
        "error_types.html", subject=subject, error_types=all_error_types(),
        error=error, error_for=error_for,
    )


# --- Quiz (flashcards) --------------------------------------------------------
# What you write is a "quiz card" (like an Anki note). Each card makes one or
# more "items" to review: a basic card makes 1, a reversed card makes 2
# (front->back and back->front), a cloze card makes one per blank number.
# Reviewing with FSRS comes in Quiz 2.

# The Quiz's areas, each reviewed separately. ("meta" comes later.)
QUIZ_AREAS = {"flashcards": "Flashcards", "blurting": "Blurting"}
# Also let every template use it, as quiz_areas (e.g. the "Copy into"
# chooser on meta-questions).
app.add_template_global(QUIZ_AREAS, "quiz_areas")

# The kinds of card, and their names.
CARD_TYPES = {"basic": "Basic", "reversed": "Basic and reversed", "cloze": "Cloze"}


def get_quiz_card(subject_id, card_id):
    """Find a quiz card (plus its subtopic and topic names), but only if it's
    in this subject. Otherwise show "404 Not Found"."""
    connection = get_connection()
    card = connection.execute(
        "SELECT quiz_cards.*, subtopics.name AS subtopic_name, "
        "       topics.id AS topic_id, topics.name AS topic_name "
        "FROM quiz_cards "
        "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE quiz_cards.id = ? AND topics.subject_id = ?",
        (card_id, subject_id),
    ).fetchone()
    connection.close()
    if card is None:
        abort(404)
    return card


def cloze_numbers(content):
    """The blank numbers used in a cloze card, smallest first, e.g. [1, 2].
    Blanks are saved as <span data-cloze="1">...</span>, so we look for those."""
    return sorted({int(n) for n in re.findall(r'data-cloze="(\d+)"', content or "")})


def card_missing(card):
    """What a card still needs before it can be reviewed, e.g. ["back"].
    Basic and reversed cards need a front AND a back; a cloze card needs at
    least one blank. An empty list means it's ready."""
    if card["card_type"] == "cloze":
        return [] if cloze_numbers(card["front"]) else ["a blank"]
    missing = []
    if not has_content(card["front"]):
        missing.append("front")
    if not has_content(card["back"]):
        missing.append("back")
    return missing


def card_variants(card):
    """The items this card should make, e.g. ["forward", "reverse"] or
    ["c1", "c2"]. A card that isn't ready makes none."""
    if card_missing(card):
        return []
    if card["card_type"] == "basic":
        return ["forward"]
    if card["card_type"] == "reversed":
        return ["forward", "reverse"]
    # cloze: one item per blank number, e.g. "c1", "c2"
    return [f"c{n}" for n in cloze_numbers(card["front"])]


def sync_items(connection, card):
    """Make the card's items match what it should have now. Adds new ones
    (e.g. after adding blank 3) and removes ones that no longer exist (e.g.
    after removing blank 2, or changing reversed to basic)."""
    wanted = card_variants(card)
    existing = [row["variant"] for row in connection.execute(
        "SELECT variant FROM quiz_items WHERE card_id = ?", (card["id"],))]
    for variant in wanted:
        if variant not in existing:
            connection.execute(
                "INSERT INTO quiz_items (card_id, variant, created_at) VALUES (?, ?, ?)",
                (card["id"], variant, now_for_saving()),
            )
    for variant in existing:
        if variant not in wanted:
            connection.execute(
                "DELETE FROM quiz_items WHERE card_id = ? AND variant = ?", (card["id"], variant)
            )


def item_counts(card_ids):
    """How many items each card has: { card id: number }."""
    if not card_ids:
        return {}
    connection = get_connection()
    placeholders = ", ".join("?" for _ in card_ids)
    rows = connection.execute(
        f"SELECT card_id, COUNT(*) AS n FROM quiz_items WHERE card_id IN ({placeholders}) GROUP BY card_id",
        list(card_ids),
    ).fetchall()
    connection.close()
    counts = {card_id: 0 for card_id in card_ids}
    for row in rows:
        counts[row["card_id"]] = row["n"]
    return counts


app.add_template_global(card_missing)


# The Quiz tab. Which area and filters come from the query string:
#   ?area=flashcards / blurting     (which area; Flashcards if missing)
#   ?folder=topic-3 / subtopic-7    (which topic/subtopic)
#   ?type=basic / reversed / cloze  (which kind of card)
#   ?q=mitosis                      (search the cards' text)
@app.route("/subjects/<int:subject_id>/quiz")
def quiz(subject_id):
    """Show the cards in one area of the Quiz, with filters and search."""
    subject = get_subject(subject_id)
    area = request.args.get("area", "flashcards")
    if area not in QUIZ_AREAS:
        area = "flashcards"

    sql = (
        "SELECT quiz_cards.*, subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM quiz_cards "
        "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND quiz_cards.deleted_at IS NULL AND quiz_cards.area = ? "
    )
    values = [subject_id, area]

    folder = request.args.get("folder", "")
    kind, _, number = folder.partition("-")
    if kind == "topic" and number.isdigit():
        sql += "AND topics.id = ? "
        values.append(int(number))
    elif kind == "subtopic" and number.isdigit():
        sql += "AND subtopics.id = ? "
        values.append(int(number))

    type_filter = request.args.get("type", "")
    if type_filter in CARD_TYPES:
        sql += "AND quiz_cards.card_type = ? "
        values.append(type_filter)

    # Newest first (higher id first if made in the same second).
    sql += "ORDER BY quiz_cards.created_at DESC, quiz_cards.id DESC"

    connection = get_connection()
    cards = connection.execute(sql, values).fetchall()
    # How many cards are in each area (for the area tabs).
    area_counts = {
        row["area"]: row["n"] for row in connection.execute(
            "SELECT quiz_cards.area, COUNT(*) AS n FROM quiz_cards "
            "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE topics.subject_id = ? AND quiz_cards.deleted_at IS NULL "
            "GROUP BY quiz_cards.area", (subject_id,))
    }
    # ?binned=5: card 5 was just moved to the Bin, so offer "Undo".
    binned_card = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        binned_card = connection.execute(
            "SELECT quiz_cards.id, quiz_cards.front FROM quiz_cards "
            "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE quiz_cards.id = ? AND topics.subject_id = ? AND quiz_cards.deleted_at IS NOT NULL",
            (binned_id, subject_id),
        ).fetchone()
    connection.close()

    # Each card's status (New / Learning / Due / Known), and the Status filter.
    statuses = card_statuses(subject_id, [c["id"] for c in cards])
    status_filter = request.args.get("status", "")
    if status_filter in ("new", "learning", "due", "known", "incomplete"):
        cards = [c for c in cards if statuses[c["id"]] == status_filter]

    # What's ready to review in this area now (for the review box).
    due_now, new_now = quiz_queue(subject_id, area)

    # The search: keep cards whose front or back text contains the words.
    # We compare plain text (no HTML tags), ignoring capital letters.
    search = request.args.get("q", "").strip()
    if search:
        needle = search.lower()
        cards = [c for c in cards
                 if needle in plain_text(c["front"]).lower() or needle in plain_text(c["back"]).lower()]

    return render_template(
        "quiz.html",
        subject=subject,
        area=area,
        areas=QUIZ_AREAS,
        area_counts=area_counts,
        card_types=CARD_TYPES,
        cards=cards,
        items=item_counts([c["id"] for c in cards]),
        tree=get_folder_tree(subject_id),
        filters={"folder": folder, "type": type_filter, "q": search, "status": status_filter},
        statuses=statuses,
        due_count=len(due_now),
        new_count=len(new_now),
        binned_card=binned_card,
        bin=bin_status(subject_id),
    )


# "+ New card" (and "Add another"): make an empty card, then open it.
@app.route("/subjects/<int:subject_id>/quiz/new", methods=["POST"])
def new_quiz_card(subject_id):
    """Create an empty quiz card in the chosen subtopic, area and type."""
    get_subject(subject_id)
    subtopic_id = request.form.get("subtopic_id", type=int) or 0
    get_subtopic(subject_id, subtopic_id)
    area = request.form.get("area", "flashcards")
    card_type = request.form.get("card_type", "basic")
    if area not in QUIZ_AREAS or card_type not in CARD_TYPES:
        abort(400)
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO quiz_cards (subtopic_id, area, card_type, created_at, last_edited_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (subtopic_id, area, card_type, now, now),
    )
    connection.commit()
    card_id = cursor.lastrowid
    connection.close()
    return redirect(url_for("quiz_card", subject_id=subject_id, card_id=card_id))


@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>")
def quiz_card(subject_id, card_id):
    """Open a quiz card to write or edit it (everything autosaves)."""
    subject = get_subject(subject_id)
    card = get_quiz_card(subject_id, card_id)
    if card["deleted_at"]:
        return redirect(url_for("quiz_bin", subject_id=subject_id))

    # Its review items, each with a friendly label and status.
    card_items = [
        {"label": item_label(card["card_type"], i["variant"]),
         "status": scheduling.quiz_item_status(i), "due_at": i["due_at"]}
        for i in quiz_items_for(subject_id, card_ids=[card_id])
    ]
    # Every answer given for this card, newest first.
    connection = get_connection()
    history = connection.execute(
        "SELECT quiz_reviews.*, quiz_items.variant FROM quiz_reviews "
        "JOIN quiz_items ON quiz_reviews.item_id = quiz_items.id "
        "WHERE quiz_items.card_id = ? ORDER BY quiz_reviews.reviewed_at DESC, quiz_reviews.id DESC",
        (card_id,),
    ).fetchall()
    connection.close()

    # If this card was copied from a meta-question (and it still exists and
    # isn't in the Bin), say where, so you can find the thinking behind it.
    copied_from = None
    if card["copied_from_meta_id"]:
        connection = get_connection()
        copied_from = connection.execute(
            "SELECT meta_questions.subtopic_id, subtopics.name AS subtopic_name, topics.name AS topic_name "
            "FROM meta_questions JOIN subtopics ON meta_questions.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE meta_questions.id = ? AND meta_questions.deleted_at IS NULL",
            (card["copied_from_meta_id"],),
        ).fetchone()
        connection.close()

    # Or made as a cue from a Training ground question (TG4b)?
    from_question = None
    if card["from_question_id"]:
        connection = get_connection()
        from_question = connection.execute(
            "SELECT set_questions.label, question_sets.id AS set_id, question_sets.title "
            "FROM set_questions JOIN question_sets ON set_questions.set_id = question_sets.id "
            "WHERE set_questions.id = ? AND question_sets.deleted_at IS NULL",
            (card["from_question_id"],),
        ).fetchone()
        connection.close()

    # Or made in a note's 🃏 Flashcards area (LG3)? Only if the note still
    # exists and isn't in the Bin.
    from_note = None
    if card["from_note_id"]:
        connection = get_connection()
        from_note = connection.execute(
            "SELECT id, title FROM notes WHERE id = ? AND deleted_at IS NULL", (card["from_note_id"],)
        ).fetchone()
        connection.close()

    # Or made while blurting, in "Missed something?" (B2)? Only a finished
    # blurt is shown (with its date).
    from_blurt = None
    if card["from_blurt_id"]:
        connection = get_connection()
        from_blurt = connection.execute(
            "SELECT blurts.*, subtopics.name AS subtopic_name FROM blurts "
            "JOIN subtopics ON blurts.subtopic_id = subtopics.id WHERE blurts.id = ?",
            (card["from_blurt_id"],)).fetchone()
        connection.close()

    return render_template(
        "quiz_card.html",
        from_note=from_note,
        from_blurt=from_blurt,
        copied_from=copied_from,
        from_question=from_question,
        card_items=card_items,
        history=history,
        item_label=item_label,
        seconds_text=scheduling.seconds_text,
        subject=subject,
        card=card,
        items=item_counts([card_id])[card_id],
        tree=get_folder_tree(subject_id),
        areas=QUIZ_AREAS,
        card_types=CARD_TYPES,
    )


# The autosave address for quiz cards (quiz_card.js sends JSON here).
@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>/save", methods=["POST"])
def save_quiz_card(subject_id, card_id):
    """Save a quiz card, then update its items. Replies with JSON."""
    get_subject(subject_id)
    card = get_quiz_card(subject_id, card_id)
    data = request.get_json(silent=True) or {}
    new = dict(card)

    for field in ("front", "back"):
        if field in data:
            new[field] = str(data[field])[:2_000_000]
    if "area" in data:
        if data["area"] not in QUIZ_AREAS:
            return jsonify(saved=False, error="Unknown area."), 400
        new["area"] = data["area"]
    if "card_type" in data:
        if data["card_type"] not in CARD_TYPES:
            return jsonify(saved=False, error="Unknown card type."), 400
        new["card_type"] = data["card_type"]
    if "subtopic_id" in data:
        subtopic_id = data["subtopic_id"]
        connection = get_connection()
        valid = isinstance(subtopic_id, int) and connection.execute(
            "SELECT 1 FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE subtopics.id = ? AND topics.subject_id = ?",
            (subtopic_id, subject_id),
        ).fetchone()
        connection.close()
        if not valid:
            return jsonify(saved=False, error="Unknown folder."), 400
        new["subtopic_id"] = subtopic_id

    columns = ["subtopic_id", "area", "card_type", "front", "back"]
    last_edited = card["last_edited_at"]
    connection = get_connection()
    if any(new[c] != card[c] for c in columns):
        last_edited = now_for_saving()
        connection.execute(
            "UPDATE quiz_cards SET subtopic_id = ?, area = ?, card_type = ?, front = ?, back = ?, "
            "last_edited_at = ? WHERE id = ?",
            [new[c] for c in columns] + [last_edited, card_id],
        )
    # Add or remove items to match the card as it is now.
    sync_items(connection, new)
    # Note when it became ready to review (for the Past work day view).
    record_completion(connection, "quiz_cards", new)
    connection.commit()
    connection.close()

    return jsonify(
        saved=True,
        saved_at=uk_time(now_for_saving()),
        last_edited=uk_datetime(last_edited),
        missing=card_missing(new),
        # How many items it makes, e.g. "Makes 2 cards to review"
        items=item_counts([card_id])[card_id],
    )


@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>/images", methods=["POST"])
def upload_quiz_image(subject_id, card_id):
    """Save an image for a quiz card (the same way as for notes)."""
    get_subject(subject_id)
    get_quiz_card(subject_id, card_id)
    return save_uploaded_image()


# --- Flashcards made from a note (LG3) ------------------------------------------
# Under every written note there's a 🃏 Flashcards area. "+ New card" makes a
# real quiz card straight away (from_note_id = the note), so it's saved from
# the very first letter you type. note_cards.js then autosaves it through the
# normal card save address (save_quiz_card), so it works exactly like a card
# made on the Quiz tab: it's "Incomplete" until both sides are written, then
# it joins the Quiz as a New card.

def note_card_item(subject_id, card):
    """What note_cards.js needs for one card: its text (the editor HTML, only
    ever drawn by the editor), settings, what it still needs, and addresses."""
    return {
        "id": card["id"],
        "card_type": card["card_type"],
        "area": card["area"],
        "subtopic_id": card["subtopic_id"],
        "front": card["front"],
        "back": card["back"],
        # The front as plain text, for the list ("" if it's empty)
        "label": short(card["front"], 70),
        "missing": card_missing(card),
        "url": url_for("quiz_card", subject_id=subject_id, card_id=card["id"]),
        "save_url": url_for("save_quiz_card", subject_id=subject_id, card_id=card["id"]),
        "image_url": url_for("upload_quiz_image", subject_id=subject_id, card_id=card["id"]),
    }


def note_cards(subject_id, note_id):
    """The quiz cards made from a note (not in the Bin), oldest first."""
    connection = get_connection()
    cards = connection.execute(
        "SELECT * FROM quiz_cards WHERE from_note_id = ? AND deleted_at IS NULL "
        "ORDER BY created_at, id", (note_id,)).fetchall()
    connection.close()
    return [note_card_item(subject_id, c) for c in cards]


# "+ New card" and "🧩 Cloze card" in a note's Flashcards area.
# note_cards.js sends {"card_type": "basic"|"reversed"|"cloze",
#                      "area": "flashcards"|"blurting", "subtopic_id": 7}.
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/cards", methods=["POST"])
def new_note_card(subject_id, note_id):
    """Make an empty quiz card that belongs to this note, and give it back."""
    get_subject(subject_id)
    note = get_note(subject_id, note_id)
    if note["deleted_at"] or note["kind"] != "text":
        abort(400)
    data = request.get_json(silent=True) or {}
    card_type = data.get("card_type", "basic")
    area = data.get("area", "flashcards")
    # The subtopic starts as the note's; another one can be chosen
    subtopic_id = data.get("subtopic_id", note["subtopic_id"])
    if card_type not in CARD_TYPES or area not in QUIZ_AREAS or not isinstance(subtopic_id, int):
        return jsonify(error="Choose a card type, a deck and a subtopic."), 400
    get_subtopic(subject_id, subtopic_id)   # 404 if it's not in this subject
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO quiz_cards (subtopic_id, area, card_type, created_at, last_edited_at, from_note_id) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (subtopic_id, area, card_type, now, now, note_id),
    )
    connection.commit()
    card_id = cursor.lastrowid
    connection.close()
    # It has no items yet (it's empty): they're made by sync_items when it's saved complete.
    return jsonify(card=note_card_item(subject_id, get_quiz_card(subject_id, card_id)))


# --- Quiz reviewing (Quiz 2) ------------------------------------------------

def item_label(card_type, variant):
    """A friendly name for one review item, e.g. "Front → back", "Blank 2"."""
    if variant == "forward":
        return "Card" if card_type == "basic" else "Front → back"
    if variant == "reverse":
        return "Back → front"
    return "Blank " + variant[1:]   # "c2" -> "Blank 2"


def quiz_items_for(subject_id, area=None, card_ids=None):
    """Quiz items (with their card's details) in this subject, not in the Bin.
    Optionally only one area, or only some cards."""
    sql = (
        "SELECT quiz_items.*, quiz_cards.card_type, quiz_cards.front, quiz_cards.back, "
        "       quiz_cards.area, quiz_cards.created_at AS card_created_at, "
        "       subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM quiz_items "
        "JOIN quiz_cards ON quiz_items.card_id = quiz_cards.id "
        "JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND quiz_cards.deleted_at IS NULL "
    )
    values = [subject_id]
    if area:
        sql += "AND quiz_cards.area = ? "
        values.append(area)
    if card_ids is not None:
        if not card_ids:
            return []
        sql += f"AND quiz_items.card_id IN ({', '.join('?' for _ in card_ids)}) "
        values += list(card_ids)
    sql += "ORDER BY quiz_items.id"
    connection = get_connection()
    rows = connection.execute(sql, values).fetchall()
    connection.close()
    return rows


def new_started_today(subject_id, area):
    """How many NEW items in this area were started (first reviewed) today."""
    today = today_uk()
    return sum(1 for item in quiz_items_for(subject_id, area)
               if item["introduced_at"] and
               datetime.fromisoformat(item["introduced_at"]).astimezone(scheduling.UK).date() == today)


def quiz_queue(subject_id, area):
    """What to review now in one area: (due items, new items).
    Due items come first (most overdue first). New items are limited by
    NEW_CARDS_PER_DAY, minus any already started today."""
    items = quiz_items_for(subject_id, area)
    due = sorted((i for i in items if i["fsrs_card"] and scheduling.is_due(i["due_at"])),
                 key=lambda i: i["due_at"])
    remaining = max(NEW_CARDS_PER_DAY.get(area, 0) - new_started_today(subject_id, area), 0)
    # New items in the order their cards were made (then item order).
    new = sorted((i for i in items if not i["fsrs_card"]),
                 key=lambda i: (i["card_created_at"], i["id"]))[:remaining]
    return due, new


def card_statuses(subject_id, card_ids):
    """Each card's overall status, from its items: { card id: status }.
    One card can have several items (e.g. a reversed card has 2), so:
    Due if any item is due, else New if any is new, else Learning if any
    is learning, else Known. A card with no items isn't ready yet."""
    by_card = {card_id: [] for card_id in card_ids}
    for item in quiz_items_for(subject_id, card_ids=list(card_ids)):
        by_card[item["card_id"]].append(scheduling.quiz_item_status(item))
    statuses = {}
    for card_id, item_statuses in by_card.items():
        for status in ("due", "new", "learning", "known"):
            if status in item_statuses:
                statuses[card_id] = status
                break
        else:
            # "for ... else": runs when the loop found nothing (no items)
            statuses[card_id] = "incomplete"
    return statuses


def queue_entry(subject_id, item):
    """Everything the review screen needs for one item, ready for JSON."""
    preview = scheduling.quiz_preview(item["fsrs_card"])
    return {
        "id": item["id"],
        "variant": item["variant"],
        "card_type": item["card_type"],
        "front": item["front"],
        "back": item["back"],
        "label": item_label(item["card_type"], item["variant"]),
        "where": f"{item['topic_name']} › {item['subtopic_name']}",
        "is_new": not item["fsrs_card"],
        "if_correct": preview["correct"],
        "if_incorrect": preview["incorrect"],
        "review_url": url_for("record_quiz_review", subject_id=subject_id, item_id=item["id"]),
        "card_url": url_for("quiz_card", subject_id=subject_id, card_id=item["card_id"]),
    }


# The review screen for one area: ?area=flashcards or ?area=blurting.
@app.route("/subjects/<int:subject_id>/quiz/review")
def quiz_review_page(subject_id):
    """Start reviewing one area: due cards first, then new ones."""
    subject = get_subject(subject_id)
    area = request.args.get("area", "flashcards")
    if area not in QUIZ_AREAS:
        area = "flashcards"
    due, new = quiz_queue(subject_id, area)
    queue = [queue_entry(subject_id, item) for item in due + new]
    return render_template("quiz_review.html", subject=subject, area=area, areas=QUIZ_AREAS, queue=queue)


# The Correct / Incorrect buttons send the answer here (as JSON).
@app.route("/subjects/<int:subject_id>/quiz/items/<int:item_id>/review", methods=["POST"])
def record_quiz_review(subject_id, item_id):
    """Save one quiz answer, update the item's FSRS schedule, and reply with
    when it's due next (and its new button previews, in case it comes back
    in this same review)."""
    get_subject(subject_id)
    found = [i for i in quiz_items_for(subject_id) if i["id"] == item_id]
    if not found:
        abort(404)
    item = found[0]
    data = request.get_json(silent=True) or {}
    correct = data.get("correct")
    if not isinstance(correct, bool):
        return jsonify(saved=False, error="Missing answer."), 400

    now = datetime.now(timezone.utc)
    card_json, due_at, gap_seconds = scheduling.quiz_review(item["fsrs_card"], correct, now)
    reviewed_at = now.isoformat(timespec="seconds")

    connection = get_connection()
    # COALESCE keeps introduced_at if it's already set (only the FIRST
    # review counts as "introducing" a new card).
    connection.execute(
        "UPDATE quiz_items SET fsrs_card = ?, due_at = ?, last_reviewed_at = ?, "
        "introduced_at = COALESCE(introduced_at, ?) WHERE id = ?",
        (card_json, due_at, reviewed_at, reviewed_at, item_id),
    )
    connection.execute(
        "INSERT INTO quiz_reviews (item_id, correct, reviewed_at, gap_seconds) VALUES (?, ?, ?, ?)",
        (item_id, int(correct), reviewed_at, gap_seconds),
    )
    connection.commit()
    connection.close()

    preview = scheduling.quiz_preview(card_json)
    return jsonify(
        saved=True,
        gap=scheduling.seconds_text(gap_seconds),
        # True if it's due again within this review (e.g. 10 minutes after
        # a wrong answer), so the page puts it back at the end of the queue.
        again_soon=gap_seconds < 86400,
        if_correct=preview["correct"],
        if_incorrect=preview["incorrect"],
    )


# --- Quiz progress (Quiz 3) --------------------------------------------------
# Works out the numbers and charts for the Progress tab from quiz_reviews
# (every answer you've given) and quiz_items (each card's schedule).

# The time ranges you can pick: the value in the address -> how many days.
PROGRESS_RANGES = {"30": 30, "90": 90, "all": None}


def uk_day(utc_text):
    """The UK date of a saved UTC time, e.g. "2026-11-23T23:30:00+00:00" -> 2026-11-23."""
    return datetime.fromisoformat(utc_text).astimezone(scheduling.UK).date()


def quiz_progress_data(subject_id, area, range_key):
    """Everything the Progress page shows, for one area and time range."""
    today = today_uk()
    items = quiz_items_for(subject_id, area)
    item_ids = [i["id"] for i in items]
    # Which subtopic and topic each item is in (for the By topic table).
    item_place = {i["id"]: (i["topic_name"], i["subtopic_name"]) for i in items}

    # Every answer for these items, oldest first.
    reviews = []
    if item_ids:
        connection = get_connection()
        reviews = connection.execute(
            f"SELECT * FROM quiz_reviews WHERE item_id IN ({', '.join('?' for _ in item_ids)}) "
            "ORDER BY reviewed_at, id",
            item_ids,
        ).fetchall()
        connection.close()

    # --- The time range: which days to include ---
    days = PROGRESS_RANGES.get(range_key, 30)
    if days is None:
        # "All time": from the first review (or today, if there are none).
        first_day = uk_day(reviews[0]["reviewed_at"]) if reviews else today
    else:
        first_day = today - timedelta(days=days - 1)
    day_list = [first_day + timedelta(days=n) for n in range((today - first_day).days + 1)]

    # --- Which answers count for "true retention" ---
    # Only answers given when a card came back after a gap of a DAY or
    # more. (A card's first-ever answer, and the quick 10-minute repeats
    # after a wrong answer, test short-term memory, so they don't count.)
    # We know the gap from the PREVIOUS answer's gap_seconds.
    previous_gap = {}          # item id -> the gap set by its last answer
    retention_answers = []     # (day, correct, item id) for answers that count
    for r in reviews:
        gap_before = previous_gap.get(r["item_id"])
        if gap_before is not None and gap_before >= 86400:
            retention_answers.append((uk_day(r["reviewed_at"]), bool(r["correct"]), r["item_id"]))
        previous_gap[r["item_id"]] = r["gap_seconds"]

    in_range = lambda day: first_day <= day <= today

    # --- Reviews per day (correct and incorrect) ---
    per_day = {day: [0, 0] for day in day_list}   # day -> [correct, incorrect]
    for r in reviews:
        day = uk_day(r["reviewed_at"])
        if day in per_day:
            per_day[day][0 if r["correct"] else 1] += 1

    # --- Retention per week (weeks start on Monday) ---
    weeks = {}   # Monday's date -> [correct, total]
    for day, correct, _ in retention_answers:
        if in_range(day):
            monday = day - timedelta(days=day.weekday())
            weeks.setdefault(monday, [0, 0])
            weeks[monday][0] += int(correct)
            weeks[monday][1] += 1
    week_list = sorted(weeks)

    # --- Retention overall, in the range ---
    counted = [c for day, c, _ in retention_answers if in_range(day)]
    retention = round(100 * sum(counted) / len(counted)) if counted else None

    # --- Cards by status (right now) ---
    status_counts = {"new": 0, "learning": 0, "due": 0, "known": 0}
    for item in items:
        status_counts[scheduling.quiz_item_status(item)] += 1

    # --- Coming up: due per day for the next 30 days ---
    # "Today" includes anything overdue.
    forecast_days = [today + timedelta(days=n) for n in range(0, 31)]
    forecast = {day: 0 for day in forecast_days}
    for item in items:
        if item["due_at"]:
            day = max(uk_day(item["due_at"]), today)
            if day in forecast:
                forecast[day] += 1

    # --- Streak: days in a row (up to today) with at least one answer ---
    review_days = {uk_day(r["reviewed_at"]) for r in reviews}
    streak = 0
    # If you haven't reviewed YET today, the streak still counts from
    # yesterday (it isn't broken until the day is over).
    check = today if today in review_days else today - timedelta(days=1)
    while check in review_days:
        streak += 1
        check -= timedelta(days=1)

    # --- By topic and subtopic ---
    # For each: how many cards, how many Known, and retention in the range.
    by_topic = {}
    for item in items:
        topic, subtopic = item_place[item["id"]]
        row = by_topic.setdefault(topic, {"cards": 0, "known": 0, "right": 0, "counted": 0, "subtopics": {}})
        sub = row["subtopics"].setdefault(subtopic, {"cards": 0, "known": 0, "right": 0, "counted": 0})
        known = scheduling.quiz_item_status(item) == "known"
        for target in (row, sub):
            target["cards"] += 1
            target["known"] += int(known)
    for day, correct, item_id in retention_answers:
        if in_range(day) and item_id in item_place:
            topic, subtopic = item_place[item_id]
            for target in (by_topic[topic], by_topic[topic]["subtopics"][subtopic]):
                target["right"] += int(correct)
                target["counted"] += 1

    # --- Today ---
    today_answers = [r for r in reviews if uk_day(r["reviewed_at"]) == today]
    tomorrow = today + timedelta(days=1)

    return {
        "tiles": {
            "reviewed_today": len(today_answers),
            "correct_today": sum(r["correct"] for r in today_answers),
            "retention": retention,
            "retention_count": len(counted),
            "due_tomorrow": forecast.get(tomorrow, 0),
            "known": status_counts["known"],
            "total": len(items),
            "streak": streak,
        },
        # The chart data, as plain lists (turned into JSON for the page).
        "charts": {
            "days": [d.strftime("%d/%m") for d in day_list],
            "correct": [per_day[d][0] for d in day_list],
            "incorrect": [per_day[d][1] for d in day_list],
            "weeks": ["w/c " + w.strftime("%d/%m") for w in week_list],
            "weekly_retention": [round(100 * weeks[w][0] / weeks[w][1]) for w in week_list],
            "weekly_counts": [weeks[w][1] for w in week_list],
            "target": round(QUIZ_RETENTION * 100),
            "statuses": ["New", "Learning", "Due", "Known"],
            "status_counts": [status_counts[k] for k in ("new", "learning", "due", "known")],
            "forecast_days": ["Today"] + [d.strftime("%d/%m") for d in forecast_days[1:]],
            "forecast": [forecast[d] for d in forecast_days],
        },
        "by_topic": by_topic,
        "has_reviews": bool(reviews),
    }


# Let templates use Python's zip(), which goes through several lists side
# by side, e.g. days and their counts. (Jinja doesn't have it built in.)
app.add_template_global(zip)


@app.route("/subjects/<int:subject_id>/quiz/progress")
def quiz_progress(subject_id):
    """The Quiz Progress tab: ?area=flashcards|blurting and ?range=30|90|all."""
    subject = get_subject(subject_id)
    area = request.args.get("area", "flashcards")
    if area not in QUIZ_AREAS:
        area = "flashcards"
    range_key = request.args.get("range", "30")
    if range_key not in PROGRESS_RANGES:
        range_key = "30"
    data = quiz_progress_data(subject_id, area, range_key)
    return render_template(
        "quiz_progress.html", subject=subject, area=area, areas=QUIZ_AREAS,
        range_key=range_key, data=data, bin=bin_status(subject_id),
    )


# --- The Quiz Bin ---

def binned_quiz_cards(subject_id):
    """The quiz cards in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT quiz_cards.*, subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM quiz_cards JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND quiz_cards.deleted_at IS NOT NULL "
        "ORDER BY quiz_cards.deleted_at DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


def delete_quiz_card_forever(connection, card):
    """Delete one quiz card for good: images in it that nothing else uses,
    then the card (its items go too, thanks to ON DELETE CASCADE)."""
    for field in ("front", "back"):
        remove_unused_images(connection, card[field], card_id=card["id"])
    connection.execute("DELETE FROM quiz_cards WHERE id = ?", (card["id"],))


@app.route("/subjects/<int:subject_id>/quiz/bin")
def quiz_bin(subject_id):
    """Show the quiz cards in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("quiz_bin.html", subject=subject, cards=binned_quiz_cards(subject_id),
                           bin=bin_status(subject_id), areas=QUIZ_AREAS)


@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>/delete", methods=["POST"])
def delete_quiz_card(subject_id, card_id):
    """Move a quiz card to the Bin."""
    get_subject(subject_id)
    card = get_quiz_card(subject_id, card_id)
    connection = get_connection()
    connection.execute("UPDATE quiz_cards SET deleted_at = ? WHERE id = ?", (now_for_saving(), card_id))
    connection.commit()
    connection.close()
    return redirect(url_for("quiz", subject_id=subject_id, area=card["area"], binned=card_id))


@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>/restore", methods=["POST"])
def restore_quiz_card(subject_id, card_id):
    """Take a quiz card out of the Bin, then open it."""
    get_subject(subject_id)
    get_quiz_card(subject_id, card_id)
    connection = get_connection()
    connection.execute("UPDATE quiz_cards SET deleted_at = NULL WHERE id = ?", (card_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("quiz_card", subject_id=subject_id, card_id=card_id))


@app.route("/subjects/<int:subject_id>/quiz/<int:card_id>/delete-forever", methods=["POST"])
def delete_quiz_card_for_good(subject_id, card_id):
    """Delete one quiz card from the Bin for good."""
    get_subject(subject_id)
    card = get_quiz_card(subject_id, card_id)
    if not card["deleted_at"]:
        abort(400)
    connection = get_connection()
    delete_quiz_card_forever(connection, card)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "quiz")


@app.route("/subjects/<int:subject_id>/quiz/bin/empty", methods=["POST"])
def empty_quiz_bin(subject_id):
    """Delete every QUIZ CARD in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for card in binned_quiz_cards(subject_id):
        delete_quiz_card_forever(connection, card)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "quiz")


# --- Meta-questions ----------------------------------------------------------
# Questions about a question, e.g. "Why are you asking that?" or "What
# assumption does this rely on?". Each one has a question and an answer
# (small editors, like the error log), is inside a subtopic, and may belong
# to the note it was written on. They're shown in two places: the
# Meta-questions tab, and the meta-questions area at the bottom of each note.
# Both use the same boxes (templates/meta_box.html) and the same script
# (static/js/meta_questions.js).

# The start of every question that looks up meta-questions: each one with
# its subtopic and topic names, and the title of the note it's linked to.
# LEFT JOIN notes: a meta-question with no note still comes back (with an
# empty note_title), which a normal JOIN would leave out.
META_SELECT = (
    "SELECT meta_questions.*, subtopics.name AS subtopic_name, "
    "       topics.id AS topic_id, topics.name AS topic_name, "
    "       notes.title AS note_title, notes.deleted_at AS note_deleted_at, "
    "       sq.label AS sq_label, qs.id AS sq_set_id, qs.title AS sq_set_title, "
    "       qs.deleted_at AS sq_set_deleted "
    "FROM meta_questions "
    "JOIN subtopics ON meta_questions.subtopic_id = subtopics.id "
    "JOIN topics ON subtopics.topic_id = topics.id "
    "LEFT JOIN notes ON meta_questions.note_id = notes.id "
    # The Training ground question (and its set) it was written on, if any
    "LEFT JOIN set_questions AS sq ON meta_questions.set_question_id = sq.id "
    "LEFT JOIN question_sets AS qs ON sq.set_id = qs.id "
)


def meta_rows(subject_id, note_id=None):
    """The meta-questions in this subject (not in the Bin), sorted by topic,
    then subtopic, then the order they were written. If note_id is given,
    only the ones written on that note."""
    sql = META_SELECT + "WHERE topics.subject_id = ? AND meta_questions.deleted_at IS NULL "
    values = [subject_id]
    if note_id is not None:
        sql += "AND meta_questions.note_id = ? "
        values.append(note_id)
    sql += "ORDER BY topics.name, subtopics.name, meta_questions.created_at, meta_questions.id"
    connection = get_connection()
    rows = connection.execute(sql, values).fetchall()
    connection.close()
    return rows


def get_meta(subject_id, meta_id):
    """Find one meta-question in this subject (in the Bin or not), or show 404."""
    connection = get_connection()
    row = connection.execute(
        META_SELECT + "WHERE meta_questions.id = ? AND topics.subject_id = ?",
        (meta_id, subject_id),
    ).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


def meta_item(subject_id, row):
    """Turn a meta-question from the database into what the pages need:
    its text, its dates already in UK format, and the addresses to save,
    bin, restore and upload images to. The same shape is used by the
    templates AND sent to meta_questions.js, so both always agree."""
    # The note it's on, but only if that note isn't in the Bin.
    on_note = row["note_id"] and not row["note_deleted_at"]
    return {
        "id": row["id"],
        "subtopic_id": row["subtopic_id"],
        "question": row["question"],
        "answer": row["answer"],
        "answered": has_content(row["answer"]),
        # Ready to copy into the Quiz: both the question and answer written
        "ready": has_content(row["question"]) and has_content(row["answer"]),
        # The quiz cards copied from it (see meta_copies)
        "copies": meta_copies(subject_id, row["id"]),
        "created": uk_datetime(row["created_at"]),
        # "" (empty) if that part hasn't been written yet
        "question_edited": uk_datetime(row["question_edited_at"]) if row["question_edited_at"] else "",
        "answer_edited": uk_datetime(row["answer_edited_at"]) if row["answer_edited_at"] else "",
        "where": f"{row['topic_name']} › {row['subtopic_name']}",
        "note_title": row["note_title"] if on_note else "",
        "note_url": url_for("note_page", subject_id=subject_id, note_id=row["note_id"]) if on_note else "",
        # The Training ground question it's on (if its set isn't in the Bin),
        # e.g. "June 2023 Paper 1 · Q1(b) (mark scheme)"
        "question_title": (f"{row['sq_set_title']} · Q{row['sq_label']} "
                           f"({'mark scheme' if row['set_question_side'] == 'answer' else 'question'})")
                          if row["sq_set_id"] and not row["sq_set_deleted"] else "",
        "question_url": url_for("question_set_page", subject_id=subject_id, set_id=row["sq_set_id"])
                        if row["sq_set_id"] and not row["sq_set_deleted"] else "",
        "save_url": url_for("save_meta", subject_id=subject_id, meta_id=row["id"]),
        "delete_url": url_for("delete_meta", subject_id=subject_id, meta_id=row["id"]),
        "restore_url": url_for("restore_meta", subject_id=subject_id, meta_id=row["id"]),
        "image_url": url_for("upload_meta_image", subject_id=subject_id, meta_id=row["id"]),
        "copy_url": url_for("copy_meta_to_quiz", subject_id=subject_id, meta_id=row["id"]),
    }


def meta_copies(subject_id, meta_id):
    """The quiz cards copied from one meta-question (not in the Bin), oldest
    first, each as {"label": "Flashcards › Mitosis", "url": <the card's page>}."""
    connection = get_connection()
    cards = connection.execute(
        "SELECT quiz_cards.id, quiz_cards.area, subtopics.name AS subtopic_name "
        "FROM quiz_cards JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "WHERE quiz_cards.copied_from_meta_id = ? AND quiz_cards.deleted_at IS NULL "
        "ORDER BY quiz_cards.created_at, quiz_cards.id",
        (meta_id,),
    ).fetchall()
    connection.close()
    return [{"label": f"{QUIZ_AREAS.get(c['area'], c['area'])} › {c['subtopic_name']}",
             "url": url_for("quiz_card", subject_id=subject_id, card_id=c["id"])}
            for c in cards]


# The Meta-questions tab. The choices are in the address, like the error log:
#   ?folder=topic-3 or ?folder=subtopic-7   which topic or subtopic
#   ?q=assumption                           search the questions and answers
#   ?show=answered or ?show=unanswered      only those that have / need an answer
@app.route("/subjects/<int:subject_id>/meta")
def meta_questions(subject_id):
    """Show the folder list and the meta-questions that match the filters."""
    subject = get_subject(subject_id)
    rows = meta_rows(subject_id)

    # How many meta-questions each subtopic has (for the numbers in the
    # folder list), counted BEFORE filtering, so they don't change as you search.
    counts = {}
    for row in rows:
        counts[row["subtopic_id"]] = counts.get(row["subtopic_id"], 0) + 1

    # --- Which folder. partition splits "topic-3" into "topic", "-", "3". ---
    folder = request.args.get("folder", "")
    kind, _, number = folder.partition("-")
    selected_topic = None
    selected_subtopic = None
    if kind == "topic" and number.isdigit():
        selected_topic = get_topic(subject_id, int(number))       # 404 if not in this subject
        rows = [r for r in rows if r["topic_id"] == selected_topic["id"]]
    elif kind == "subtopic" and number.isdigit():
        selected_subtopic = get_subtopic(subject_id, int(number))
        rows = [r for r in rows if r["subtopic_id"] == selected_subtopic["id"]]
    else:
        folder = ""   # anything else means "All"

    # --- Answered / still needs an answer ---
    show = request.args.get("show", "")
    if show == "answered":
        rows = [r for r in rows if has_content(r["answer"])]
    elif show == "unanswered":
        rows = [r for r in rows if not has_content(r["answer"])]
    else:
        show = ""

    # --- Search: keep the ones whose question or answer contains the words.
    # Plain text (no HTML tags), ignoring capital letters, like the Quiz search.
    search = request.args.get("q", "").strip()
    if search:
        needle = search.lower()
        rows = [r for r in rows
                if needle in plain_text(r["question"]).lower() or needle in plain_text(r["answer"]).lower()]

    return render_template(
        "meta_questions.html",
        subject=subject,
        tree=get_folder_tree(subject_id),
        counts=counts,
        total=sum(counts.values()),
        items=[meta_item(subject_id, r) for r in rows],
        filters={"folder": folder, "show": show, "q": search},
        selected_topic=selected_topic,
        selected_subtopic=selected_subtopic,
        bin=bin_status(subject_id),
    )


# "+ Add meta-question" (on the tab and on notes). meta_questions.js sends
# JSON: {"subtopic_id": 7} from the tab, or {"note_id": 12} from a note.
# It replies with the new meta-question, so the page can add its box
# without reloading.
@app.route("/subjects/<int:subject_id>/meta/new", methods=["POST"])
def new_meta(subject_id):
    """Create an empty meta-question and reply with it as JSON."""
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    note_id = data.get("note_id")
    set_question_id = data.get("set_question_id")
    side = None
    if isinstance(set_question_id, int):
        # Written on a Training ground question: it goes in the question's
        # subtopic, on the side it was written on.
        question = get_question_with_set(subject_id, set_question_id)
        side = "answer" if data.get("side") == "answer" else "question"
        subtopic_id = question["subtopic_id"]
        note_id = None
    elif isinstance(note_id, int):
        # Written on a note: it goes in the same subtopic as the note.
        note = get_note(subject_id, note_id)
        subtopic_id = note["subtopic_id"]
    else:
        note_id = None
        set_question_id = None
        subtopic_id = data.get("subtopic_id")
        if not isinstance(subtopic_id, int):
            return jsonify(saved=False, error="Choose a subtopic first."), 400
        get_subtopic(subject_id, subtopic_id)   # 404 if it's not in this subject

    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO meta_questions (subtopic_id, note_id, set_question_id, set_question_side, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (subtopic_id, note_id, set_question_id if side else None, side, now_for_saving()),
    )
    connection.commit()
    meta_id = cursor.lastrowid
    connection.close()
    return jsonify(saved=True, item=meta_item(subject_id, get_meta(subject_id, meta_id)))


# The autosave address for one meta-question. meta_questions.js sends
# {"question": "<p>...</p>", "answer": "<p>...</p>"}.
@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/save", methods=["POST"])
def save_meta(subject_id, meta_id):
    """Save a meta-question. Each part's "edited" time only changes if
    THAT part changed, so the question and answer keep separate times."""
    get_subject(subject_id)
    meta = get_meta(subject_id, meta_id)
    data = request.get_json(silent=True) or {}
    question = str(data.get("question", meta["question"]))
    answer = str(data.get("answer", meta["answer"]))

    # Did each part really change? An empty editor sends "<p></p>", which
    # isn't a change from "nothing written yet", so empty = empty.
    def changed(new, old):
        if not has_content(new) and not has_content(old):
            return False
        return new != old
    question_changed = changed(question, meta["question"])
    answer_changed = changed(answer, meta["answer"])

    now = now_for_saving()
    # Only the part that changed gets a new "edited" time.
    question_edited = now if question_changed else meta["question_edited_at"]
    answer_edited = now if answer_changed else meta["answer_edited_at"]
    if question_changed or answer_changed:
        connection = get_connection()
        connection.execute(
            "UPDATE meta_questions SET question = ?, answer = ?, "
            "question_edited_at = ?, answer_edited_at = ? WHERE id = ?",
            (question, answer, question_edited, answer_edited, meta_id),
        )
        # Note when it was first answered (for the Past work day view).
        record_completion(connection, "meta_questions", dict(meta, answer=answer))
        connection.commit()
        connection.close()

    # Reply with the new dates, so the box can show them straight away.
    item = meta_item(subject_id, get_meta(subject_id, meta_id))
    return jsonify(
        saved=True,
        saved_at=uk_time(now),
        question_edited=item["question_edited"],
        answer_edited=item["answer_edited"],
        answered=item["answered"],
        ready=item["ready"],
    )


@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/images", methods=["POST"])
def upload_meta_image(subject_id, meta_id):
    """Save an image pasted or inserted into a meta-question (like notes)."""
    get_subject(subject_id)
    get_meta(subject_id, meta_id)
    return save_uploaded_image()


# "🃏 Add to Flashcards" and "Copy again…" (Meta-questions 2).
# meta_questions.js sends JSON: {"area": "blurting", "subtopic_id": 7}.
# Both are optional: the first copy uses Flashcards and the meta-question's
# own subtopic. The copy is a normal Basic quiz card (front = question,
# back = answer) that remembers where it came from (copied_from_meta_id).
@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/copy", methods=["POST"])
def copy_meta_to_quiz(subject_id, meta_id):
    """Copy a meta-question into the Quiz as a new card. Replies with JSON."""
    get_subject(subject_id)
    meta = get_meta(subject_id, meta_id)
    if meta["deleted_at"]:
        abort(400)
    # A card needs a front AND a back to be reviewed.
    if not (has_content(meta["question"]) and has_content(meta["answer"])):
        return jsonify(copied=False, error="Write the question and answer first."), 400

    data = request.get_json(silent=True) or {}
    area = data.get("area", "flashcards")
    subtopic_id = data.get("subtopic_id", meta["subtopic_id"])
    if area not in QUIZ_AREAS or not isinstance(subtopic_id, int):
        return jsonify(copied=False, error="Choose an area and a subtopic."), 400
    subtopic = get_subtopic(subject_id, subtopic_id)   # 404 if not in this subject

    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO quiz_cards (subtopic_id, area, card_type, front, back, created_at, "
        "                        last_edited_at, copied_from_meta_id, completed_at) "
        "VALUES (?, ?, 'basic', ?, ?, ?, ?, ?, ?)",
        # completed_at = now: a copy always has a front and back, so it's ready
        (subtopic_id, area, meta["question"], meta["answer"], now, now, meta_id, now),
    )
    # Make its review item, so it joins the Quiz straight away as a New card.
    card = connection.execute("SELECT * FROM quiz_cards WHERE id = ?", (cursor.lastrowid,)).fetchone()
    sync_items(connection, card)
    connection.commit()
    connection.close()
    return jsonify(
        copied=True,
        label=f"{QUIZ_AREAS[area]} › {subtopic['name']}",
        copies=meta_copies(subject_id, meta_id),
    )


# --- Meta-questions and the Bin ---

def binned_meta(subject_id):
    """The meta-questions in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(
        META_SELECT + "WHERE topics.subject_id = ? AND meta_questions.deleted_at IS NOT NULL "
        "ORDER BY meta_questions.deleted_at DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


def delete_meta_forever(connection, meta):
    """Delete one meta-question for good: images in it that nothing else
    uses, then the meta-question itself."""
    for field in ("question", "answer"):
        remove_unused_images(connection, meta[field], meta_id=meta["id"])
    connection.execute("DELETE FROM meta_questions WHERE id = ?", (meta["id"],))


# "Move to Bin" is pressed inside a box, so meta_questions.js sends it in
# the background and replies with JSON (the box then offers "Undo").
@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/delete", methods=["POST"])
def delete_meta(subject_id, meta_id):
    """Move a meta-question to the Bin."""
    get_subject(subject_id)
    get_meta(subject_id, meta_id)
    connection = get_connection()
    connection.execute(
        "UPDATE meta_questions SET deleted_at = ? WHERE id = ?", (now_for_saving(), meta_id)
    )
    connection.commit()
    connection.close()
    return jsonify(binned=True)


# Restoring happens in two ways:
#   - "Undo" in a box: meta_questions.js sends JSON and gets the item back,
#     so it can put the box back where it was.
#   - "Restore" on a Bin page: a normal form, so go to its folder afterwards.
@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/restore", methods=["POST"])
def restore_meta(subject_id, meta_id):
    """Take a meta-question out of the Bin."""
    get_subject(subject_id)
    meta = get_meta(subject_id, meta_id)
    connection = get_connection()
    connection.execute("UPDATE meta_questions SET deleted_at = NULL WHERE id = ?", (meta_id,))
    connection.commit()
    connection.close()
    # request.is_json is True when the page sent JSON (the Undo button).
    if request.is_json:
        return jsonify(restored=True, item=meta_item(subject_id, get_meta(subject_id, meta_id)))
    return redirect(url_for("meta_questions", subject_id=subject_id,
                            folder=f"subtopic-{meta['subtopic_id']}"))


@app.route("/subjects/<int:subject_id>/meta/<int:meta_id>/delete-forever", methods=["POST"])
def delete_meta_for_good(subject_id, meta_id):
    """Delete one meta-question from the Bin for good."""
    get_subject(subject_id)
    meta = get_meta(subject_id, meta_id)
    if not meta["deleted_at"]:
        abort(400)   # only things already in the Bin
    connection = get_connection()
    delete_meta_forever(connection, meta)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "meta")


@app.route("/subjects/<int:subject_id>/meta/bin")
def meta_bin(subject_id):
    """Show the meta-questions in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("meta_bin.html", subject=subject, items=binned_meta(subject_id),
                           bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/meta/bin/empty", methods=["POST"])
def empty_meta_bin(subject_id):
    """Delete every META-QUESTION in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for meta in binned_meta(subject_id):
        delete_meta_forever(connection, meta)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "meta")


# --- Topic and subtopic views (Phase 2) ------------------------------------
# The "Past work" timeline and the "To finish" strip, shown on every topic
# page and subtopic page. They gather work from every section (notes, the
# error log, the quiz and meta-questions) for one topic or one subtopic.
# Study sessions join in too (Phase 5, S5).

# The sections the timeline can be filtered to (?section=...), with their labels.
PAST_WORK_SECTIONS = {"notes": "Notes", "resources": "Resources", "training": "Training ground",
                      "errors": "Error log", "quiz": "Quiz", "meta": "Meta-questions",
                      "sessions": "Sessions"}


def work_in_place(subject_id, topic_id, subtopic_id, columns, table, joins="", extra=""):
    """Run one question about items in a subject, narrowed to one topic or
    one subtopic. Every item belongs to a subtopic, so:
      columns - what to fetch, e.g. "notes.*"
      table   - the table that has the subtopic_id, e.g. "notes"
      joins   - more tables to join first (e.g. reviews -> their entry)
      extra   - more conditions, e.g. "AND notes.deleted_at IS NULL"
    Each row also gets sub_id, subtopic_name and topic_name."""
    sql = (
        f"SELECT {columns}, subtopics.id AS sub_id, subtopics.name AS subtopic_name, "
        f"       topics.id AS top_id, topics.name AS topic_name "
        f"FROM {joins or table} "
        f"JOIN subtopics ON {table}.subtopic_id = subtopics.id "
        f"JOIN topics ON subtopics.topic_id = topics.id "
        f"WHERE topics.subject_id = ? {extra} "
    )
    values = [subject_id]
    # Narrow down to the subtopic (or the topic) being viewed.
    if subtopic_id is not None:
        sql += "AND subtopics.id = ? "
        values.append(subtopic_id)
    elif topic_id is not None:
        sql += "AND topics.id = ? "
        values.append(topic_id)
    connection = get_connection()
    rows = connection.execute(sql, values).fetchall()
    connection.close()
    return rows


def short(html_text, length=80):
    """A short plain-text preview of editor HTML, ending in "…" if it's cut."""
    text = plain_text(html_text)
    return text if len(text) <= length else text[:length - 1].rstrip() + "…"


# --- When things became complete (for the Past work day view) ---------------
# For each kind of item: the column that holds WHEN it became complete, and
# how to tell whether a row is complete right now.
COMPLETION = {
    "error_entries": ("completed_at", lambda row: not missing_parts(row)),
    "quiz_cards": ("completed_at", lambda row: not card_missing(row)),
    "meta_questions": ("answered_at", lambda row: has_content(row["answer"])),
}


def record_completion(connection, table, row):
    """Called after an item is saved. If it has just become complete, save
    the time; if it's no longer complete (e.g. its answer was deleted),
    empty the time again. The table and column names come from COMPLETION
    above, never from the user."""
    column, is_complete = COMPLETION[table]
    complete = is_complete(row)
    if complete and not row[column]:
        connection.execute(f"UPDATE {table} SET {column} = ? WHERE id = ?", (now_for_saving(), row["id"]))
    elif not complete and row[column]:
        connection.execute(f"UPDATE {table} SET {column} = NULL WHERE id = ?", (row["id"],))


def estimate_old_completions():
    """Things made BEFORE completion times were saved have none, so estimate
    one: when it was last edited, or its first review if that was earlier
    (it must have been complete to be reviewed). Runs when the app starts,
    and only touches complete items that have no time yet."""
    connection = get_connection()
    for entry in connection.execute("SELECT * FROM error_entries WHERE completed_at IS NULL").fetchall():
        if not missing_parts(entry):
            first_review = connection.execute(
                "SELECT MIN(reviewed_at) FROM error_reviews WHERE entry_id = ?", (entry["id"],)).fetchone()[0]
            # min() of the times that exist. They're UTC text in the same
            # format, so the smallest text is the earliest time.
            when = min(t for t in (entry["last_edited_at"], first_review) if t)
            connection.execute("UPDATE error_entries SET completed_at = ? WHERE id = ?", (when, entry["id"]))
    for card in connection.execute("SELECT * FROM quiz_cards WHERE completed_at IS NULL").fetchall():
        if not card_missing(card):
            first_review = connection.execute(
                "SELECT MIN(quiz_reviews.reviewed_at) FROM quiz_reviews "
                "JOIN quiz_items ON quiz_reviews.item_id = quiz_items.id WHERE quiz_items.card_id = ?",
                (card["id"],)).fetchone()[0]
            when = min(t for t in (card["last_edited_at"], first_review) if t)
            connection.execute("UPDATE quiz_cards SET completed_at = ? WHERE id = ?", (when, card["id"]))
    for meta in connection.execute("SELECT * FROM meta_questions WHERE answered_at IS NULL").fetchall():
        if has_content(meta["answer"]):
            when = meta["answer_edited_at"] or meta["created_at"]
            connection.execute("UPDATE meta_questions SET answered_at = ? WHERE id = ?", (when, meta["id"]))
    connection.commit()
    connection.close()


def past_work(subject_id, topic_id=None, subtopic_id=None):
    """Everything done in one topic or subtopic. Returns two lists:

    events: things that HAPPENED, each a dictionary in the same shape:
      when    - the time it happened (UTC text, used for sorting)
      day     - its UK date
      kind    - "started" (something new was made) or "done" (work on it)
      section - "notes", "errors", "quiz" or "meta" (for the filter)
      icon, text, title, url, where - what to show and where it links
      done_day / done_text / todo_text - only on "started" items that can
          be finished: the day it was finished (or None), and the labels
          for finished / not finished, e.g. "Finished" / "Incomplete"

    trackables: every item that can be unfinished (error log entries,
      quiz cards, meta-questions), with the day it was made (created_day)
      and the day it was finished (done_day, None if not yet). The day view
      uses these for "Still incomplete at the end of the day".
    """
    # A shortcut, so each question below only says what's different.
    def find(columns, table, joins="", extra=""):
        return work_in_place(subject_id, topic_id, subtopic_id, columns, table, joins, extra)

    events = []
    trackables = []

    def add(when, kind, section, icon, text, title, url, row, **more):
        """Add one event. "where" comes from the row's topic and subtopic
        names. **more takes any extra parts (e.g. done_day), and can also
        give "where" directly (resources, which may be filed in a topic)."""
        event = {"when": when, "day": uk_day(when), "kind": kind, "section": section,
                 "icon": icon, "text": text, "title": title, "url": url,
                 "where": f"{row['topic_name']} › {row['subtopic_name']}" if row else ""}
        event.update(more)
        events.append(event)

    def track(row, section, icon, label, title, url, finished_at, done_text, todo_text):
        """Add an item that can be unfinished: an event for when it was
        made, a "done" event if it was finished on a LATER day, and an entry
        in trackables."""
        done_day = uk_day(finished_at) if finished_at else None
        add(row["created_at"], "started", section, icon, label, title, url, row,
            done_day=done_day, done_text=done_text, todo_text=todo_text)
        trackables.append({"section": section, "icon": icon, "title": title, "url": url,
                           "where": f"{row['topic_name']} › {row['subtopic_name']}",
                           "created_day": uk_day(row["created_at"]), "done_day": done_day,
                           "todo_text": todo_text, "when": row["created_at"]})
        return done_day

    # --- Notes: written (or uploaded), and edited on a later day.
    # Only the LATEST edit time is saved, so a note has at most two lines.
    for note in find("notes.*", "notes", extra="AND notes.deleted_at IS NULL"):
        url = url_for("note_page", subject_id=subject_id, note_id=note["id"])
        if note["kind"] == "file":
            add(note["created_at"], "started", "notes", "📎", "Uploaded a file", note["title"], url, note)
        else:
            add(note["created_at"], "started", "notes", "📝", "Wrote a note", note["title"], url, note)
            if uk_day(note["last_edited_at"]) != uk_day(note["created_at"]):
                add(note["last_edited_at"], "done", "notes", "✏️", "Edited a note", note["title"], url, note)

    # --- Error log entries: logged, and finished ---
    for entry in find("error_entries.*", "error_entries", extra="AND error_entries.deleted_at IS NULL"):
        url = url_for("error_entry", subject_id=subject_id, entry_id=entry["id"])
        title = short(entry["question"]) or "(No question written yet)"
        done_day = track(entry, "errors", "❌", "Logged a mistake", title, url,
                         entry["completed_at"], "Finished", "Incomplete")
        if done_day and done_day != uk_day(entry["created_at"]):
            add(entry["completed_at"], "done", "errors", "✅", "Finished an error log entry", title, url, entry)

    # --- Error log retests: ONE line per day per subtopic ---
    # groups: (day, subtopic id) -> [latest time, how many, how many correct, a row]
    groups = {}
    for r in find("error_reviews.correct, error_reviews.reviewed_at", "error_entries",
                  joins="error_reviews JOIN error_entries ON error_reviews.entry_id = error_entries.id",
                  extra="AND error_entries.deleted_at IS NULL"):
        group = groups.setdefault((uk_day(r["reviewed_at"]), r["sub_id"]), [r["reviewed_at"], 0, 0, r])
        group[0] = max(group[0], r["reviewed_at"])
        group[1] += 1
        group[2] += r["correct"]
    for (day, sub_id), (when, count, right, row) in groups.items():
        add(when, "done", "errors", "🔁",
            f"Retested {count} question{'' if count == 1 else 's'}: {right} correct", "",
            url_for("error_log", subject_id=subject_id, folder=f"subtopic-{sub_id}"), row)

    # --- Quiz cards: made (or copied from a meta-question), and finished ---
    for card in find("quiz_cards.*", "quiz_cards", extra="AND quiz_cards.deleted_at IS NULL"):
        area = QUIZ_AREAS.get(card["area"], card["area"])
        url = url_for("quiz_card", subject_id=subject_id, card_id=card["id"])
        title = short(card["front"]) or "(Empty card)"
        label = (f"Copied a meta-question into {area}" if card["copied_from_meta_id"]
                 else f"Made a {area} card")
        done_day = track(card, "quiz", "🃏", label, title, url,
                         card["completed_at"], "Finished", "Incomplete")
        if done_day and done_day != uk_day(card["created_at"]):
            add(card["completed_at"], "done", "quiz", "✅", f"Finished a {area} card", title, url, card)

    # --- Quiz reviews: ONE line per day, per subtopic, per area ---
    groups = {}
    for r in find("quiz_reviews.correct, quiz_reviews.reviewed_at, quiz_cards.area", "quiz_cards",
                  joins="quiz_reviews JOIN quiz_items ON quiz_reviews.item_id = quiz_items.id "
                        "JOIN quiz_cards ON quiz_items.card_id = quiz_cards.id",
                  extra="AND quiz_cards.deleted_at IS NULL"):
        key = (uk_day(r["reviewed_at"]), r["sub_id"], r["area"])
        group = groups.setdefault(key, [r["reviewed_at"], 0, 0, r])
        group[0] = max(group[0], r["reviewed_at"])
        group[1] += 1
        group[2] += r["correct"]
    for (day, sub_id, area), (when, count, right, row) in groups.items():
        add(when, "done", "quiz", "🔁",
            f"Reviewed {count} {QUIZ_AREAS.get(area, area)} card{'' if count == 1 else 's'}: {right} correct", "",
            url_for("quiz", subject_id=subject_id, area=area, folder=f"subtopic-{sub_id}"), row)

    # --- Meta-questions: written, and answered ---
    for meta in find("meta_questions.*", "meta_questions", extra="AND meta_questions.deleted_at IS NULL"):
        url = url_for("meta_questions", subject_id=subject_id, folder=f"subtopic-{meta['subtopic_id']}")
        title = short(meta["question"]) or "(No question written yet)"
        done_day = track(meta, "meta", "❓", "Wrote a meta-question", title, url,
                         meta["answered_at"], "Answered", "Needs an answer")
        if done_day and done_day != uk_day(meta["created_at"]):
            add(meta["answered_at"], "done", "meta", "💬", "Answered a meta-question", title, url, meta)

    # --- Training ground: ONE line per question set per day, e.g.
    # "Worked on June 2023 Paper 1: 4 questions, 9/12 marks". Each question
    # counts once a day, with its LATEST mark that day (if you marked it
    # twice, the second one). Only questions in this topic / subtopic count.
    groups = {}   # (day, set id) -> {"when", "title", "row", "latest": {question id: attempt}}
    attempts = find("question_attempts.question_id, question_attempts.attempted_at, question_attempts.marks_scored, "
                    "question_attempts.marks_available, question_sets.id AS set_id, question_sets.title AS set_title",
                    "set_questions",
                    joins="question_attempts JOIN set_questions ON question_attempts.question_id = set_questions.id "
                          "JOIN question_sets ON set_questions.set_id = question_sets.id",
                    extra="AND question_sets.deleted_at IS NULL")
    # Oldest first (sorted here, because work_in_place adds to the end of
    # its question, where an ORDER BY can't go).
    for a in sorted(attempts, key=lambda a: a["attempted_at"]):
        group = groups.setdefault((uk_day(a["attempted_at"]), a["set_id"]),
                                  {"when": a["attempted_at"], "title": a["set_title"], "row": a, "latest": {}})
        group["when"] = max(group["when"], a["attempted_at"])
        group["latest"][a["question_id"]] = a   # oldest first, so the last one wins
    for (day, set_id), group in groups.items():
        latest = group["latest"].values()
        count = len(group["latest"])
        scored = sum(a["marks_scored"] for a in latest)
        available = sum(a["marks_available"] for a in latest)
        add(group["when"], "done", "training", "🎯",
            f"Worked on {group['title']}: {count} question{'' if count == 1 else 's'}, {scored}/{available} marks", "",
            url_for("question_set_overview", subject_id=subject_id, set_id=set_id), group["row"])

    # --- Resources: when each was added, and when it was last opened.
    # Only the LATEST opening time is saved (like a note's last edit), so
    # "Opened" only shows if that was on a later day than it was added.
    for resource in resources_in(subject_id, topic_id, subtopic_id):
        url = url_for("resource_page", subject_id=subject_id, resource_id=resource["id"])
        # where=...: a resource can be filed in a topic (no subtopic), so
        # it gives its own "Cells" / "Cells › Mitosis" words.
        add(resource["created_at"], "started", "resources", resource_icon(resource),
            "Added a resource", resource["title"], url, None, where=resource_where(resource))
        opened = resource["last_opened_at"]
        if opened and uk_day(opened) != uk_day(resource["created_at"]):
            add(opened, "done", "resources", "👀", "Opened a resource", resource["title"], url, None,
                where=resource_where(resource))

    # --- Study sessions (S5): every session that was started, if its focus
    # or one of its tasks is about this topic / subtopic. Shown on the day
    # it started, e.g. "Studied in Evening revision, 17:00–18:35 · 3 of 4
    # tasks done", linking to the session's page.
    connection = get_connection()
    started = connection.execute(
        SESSION_SELECT + "WHERE study_sessions.subject_id = ? AND study_sessions.started_at IS NOT NULL "
        "AND study_sessions.deleted_at IS NULL", (subject_id,)).fetchall()
    # Which topic each subtopic is in (to tell if a subtopic is in the topic)
    topic_of = {row["id"]: row["topic_id"] for row in connection.execute(
        "SELECT subtopics.id, subtopics.topic_id FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ?", (subject_id,))}
    connection.close()

    def about_here(topic, subtopic):
        """Is a focus / task with this topic and subtopic about the place
        being viewed? (None and None = the whole subject: everything.)"""
        if subtopic_id is not None:
            return subtopic == subtopic_id
        if topic_id is not None:
            return topic == topic_id or (subtopic is not None and topic_of.get(subtopic) == topic_id)
        return True

    for session in started:
        items = session_items_of(session["id"])
        tasks = [item for item in items if item["kind"] == "task"]
        if not (about_here(session["focus_topic_id"], session["focus_subtopic_id"])
                or any(about_here(item["topic_id"], item["subtopic_id"]) for item in tasks)):
            continue
        # Real times: when it started, and when it finished (or "now")
        times = f"{uk_time(session['started_at'])}–" + (uk_time(session["finished_at"]) if session["finished_at"]
                                                        else "now")
        done = sum(1 for item in tasks if item["status"] == "done")
        add(session["started_at"], "done", "sessions", "⏱", f"Studied in {session['title']}",
            f"{times} · {done} of {len(tasks)} task{'' if len(tasks) == 1 else 's'} done",
            url_for("session_page", subject_id=subject_id, session_id=session["id"]), None,
            where=session_focus(session))

    return events, trackables


def due_on_day(subject_id, day, topic_id=None, subtopic_id=None):
    """What was due for review on one day, and how much of it was done.
    Returns a list like
      [{"section": "errors", "label": "Error log", "due": 6, "done": 4, "url": ...}, ...]
    (only lines with something due).

    The app only stores each item's CURRENT due date, so past due dates
    are worked out from the review history: after each review, the next
    due date = that review + the gap it set. Something counts as due on a
    day if, at the start of that day, its next due date had arrived (so an
    overdue item counts every day until it's done). It counts as done if
    it was reviewed that day."""
    def find(columns, table, joins="", extra=""):
        return work_in_place(subject_id, topic_id, subtopic_id, columns, table, joins, extra)
    folder = f"subtopic-{subtopic_id}" if subtopic_id is not None else f"topic-{topic_id}"
    lines = []

    # --- Error log: first due the day after it was completed, then after
    # each retest, the gap (in days) that retest set. ---
    entries = find("error_entries.id, error_entries.completed_at", "error_entries",
                   extra="AND error_entries.deleted_at IS NULL AND error_entries.completed_at IS NOT NULL")
    retests = {}   # entry id -> its retests, oldest first
    for r in find("error_reviews.entry_id, error_reviews.reviewed_at, error_reviews.gap_days", "error_entries",
                  joins="error_reviews JOIN error_entries ON error_reviews.entry_id = error_entries.id",
                  extra="AND error_entries.deleted_at IS NULL"):
        retests.setdefault(r["entry_id"], []).append(r)
    due = done = 0
    for entry in entries:
        history = sorted(retests.get(entry["id"], []), key=lambda r: r["reviewed_at"])
        next_due = uk_day(entry["completed_at"]) + timedelta(days=1)
        for r in history:
            if uk_day(r["reviewed_at"]) < day:
                next_due = uk_day(r["reviewed_at"]) + timedelta(days=r["gap_days"])
        if next_due <= day:
            due += 1
            if any(uk_day(r["reviewed_at"]) == day for r in history):
                done += 1
    if due:
        lines.append({"section": "errors", "label": "Error log", "due": due, "done": done,
                      "url": url_for("error_log", subject_id=subject_id, folder=folder)})

    # --- Quiz, per area: an item is only scheduled after its first review,
    # so new cards are never "due". After each review, the next due time is
    # that review + the gap it set (in seconds). ---
    reviews = {}   # item id -> (area, its reviews)
    for r in find("quiz_reviews.item_id, quiz_reviews.reviewed_at, quiz_reviews.gap_seconds, quiz_cards.area",
                  "quiz_cards",
                  joins="quiz_reviews JOIN quiz_items ON quiz_reviews.item_id = quiz_items.id "
                        "JOIN quiz_cards ON quiz_items.card_id = quiz_cards.id",
                  extra="AND quiz_cards.deleted_at IS NULL"):
        reviews.setdefault(r["item_id"], (r["area"], []))[1].append(r)
    for area, area_name in QUIZ_AREAS.items():
        due = done = 0
        for item_area, history in reviews.values():
            if item_area != area:
                continue
            before = [r for r in history if uk_day(r["reviewed_at"]) < day]
            if not before:
                continue   # still new at the start of the day: not due
            last = max(before, key=lambda r: r["reviewed_at"])
            next_due = (datetime.fromisoformat(last["reviewed_at"])
                        + timedelta(seconds=last["gap_seconds"])).astimezone(scheduling.UK).date()
            if next_due <= day:
                due += 1
                if any(uk_day(r["reviewed_at"]) == day for r in history):
                    done += 1
        if due:
            lines.append({"section": "quiz", "label": area_name, "due": due, "done": done,
                          "url": url_for("quiz", subject_id=subject_id, area=area, folder=folder)})
    return lines


def to_finish(subject_id, topic_id=None, subtopic_id=None):
    """What's left to finish (or due) in one topic or subtopic, for the
    "To finish" strip. A list of {"icon", "text", "url"}; empty = all done.
    Each one links to the right section, already filtered to this place."""
    folder = f"subtopic-{subtopic_id}" if subtopic_id is not None else f"topic-{topic_id}"
    found = []

    def say(count, singular, plural, icon, url):
        """Add a line, but only if there's at least one."""
        if count:
            found.append({"icon": icon, "text": f"{count} {singular if count == 1 else plural}", "url": url})

    # Error log: entries still being written, and ones due for a retest.
    entries = work_in_place(subject_id, topic_id, subtopic_id, "error_entries.*", "error_entries",
                            extra="AND error_entries.deleted_at IS NULL")
    say(sum(1 for e in entries if missing_parts(e)),
        "error log entry to finish", "error log entries to finish", "⚠",
        url_for("error_log", subject_id=subject_id, folder=folder, status="incomplete"))
    due_ids = {e["id"] for e in due_entries(subject_id)}
    say(sum(1 for e in entries if e["id"] in due_ids),
        "error log question due today", "error log questions due today", "🔁",
        url_for("error_log", subject_id=subject_id, folder=folder, status="due"))

    # Quiz: per area, cards still being written and cards due to review.
    cards = work_in_place(subject_id, topic_id, subtopic_id, "quiz_cards.*", "quiz_cards",
                          extra="AND quiz_cards.deleted_at IS NULL")
    statuses = card_statuses(subject_id, [c["id"] for c in cards])
    for area, area_name in QUIZ_AREAS.items():
        in_area = [c for c in cards if c["area"] == area]
        say(sum(1 for c in in_area if statuses[c["id"]] == "incomplete"),
            f"{area_name} card to finish", f"{area_name} cards to finish", "⚠",
            url_for("quiz", subject_id=subject_id, area=area, folder=folder, status="incomplete"))
        say(sum(1 for c in in_area if statuses[c["id"]] == "due"),
            f"{area_name} card due today", f"{area_name} cards due today", "🔁",
            url_for("quiz", subject_id=subject_id, area=area, folder=folder, status="due"))

    # Your own tasks (Sessions) due today or overdue, in this place: a topic's
    # include those for its subtopics.
    connection = get_connection()
    for task in connection.execute(OWN_TASK_SELECT + "WHERE own_tasks.subject_id = ? AND own_tasks.done_at IS NULL "
                                   "AND own_tasks.deleted_at IS NULL AND own_tasks.due_date <= ? ORDER BY own_tasks.due_date",
                                   (subject_id, today_uk().isoformat())).fetchall():
        here = (task["subtopic_id"] == subtopic_id if subtopic_id is not None
                else task["topic_id"] == topic_id or task["sub_topic_id"] == topic_id)
        if here:
            late = (today_uk() - date.fromisoformat(task["due_date"])).days
            found.append({"icon": "📋",
                          "text": f"{task['name']} ({f'{late} day' + ('' if late == 1 else 's') + ' overdue' if late else 'due today'})",
                          "url": url_for("sessions", subject_id=subject_id)})
    connection.close()

    # Meta-questions with no answer yet.
    metas = work_in_place(subject_id, topic_id, subtopic_id, "meta_questions.*", "meta_questions",
                          extra="AND meta_questions.deleted_at IS NULL")
    say(sum(1 for m in metas if not has_content(m["answer"])),
        "meta-question needs an answer", "meta-questions need an answer", "❓",
        url_for("meta_questions", subject_id=subject_id, folder=folder, show="unanswered"))
    return found


def past_work_view(subject_id, topic_id=None, subtopic_id=None):
    """Everything the "Past work" part of a topic or subtopic page needs,
    using the choices in the address:
      ?section=notes|errors|quiz|meta   only one section
      ?day=2026-11-23                   which day is selected (default today)"""
    section = request.args.get("section", "")
    if section not in PAST_WORK_SECTIONS:
        section = ""
    events, trackables = past_work(subject_id, topic_id, subtopic_id)
    if section:
        events = [e for e in events if e["section"] == section]
        trackables = [t for t in trackables if t["section"] == section]

    # --- The strip of days: from the first day anything happened to today ---
    today = today_uk()
    first_day = min([e["day"] for e in events] + [today])
    # How much happened on each day (the number on each day's tile).
    counts = {}
    for e in events:
        counts[e["day"]] = counts.get(e["day"], 0) + 1
    strip = [{"day": first_day + timedelta(days=n), "count": counts.get(first_day + timedelta(days=n), 0)}
             for n in range((today - first_day).days + 1)]

    # --- The selected day. strptime reads "2026-11-23" as a date; anything
    # that isn't a real date, or is outside the strip, means "today". ---
    try:
        day = datetime.strptime(request.args.get("day", ""), "%Y-%m-%d").date()
    except ValueError:
        day = today
    if not first_day <= day <= today:
        day = today

    # --- That day: started, done, and still incomplete at its end ---
    on_day = sorted((e for e in events if e["day"] == day), key=lambda e: e["when"], reverse=True)
    started = [e for e in on_day if e["kind"] == "started"]
    done = [e for e in on_day if e["kind"] == "done"]
    # Each started item that can be finished: was it finished by the END of
    # that day? (A later finish doesn't count for that day.)
    for e in started:
        if "todo_text" in e:
            finished = e["done_day"] is not None and e["done_day"] <= day
            e["state"] = e["done_text"] if finished else e["todo_text"]
            e["finished"] = finished
    # Made on or before that day, and not finished by the end of it.
    # (Ones made that same day are already in "Started", so leave them out.)
    incomplete = sorted(
        (t for t in trackables
         if t["created_day"] < day and (t["done_day"] is None or t["done_day"] > day)),
        key=lambda t: t["when"], reverse=True)

    # What was due that day, and how much of it was done.
    due = due_on_day(subject_id, day, topic_id, subtopic_id)
    if section:
        due = [d for d in due if d["section"] == section]

    # link(...): the address of THIS page with different choices, e.g.
    # link(day=...). It keeps the page's own id (topic or subtopic) from
    # request.view_args, and adds #past-work so the browser scrolls straight
    # to this part. Today's date is left out of the address (it's the default).
    def link(section=section, day=day):
        return url_for(request.endpoint, **request.view_args, section=section or None,
                       day=day.isoformat() if day != today else None, _anchor="past-work")

    return {
        "link": link,
        "section": section,
        "sections": PAST_WORK_SECTIONS,
        "strip": strip,
        "day": day,
        "today": today,
        "started": started,
        "done": done,
        "incomplete": incomplete,
        "due": due,
        "to_finish": to_finish(subject_id, topic_id, subtopic_id),
    }


# --- Search (Phase 2) ----------------------------------------------------------
# One search box (in the header) that looks through notes, error log
# entries, quiz cards and meta-questions in the current subject, leaving
# out anything in the Bin. Results page: /subjects/<id>/search?q=...

# The sections search looks in, with their labels and icons (in this order).
SEARCH_SECTIONS = {
    "notes": ("Notes", "📝"),
    "resources": ("Resources", "📚"),
    "errors": ("Error log", "❌"),
    "quiz": ("Quiz", "🃏"),
    "meta": ("Meta-questions", "❓"),
}


def search_terms(query):
    """Split what was typed into the things to look for, in lower case.
    Words in "quotes" stay together as one exact phrase; everything else
    is split into single words. For example:
      'mitosis "cell plate" Spindle' -> ["mitosis", "cell plate", "spindle"]
    The pattern means: EITHER a quote, then anything that isn't a quote
    (kept, in brackets), then a quote; OR a run of non-space characters."""
    terms = []
    for phrase, word in re.findall(r'"([^"]+)"|(\S+)', query):
        term = (phrase or word).strip().lower()
        if term and term not in terms:
            terms.append(term)
    return terms


def highlight(text, terms):
    """Make text safe to show in a page, with every search term wrapped in
    <mark> so it's highlighted. Safe means: anything typed into a note (or
    the search) that looks like HTML is shown as plain text, never run.

    It splits the text at each match, makes each piece safe with escape(),
    and only then adds the <mark> tags. Markup(...) tells the template
    "this is already safe, don't escape it again"."""
    if not terms:
        return escape(text)
    # One pattern that finds any of the terms. re.escape makes characters
    # like "." or "(" in a search mean themselves; IGNORECASE ignores capitals.
    pattern = re.compile("|".join(re.escape(term) for term in terms), re.IGNORECASE)
    pieces = []
    last_end = 0
    for match in pattern.finditer(text):
        pieces.append(escape(text[last_end:match.start()]))
        pieces.append(Markup("<mark>") + escape(match.group()) + Markup("</mark>"))
        last_end = match.end()
    pieces.append(escape(text[last_end:]))
    return Markup("").join(pieces)


def extract(text, terms, width=160):
    """A short piece of text around the first match, e.g. "…the spindle
    fibres pull the chromatids apart…", highlighted. If no term is in the
    text (e.g. it only matched the title), the start of the text."""
    lower = text.lower()
    # Where each term first appears (find gives -1 if it isn't there).
    places = [lower.find(term) for term in terms if lower.find(term) != -1]
    start = max(min(places) - width // 3, 0) if places else 0
    piece = text[start:start + width]
    # "…" shows that text was cut off at either end.
    before = "…" if start > 0 else ""
    after = "…" if start + width < len(text) else ""
    return Markup(before) + highlight(piece, terms) + Markup(after)


def searchable_items(subject_id, topic_id=None, subtopic_id=None):
    """Everything search can find, in one shape, so it can all be searched
    and shown the same way. Each item has:
      section, title, text (all its words, as plain text), url, where,
      edited (when it was last changed), and label (an extra chip, e.g.
      "Flashcards", or "")."""
    def find(columns, table, extra):
        return work_in_place(subject_id, topic_id, subtopic_id, columns, table, extra=extra)

    def where(row):
        return f"{row['topic_name']} › {row['subtopic_name']}"

    items = []

    # Notes. Written notes: their text. Uploaded files: just their file name
    # (reading inside PDFs and Word files is left for later).
    for note in find("notes.*", "notes", "AND notes.deleted_at IS NULL"):
        text = note["file_name"] if note["kind"] == "file" else plain_text(note["content"])
        items.append({"section": "notes", "title": note["title"], "text": text or "",
                      "url": url_for("note_page", subject_id=subject_id, note_id=note["id"]),
                      "where": where(note), "edited": note["last_edited_at"],
                      "label": "File" if note["kind"] == "file" else ""})

    # Error log entries: every part you write.
    for entry in find("error_entries.*", "error_entries", "AND error_entries.deleted_at IS NULL"):
        parts = [plain_text(entry["question"]), plain_text(entry["context"]), plain_text(entry["mark_scheme"]),
                 plain_text(entry["model_answer"]), entry["why_wrong"], entry["trigger_note"], entry["source"]]
        items.append({"section": "errors", "title": short(entry["question"]) or "(No question written yet)",
                      # " · " between the parts, leaving out empty ones
                      "text": " · ".join(part for part in parts if part),
                      "url": url_for("error_entry", subject_id=subject_id, entry_id=entry["id"]),
                      "where": where(entry), "edited": entry["last_edited_at"], "label": ""})

    # Quiz cards (Flashcards and Blurting): front and back.
    for card in find("quiz_cards.*", "quiz_cards", "AND quiz_cards.deleted_at IS NULL"):
        parts = [plain_text(card["front"]), plain_text(card["back"])]
        items.append({"section": "quiz", "title": short(card["front"]) or "(Empty card)",
                      "text": " · ".join(part for part in parts if part),
                      "url": url_for("quiz_card", subject_id=subject_id, card_id=card["id"]),
                      "where": where(card), "edited": card["last_edited_at"],
                      "label": QUIZ_AREAS.get(card["area"], card["area"])})

    # Meta-questions: question and answer. Last changed = the latest of
    # its created / question edited / answer edited times.
    for meta in find("meta_questions.*", "meta_questions", "AND meta_questions.deleted_at IS NULL"):
        parts = [plain_text(meta["question"]), plain_text(meta["answer"])]
        times = [t for t in (meta["created_at"], meta["question_edited_at"], meta["answer_edited_at"]) if t]
        items.append({"section": "meta", "title": short(meta["question"]) or "(No question written yet)",
                      "text": " · ".join(part for part in parts if part),
                      "url": url_for("meta_questions", subject_id=subject_id, folder=f"subtopic-{meta['subtopic_id']}"),
                      "where": where(meta), "edited": max(times), "label": ""})
    # Resources: title, description, web address and file name. Unfiled
    # ones (older resources) only show when no topic is chosen.
    for resource in resources_in(subject_id, topic_id, subtopic_id):
        parts = [resource["description"], resource["url"], resource["file_name"]]
        items.append({"section": "resources", "title": resource["title"],
                      "text": " · ".join(part for part in parts if part),
                      "url": url_for("resource_page", subject_id=subject_id, resource_id=resource["id"]),
                      "where": resource_where(resource), "edited": resource["last_edited_at"],
                      "label": RESOURCE_CATEGORIES.get(resource["category"], "Other")})
    return items


@app.route("/subjects/<int:subject_id>/search")
def search(subject_id):
    """The search results page. The choices are in the address:
      ?q=words                           what to search for
      ?section=notes|errors|quiz|meta    only one section
      ?folder=topic-N | subtopic-N       only one topic or subtopic"""
    subject = get_subject(subject_id)
    query = request.args.get("q", "").strip()
    terms = search_terms(query)

    # Which topic or subtopic (the same "topic-3" / "subtopic-7" values as
    # the other filters). Anything else means "all topics".
    folder = request.args.get("folder", "")
    kind, _, number = folder.partition("-")
    topic_id = subtopic_id = None
    if kind == "topic" and number.isdigit():
        topic_id = get_topic(subject_id, int(number))["id"]          # 404 if not in this subject
    elif kind == "subtopic" and number.isdigit():
        subtopic_id = get_subtopic(subject_id, int(number))["id"]
    else:
        folder = ""

    section = request.args.get("section", "")
    if section not in SEARCH_SECTIONS:
        section = ""

    results = []
    counts = {key: 0 for key in SEARCH_SECTIONS}
    if terms:
        for item in searchable_items(subject_id, topic_id, subtopic_id):
            everything = (item["title"] + " " + item["text"]).lower()
            # all(...) is True only if EVERY term is somewhere in the item.
            if all(term in everything for term in terms):
                counts[item["section"]] += 1
                if not section or item["section"] == section:
                    results.append(item)
        # Best first: results with a term in the TITLE, then the most
        # recently changed. Sorting twice works because Python's sort keeps
        # the earlier order when the second sort sees a tie.
        results.sort(key=lambda item: item["edited"], reverse=True)
        results.sort(key=lambda item: not any(term in item["title"].lower() for term in terms))
        # Add the highlighted title and extract, ready for the page.
        for item in results:
            item["title_html"] = highlight(item["title"], terms)
            item["extract_html"] = extract(item["text"], terms)

    return render_template(
        "search.html",
        subject=subject,
        query=query,
        results=results,
        counts=counts,
        total=sum(counts.values()),
        # Not called just "sections": base.html already uses that name for the menu.
        search_sections=SEARCH_SECTIONS,
        filters={"section": section, "folder": folder},
        tree=get_folder_tree(subject_id),
    )


# --- Resources (Phase 2) ---------------------------------------------------------
# Source material you learn FROM: uploaded files (textbooks, past papers,
# mark schemes...), YouTube videos (played in the page) and web links.
# Each is filed at one of three levels: the whole subject, a topic, or a
# subtopic (see the resources table in database.py).

# The start of every question about resources: each resource with the names
# of where it's filed. A resource filed in a subtopic only stores the
# subtopic, so its topic is found THROUGH the subtopic ("sub_topic").
# LEFT JOIN keeps resources with no topic or subtopic (the whole subject).
RESOURCE_SELECT = (
    "SELECT resources.*, "
    "       subtopics.name AS subtopic_name, "
    "       COALESCE(topics.id, sub_topic.id) AS place_topic_id, "
    "       COALESCE(topics.name, sub_topic.name) AS topic_name "
    "FROM resources "
    "LEFT JOIN topics ON resources.topic_id = topics.id "
    "LEFT JOIN subtopics ON resources.subtopic_id = subtopics.id "
    "LEFT JOIN topics AS sub_topic ON subtopics.topic_id = sub_topic.id "
)
# (COALESCE(a, b) means "a, or b if a is empty": the topic is either the
# one it's filed in directly, or its subtopic's topic.)


# Every resource is filed in a topic or a subtopic (the user's choice: the
# whole app is already one subject, so a "Whole subject" level isn't needed).
# Resources added before that rule may have neither: they show as "Not
# filed yet" until a topic or subtopic is chosen on their page.

def resource_place(resource):
    """Where a resource is filed, as the value the dropdowns use:
    "topic-3" or "subtopic-7" ("" if it isn't filed yet)."""
    if resource["subtopic_id"]:
        return f"subtopic-{resource['subtopic_id']}"
    if resource["topic_id"]:
        return f"topic-{resource['topic_id']}"
    return ""


def resource_where(resource):
    """Where a resource is filed, in words: "Cells" or "Cells › Mitosis"
    ("Not filed yet" if it isn't filed)."""
    if resource["subtopic_id"]:
        return f"{resource['topic_name']} › {resource['subtopic_name']}"
    if resource["topic_id"]:
        return resource["topic_name"]
    return "Not filed yet"


def read_place(subject_id, value):
    """Turn a "topic-3" / "subtopic-7" choice from a form into
    (topic_id, subtopic_id), checking it belongs to this subject (404 if
    not). Gives None if no topic or subtopic was chosen."""
    kind, _, number = (value or "").partition("-")
    if kind == "topic" and number.isdigit():
        return get_topic(subject_id, int(number))["id"], None
    if kind == "subtopic" and number.isdigit():
        return None, get_subtopic(subject_id, int(number))["id"]
    return None


def youtube_id(url):
    """The video's id if url is a YouTube video, e.g.
    "https://www.youtube.com/watch?v=dQw4w9WgXcQ" -> "dQw4w9WgXcQ".
    Works for youtube.com/watch?v=..., youtu.be/..., /shorts/... and
    /embed/... addresses. Gives None for anything else.
    A YouTube id is always 11 letters, digits, "-" or "_"."""
    match = re.match(
        r"https?://(?:www\.|m\.)?(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|embed/)|youtu\.be/)"
        r"([A-Za-z0-9_-]{11})",
        url or "",
    )
    return match.group(1) if match else None
# Templates can use it too, to build the embedded player's address.
app.add_template_global(youtube_id)


def clean_url(url):
    """Check a web address typed in for a link or video. Only http:// and
    https:// addresses are allowed: anything else (e.g. "javascript:...")
    could do harm when clicked. Gives the address, or None if it's not OK."""
    url = (url or "").strip()[:2000]
    # A plain "example.com/page" is fine too: add https:// for it.
    if url and "://" not in url:
        url = "https://" + url
    # fullmatch: the WHOLE address must fit the pattern: http(s)://, then a
    # name with a dot in it (e.g. bbc.co.uk), then anything with no spaces.
    return url if re.fullmatch(r"https?://[^\s/]+\.\S+", url) else None


def get_resource(subject_id, resource_id):
    """Find a resource in this subject (in the Bin or not), or show 404."""
    connection = get_connection()
    resource = connection.execute(
        RESOURCE_SELECT + "WHERE resources.id = ? AND resources.subject_id = ?",
        (resource_id, subject_id),
    ).fetchone()
    connection.close()
    if resource is None:
        abort(404)
    return resource


def resource_rows(subject_id, deleted=False):
    """Every resource in this subject (or, with deleted=True, every one in
    the Bin), newest first."""
    connection = get_connection()
    rows = connection.execute(
        RESOURCE_SELECT + "WHERE resources.subject_id = ? AND resources.deleted_at IS "
        + ("NOT NULL ORDER BY resources.deleted_at DESC" if deleted
           else "NULL ORDER BY resources.created_at DESC, resources.id DESC"),
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


def resources_in(subject_id, topic_id=None, subtopic_id=None):
    """The resources (not in the Bin) in one subtopic, or in one topic
    (filed in the topic itself OR in any of its subtopics), newest first.
    With neither, every resource in the subject. Used by search, Past work
    and the topic and subtopic pages."""
    rows = resource_rows(subject_id)
    if subtopic_id is not None:
        return [r for r in rows if r["subtopic_id"] == subtopic_id]
    if topic_id is not None:
        return [r for r in rows if r["place_topic_id"] == topic_id]
    return rows


def resource_icon(resource):
    """An icon for a resource: the file type's icon, ▶️ or 🔗."""
    if resource["kind"] == "file":
        return file_type(resource["file_name"])[1]
    return "▶️" if resource["kind"] == "video" else "🔗"
app.add_template_global(resource_icon)
# Templates can use resource_where too, e.g. {{ resource_where(r) }}
app.add_template_global(resource_where)
# ...and the category names, as resource_categories (e.g. on topic pages)
app.add_template_global(RESOURCE_CATEGORIES, "resource_categories")


# The Resources tab. Choices in the address, like the other tabs:
#   ?folder=topic-3 | subtopic-7              (nothing = all resources)
#   ?category=textbook ...                    only one category
#   ?q=words                                  search titles, descriptions, links
#   ?skipped=2 / ?error=link|place / ?binned=5  messages after an action
@app.route("/subjects/<int:subject_id>/resources")
def resources(subject_id):
    """Show the folder list and the resources in the chosen folder."""
    subject = get_subject(subject_id)
    rows = resource_rows(subject_id)
    total = len(rows)   # how many altogether, before any filtering

    # How many in each folder, for the numbers in the folder list. A topic's
    # number includes its subtopics' resources.
    counts = {}
    for r in rows:
        if r["subtopic_id"]:
            counts[f"subtopic-{r['subtopic_id']}"] = counts.get(f"subtopic-{r['subtopic_id']}", 0) + 1
        if r["place_topic_id"]:
            counts[f"topic-{r['place_topic_id']}"] = counts.get(f"topic-{r['place_topic_id']}", 0) + 1

    # --- The chosen folder ---
    folder = request.args.get("folder", "")
    kind, _, number = folder.partition("-")
    folder_name = "All resources"
    if kind == "topic" and number.isdigit():
        topic = get_topic(subject_id, int(number))
        rows = [r for r in rows if r["place_topic_id"] == topic["id"]]
        folder_name = topic["name"]
    elif kind == "subtopic" and number.isdigit():
        subtopic = get_subtopic(subject_id, int(number))
        rows = [r for r in rows if r["subtopic_id"] == subtopic["id"]]
        folder_name = f"{subtopic['topic_name']} › {subtopic['name']}"
    else:
        folder = ""

    # --- Category and search ---
    category = request.args.get("category", "")
    if category in RESOURCE_CATEGORIES:
        rows = [r for r in rows if r["category"] == category]
    else:
        category = ""
    search_words = request.args.get("q", "").strip()
    if search_words:
        terms = search_terms(search_words)
        rows = [r for r in rows
                if all(term in f"{r['title']} {r['description']} {r['url'] or ''} {r['file_name'] or ''}".lower()
                       for term in terms)]

    # Something just moved to the Bin? Offer "Undo".
    binned = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        binned = next((r for r in resource_rows(subject_id, deleted=True) if r["id"] == binned_id), None)

    return render_template(
        "resources.html",
        subject=subject,
        tree=get_folder_tree(subject_id),
        counts=counts,
        total=total,
        items=rows,
        folder=folder,
        folder_name=folder_name,
        filters={"category": category, "q": search_words},
        categories=RESOURCE_CATEGORIES,
        skipped=request.args.get("skipped", type=int),
        error=request.args.get("error", ""),
        binned=binned,
        bin=bin_status(subject_id),
        max_file_mb=MAX_NOTE_FILE_MB,
    )


def store_resource_file(connection, subject_id, topic_id, subtopic_id, uploaded,
                        category="other", endings=None):
    """Save ONE uploaded file as a file resource, and give its new id, or
    None if it isn't allowed (wrong type, or too big). Used by the
    Resources tab AND the Training ground (question papers, mark schemes).
      endings - the file endings allowed (all of NOTE_FILE_TYPES if not given;
                the Training ground only allows "pdf")
    The caller saves the change with connection.commit()."""
    # The same checks as uploading notes (see upload_note_files).
    original_name = os.path.basename(uploaded.filename)
    ending = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
    allowed = endings or NOTE_FILE_TYPES
    size = file_size_of(uploaded)
    if ending not in allowed or size > MAX_NOTE_FILE_MB * 1024 * 1024:
        return None
    # Saved under a random name, so two files with the same name never clash.
    os.makedirs(os.path.join(UPLOAD_FOLDER, "resources"), exist_ok=True)
    stored_name = f"resources/{uuid.uuid4().hex}.{ending}"
    uploaded.save(os.path.join(UPLOAD_FOLDER, stored_name))
    now = now_for_saving()
    cursor = connection.execute(
        "INSERT INTO resources (subject_id, topic_id, subtopic_id, kind, category, title, "
        "                       file_name, stored_file, file_size, created_at, last_edited_at) "
        "VALUES (?, ?, ?, 'file', ?, ?, ?, ?, ?, ?, ?)",
        (subject_id, topic_id, subtopic_id, category, original_name.rsplit(".", 1)[0][:200] or "Untitled file",
         original_name, stored_name, size, now, now),
    )
    return cursor.lastrowid


# "⬆ Upload files" on the Resources tab sends the files here, with where
# to file them ("place"). Several files can be uploaded at once.
@app.route("/subjects/<int:subject_id>/resources/upload", methods=["POST"])
def upload_resources(subject_id):
    """Save each uploaded file as a resource."""
    get_subject(subject_id)
    place = request.form.get("place", "")
    spot = read_place(subject_id, place)
    if spot is None:
        # No topic or subtopic chosen: back to the tab with a message.
        return redirect(url_for("resources", subject_id=subject_id, error="place"))
    topic_id, subtopic_id = spot
    files = [f for f in request.files.getlist("files") if f and f.filename]

    new_ids = []
    skipped = 0
    connection = get_connection()
    for uploaded in files:
        resource_id = store_resource_file(connection, subject_id, topic_id, subtopic_id, uploaded)
        if resource_id is None:
            skipped += 1   # wrong type or too big
        else:
            new_ids.append(resource_id)
    connection.commit()
    connection.close()

    # One file and nothing skipped: open it, so you can set its category.
    if len(new_ids) == 1 and not skipped:
        return redirect(url_for("resource_page", subject_id=subject_id, resource_id=new_ids[0]))
    # Otherwise show the folder they went into (with a message if any were skipped).
    return redirect(url_for("resources", subject_id=subject_id,
                            folder=place, skipped=skipped or None))


# "+ Add link" on the Resources tab: a web address, filed in "place".
@app.route("/subjects/<int:subject_id>/resources/link", methods=["POST"])
def add_resource_link(subject_id):
    """Add a web link (or a YouTube video) as a resource, then open it."""
    get_subject(subject_id)
    spot = read_place(subject_id, request.form.get("place", ""))
    if spot is None:
        return redirect(url_for("resources", subject_id=subject_id, error="place"))
    topic_id, subtopic_id = spot
    url = clean_url(request.form.get("url"))
    if not url:
        # Not a usable web address: back to the tab with a message.
        return redirect(url_for("resources", subject_id=subject_id, error="link"))

    connection = get_connection()
    resource_id = store_resource_link(connection, subject_id, topic_id, subtopic_id, url)
    connection.commit()
    connection.close()
    return redirect(url_for("resource_page", subject_id=subject_id, resource_id=resource_id))


def store_resource_link(connection, subject_id, topic_id, subtopic_id, url):
    """Save a CHECKED web address (see clean_url) as a resource and give its
    new id. Used by the Resources tab AND the Learning ground.
    YouTube addresses become videos (played in the page); others are links.
    The title starts as the website's name, e.g. "bbc.co.uk"; you can
    change it on the resource's page. The caller saves with commit()."""
    video = youtube_id(url)
    site = re.sub(r"^www\.", "", url.split("://", 1)[1].split("/", 1)[0])
    now = now_for_saving()
    cursor = connection.execute(
        "INSERT INTO resources (subject_id, topic_id, subtopic_id, kind, category, title, url, "
        "                       created_at, last_edited_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (subject_id, topic_id, subtopic_id, "video" if video else "link",
         "video" if video else "website", "YouTube video" if video else site, url, now, now),
    )
    return cursor.lastrowid


def text_of_file(stored_file):
    """The text inside an uploaded .txt file (the first million characters),
    or None if the file can't be found. errors="replace" swaps characters
    that can't be read for a ? instead of crashing."""
    path = os.path.join(UPLOAD_FOLDER, stored_file)
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as text_file:
        return text_file.read(1_000_000)


@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>")
def resource_page(subject_id, resource_id):
    """Open a resource: the file, video or link, and its details."""
    subject = get_subject(subject_id)
    resource = get_resource(subject_id, resource_id)
    if resource["deleted_at"]:
        return redirect(url_for("resources_bin", subject_id=subject_id))

    # Remember when it was opened BEFORE now (to show), then save "now".
    previously_opened = resource["last_opened_at"]
    connection = get_connection()
    connection.execute("UPDATE resources SET last_opened_at = ? WHERE id = ?",
                       (now_for_saving(), resource_id))
    log_activity(connection, subject_id, "resource_open", resource_id)   # S5: for the session view
    connection.commit()
    connection.close()

    file_text = None
    if resource["kind"] == "file" and file_type(resource["file_name"])[0] == "Text":
        file_text = text_of_file(resource["stored_file"])

    return render_template(
        "resource.html",
        # 📝 Notes taken from this (LG4)
        taken_notes=resource_notes(subject_id, resource_id),
        subject=subject,
        resource=resource,
        place=resource_place(resource),
        tree=get_folder_tree(subject_id),
        categories=RESOURCE_CATEGORIES,
        previously_opened=previously_opened,
        file_text=file_text,
    )


# The autosave address for a resource's details (resource.js sends JSON).
@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>/save", methods=["POST"])
def save_resource(subject_id, resource_id):
    """Save a resource's title, description, category, place and (for links
    and videos) its web address. Replies with JSON."""
    get_subject(subject_id)
    resource = get_resource(subject_id, resource_id)
    data = request.get_json(silent=True) or {}

    title = str(data.get("title", resource["title"])).strip()[:200] or "Untitled resource"
    description = str(data.get("description", resource["description"]))[:5000]
    category = data.get("category", resource["category"])
    if category not in RESOURCE_CATEGORIES:
        return jsonify(saved=False, error="Unknown category."), 400
    # Where it's filed. If no topic or subtopic was chosen (only possible for
    # an older resource that isn't filed yet), keep it as it is.
    spot = read_place(subject_id, data.get("place", resource_place(resource)))
    topic_id, subtopic_id = spot if spot else (resource["topic_id"], resource["subtopic_id"])

    # Links and videos: the address can be changed. A YouTube address makes
    # it a video, any other address a link (the page reloads to show it).
    kind, url = resource["kind"], resource["url"]
    if kind != "file" and "url" in data:
        url = clean_url(data["url"])
        if not url:
            return jsonify(saved=False, error="That isn't a web address (it should start with https://)."), 400
        kind = "video" if youtube_id(url) else "link"

    new = (title, description, category, topic_id, subtopic_id, kind, url)
    old = (resource["title"], resource["description"], resource["category"],
           resource["topic_id"], resource["subtopic_id"], resource["kind"], resource["url"])
    last_edited = resource["last_edited_at"]
    if new != old:
        last_edited = now_for_saving()
        connection = get_connection()
        connection.execute(
            "UPDATE resources SET title = ?, description = ?, category = ?, topic_id = ?, "
            "subtopic_id = ?, kind = ?, url = ?, last_edited_at = ? WHERE id = ?",
            new + (last_edited, resource_id),
        )
        connection.commit()
        connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()), last_edited=uk_datetime(last_edited),
                   # True if it changed between video and link: the page reloads
                   reload=kind != resource["kind"])


# Sends a file resource's file: shown in the page, or downloaded (?download=1).
@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>/file")
def resource_file(subject_id, resource_id):
    """Send the file of a file resource."""
    get_subject(subject_id)
    resource = get_resource(subject_id, resource_id)
    if resource["kind"] != "file":
        abort(404)
    return send_from_directory(UPLOAD_FOLDER, resource["stored_file"],
                               download_name=resource["file_name"],
                               as_attachment=request.args.get("download") == "1")


# --- The Learning ground (Phase 4) -------------------------------------------------
# A split screen: resources open in tabs on one side (LG1), notes and
# meta-questions on the other (LG2). Everything you open is a resource from
# the Resources tab; uploading or pasting a link here adds a new one there
# (filed in a topic or subtopic, as usual), so nothing is stored twice.
#
# "Reopen what you had open next time?" is asked ONCE. The answer is kept in
# the database (app_settings "learn_remember" = "yes" / "no"), so it's the
# same on every device. With "yes", what's open is saved per subject in
# app_settings "learn_state:<subject id>" as JSON, e.g.
#   {"tabs": [4, 9], "active": 9, "swapped": false,
#    "right": {"type": "note", "id": 12, "mode": "write"}, "split": 50}
# ("right" = the notes side; "split" = how wide the LEFT side is, in %)

LEARN_REMEMBER = "learn_remember"


def app_setting(name):
    """One saved setting from the app_settings table (None if not saved)."""
    connection = get_connection()
    row = connection.execute("SELECT value FROM app_settings WHERE name = ?", (name,)).fetchone()
    connection.close()
    return row["value"] if row else None


def save_app_setting(name, value):
    """Save (or overwrite) one setting in the app_settings table."""
    connection = get_connection()
    connection.execute("INSERT OR REPLACE INTO app_settings (name, value) VALUES (?, ?)", (name, value))
    connection.commit()
    connection.close()


def learn_state(subject_id):
    """What was open in this subject's Learning ground last time, as
    {"tabs": [...], "active": id or None, "swapped": True/False}. Empty
    unless "remember" is switched on. Resources that have since gone to
    the Bin (or don't exist) are left out."""
    empty = {"tabs": [], "active": None, "swapped": False, "right": None, "split": 50}
    if app_setting(LEARN_REMEMBER) != "yes":
        return empty
    try:
        saved = json.loads(app_setting(f"learn_state:{subject_id}") or "{}")
    except ValueError:
        return empty   # something unreadable was saved: start fresh
    live = {r["id"] for r in resource_rows(subject_id)}
    tabs = [i for i in saved.get("tabs", []) if i in live]
    active = saved.get("active") if saved.get("active") in tabs else (tabs[0] if tabs else None)
    return {"tabs": tabs, "active": active, "swapped": bool(saved.get("swapped")),
            # The notes side (None if nothing, or if it's gone since)
            "right": learn_right_ok(subject_id, saved.get("right")),
            "split": learn_split(saved.get("split"))}


def learn_split(value):
    """How much of the width the LEFT side takes, as a percentage: kept
    between 20 and 80 so neither side can vanish. 50 = half each."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 50
    return round(min(80, max(20, value)), 1)


def log_activity(connection, subject_id, kind, item_id, gap_minutes=0):
    """Add a row to the activity log (S5): a note edited ("note_edit") or a
    resource opened ("resource_open"), so a session can show it even after
    it's used again later. gap_minutes: skip it if the same thing was
    logged less than this long ago (notes autosave every few seconds while
    you type; one row every few minutes is plenty). But a session that
    started in the meantime always gets its own row, so an edit made just
    before starting can't hide the edits made during the session."""
    if gap_minutes:
        since = (datetime.now(timezone.utc) - timedelta(minutes=gap_minutes)).isoformat(timespec="seconds")
        # The session running right now, if it started more recently
        # (times are UTC text in one format, so max() picks the later one)
        started = connection.execute(
            "SELECT MAX(started_at) FROM study_sessions WHERE status IN ('running', 'paused') "
            "AND deleted_at IS NULL").fetchone()[0]
        if started:
            since = max(since, started)
        if connection.execute("SELECT 1 FROM activity_log WHERE kind = ? AND item_id = ? AND at > ?",
                              (kind, item_id, since)).fetchone():
            return
    connection.execute("INSERT INTO activity_log (subject_id, kind, item_id, at) VALUES (?, ?, ?, ?)",
                       (subject_id, kind, item_id, now_for_saving()))


def mark_opened(resource_id):
    """Save "now" as when a resource was last opened (Past work shows it),
    and log the opening (for the session it happens in)."""
    connection = get_connection()
    connection.execute("UPDATE resources SET last_opened_at = ? WHERE id = ?",
                       (now_for_saving(), resource_id))
    row = connection.execute("SELECT subject_id FROM resources WHERE id = ?", (resource_id,)).fetchone()
    if row:
        log_activity(connection, row["subject_id"], "resource_open", resource_id)
    connection.commit()
    connection.close()


def resource_file_text(resource):
    """The text of a .txt file resource (None for anything else), for the viewer."""
    if resource["kind"] == "file" and file_type(resource["file_name"])[0] == "Text":
        return text_of_file(resource["stored_file"])
    return None


@app.route("/subjects/<int:subject_id>/learn")
def learn(subject_id):
    """The Learning ground: resources in tabs on one side, notes on the other.
    The 📖 buttons on other pages (LG4) add one of these to the address:
      ?open=4             open resource 4 in a tab (with any already open)
      ?note=12            show note 12 on the notes side, and open its
                          sources (📚 Taken from) as tabs
      ?place=subtopic-7   (or topic-3) get ready for that place: it's chosen
                          for new resources, new notes and meta-questions"""
    subject = get_subject(subject_id)
    state = learn_state(subject_id)
    rows = {r["id"]: r for r in resource_rows(subject_id)}

    # ?note=12: that note on the notes side (Write), its sources as tabs
    note_id = request.args.get("note", type=int)
    if note_id:
        right = learn_right_ok(subject_id, {"type": "note", "id": note_id, "mode": "write"})
        if right:
            state["right"] = right
            for source in note_sources(subject_id, note_id):
                if source["id"] not in state["tabs"]:
                    state["tabs"].append(source["id"])
                state["active"] = source["id"]
    # ?open=4: that resource in a tab, shown first (if it's live)
    open_id = request.args.get("open", type=int)
    if open_id in rows:
        if open_id not in state["tabs"]:
            state["tabs"].append(open_id)
        state["active"] = open_id
    # ?place=subtopic-7 / topic-3: what to get ready for (None if not given)
    ready = None
    place = request.args.get("place", "")
    if read_place(subject_id, place):
        topic_id, subtopic_id = read_place(subject_id, place)
        if subtopic_id:
            sub = get_subtopic(subject_id, subtopic_id)
            ready = {"place": place, "subtopic_id": subtopic_id, "name": f"{sub['topic_name']} › {sub['name']}"}
        else:
            ready = {"place": place, "subtopic_id": None, "name": get_topic(subject_id, topic_id)["name"]}

    # The tabs to show straight away (remembered ones, plus any asked for above)
    open_tabs = [rows[i] for i in state["tabs"]]
    if state["active"]:
        mark_opened(state["active"])   # reopening it counts as opening it
    return render_template(
        "learn.html",
        # The notes side: what to show first (if remembered), and the lists
        right_src=learn_right_url(subject_id, state["right"]) if state["right"] else "",
        note_groups=note_groups(subject_id),
        # A pretend id, swapped for the real one by learn.js to build addresses
        any_id=999999999,
        subject=subject,
        tree=get_folder_tree(subject_id),
        all_resources=list(rows.values()),
        # For the "Open a saved resource" list: grouped by where they're
        # filed ("Cells", "Cells › Mitosis"...), in A-Z order
        resource_groups=resource_groups(rows.values()),
        open_tabs=open_tabs,
        file_texts={r["id"]: resource_file_text(r) for r in open_tabs},
        state=state,
        ready=ready,
        remember=app_setting(LEARN_REMEMBER),   # None = not asked yet
        max_file_mb=MAX_NOTE_FILE_MB,
    )


def learn_right_ok(subject_id, right):
    """Check what was saved for the notes side still exists, and give it
    back tidied up, or None. right is {"type": "note"|"subtopic"|"meta",
    "id": number, "mode": "write"|"read"}:
      note     = one note (mode write or read)
      subtopic = "Read all notes in this subtopic"
      meta     = "Meta-questions only" for a subtopic"""
    if not isinstance(right, dict) or not isinstance(right.get("id"), int):
        return None
    kind, item_id = right.get("type"), right["id"]
    connection = get_connection()
    if kind == "note":
        # The note must be in this subject and not in the Bin
        found = connection.execute(
            "SELECT 1 FROM notes JOIN subtopics ON notes.subtopic_id = subtopics.id "
            "JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE notes.id = ? AND topics.subject_id = ? AND notes.deleted_at IS NULL",
            (item_id, subject_id)).fetchone()
    elif kind in ("subtopic", "meta"):
        found = connection.execute(
            "SELECT 1 FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE subtopics.id = ? AND topics.subject_id = ?", (item_id, subject_id)).fetchone()
    else:
        found = None
    connection.close()
    if not found:
        return None
    return {"type": kind, "id": item_id, "mode": "read" if right.get("mode") == "read" else "write"}


def learn_right_url(subject_id, right):
    """The address of the page shown on the notes side (always with
    ?embed=1, so it's shown without the header and menu)."""
    if right["type"] == "note":
        return url_for("note_page", subject_id=subject_id, note_id=right["id"], embed=1,
                       mode="read" if right["mode"] == "read" else None)
    if right["type"] == "subtopic":
        return url_for("notes_combined", subject_id=subject_id, subtopic_id=right["id"], embed=1)
    return url_for("learn_meta", subject_id=subject_id, subtopic_id=right["id"], embed=1)


def note_groups(subject_id):
    """Every note in the subject (not in the Bin), for "Open a note":
    grouped as ("Topic › Subtopic", [notes A-Z]), groups A-Z."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT notes.id, notes.title, notes.kind, notes.file_name, "
        "       subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM notes JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? AND notes.deleted_at IS NULL "
        "ORDER BY topics.name, subtopics.name, notes.title COLLATE NOCASE",
        (subject_id,)).fetchall()
    connection.close()
    groups = {}
    for note in rows:
        # The ORDER BY above means each group is filled in A-Z order
        groups.setdefault(f"{note['topic_name']} › {note['subtopic_name']}", []).append(note)
    return list(groups.items())


# "📝 New note" on the notes side (JSON: {"title": ..., "subtopic_id": ...}).
@app.route("/subjects/<int:subject_id>/learn/note", methods=["POST"])
def learn_new_note(subject_id):
    """Make a new written note (a normal note: it's in the Notes tab too) and
    give back its id and the address to show it on the notes side."""
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    subtopic_id = data.get("subtopic_id")
    if not isinstance(subtopic_id, int):
        return jsonify(error="Choose a subtopic for the note first."), 400
    get_subtopic(subject_id, subtopic_id)   # 404 if it's not in this subject
    title = str(data.get("title", "")).strip()[:200] or "Untitled note"
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO notes (subtopic_id, title, created_at, last_edited_at) VALUES (?, ?, ?, ?)",
        (subtopic_id, title, now, now))
    connection.commit()
    note_id = cursor.lastrowid
    connection.close()
    note = get_note(subject_id, note_id)
    return jsonify(id=note_id, title=title, where=f"{note['topic_name']} › {note['subtopic_name']}",
                   url=learn_right_url(subject_id, {"type": "note", "id": note_id, "mode": "write"}))


# "❓ Meta-questions only": one subtopic's meta-questions, shown on the
# notes side (always embedded). "+ Add" is at the TOP and new ones appear
# at the top, so you can start writing straight away.
@app.route("/subjects/<int:subject_id>/learn/meta/<int:subtopic_id>")
def learn_meta(subject_id, subtopic_id):
    """A subtopic's meta-questions, newest first, with "+ Add" at the top."""
    subject = get_subject(subject_id)
    subtopic = get_subtopic(subject_id, subtopic_id)
    rows = [m for m in meta_rows(subject_id) if m["subtopic_id"] == subtopic_id]
    rows.reverse()   # meta_rows gives oldest first: newest first is handier here
    return render_template(
        "learn_meta.html",
        subject=subject,
        subtopic=subtopic,
        tree=get_folder_tree(subject_id),   # for the "Copy into" chooser
        meta_items=[meta_item(subject_id, m) for m in rows],
    )


def resource_groups(rows):
    """Resources grouped by where they're filed, A-Z, as a list of
    (place in words, [resources in it, A-Z by title])."""
    groups = {}
    for r in rows:
        groups.setdefault(resource_where(r), []).append(r)
    return [(where, sorted(items, key=lambda r: r["title"].lower()))
            for where, items in sorted(groups.items(), key=lambda pair: pair[0].lower())]


def learn_tab(subject_id, resource):
    """What learn.js needs to add a tab: the resource's id, title, icon,
    where it's filed, and its viewer as HTML (made by learn_panel.html)."""
    subject = get_subject(subject_id)
    return {
        "id": resource["id"],
        "title": resource["title"],
        "icon": resource_icon(resource),
        "where": resource_where(resource),
        "html": render_template("learn_panel.html", subject=subject, resource=resource,
                                file_texts={resource["id"]: resource_file_text(resource)}),
    }


# learn.js asks here for a resource's tab when you open it.
@app.route("/subjects/<int:subject_id>/learn/tab/<int:resource_id>")
def learn_open(subject_id, resource_id):
    """One resource's tab, as JSON."""
    resource = get_resource(subject_id, resource_id)
    if resource["deleted_at"]:
        return jsonify(error="That resource is in the Bin."), 404
    return jsonify(learn_tab(subject_id, resource))


# "Upload a file" in the Learning ground: ONE file, filed in "place".
@app.route("/subjects/<int:subject_id>/learn/upload", methods=["POST"])
def learn_upload(subject_id):
    """Save an uploaded file as a resource and give back its tab."""
    get_subject(subject_id)
    spot = read_place(subject_id, request.form.get("place", ""))
    if spot is None:
        return jsonify(error="Choose a topic or subtopic to file it in first."), 400
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        return jsonify(error="Choose a file first."), 400
    connection = get_connection()
    resource_id = store_resource_file(connection, subject_id, *spot, uploaded)
    connection.commit()
    connection.close()
    if resource_id is None:
        return jsonify(error=f"That file can't be added: it must be a PDF, Word, PowerPoint, "
                             f"picture or text file, up to {MAX_NOTE_FILE_MB} MB."), 400
    return jsonify(learn_tab(subject_id, get_resource(subject_id, resource_id)))


# "Paste a link" in the Learning ground (JSON: {"url": ..., "place": ...}).
@app.route("/subjects/<int:subject_id>/learn/link", methods=["POST"])
def learn_link(subject_id):
    """Save a web address (or YouTube video) as a resource and give back its tab."""
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    spot = read_place(subject_id, data.get("place", ""))
    if spot is None:
        return jsonify(error="Choose a topic or subtopic to file it in first."), 400
    url = clean_url(data.get("url"))
    if not url:
        return jsonify(error="That isn't a web address (e.g. https://www.youtube.com/watch?v=...)."), 400
    connection = get_connection()
    resource_id = store_resource_link(connection, subject_id, *spot, url)
    connection.commit()
    connection.close()
    return jsonify(learn_tab(subject_id, get_resource(subject_id, resource_id)))


# learn.js sends what's open whenever it changes (JSON: tabs, active, swapped).
@app.route("/subjects/<int:subject_id>/learn/state", methods=["POST"])
def learn_save_state(subject_id):
    """Count the chosen tab as opened, and (only if "remember" is on) save
    what's open so it reopens next time."""
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    live = {r["id"] for r in resource_rows(subject_id)}
    # Only keep numbers that are this subject's resources (nothing else is saved)
    tabs = [i for i in data.get("tabs", []) if isinstance(i, int) and i in live][:30]
    active = data.get("active") if data.get("active") in tabs else None
    if active and data.get("opened"):
        mark_opened(active)   # a tab was just opened or switched to
    remembered = app_setting(LEARN_REMEMBER) == "yes"
    if remembered:
        save_app_setting(f"learn_state:{subject_id}", json.dumps(
            {"tabs": tabs, "active": active, "swapped": bool(data.get("swapped")),
             "right": learn_right_ok(subject_id, data.get("right")),
             "split": learn_split(data.get("split"))}))
    return jsonify(saved=remembered)


# The one-time question (and the switch on the page): JSON {"remember": true/false}.
@app.route("/learn/remember", methods=["POST"])
def learn_remember():
    """Save the answer to "Reopen what you had open next time?". It's one
    answer for the whole app, kept in the database, so it's the same on
    every device. "No" also forgets anything saved before."""
    remember = bool((request.get_json(silent=True) or {}).get("remember"))
    save_app_setting(LEARN_REMEMBER, "yes" if remember else "no")
    if not remember:
        connection = get_connection()
        connection.execute("DELETE FROM app_settings WHERE name LIKE 'learn_state:%'")
        connection.commit()
        connection.close()
    return jsonify(remember=remember)


# --- Resources and the Bin ---

def delete_resource_forever(connection, resource):
    """Delete one resource for good: its uploaded file (if it has one), then
    the resource itself."""
    if resource["stored_file"]:
        remove_upload(resource["stored_file"])
    connection.execute("DELETE FROM resources WHERE id = ?", (resource["id"],))


@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>/delete", methods=["POST"])
def delete_resource(subject_id, resource_id):
    """Move a resource to the Bin."""
    get_subject(subject_id)
    resource = get_resource(subject_id, resource_id)
    connection = get_connection()
    connection.execute("UPDATE resources SET deleted_at = ? WHERE id = ?", (now_for_saving(), resource_id))
    connection.commit()
    connection.close()
    # Back to its folder, with "Undo" at the top.
    return redirect(url_for("resources", subject_id=subject_id,
                            folder=resource_place(resource), binned=resource_id))


@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>/restore", methods=["POST"])
def restore_resource(subject_id, resource_id):
    """Take a resource out of the Bin, then open it."""
    get_subject(subject_id)
    get_resource(subject_id, resource_id)
    connection = get_connection()
    connection.execute("UPDATE resources SET deleted_at = NULL WHERE id = ?", (resource_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("resource_page", subject_id=subject_id, resource_id=resource_id))


@app.route("/subjects/<int:subject_id>/resources/<int:resource_id>/delete-forever", methods=["POST"])
def delete_resource_for_good(subject_id, resource_id):
    """Delete one resource from the Bin for good."""
    get_subject(subject_id)
    resource = get_resource(subject_id, resource_id)
    if not resource["deleted_at"]:
        abort(400)   # only things already in the Bin
    connection = get_connection()
    delete_resource_forever(connection, resource)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "resources")


@app.route("/subjects/<int:subject_id>/resources/bin")
def resources_bin(subject_id):
    """Show the resources in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("resources_bin.html", subject=subject,
                           items=resource_rows(subject_id, deleted=True), bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/resources/bin/empty", methods=["POST"])
def empty_resources_bin(subject_id):
    """Delete every RESOURCE in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for resource in resource_rows(subject_id, deleted=True):
        delete_resource_forever(connection, resource)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "resources")


# --- Training ground (Phase 3) ---------------------------------------------------
# Work through past papers and practice questions, one question at a time.
# TG1 (this part): setting up a question set: its PDFs (which are
# resources) and the list of questions with their marks and pages.
# Marking, attempts and the working screen come in the next steps.

# The start of every question about sets: each set with its main subtopic,
# and the titles of its PDFs (and whether those are in the Bin).
SET_SELECT = (
    "SELECT question_sets.*, subtopics.name AS subtopic_name, topics.name AS topic_name, "
    "       qr.title AS questions_title, qr.deleted_at AS questions_deleted, "
    "       ar.title AS answers_title, ar.deleted_at AS answers_deleted "
    "FROM question_sets "
    "JOIN subtopics ON question_sets.subtopic_id = subtopics.id "
    "JOIN topics ON subtopics.topic_id = topics.id "
    "LEFT JOIN resources AS qr ON question_sets.questions_resource_id = qr.id "
    "LEFT JOIN resources AS ar ON question_sets.answers_resource_id = ar.id "
)


def get_set(subject_id, set_id):
    """Find a question set in this subject (in the Bin or not), or show 404."""
    connection = get_connection()
    row = connection.execute(SET_SELECT + "WHERE question_sets.id = ? AND question_sets.subject_id = ?",
                             (set_id, subject_id)).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


def set_questions_of(set_id):
    """A set's questions, in order, with each one's subtopic name."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT set_questions.*, subtopics.name AS subtopic_name FROM set_questions "
        "JOIN subtopics ON set_questions.subtopic_id = subtopics.id "
        "WHERE set_id = ? ORDER BY position, id",
        (set_id,),
    ).fetchall()
    connection.close()
    return rows


def question_missing(question):
    """What a question still needs before it can be worked through, e.g.
    ["marks", "answer pages"]. An empty list means it's ready."""
    missing = []
    if not question["label"].strip():
        missing.append("label")
    if not question["marks"]:
        missing.append("marks")
    if not question["q_from"]:
        missing.append("question pages")
    if not question["a_from"]:
        missing.append("answer pages")
    return missing
app.add_template_global(question_missing)


def pdf_resources(subject_id):
    """Every PDF resource in this subject (not in the Bin), for choosing a
    set's question paper and mark scheme. Newest first."""
    return [r for r in resource_rows(subject_id)
            if r["kind"] == "file" and (r["file_name"] or "").lower().endswith(".pdf")]


@app.route("/subjects/<int:subject_id>/training")
def training(subject_id):
    """The Training ground tab: every question set, newest first."""
    subject = get_subject(subject_id)
    connection = get_connection()
    sets = connection.execute(
        SET_SELECT + "WHERE question_sets.subject_id = ? AND question_sets.deleted_at IS NULL "
        "ORDER BY question_sets.created_at DESC, question_sets.id DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    # For each set: how many questions, and how many are ready to work through.
    counts = {}
    for s in sets:
        questions = set_questions_of(s["id"])
        latest = latest_attempts([q["id"] for q in questions])
        counts[s["id"]] = {
            "total": len(questions),
            "ready": sum(1 for q in questions if not question_missing(q)),
            # How many questions you've marked at least once, and your
            # latest marks: each question's latest attempt, added up.
            "attempted": len(latest),
            "scored": sum(a["marks_scored"] for a in latest.values()),
            "available": sum(a["marks_available"] for a in latest.values()),
            # Your FIRST attempts' marks (the honest mastery figure, TG5)
            "first": "",
            # An unfinished sitting with work in it: the button says "Continue"
            "in_progress": False,
        }
        # First-attempt score, e.g. "24 / 40 (60%)" (score_text, from TG5)
        connection = get_connection()
        firsts = connection.execute(
            "SELECT COALESCE(SUM(marks_scored), 0), COALESCE(SUM(marks_available), 0) FROM question_attempts "
            "JOIN set_questions ON question_attempts.question_id = set_questions.id "
            "WHERE set_questions.set_id = ? AND question_attempts.is_first = 1", (s["id"],)).fetchone()
        connection.close()
        counts[s["id"]]["first"] = score_text(firsts[0], firsts[1]) if firsts[1] else ""
        unfinished = open_sitting(s["id"])
        if unfinished and sitting_has_work(unfinished["id"]):
            counts[s["id"]]["in_progress"] = True
    binned = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        binned = get_set(subject_id, binned_id)
    return render_template("training.html", subject=subject, sets=sets, counts=counts,
                           categories=ERROR_CATEGORIES, binned=binned, bin=bin_status(subject_id))


def pdf_choice_ok(subject_id, prefix):
    """Check one PDF choice on the "new question set" form, WITHOUT saving
    anything. prefix is "questions" or "answers". The form sends either an
    existing resource's id, or "upload" plus a file. OK means: a PDF
    resource in this subject, or an uploaded .pdf within the size limit."""
    choice = request.form.get(f"{prefix}_resource", "")
    if choice == "upload":
        uploaded = request.files.get(f"{prefix}_file")
        return (bool(uploaded and uploaded.filename)
                and uploaded.filename.lower().endswith(".pdf")
                and file_size_of(uploaded) <= MAX_NOTE_FILE_MB * 1024 * 1024)
    return choice.isdigit() and any(r["id"] == int(choice) for r in pdf_resources(subject_id))


def chosen_pdf(connection, subject_id, prefix, subtopic_id, category):
    """The resource id for a PDF choice that pdf_choice_ok() has already
    checked. An uploaded file becomes a new resource first, filed in the
    set's main subtopic, with the given category."""
    choice = request.form.get(f"{prefix}_resource", "")
    if choice == "upload":
        return store_resource_file(connection, subject_id, None, subtopic_id,
                                   request.files[f"{prefix}_file"], category=category, endings={"pdf": True})
    return int(choice)


@app.route("/subjects/<int:subject_id>/training/new", methods=["GET", "POST"])
def new_question_set(subject_id):
    """The "New question set" form. POST creates the set, then opens it."""
    subject = get_subject(subject_id)
    error = None
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:200]
        category = request.form.get("category", "exam")
        subtopic_id = request.form.get("subtopic_id", type=int) or 0
        get_subtopic(subject_id, subtopic_id)   # 404 if it isn't in this subject
        if category not in ERROR_CATEGORIES:
            category = "exam"
        separate = request.form.get("answers_mode") == "separate"

        # Check everything BEFORE saving anything, so a mistake never leaves
        # a half-made set or an unused uploaded file behind.
        if not title:
            error = "Give the set a name, e.g. June 2023 Paper 1."
        elif not pdf_choice_ok(subject_id, "questions"):
            error = f"Choose the questions PDF (or upload one). Only PDF files, up to {MAX_NOTE_FILE_MB} MB."
        elif separate and not pdf_choice_ok(subject_id, "answers"):
            error = "Choose the answers PDF (or upload one), or pick \"In the same PDF\"."
        if not error:
            connection = get_connection()
            # New uploads are filed as resources: a past paper (or practice
            # questions) and a mark scheme.
            questions_id = chosen_pdf(connection, subject_id, "questions", subtopic_id,
                                      "past_paper" if category == "exam" else "practice")
            answers_id = chosen_pdf(connection, subject_id, "answers", subtopic_id, "mark_scheme") if separate else None
            now = now_for_saving()
            cursor = connection.execute(
                "INSERT INTO question_sets (subject_id, title, category, subtopic_id, questions_resource_id, "
                "                           answers_resource_id, answers_same, created_at, last_edited_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (subject_id, title, category, subtopic_id, questions_id, answers_id,
                 0 if separate else 1, now, now),
            )
            set_id = cursor.lastrowid
            connection.commit()
            connection.close()
            # One-click start: ?auto=1 tells the set-up page to find the
            # questions straight away and, if it can, open the working
            # screen (question_finder.js). Otherwise you stay there.
            return redirect(url_for("question_set_setup", subject_id=subject_id, set_id=set_id, auto=1))

    return render_template("training_new.html", subject=subject, tree=get_folder_tree(subject_id),
                           pdfs=pdf_resources(subject_id), categories=ERROR_CATEGORIES,
                           error=error, form=request.form)


def attempts_count(question_id):
    """How many times a question has been marked."""
    connection = get_connection()
    count = connection.execute("SELECT COUNT(*) FROM question_attempts WHERE question_id = ?",
                               (question_id,)).fetchone()[0]
    connection.close()
    return count


def question_item(subject_id, question):
    """One question as the set-up page and training_setup.js need it."""
    return {
        "id": question["id"], "label": question["label"], "marks": question["marks"],
        "q_from": question["q_from"], "q_to": question["q_to"],
        "a_from": question["a_from"], "a_to": question["a_to"],
        "subtopic_id": question["subtopic_id"], "missing": question_missing(question),
        # How many times it's been marked (Remove warns that these go too)
        "attempts": attempts_count(question["id"]),
        "save_url": url_for("save_set_question", subject_id=subject_id, question_id=question["id"]),
        "delete_url": url_for("delete_set_question", subject_id=subject_id, question_id=question["id"]),
    }


@app.route("/subjects/<int:subject_id>/training/<int:set_id>/setup")
def question_set_setup(subject_id, set_id):
    """The set-up page: the PDF on the left, the set's details and its list
    of questions on the right. Everything autosaves (training_setup.js)."""
    subject = get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    if qset["deleted_at"]:
        return redirect(url_for("training_bin", subject_id=subject_id))
    # The PDFs' addresses (or None if missing / in the Bin).
    def file_url(resource_id, deleted):
        if resource_id and not deleted:
            return url_for("resource_file", subject_id=subject_id, resource_id=resource_id)
        return None
    return render_template(
        "training_setup.html",
        subject=subject,
        qset=qset,
        questions=[question_item(subject_id, q) for q in set_questions_of(set_id)],
        # One-click start: labels left out because they need checking
        checking=labels_to_check(qset, set_questions_of(set_id)),
        # True if a sitting is under way, so the button says "▶ Continue"
        in_progress=bool(open_sitting(set_id) and sitting_has_work(open_sitting(set_id)["id"])),
        tree=get_folder_tree(subject_id),
        pdfs=pdf_resources(subject_id),
        categories=ERROR_CATEGORIES,
        questions_url=file_url(qset["questions_resource_id"], qset["questions_deleted"]),
        answers_url=file_url(qset["answers_resource_id"], qset["answers_deleted"]),
        # True if the set should have a separate answers PDF, but it's gone
        # (deleted for good, or in the Bin)
        answers_missing=not qset["answers_same"] and not file_url(qset["answers_resource_id"], qset["answers_deleted"]),
    )


# Autosave for a set's details (title, category, main subtopic, PDFs).
@app.route("/subjects/<int:subject_id>/training/<int:set_id>/save", methods=["POST"])
def save_question_set(subject_id, set_id):
    """Save a set's details. Replies with JSON."""
    get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", qset["title"])).strip()[:200] or "Untitled set"
    category = data.get("category", qset["category"])
    subtopic_id = data.get("subtopic_id", qset["subtopic_id"])
    if category not in ERROR_CATEGORIES or not isinstance(subtopic_id, int):
        return jsonify(saved=False, error="Unknown choice."), 400
    get_subtopic(subject_id, subtopic_id)
    pdf_ids = {r["id"] for r in pdf_resources(subject_id)}
    questions_id = data.get("questions_resource_id", qset["questions_resource_id"])
    # Answers: the page sends null for "in the questions PDF". If it isn't
    # sent at all, keep things as they are.
    if "answers_resource_id" in data:
        answers_id = data["answers_resource_id"]
        answers_same = 1 if answers_id is None else 0
    else:
        answers_id, answers_same = qset["answers_resource_id"], qset["answers_same"]
    if questions_id not in pdf_ids or (answers_id is not None and answers_id not in pdf_ids):
        # (Keeping a PDF that's now in the Bin is allowed: it's what's saved.)
        if questions_id != qset["questions_resource_id"] or answers_id != qset["answers_resource_id"]:
            return jsonify(saved=False, error="Choose a PDF from your resources."), 400
    connection = get_connection()
    connection.execute(
        "UPDATE question_sets SET title = ?, category = ?, subtopic_id = ?, questions_resource_id = ?, "
        "answers_resource_id = ?, answers_same = ?, last_edited_at = ? WHERE id = ?",
        (title, category, subtopic_id, questions_id, answers_id, answers_same, now_for_saving(), set_id),
    )
    connection.commit()
    connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()),
                   # True if a PDF changed: the page reloads to show it
                   reload=(questions_id, answers_id, answers_same)
                   != (qset["questions_resource_id"], qset["answers_resource_id"], qset["answers_same"]))


def next_label(label):
    """A guess at the next question's label: "3" -> "4". Anything else
    (e.g. "3(a)") is left for you to type: ""."""
    return str(int(label) + 1) if label.strip().isdigit() else ""


# "+ Add question": a new row at the end, copying the last row's pages and
# subtopic (questions often share pages), so filling in a paper is quick.
@app.route("/subjects/<int:subject_id>/training/<int:set_id>/questions/new", methods=["POST"])
def new_set_question(subject_id, set_id):
    """Add a question to a set. Replies with it as JSON."""
    get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    questions = set_questions_of(set_id)
    last = questions[-1] if questions else None
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO set_questions (set_id, position, label, q_from, q_to, a_from, a_to, subtopic_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (set_id, (last["position"] + 1) if last else 1,
         next_label(last["label"]) if last else "1",
         last["q_to"] or last["q_from"] if last else 1, None,
         last["a_to"] or last["a_from"] if last else None, None,
         last["subtopic_id"] if last else qset["subtopic_id"], now_for_saving()),
    )
    connection.commit()
    new_id = cursor.lastrowid
    connection.close()
    return jsonify(saved=True, item=question_item(subject_id, get_set_question(subject_id, new_id)))


# "✓ Use these" after "🔍 Find questions" (question_finder.js) sends
# {"questions": [{"label": "1.1", "marks": 2, "q_from": 2, "q_to": 2,
#   "a_from": 3, "a_to": 3, "group_label": "1",
#   "stem": {"page": 2, "top": 0.1, "bottom": 0.3} or null,
#   "answer_text": "..."}, ...]}
@app.route("/subjects/<int:subject_id>/training/<int:set_id>/questions/found", methods=["POST"])
def add_found_questions(subject_id, set_id):
    """Add the questions the finder found, after any already in the set.
    A label that's already in the table is SKIPPED, so nothing you've set
    up or marked is ever changed. Each new one goes in the set's main
    subtopic (change it in the table). Replies with how many were added."""
    get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    found = (request.get_json(silent=True) or {}).get("questions")
    if not isinstance(found, list) or len(found) > 300:
        return jsonify(error="Nothing to add."), 400

    def whole(value):
        """A whole number of 1 or more, or None (anything else)."""
        return value if isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 9999 else None

    def fraction(value):
        """A number from 0 to 1 (how far down a page), or None."""
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and 0 <= value <= 1 else None

    # Labels compared without spaces or capitals ("1 (a)" = "1(a)")
    same = lambda text: re.sub(r"\s+", "", text).lower()
    questions = set_questions_of(set_id)
    taken = {same(q["label"]) for q in questions}
    position = max([q["position"] for q in questions], default=0)
    added = 0
    connection = get_connection()
    for item in found:
        if not isinstance(item, dict):
            continue
        label = str(item.get("label", "")).strip()[:40]
        if not label or same(label) in taken:
            continue
        taken.add(same(label))
        position += 1
        # 📌 Context strips: each {page, top, bottom}, checked; at most 8
        strips = []
        for strip in (item.get("strips") if isinstance(item.get("strips"), list) else [])[:8]:
            if isinstance(strip, dict) and whole(strip.get("page")) and fraction(strip.get("top")) is not None \
                    and fraction(strip.get("bottom")) is not None and strip["bottom"] > strip["top"]:
                strips.append({"page": strip["page"], "top": float(strip["top"]), "bottom": float(strip["bottom"])})
        stem = strips[0] if strips else {}
        connection.execute(
            "INSERT INTO set_questions (set_id, position, label, marks, q_from, q_to, a_from, a_to, subtopic_id, "
            "                           created_at, group_label, stem_page, stem_top, stem_bottom, answer_text, "
            "                           context_strips, context_text) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (set_id, position, label, whole(item.get("marks")), whole(item.get("q_from")), whole(item.get("q_to")),
             whole(item.get("a_from")), whole(item.get("a_to")), qset["subtopic_id"], now_for_saving(),
             str(item.get("group_label", ""))[:40] or None,
             whole(stem.get("page")), fraction(stem.get("top")), fraction(stem.get("bottom")),
             str(item.get("answer_text", ""))[:5000] or None,
             json.dumps(strips) if strips else None,
             # 🤖 from a chatbot: the information needed, as text
             str(item.get("context_text", ""))[:5000].strip() or None),
        )
        added += 1
    # One-click start: the labels that were LEFT OUT because they need
    # checking (sent only by the automatic start), for the working
    # screen's "⚠ need checking" banner
    checking = (request.get_json(silent=True) or {}).get("checking")
    if isinstance(checking, list):
        labels = [str(label).strip()[:40] for label in checking[:300] if str(label).strip()]
        connection.execute("UPDATE question_sets SET checking_labels = ? WHERE id = ?",
                           (json.dumps(labels) if labels else None, set_id))
    connection.execute("UPDATE question_sets SET last_edited_at = ? WHERE id = ?", (now_for_saving(), set_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True, added=added)


def labels_to_check(qset, questions):
    """The labels the one-click start left out (they need checking) that
    still aren't in the set. They disappear by themselves once added on
    the Set up page (by 🔍 Find questions or by hand)."""
    try:
        labels = json.loads(qset["checking_labels"] or "[]")
    except ValueError:
        return []
    same = lambda text: re.sub(r"\s+", "", text).lower()
    in_set = {same(q["label"]) for q in questions}
    return [label for label in labels if same(label) not in in_set]


def get_set_question(subject_id, question_id):
    """Find a question (of a set in this subject), or show 404."""
    connection = get_connection()
    row = connection.execute(
        "SELECT set_questions.* FROM set_questions "
        "JOIN question_sets ON set_questions.set_id = question_sets.id "
        "WHERE set_questions.id = ? AND question_sets.subject_id = ?",
        (question_id, subject_id),
    ).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


# Autosave for one question row (label, marks, pages, subtopic).
@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/save", methods=["POST"])
def save_set_question(subject_id, question_id):
    """Save one question. Pages and marks must be whole numbers of 1 or
    more (empty is allowed while you're filling it in). Replies with what
    it still needs."""
    get_subject(subject_id)
    question = get_set_question(subject_id, question_id)
    data = request.get_json(silent=True) or {}

    def whole_number(value):
        """1 or more as a number; empty (None) for anything else."""
        try:
            number = int(value)
        except (TypeError, ValueError):
            return None
        return number if 1 <= number <= 9999 else None

    new = dict(question)
    new["label"] = str(data.get("label", question["label"]))[:40]
    for field in ("marks", "q_from", "q_to", "a_from", "a_to"):
        if field in data:
            new[field] = whole_number(data[field])
    # A "to" page before its "from" page makes no sense: treat it as empty.
    for start, end in (("q_from", "q_to"), ("a_from", "a_to")):
        if new[start] and new[end] and new[end] < new[start]:
            new[end] = None
    if "subtopic_id" in data:
        if not isinstance(data["subtopic_id"], int):
            return jsonify(saved=False, error="Unknown subtopic."), 400
        new["subtopic_id"] = get_subtopic(subject_id, data["subtopic_id"])["id"]
    connection = get_connection()
    connection.execute(
        "UPDATE set_questions SET label = ?, marks = ?, q_from = ?, q_to = ?, a_from = ?, a_to = ?, "
        "subtopic_id = ? WHERE id = ?",
        (new["label"], new["marks"], new["q_from"], new["q_to"], new["a_from"], new["a_to"],
         new["subtopic_id"], question_id),
    )
    # A question moved to another subtopic takes its meta-questions with it
    # (like moving a note).
    if new["subtopic_id"] != question["subtopic_id"]:
        connection.execute("UPDATE meta_questions SET subtopic_id = ? WHERE set_question_id = ?",
                           (new["subtopic_id"], question_id))
    connection.execute("UPDATE question_sets SET last_edited_at = ? WHERE id = ?",
                       (now_for_saving(), question["set_id"]))
    connection.commit()
    connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()), missing=question_missing(new))


@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/delete", methods=["POST"])
def delete_set_question(subject_id, question_id):
    """Remove a question from its set (asked first, on the page, which
    warns if it has been marked: its attempts are deleted with it)."""
    get_subject(subject_id)
    get_set_question(subject_id, question_id)
    connection = get_connection()
    connection.execute("DELETE FROM set_questions WHERE id = ?", (question_id,))
    connection.commit()
    connection.close()
    return jsonify(deleted=True)


# --- TG2: the working screen ---

def sitting_progress(sitting_id):
    """What's been done in a sitting, for carrying on: the answers revealed
    in it, each question's latest mark in it, and each question's last mark
    BEFORE it (for the tabs). Gives (revealed ids, {id: attempt}, {id: attempt})."""
    connection = get_connection()
    revealed_ids = [r["question_id"] for r in connection.execute(
        "SELECT question_id FROM sitting_reveals WHERE sitting_id = ?", (sitting_id,))]
    sitting_marks = {}
    for attempt in connection.execute("SELECT * FROM question_attempts WHERE sitting_id = ? ORDER BY attempted_at, id",
                                      (sitting_id,)):
        sitting_marks[attempt["question_id"]] = attempt   # later ones replace earlier ones
    connection.close()
    # Your last result BEFORE this sitting, for each question's tab.
    connection = get_connection()
    latest = {}
    for attempt in connection.execute(
            "SELECT * FROM question_attempts WHERE sitting_id IS NOT ? ORDER BY attempted_at, id", (sitting_id,)):
        latest[attempt["question_id"]] = attempt
    connection.close()
    return revealed_ids, sitting_marks, latest


@app.route("/subjects/<int:subject_id>/training/<int:set_id>")
def question_set_page(subject_id, set_id):
    """Work through a question set: the question on one side, its answer on
    the other, one question at a time (static/js/training_work.js).
    Only questions that are fully set up are shown."""
    subject = get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    if qset["deleted_at"]:
        return redirect(url_for("training_bin", subject_id=subject_id))
    questions = set_questions_of(set_id)
    ready = [q for q in questions if not question_missing(q)]
    # TG5: ?review=1 is 📖 Review mode: only the questions you've already
    # marked, with their answers shown, and no marking (and no sitting).
    review = request.args.get("review") == "1"
    if review:
        marked_before = latest_attempts([q["id"] for q in ready])
        ready = [q for q in ready if q["id"] in marked_before]

    # --- Which sitting (TG4b) ---
    #   ?sitting=continue  carry on with the unfinished one
    #   ?sitting=new       finish that one, and start a new one
    #   neither            if there's unfinished work, ASK which you want
    choice = request.args.get("sitting", "")
    sitting = None if review else open_sitting(set_id)   # review mode has no sitting
    if sitting and sitting_has_work(sitting["id"]) and choice != "continue":
        if choice != "new":
            # Show just the "Continue / Start a new sitting" choice.
            current = next((q for q in questions if q["id"] == sitting["current_question_id"]), None)
            connection = get_connection()
            marked = connection.execute("SELECT COUNT(DISTINCT question_id) FROM question_attempts WHERE sitting_id = ?",
                                        (sitting["id"],)).fetchone()[0]
            connection.close()
            return render_template("training_work.html", subject=subject, qset=qset, ask=True,
                                   # just for the heading ("4 questions · 1 not set up yet")
                                   questions=[{"label": q["label"]} for q in ready],
                                   not_ready=len(questions) - len(ready),
                                   checking=labels_to_check(qset, questions),
                                   unfinished={"last_active": sitting["last_active_at"],
                                               "label": current["label"] if current else None,
                                               "marked": marked, "total": len(ready)})
        connection = get_connection()
        connection.execute("UPDATE sittings SET finished_at = ? WHERE id = ?", (now_for_saving(), sitting["id"]))
        connection.commit()
        connection.close()
        sitting = None
    if sitting is None and not review:
        # A new sitting. (An unfinished one with nothing done in it is simply
        # reused, so opening the page doesn't pile up empty sittings.)
        now = now_for_saving()
        connection = get_connection()
        cursor = connection.execute("INSERT INTO sittings (set_id, started_at, last_active_at) VALUES (?, ?, ?)",
                                    (set_id, now, now))
        connection.commit()
        sitting = connection.execute("SELECT * FROM sittings WHERE id = ?", (cursor.lastrowid,)).fetchone()
        connection.close()
    # What was already done in this sitting: the answers revealed, and each
    # question's latest mark in it.
    # (Review mode: every answer shown, no marks this "sitting", and each
    # question's last mark on its tab.)
    if review:
        revealed_ids = [q["id"] for q in ready]
        sitting_marks = {}
        latest = marked_before
    else:
        revealed_ids, sitting_marks, latest = sitting_progress(sitting["id"])
    # Each question's meta-questions (TG4a), by question id and side.
    connection = get_connection()
    meta_rows_here = connection.execute(
        META_SELECT + "WHERE sq.set_id = ? AND meta_questions.deleted_at IS NULL "
        "ORDER BY meta_questions.created_at, meta_questions.id",
        (set_id,),
    ).fetchall()
    connection.close()
    metas = {}   # (question id, "question" or "answer") -> [meta-questions]
    for row in meta_rows_here:
        metas.setdefault((row["set_question_id"], row["set_question_side"]), []).append(meta_item(subject_id, row))

    def file_url(resource_id, deleted):
        if resource_id and not deleted:
            return url_for("resource_file", subject_id=subject_id, resource_id=resource_id)
        return None
    questions_url = file_url(qset["questions_resource_id"], qset["questions_deleted"])
    # Answers in the same PDF: use the questions PDF for them too.
    answers_url = questions_url if qset["answers_same"] else file_url(qset["answers_resource_id"],
                                                                       qset["answers_deleted"])
    return render_template(
        "training_work.html",
        subject=subject,
        qset=qset,
        # Just what the screen needs about each question
        questions=[{"id": q["id"], "label": q["label"], "marks": q["marks"],
                    "q_from": q["q_from"], "q_to": q["q_to"] or q["q_from"],
                    "a_from": q["a_from"], "a_to": q["a_to"] or q["a_from"],
                    "subtopic": q["subtopic_name"],
                    # Your last result before this sitting (or None)
                    "last": attempt_result(subject_id, latest[q["id"]]) if q["id"] in latest else None,
                    "attempt_url": url_for("save_attempt", subject_id=subject_id, question_id=q["id"]),
                    # TG4a: notes, and where to save them
                    "question_notes": q["question_notes"],
                    "answer_notes": q["answer_notes"],
                    "notes_edited": uk_datetime(q["notes_edited_at"]) if q["notes_edited_at"] else "",
                    "notes_url": url_for("save_question_notes", subject_id=subject_id, question_id=q["id"]),
                    "image_url": url_for("upload_question_snapshot", subject_id=subject_id, question_id=q["id"]),
                    # TG6b: where its question's opening information is, so
                    # a picture of it can be cut out for the 📌 Context box
                    "strips": context_strips_of(q),
                    # TG4b: its cues, and where to add one
                    "subtopic_id": q["subtopic_id"],
                    "cues": question_cues(subject_id, q["id"]),
                    "cue_url": url_for("add_question_cue", subject_id=subject_id, question_id=q["id"]),
                    "cue_image_url": url_for("upload_cue_image", subject_id=subject_id, question_id=q["id"])}
                   for q in ready],
        # TG4b: this sitting, and what's already been done in it
        sitting={
            "review": review,
            "id": sitting["id"] if sitting else None,
            "revealed": revealed_ids,
            "marked": {q_id: attempt_result(subject_id, a) for q_id, a in sitting_marks.items()},
            "start": next((i for i, q in enumerate(ready) if sitting and q["id"] == sitting["current_question_id"]), 0),
            # (None in review mode: nothing about the sitting is saved)
            "reveal_url": url_for("sitting_reveal", subject_id=subject_id, sitting_id=sitting["id"]) if sitting else None,
            "current_url": url_for("sitting_current", subject_id=subject_id, sitting_id=sitting["id"]) if sitting else None,
            "finish_url": url_for("sitting_finish", subject_id=subject_id, sitting_id=sitting["id"]) if sitting else None,
            "continued": choice == "continue",
        },
        not_ready=len(questions) - len(ready),
        # One-click start: questions left out because they need checking
        checking=labels_to_check(qset, questions),
        # Meta-questions for each question's two sides (the template draws
        # their boxes), and every one of them in one list (for meta_setup.html)
        metas=metas,
        meta_items=[item for items in metas.values() for item in items],
        tree=get_folder_tree(subject_id),
        questions_url=questions_url,
        answers_url=answers_url,
    )


# --- TG3: marking --------------------------------------------------------------------
# After revealing an answer you give yourself marks. Each time is saved as
# an ATTEMPT (question_attempts). A cross (any mark lost) goes into the
# Error log automatically, with pictures ("snapshots") of the question and
# mark scheme pages, which training_work.js makes with PDF.js and uploads.

# The address of a snapshot this app saved (save_uploaded_image puts every
# image in uploads/note-images/ under a random 32-letter name). Only these
# are accepted, so nothing else can be slipped into an Error log entry.
SNAPSHOT_ADDRESS = re.compile(r"/uploads/note-images/[0-9a-f]{32}\.(?:jpg|jpeg|png)")


def get_question_with_set(subject_id, question_id):
    """A question plus its set's title, category and whether the set is in
    the Bin. 404 if it isn't in this subject."""
    connection = get_connection()
    row = connection.execute(
        "SELECT set_questions.*, question_sets.title AS set_title, question_sets.category AS set_category, "
        "       question_sets.deleted_at AS set_deleted "
        "FROM set_questions JOIN question_sets ON set_questions.set_id = question_sets.id "
        "WHERE set_questions.id = ? AND question_sets.subject_id = ?",
        (question_id, subject_id),
    ).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


def latest_attempts(question_ids):
    """Each question's most recent attempt: {question id: attempt row}."""
    if not question_ids:
        return {}
    connection = get_connection()
    rows = connection.execute(
        f"SELECT * FROM question_attempts WHERE question_id IN ({', '.join('?' for _ in question_ids)}) "
        "ORDER BY attempted_at, id",
        list(question_ids),
    ).fetchall()
    connection.close()
    latest = {}
    for row in rows:
        latest[row["question_id"]] = row   # later rows replace earlier ones
    return latest


def attempt_result(subject_id, attempt):
    """An attempt as the working screen shows it."""
    entry_url = None
    entry = None
    if attempt["error_entry_id"]:
        connection = get_connection()
        entry = connection.execute("SELECT * FROM error_entries WHERE id = ? AND deleted_at IS NULL",
                                   (attempt["error_entry_id"],)).fetchone()
        connection.close()
        if entry:
            entry_url = url_for("error_entry", subject_id=subject_id, entry_id=attempt["error_entry_id"])
    return {
        # TG4b: the Error log entry's model answer and trigger (written in
        # the Model answer tab), and where to save them and upload pictures
        "model_answer": entry["model_answer"] if entry else "",
        "trigger_note": entry["trigger_note"] if entry else "",
        "entry_save_url": url_for("save_error_entry", subject_id=subject_id, entry_id=entry["id"]) if entry else "",
        "entry_image_url": url_for("upload_entry_image", subject_id=subject_id, entry_id=entry["id"]) if entry else "",
        "id": attempt["id"],
        "correct": bool(attempt["correct"]),
        "marks_scored": attempt["marks_scored"],
        "marks_available": attempt["marks_available"],
        "is_first": bool(attempt["is_first"]),
        "when": uk_datetime(attempt["attempted_at"]),
        "entry_url": entry_url,
        "change_url": url_for("change_attempt", subject_id=subject_id, attempt_id=attempt["id"]),
    }


def snapshot_html(caption, addresses):
    """Editor HTML for an Error log entry: a line of text, then the snapshot
    pictures (full width). Every part is made safe with escape(), and only
    addresses that match SNAPSHOT_ADDRESS are used."""
    pictures = "".join(f'<img src="{escape(a)}" data-size="full">'
                       for a in addresses if isinstance(a, str) and SNAPSHOT_ADDRESS.fullmatch(a))
    return f"<p>{escape(caption)}</p>{pictures}"


# Lines in a mark scheme row that are instructions for the MARKER, not
# answers, e.g. "1 mark for each correct point", "award 2 marks if...",
# "max 3", "ignore units", "do not accept...", "reject...", "M1 for...". The 📌 Context
# box only shows the answers, so these are left out.
# Also lines that start with a marking code: M1, A1, B1, dM1, A1ft, SC...
MARKER_ONLY = re.compile(r"^(\d+\s+marks?\b|marks?\s+for\b|award\b|max(imum)?\b|ignore\b|do not (accept|allow)\b|reject\b"
                         r"|d?[MAB]\d+(ft)?\b(?!\s*=)|SC\s?\d*\b)", re.I)


def context_strips_of(question):
    """Where a question's 📌 Context is on the paper, as a list of strips
    {page, top, bottom} (empty if it has none). Questions found before
    context_strips existed have just the one stem strip."""
    try:
        strips = json.loads(question["context_strips"] or "[]")
    except ValueError:
        strips = []
    if not strips and question["stem_page"] and question["stem_top"] is not None and question["stem_bottom"]:
        strips = [{"page": question["stem_page"], "top": question["stem_top"], "bottom": question["stem_bottom"]}]
    return strips


def context_html(connection, question, stem_image):
    """The 📌 Context for a part of a question (TG6b), as editor HTML, or ""
    if it doesn't need one. It's READ-ONLY (the user's choice: "the answers
    are the answers"), so it's only ever shown, never edited:
      - the question's opening information: stem_image, a picture cut from
        the paper by training_work.js (only an address that matches
        SNAPSHOT_ADDRESS is used),
      - then each EARLIER part's answer from the mark scheme (only the
        answers, not the earlier questions themselves).
    Every piece of text is made safe with escape()."""
    if not question["group_label"]:
        return ""   # not a part (or set up by hand): no context
    earlier = connection.execute(
        "SELECT label, answer_text FROM set_questions WHERE set_id = ? AND group_label = ? AND position < ? "
        "ORDER BY position, id",
        (question["set_id"], question["group_label"], question["position"])).fetchall()
    html_parts = []
    if isinstance(stem_image, str) and SNAPSHOT_ADDRESS.fullmatch(stem_image):
        html_parts.append(f"<p>Question {escape(question['group_label'])}: the information you need</p>"
                          f'<img src="{escape(stem_image)}" data-size="full">')
    elif question["context_text"]:
        # No picture (set up with a chatbot): the chatbot's text instead,
        # each line on its own line, all made safe
        lines = [escape(line) for line in question["context_text"].splitlines() if line.strip()]
        html_parts.append(f"<p>Question {escape(question['group_label'])}: the information you need</p>"
                          f"<p>{Markup('<br>').join(lines)}</p>")
    # Each earlier part's answer lines, made safe (leaving out the lines that
    # are only for the marker). A mark scheme whose tables are PICTURES has
    # no text to read, so some (or all) can be empty.
    answers = []
    for part in earlier:
        lines = [escape(line) for line in (part["answer_text"] or "").splitlines()
                 if line.strip() and not MARKER_ONLY.match(line.strip())]
        if lines:
            answers.append(f"<p><strong>{escape(part['label'])}:</strong> {Markup('<br>').join(lines)}</p>")
    if answers:
        html_parts.append("<p><strong>The earlier parts' answers (from the mark scheme):</strong></p>")
        html_parts.extend(answers)
    elif earlier:
        html_parts.append("<p><em>The earlier parts' answers couldn't be read: this mark scheme's answers "
                          "are pictures, not text.</em></p>")
    return "".join(html_parts)


def entry_for_cross(connection, question, marks_scored, question_images, answer_images, stem_image=None):
    """The Error log entry for a cross. If this question already has one
    (from an earlier attempt, and not in the Bin), link to that instead of
    making a duplicate. Gives (entry id, True if it was made just now).
    stem_image: the picture of the question's opening information, for the
    entry's 📌 Context (TG6b)."""
    context = context_html(connection, question, stem_image)
    existing = connection.execute(
        "SELECT error_entries.id, error_entries.context FROM question_attempts "
        "JOIN error_entries ON question_attempts.error_entry_id = error_entries.id "
        "WHERE question_attempts.question_id = ? AND error_entries.deleted_at IS NULL "
        "ORDER BY question_attempts.attempted_at DESC LIMIT 1",
        (question["id"],),
    ).fetchone()
    if existing:
        # An older entry made before 📌 Context existed gets one now.
        if context and not existing["context"]:
            connection.execute("UPDATE error_entries SET context = ? WHERE id = ?", (context, existing["id"]))
        elif stem_image:
            remove_unused_images(connection, snapshot_html("", [stem_image]))
        # The new snapshots aren't needed: delete their files (unless
        # something else happens to use them).
        unused = snapshot_html("", list(question_images) + list(answer_images))
        remove_unused_images(connection, unused)
        return existing["id"], False

    # e.g. "June 2023 Paper 1 · Q1(b)" (used as the entry's Source too)
    source = f"{question['set_title']} · Q{question['label']}"
    pages = lambda first, last: f"page {first}" if not last or last == first else f"pages {first}–{last}"
    now = now_for_saving()
    cursor = connection.execute(
        "INSERT INTO error_entries (subtopic_id, category, source, marks_scored, marks_available, "
        "                           question, mark_scheme, created_at, last_edited_at, context) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (question["subtopic_id"], question["set_category"], source[:200], marks_scored, question["marks"],
         snapshot_html(f"From {source}, {pages(question['q_from'], question['q_to'])}:", question_images),
         snapshot_html(f"Mark scheme, {pages(question['a_from'], question['a_to'])}:", answer_images),
         now, now, context or None),
    )
    return cursor.lastrowid, True


def read_marks(data, question):
    """The marks from the page, as a whole number from 0 to the question's
    marks, or None if it isn't one."""
    try:
        marks = int(data.get("marks_scored"))
    except (TypeError, ValueError):
        return None
    return marks if 0 <= marks <= question["marks"] else None


# Snapshots: training_work.js uploads each picture here first (the same
# checks and folder as images pasted into notes).
@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/images", methods=["POST"])
def upload_question_snapshot(subject_id, question_id):
    get_subject(subject_id)
    get_question_with_set(subject_id, question_id)
    return save_uploaded_image()


# Marking a question. training_work.js sends JSON:
#   {"marks_scored": 3, "question_images": [...], "answer_images": [...],
#    "stem_image": "..."}
# (the images only for a cross; stem_image only for a part of a question,
# for its 📌 Context box).
@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/attempt", methods=["POST"])
def save_attempt(subject_id, question_id):
    """Save an attempt. A cross also makes (or links) an Error log entry."""
    get_subject(subject_id)
    question = get_question_with_set(subject_id, question_id)
    if question["set_deleted"] or question_missing(question):
        abort(400)
    data = request.get_json(silent=True) or {}
    marks = read_marks(data, question)
    if marks is None:
        return jsonify(saved=False, error=f"Choose a mark from 0 to {question['marks']}."), 400
    correct = marks == question["marks"]
    # The sitting it's given in (TG4b), checked to be this set's.
    sitting_id = data.get("sitting_id")
    if isinstance(sitting_id, int):
        if get_sitting(subject_id, sitting_id)["set_id"] != question["set_id"]:
            abort(400)
    else:
        sitting_id = None

    connection = get_connection()
    # Your FIRST attempt at this question: no marks before it, AND you hadn't
    # already seen its answer in an earlier sitting (revealing it counts as
    # seeing it, even if you didn't mark it then).
    seen_before = connection.execute(
        "SELECT 1 FROM sitting_reveals WHERE question_id = ? AND sitting_id IS NOT ?",
        (question_id, sitting_id)).fetchone()
    first = connection.execute("SELECT COUNT(*) FROM question_attempts WHERE question_id = ?",
                               (question_id,)).fetchone()[0] == 0 and not seen_before
    entry_id, created = (None, False)
    if not correct:
        entry_id, created = entry_for_cross(connection, question, marks,
                                            data.get("question_images") or [], data.get("answer_images") or [],
                                            # TG6b: the picture for the 📌 Context box
                                            data.get("stem_image"))
    cursor = connection.execute(
        "INSERT INTO question_attempts (question_id, marks_scored, marks_available, correct, is_first, "
        "                               attempted_at, error_entry_id, entry_created, sitting_id) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (question_id, marks, question["marks"], int(correct), int(first), now_for_saving(),
         entry_id, int(created), sitting_id),
    )
    if sitting_id:
        touch_sitting(connection, sitting_id, question_id)
    attempt = connection.execute("SELECT * FROM question_attempts WHERE id = ?", (cursor.lastrowid,)).fetchone()
    connection.commit()
    connection.close()
    return jsonify(saved=True, result=attempt_result(subject_id, attempt), entry_created=created)


# --- TG4a: notes on a question ---
# training_work.js sends {"question_notes": "<p>...</p>"} or
# {"answer_notes": "<p>...</p>"} (or both).
@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/notes", methods=["POST"])
def save_question_notes(subject_id, question_id):
    """Save a question's notes (on the question and/or on its answer)."""
    get_subject(subject_id)
    question = get_question_with_set(subject_id, question_id)
    data = request.get_json(silent=True) or {}
    question_notes = str(data.get("question_notes", question["question_notes"]))[:2_000_000]
    answer_notes = str(data.get("answer_notes", question["answer_notes"]))[:2_000_000]
    edited = question["notes_edited_at"]
    if (question_notes, answer_notes) != (question["question_notes"], question["answer_notes"]):
        edited = now_for_saving()
        connection = get_connection()
        connection.execute(
            "UPDATE set_questions SET question_notes = ?, answer_notes = ?, notes_edited_at = ? WHERE id = ?",
            (question_notes, answer_notes, edited, question_id),
        )
        connection.commit()
        connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()),
                   edited=uk_datetime(edited) if edited else "")


# "Change mark", for a mis-click in the same sitting. Only the question's
# LATEST attempt can be changed (so your history can't be rewritten).
@app.route("/subjects/<int:subject_id>/training/attempts/<int:attempt_id>/change", methods=["POST"])
def change_attempt(subject_id, attempt_id):
    """Change an attempt's marks, and fix its Error log entry to match."""
    get_subject(subject_id)
    connection = get_connection()
    attempt = connection.execute("SELECT * FROM question_attempts WHERE id = ?", (attempt_id,)).fetchone()
    connection.close()
    if attempt is None:
        abort(404)
    question = get_question_with_set(subject_id, attempt["question_id"])   # 404 if another subject's
    if latest_attempts([question["id"]])[question["id"]]["id"] != attempt_id:
        return jsonify(saved=False, error="Only your latest mark can be changed."), 400
    data = request.get_json(silent=True) or {}
    marks = read_marks(data, question)
    if marks is None:
        return jsonify(saved=False, error=f"Choose a mark from 0 to {question['marks']}."), 400
    correct = marks == attempt["marks_available"]

    connection = get_connection()
    entry_id, created = attempt["error_entry_id"], bool(attempt["entry_created"])
    if correct and entry_id:
        # Now full marks: an entry THIS attempt made goes to the Bin (it can
        # be restored from there); a linked older entry is just unlinked.
        if created:
            connection.execute("UPDATE error_entries SET deleted_at = ? WHERE id = ?", (now_for_saving(), entry_id))
        entry_id, created = None, False
    elif not correct and not entry_id:
        entry_id, created = entry_for_cross(connection, question, marks,
                                            data.get("question_images") or [], data.get("answer_images") or [],
                                            # TG6b: the picture for the 📌 Context box
                                            data.get("stem_image"))
    elif not correct and created:
        # Still a cross: keep the entry's marks up to date.
        connection.execute("UPDATE error_entries SET marks_scored = ? WHERE id = ?", (marks, entry_id))
    connection.execute(
        "UPDATE question_attempts SET marks_scored = ?, correct = ?, error_entry_id = ?, entry_created = ? WHERE id = ?",
        (marks, int(correct), entry_id, int(created), attempt_id),
    )
    attempt = connection.execute("SELECT * FROM question_attempts WHERE id = ?", (attempt_id,)).fetchone()
    connection.commit()
    connection.close()
    return jsonify(saved=True, result=attempt_result(subject_id, attempt))


# --- TG4b: sittings, cues, model answers, and "can't move on until" ---------------
# A SITTING is one go at a question set. It remembers the question you're
# on, the answers you've revealed and the marks you've given, so you can
# "Continue where you left off". Revealing an answer counts as having seen
# it: your next mark for that question then isn't a first attempt.

def get_sitting(subject_id, sitting_id):
    """A sitting in this subject (404 if not)."""
    connection = get_connection()
    row = connection.execute(
        "SELECT sittings.* FROM sittings JOIN question_sets ON sittings.set_id = question_sets.id "
        "WHERE sittings.id = ? AND question_sets.subject_id = ?",
        (sitting_id, subject_id),
    ).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


def open_sitting(set_id):
    """The set's unfinished sitting (the newest), or None."""
    connection = get_connection()
    row = connection.execute(
        "SELECT * FROM sittings WHERE set_id = ? AND finished_at IS NULL ORDER BY id DESC LIMIT 1",
        (set_id,),
    ).fetchone()
    connection.close()
    return row


def sitting_has_work(sitting_id):
    """True if anything was done in a sitting (an answer revealed or a mark)."""
    connection = get_connection()
    found = connection.execute(
        "SELECT 1 FROM sitting_reveals WHERE sitting_id = ? "
        "UNION SELECT 1 FROM question_attempts WHERE sitting_id = ?",
        (sitting_id, sitting_id),
    ).fetchone()
    connection.close()
    return bool(found)


def touch_sitting(connection, sitting_id, question_id=None):
    """Note that something just happened in a sitting (and, if given, which
    question you're on now)."""
    if question_id:
        connection.execute("UPDATE sittings SET last_active_at = ?, current_question_id = ? WHERE id = ?",
                           (now_for_saving(), question_id, sitting_id))
    else:
        connection.execute("UPDATE sittings SET last_active_at = ? WHERE id = ?", (now_for_saving(), sitting_id))


def question_cues(subject_id, question_id):
    """The quiz cards made as cues from a question (not in the Bin), each as
    {"label": "Flashcards › Mitosis: What is…", "url": <its page>}."""
    connection = get_connection()
    cards = connection.execute(
        "SELECT quiz_cards.id, quiz_cards.area, quiz_cards.front, quiz_cards.created_at, "
        "       subtopics.name AS subtopic_name "
        "FROM quiz_cards JOIN subtopics ON quiz_cards.subtopic_id = subtopics.id "
        "WHERE quiz_cards.from_question_id = ? AND quiz_cards.deleted_at IS NULL "
        "ORDER BY quiz_cards.created_at, quiz_cards.id",
        (question_id,),
    ).fetchall()
    connection.close()
    return [{"label": f"{QUIZ_AREAS.get(c['area'], c['area'])} › {c['subtopic_name']}: {short(c['front'], 60)}",
             "url": url_for("quiz_card", subject_id=subject_id, card_id=c["id"]),
             "created": uk_datetime(c["created_at"])} for c in cards]


def question_still_needs(connection, sitting_id, question_id):
    """What a REVEALED question still needs before you can move on (your
    spec's rules), e.g. ["a mark", "an answer to 1 meta-question"].
    An empty list means it's done. The working screen keeps its own live
    copy of this checklist; this is the server's check, used when a sitting
    is finished."""
    needs = []
    attempt = connection.execute(
        "SELECT * FROM question_attempts WHERE sitting_id = ? AND question_id = ? "
        "ORDER BY attempted_at DESC, id DESC LIMIT 1",
        (sitting_id, question_id),
    ).fetchone()
    if attempt is None:
        return ["a mark"]
    unanswered = sum(1 for m in connection.execute(
        "SELECT answer FROM meta_questions WHERE set_question_id = ? AND deleted_at IS NULL", (question_id,))
        if not has_content(m["answer"]))
    if unanswered:
        needs.append(f"an answer to {unanswered} meta-question{'' if unanswered == 1 else 's'}")
    if not attempt["correct"]:
        cues = connection.execute("SELECT COUNT(*) FROM quiz_cards WHERE from_question_id = ? AND deleted_at IS NULL",
                                  (question_id,)).fetchone()[0]
        if not cues:
            needs.append("a cue")
        entry = connection.execute("SELECT model_answer FROM error_entries WHERE id = ? AND deleted_at IS NULL",
                                   (attempt["error_entry_id"],)).fetchone() if attempt["error_entry_id"] else None
        if entry is None or not has_content(entry["model_answer"]):
            needs.append("a model answer")
    return needs


@app.route("/subjects/<int:subject_id>/training/sittings/<int:sitting_id>/reveal", methods=["POST"])
def sitting_reveal(subject_id, sitting_id):
    """Note that an answer was revealed in this sitting. JSON {"question_id": 3}."""
    sitting = get_sitting(subject_id, sitting_id)
    question_id = (request.get_json(silent=True) or {}).get("question_id")
    if not isinstance(question_id, int):
        abort(400)
    question = get_question_with_set(subject_id, question_id)
    if question["set_id"] != sitting["set_id"]:
        abort(400)
    connection = get_connection()
    # INSERT OR IGNORE: if it's already noted for this sitting, do nothing.
    connection.execute("INSERT OR IGNORE INTO sitting_reveals (sitting_id, question_id, revealed_at) VALUES (?, ?, ?)",
                       (sitting_id, question_id, now_for_saving()))
    touch_sitting(connection, sitting_id, question_id)
    connection.commit()
    connection.close()
    return jsonify(saved=True)


@app.route("/subjects/<int:subject_id>/training/sittings/<int:sitting_id>/current", methods=["POST"])
def sitting_current(subject_id, sitting_id):
    """Remember which question you're on. JSON {"question_id": 3}."""
    sitting = get_sitting(subject_id, sitting_id)
    question_id = (request.get_json(silent=True) or {}).get("question_id")
    if not isinstance(question_id, int):
        abort(400)
    question = get_question_with_set(subject_id, question_id)
    if question["set_id"] != sitting["set_id"]:
        abort(400)
    connection = get_connection()
    touch_sitting(connection, sitting_id, question_id)
    connection.commit()
    connection.close()
    return jsonify(saved=True)


@app.route("/subjects/<int:subject_id>/training/sittings/<int:sitting_id>/finish", methods=["POST"])
def sitting_finish(subject_id, sitting_id):
    """Finish a sitting, if every question in the set is marked in it and
    meets the rules. Replies with what's left, if anything."""
    sitting = get_sitting(subject_id, sitting_id)
    questions = [q for q in set_questions_of(sitting["set_id"]) if not question_missing(q)]
    connection = get_connection()
    left = {q["label"]: question_still_needs(connection, sitting_id, q["id"]) for q in questions}
    left = {label: needs for label, needs in left.items() if needs}
    if not left and not sitting["finished_at"]:
        connection.execute("UPDATE sittings SET finished_at = ? WHERE id = ?", (now_for_saving(), sitting_id))
        connection.commit()
    connection.close()
    return jsonify(finished=not left, left=left)


# The cue box: "+ Add a cue" makes a Basic quiz card from a question.
# training_work.js sends {"front": "<p>…</p>", "back": "<p>…</p>",
#                         "area": "flashcards", "subtopic_id": 7}.
@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/cue", methods=["POST"])
def add_question_cue(subject_id, question_id):
    """Make a cue (a quiz card) from a question. Replies with the question's cues."""
    get_subject(subject_id)
    question = get_question_with_set(subject_id, question_id)
    data = request.get_json(silent=True) or {}
    front = str(data.get("front", ""))[:2_000_000]
    back = str(data.get("back", ""))[:2_000_000]
    area = data.get("area", "flashcards")
    subtopic_id = data.get("subtopic_id", question["subtopic_id"])
    if not (has_content(front) and has_content(back)):
        return jsonify(saved=False, error="Write the front and the back first."), 400
    if area not in QUIZ_AREAS or not isinstance(subtopic_id, int):
        return jsonify(saved=False, error="Choose an area and a subtopic."), 400
    get_subtopic(subject_id, subtopic_id)
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO quiz_cards (subtopic_id, area, card_type, front, back, created_at, last_edited_at, "
        "                        from_question_id, completed_at) VALUES (?, ?, 'basic', ?, ?, ?, ?, ?, ?)",
        (subtopic_id, area, front, back, now, now, question_id, now),
    )
    card = connection.execute("SELECT * FROM quiz_cards WHERE id = ?", (cursor.lastrowid,)).fetchone()
    sync_items(connection, card)   # it joins the Quiz as a New card
    connection.commit()
    connection.close()
    return jsonify(saved=True, cues=question_cues(subject_id, question_id))


@app.route("/subjects/<int:subject_id>/training/questions/<int:question_id>/cue-images", methods=["POST"])
def upload_cue_image(subject_id, question_id):
    """Images pasted into the cue box's editors (like notes)."""
    get_subject(subject_id)
    get_question_with_set(subject_id, question_id)
    return save_uploaded_image()


# --- TG5: coming back to a set (the Overview page) ---------------------------------
# Everything you did on a question set, with dates: its scores, every
# sitting, and for each question its attempts, Error log entry, cues,
# meta-questions, notes and model answer. Nothing new is saved here: it all
# comes from what TG3 and TG4 already save.

def score_text(scored, available):
    """e.g. "24 / 40 (60%)", or "–" if there's nothing to count yet."""
    if not available:
        return "–"
    return f"{scored} / {available} ({round(100 * scored / available)}%)"


def set_overview_data(subject_id, set_id):
    """Everything the Overview page shows for one set."""
    questions = set_questions_of(set_id)
    ids = [q["id"] for q in questions]
    connection = get_connection()
    # The set's sittings, oldest first, numbered 1, 2, 3... (by when they started)
    sittings = connection.execute("SELECT * FROM sittings WHERE set_id = ? ORDER BY started_at, id",
                                  (set_id,)).fetchall()
    number_of = {row["id"]: n for n, row in enumerate(sittings, 1)}
    attempts = connection.execute(
        f"SELECT * FROM question_attempts WHERE question_id IN ({', '.join('?' for _ in ids) or 'NULL'}) "
        "ORDER BY attempted_at, id", ids).fetchall()
    connection.close()

    by_question = {q_id: [] for q_id in ids}   # question id -> its attempts, oldest first
    for a in attempts:
        by_question[a["question_id"]].append(a)

    # --- The three scores ---
    # First attempts: only each question's FIRST go (the honest mastery figure).
    firsts = [a for a in attempts if a["is_first"]]
    # Latest: each question's most recent mark.
    latest = [rows[-1] for rows in by_question.values() if rows]
    # Each sitting's score: each question's latest mark IN that sitting.
    sitting_rows = []
    for row in sittings:
        in_sitting = {}
        for a in attempts:
            if a["sitting_id"] == row["id"]:
                in_sitting[a["question_id"]] = a   # later ones replace earlier ones
        scored = sum(a["marks_scored"] for a in in_sitting.values())
        available = sum(a["marks_available"] for a in in_sitting.values())
        sitting_rows.append({
            "number": number_of[row["id"]],
            "started": row["started_at"],
            "finished": row["finished_at"],
            "marked": len(in_sitting),
            "scored": scored,
            "available": available,
            "score": score_text(scored, available),
            "open": row["finished_at"] is None,
        })
    # Best sitting: the highest percentage (only sittings with marks count).
    marked_sittings = [r for r in sitting_rows if r["available"]]
    best = max(marked_sittings, key=lambda r: r["scored"] / r["available"]) if marked_sittings else None

    # --- Each question, with its full history ---
    rows = []
    entry_ids = [a["error_entry_id"] for a in attempts if a["error_entry_id"]]
    connection = get_connection()
    entries = {e["id"]: e for e in connection.execute(
        f"SELECT * FROM error_entries WHERE deleted_at IS NULL AND id IN ({', '.join('?' for _ in entry_ids) or 'NULL'})",
        entry_ids)}
    metas = connection.execute(
        META_SELECT + "WHERE sq.set_id = ? AND meta_questions.deleted_at IS NULL "
        "ORDER BY meta_questions.created_at, meta_questions.id", (set_id,)).fetchall()
    connection.close()
    results = review_results(list(entries))
    for q in questions:
        history = by_question[q["id"]]
        # Its Error log entry: the newest one an attempt made or linked to (if not in the Bin)
        entry = next((entries[a["error_entry_id"]] for a in reversed(history)
                      if a["error_entry_id"] in entries), None)
        q_metas = [m for m in metas if m["set_question_id"] == q["id"]]
        rows.append({
            "question": q,
            "ready": not question_missing(q),
            "attempts": [{"when": a["attempted_at"], "sitting": number_of.get(a["sitting_id"]),
                          "scored": a["marks_scored"], "available": a["marks_available"],
                          "correct": bool(a["correct"]), "first": bool(a["is_first"])} for a in history],
            "first": next((a for a in history if a["is_first"]), None),
            "latest": history[-1] if history else None,
            "entry": entry,
            "entry_status": entry_status(entry, results[entry["id"]]) if entry else None,
            "cues": question_cues(subject_id, q["id"]),
            "metas": [{"side": m["set_question_side"], "question": plain_text(m["question"]) or "(No question written)",
                       "answer": plain_text(m["answer"]), "created": m["created_at"],
                       "answered_at": m["answered_at"]} for m in q_metas],
            "unanswered": sum(1 for m in q_metas if not has_content(m["answer"])),
            # Notes as plain text (they're editor HTML; never shown as HTML here)
            "question_notes": plain_text(q["question_notes"]),
            "answer_notes": plain_text(q["answer_notes"]),
            "notes_edited": q["notes_edited_at"],
            "model_answer": plain_text(entry["model_answer"]) if entry else "",
            "model_has_picture": bool(entry and "<img" in (entry["model_answer"] or "")),
            "trigger": entry["trigger_note"] if entry else "",
        })

    return {
        "scores": {
            "first": score_text(sum(a["marks_scored"] for a in firsts), sum(a["marks_available"] for a in firsts)),
            "first_count": len(firsts),
            "latest": score_text(sum(a["marks_scored"] for a in latest), sum(a["marks_available"] for a in latest)),
            "latest_count": len(latest),
            "best": best,
            "sittings": len(sitting_rows),
            "unfinished": sum(1 for r in sitting_rows if r["open"] and r["marked"]),
        },
        "sittings": list(reversed(sitting_rows)),   # newest first on the page
        "questions": rows,
        "attempted": len(latest),
    }


@app.route("/subjects/<int:subject_id>/training/<int:set_id>/overview")
def question_set_overview(subject_id, set_id):
    """The 📋 Overview page: everything you did on a set, with dates."""
    subject = get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    if qset["deleted_at"]:
        return redirect(url_for("training_bin", subject_id=subject_id))
    return render_template("training_overview.html", subject=subject, qset=qset,
                           data=set_overview_data(subject_id, set_id))


# --- The Progress tracker: MASTERY ------------------------------------------------
# Mastery = marks scored ÷ marks available, on your FIRST attempts only (your
# first go at each Training ground question; question_attempts.is_first).
# Retests, reviews and second goes are memory, not mastery, so they're kept
# out of it (the rules are in docs/SPEC.md).

# The type filter: every set, or only exam / practice sets.
MASTERY_KINDS = {"": "Exam and practice", "exam": "Exam questions", "practice": "Practice questions"}


def first_attempts(subject_id, kind=""):
    """Every FIRST attempt in this subject (sets not in the Bin), oldest
    first, with its question's subtopic and topic. kind: "", "exam" or "practice"."""
    sql = ("SELECT question_attempts.*, subtopics.id AS sub_id, subtopics.name AS subtopic_name, "
           "       topics.id AS top_id, topics.name AS topic_name "
           "FROM question_attempts "
           "JOIN set_questions ON question_attempts.question_id = set_questions.id "
           "JOIN question_sets ON set_questions.set_id = question_sets.id "
           "JOIN subtopics ON set_questions.subtopic_id = subtopics.id "
           "JOIN topics ON subtopics.topic_id = topics.id "
           "WHERE topics.subject_id = ? AND question_sets.deleted_at IS NULL AND question_attempts.is_first = 1 ")
    values = [subject_id]
    if kind in ("exam", "practice"):
        sql += "AND question_sets.category = ? "
        values.append(kind)
    sql += "ORDER BY question_attempts.attempted_at, question_attempts.id"
    connection = get_connection()
    rows = connection.execute(sql, values).fetchall()
    connection.close()
    return rows


def mastery_of(attempts):
    """Mastery for some first attempts:
      count / scored / available  the real numbers
      percent  CAUTIOUS mastery: (scored + the imaginary marks you "got")
               ÷ (available + the imaginary marks), e.g. 4/4 real marks
               -> (4 + 5) ÷ (4 + 10) = 64%. None if there are fewer than
               MASTERY_MIN_QUESTIONS first attempts.
      plain    the plain percentage (scored ÷ available), or None
      enough   True if there are at least MASTERY_MIN_QUESTIONS
      incorrect  how many of them lost at least one mark"""
    scored = sum(a["marks_scored"] for a in attempts)
    available = sum(a["marks_available"] for a in attempts)
    enough = bool(len(attempts) >= MASTERY_MIN_QUESTIONS and available)
    prior_scored = MASTERY_PRIOR_MARKS * MASTERY_PRIOR_PERCENT / 100   # e.g. 5 of the 10 imaginary marks
    cautious = 100 * (scored + prior_scored) / (available + MASTERY_PRIOR_MARKS)
    return {"count": len(attempts), "scored": scored, "available": available, "enough": enough,
            "incorrect": sum(1 for a in attempts if not a["correct"]),
            "percent": round(cautious) if enough else None,
            "plain": round(100 * scored / available) if available else None}


def change_between(now, before):
    """The change in mastery from an earlier period, in percentage points,
    or None if either period doesn't have enough first attempts."""
    if now["percent"] is None or before["percent"] is None:
        return None
    return now["percent"] - before["percent"]


def mastery_data(subject_id, range_key, kind=""):
    """Everything the Progress tracker shows."""
    everything = first_attempts(subject_id, kind)
    today = today_uk()
    days = PROGRESS_RANGES.get(range_key, 30)
    if days is None:
        # All time: from the first first-attempt (or today), no "change".
        first_day = min([uk_day(a["attempted_at"]) for a in everything] + [today])
        previous_first = previous_last = None
    else:
        first_day = today - timedelta(days=days - 1)
        # The same length of time just before, for "change"
        previous_last = first_day - timedelta(days=1)
        previous_first = previous_last - timedelta(days=days - 1)
    in_range = [a for a in everything if first_day <= uk_day(a["attempted_at"]) <= today]
    before = [a for a in everything if previous_first and previous_first <= uk_day(a["attempted_at"]) <= previous_last]

    overall = mastery_of(in_range)

    # --- The Change tile: the last MASTERY_CHANGE_DAYS days (rolling, ending
    # today) against the same number of days just before. It doesn't depend
    # on the range chosen at the top, so it always means "lately". ---
    week_first = today - timedelta(days=MASTERY_CHANGE_DAYS - 1)
    week_before_last = week_first - timedelta(days=1)
    week_before_first = week_before_last - timedelta(days=MASTERY_CHANGE_DAYS - 1)
    this_week = mastery_of([a for a in everything if week_first <= uk_day(a["attempted_at"]) <= today])
    last_week = mastery_of([a for a in everything
                            if week_before_first <= uk_day(a["attempted_at"]) <= week_before_last])

    # --- Each subtopic (and topic): this period, the one before, last practised ---
    # "Last practised" uses ANY attempt (not just first ones), any time.
    connection = get_connection()
    last_practised = {row["sub_id"]: row["last"] for row in connection.execute(
        "SELECT set_questions.subtopic_id AS sub_id, MAX(question_attempts.attempted_at) AS last "
        "FROM question_attempts JOIN set_questions ON question_attempts.question_id = set_questions.id "
        "JOIN question_sets ON set_questions.set_id = question_sets.id "
        "WHERE question_sets.subject_id = ? AND question_sets.deleted_at IS NULL "
        "GROUP BY set_questions.subtopic_id", (subject_id,))}
    connection.close()
    practised_ever = {a["sub_id"] for a in everything}
    topics = []
    for item in get_folder_tree(subject_id):
        sub_rows = []
        for sub in item["subtopics"]:
            now_m = mastery_of([a for a in in_range if a["sub_id"] == sub["id"]])
            sub_rows.append({
                "id": sub["id"], "name": sub["name"], **now_m,
                "change": change_between(now_m, mastery_of([a for a in before if a["sub_id"] == sub["id"]])),
                "last": last_practised.get(sub["id"]),
                "never": sub["id"] not in practised_ever,
            })
        topic_now = mastery_of([a for a in in_range if a["top_id"] == item["topic"]["id"]])
        topics.append({
            "id": item["topic"]["id"], "name": item["topic"]["name"], **topic_now,
            # Coverage for the topic: its subtopics practised enough in this time
            "covered": sum(1 for s in sub_rows if s["enough"]),
            "sub_total": len(sub_rows),
            "change": change_between(topic_now, mastery_of([a for a in before if a["top_id"] == item["topic"]["id"]])),
            "last": max([s["last"] for s in sub_rows if s["last"]], default=None),
            "subtopics": sub_rows,
        })

    # --- Needs attention, in this order: subtopics never practised, then
    # those without enough first attempts in this time, then the weakest ---
    all_subs = [dict(s, topic_name=t["name"]) for t in topics for s in t["subtopics"]]
    never = [s for s in all_subs if s["never"]]
    not_enough = [s for s in all_subs if not s["never"] and not s["enough"]]
    weakest = sorted((s for s in all_subs if s["percent"] is not None), key=lambda s: s["percent"])[:5]

    # --- Coverage: subtopics practised enough (MASTERY_MIN_QUESTIONS first
    # attempts) in this time, out of all of them ---
    covered = sum(1 for s in all_subs if s["enough"])
    # --- Readiness: the average cautious mastery across ALL subtopics, with
    # any not practised enough counted as 0. Each subtopic counts equally.
    readiness = round(sum(s["percent"] or 0 for s in all_subs) / len(all_subs)) if all_subs else None

    # --- Each week: mastery %, and how many first attempts ---
    week_of = lambda day: day - timedelta(days=day.weekday())   # that week's Monday
    weeks = []
    week = week_of(first_day)
    while week <= today:
        in_week = [a for a in in_range if week_of(uk_day(a["attempted_at"])) == week]
        m = mastery_of(in_week)
        weeks.append({"label": week.strftime("%d/%m"), "count": m["count"],
                      # Weekly figures show even below the minimum, but only
                      # with at least one attempt (the table says how many)
                      "percent": round(100 * m["scored"] / m["available"]) if m["available"] else None})
        week += timedelta(days=7)

    return {
        "overall": overall,
        # The Change tile (last 7 days vs the 7 before) and its dates
        "change": change_between(this_week, last_week),
        "change_days": MASTERY_CHANGE_DAYS,
        "change_dates": {"now_first": week_first, "now_last": today,
                         "before_first": week_before_first, "before_last": week_before_last},
        "never_count": len(never),
        "topics": topics,
        "weakest": weakest,
        "never": never,
        "not_enough": not_enough,
        "covered": covered,
        "sub_total": len(all_subs),
        "coverage": round(100 * covered / len(all_subs)) if all_subs else None,
        "readiness": readiness,
        "prior_marks": MASTERY_PRIOR_MARKS,
        "prior_percent": MASTERY_PRIOR_PERCENT,
        "chart": {"weeks": [w["label"] for w in weeks],
                  "mastery": [w["percent"] for w in weeks],
                  "counts": [w["count"] for w in weeks]},
        "has_attempts": bool(everything),
        "minimum": MASTERY_MIN_QUESTIONS,
    }


def memory_data(subject_id, range_key):
    """"Memory, not mastery": the Error log's retest accuracy and the Quiz's
    retention, from their own progress pages. Kept OUT of mastery."""
    return {
        "errors": error_progress_data(subject_id, range_key)["tiles"],
        "flashcards": quiz_progress_data(subject_id, "flashcards", range_key)["tiles"],
        "blurting": quiz_progress_data(subject_id, "blurting", range_key)["tiles"],
    }


def subtopic_mastery(subject_id, subtopic_id):
    """A subtopic's all-time mastery, for the line on its page."""
    return mastery_of([a for a in first_attempts(subject_id) if a["sub_id"] == subtopic_id])


# --- Question sets and the Bin ---

def binned_sets(subject_id):
    """The question sets in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(
        SET_SELECT + "WHERE question_sets.subject_id = ? AND question_sets.deleted_at IS NOT NULL "
        "ORDER BY question_sets.deleted_at DESC",
        (subject_id,),
    ).fetchall()
    connection.close()
    return rows


def delete_set_forever(connection, qset):
    """Delete a question set for good (its questions go too: ON DELETE
    CASCADE). Its PDFs are resources, so they're kept. Images in its
    questions' notes that nothing else uses are deleted."""
    for question in connection.execute("SELECT * FROM set_questions WHERE set_id = ?", (qset["id"],)).fetchall():
        for field in ("question_notes", "answer_notes"):
            remove_unused_images(connection, question[field], question_id=question["id"])
    connection.execute("DELETE FROM question_sets WHERE id = ?", (qset["id"],))


@app.route("/subjects/<int:subject_id>/training/<int:set_id>/delete", methods=["POST"])
def delete_question_set(subject_id, set_id):
    """Move a question set to the Bin."""
    get_subject(subject_id)
    get_set(subject_id, set_id)
    connection = get_connection()
    connection.execute("UPDATE question_sets SET deleted_at = ? WHERE id = ?", (now_for_saving(), set_id))
    connection.commit()
    connection.close()
    return redirect(url_for("training", subject_id=subject_id, binned=set_id))


@app.route("/subjects/<int:subject_id>/training/<int:set_id>/restore", methods=["POST"])
def restore_question_set(subject_id, set_id):
    """Take a question set out of the Bin, then open it."""
    get_subject(subject_id)
    get_set(subject_id, set_id)
    connection = get_connection()
    connection.execute("UPDATE question_sets SET deleted_at = NULL WHERE id = ?", (set_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("question_set_setup", subject_id=subject_id, set_id=set_id))


@app.route("/subjects/<int:subject_id>/training/<int:set_id>/delete-forever", methods=["POST"])
def delete_question_set_for_good(subject_id, set_id):
    """Delete one question set from the Bin for good."""
    get_subject(subject_id)
    qset = get_set(subject_id, set_id)
    if not qset["deleted_at"]:
        abort(400)
    connection = get_connection()
    delete_set_forever(connection, qset)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "training")


@app.route("/subjects/<int:subject_id>/training/bin")
def training_bin(subject_id):
    """Show the question sets in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("training_bin.html", subject=subject, items=binned_sets(subject_id),
                           bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/training/bin/empty", methods=["POST"])
def empty_training_bin(subject_id):
    """Delete every QUESTION SET in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    for qset in binned_sets(subject_id):
        delete_set_forever(connection, qset)
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "training")


# --- Phase 5, S1: planning study sessions ---------------------------------------
# A study session is a timebox: a date, a start time and a FLOW of tasks and
# breaks, each with a number of minutes. Tasks say where in the app they
# happen (so S3 can take you there) and have to-dos. Running a session
# (timers, pop-ups) comes in S3 and S4.

# Where a task can happen. The key is saved; the label is shown.
SESSION_DESTINATIONS = {
    "learning": "📖 Learning ground",
    "training": "🎯 Training ground",
    "flashcards": "🃏 Flashcards review",
    "blurting": "🧠 Blurting review",
    "errors": "❌ Error log retest",
    "notes": "📝 Notes",
    "meta": "❓ Meta-questions",
    "review": "🧠 Subtopic review (blurt)",
    "off": "✏️ Off the app (e.g. on paper)",
}
app.add_template_global(SESSION_DESTINATIONS, "session_destinations")

# The start of every question about sessions: each session with its focus's
# names (LEFT JOIN: the focus is optional).
SESSION_SELECT = (
    "SELECT study_sessions.*, focus_topic.name AS focus_topic_name, "
    "       focus_sub.name AS focus_subtopic_name, sub_topic.name AS focus_sub_topic_name "
    "FROM study_sessions "
    "LEFT JOIN topics AS focus_topic ON study_sessions.focus_topic_id = focus_topic.id "
    "LEFT JOIN subtopics AS focus_sub ON study_sessions.focus_subtopic_id = focus_sub.id "
    "LEFT JOIN topics AS sub_topic ON focus_sub.topic_id = sub_topic.id "
)


def session_focus(session):
    """A session's focus in words: "Cells › Mitosis", "Cells" or ""."""
    if session["focus_subtopic_id"]:
        return f"{session['focus_sub_topic_name']} › {session['focus_subtopic_name']}"
    if session["focus_topic_id"]:
        return session["focus_topic_name"]
    return ""
app.add_template_global(session_focus)


def get_session(subject_id, session_id):
    """Find a session in this subject (in the Bin or not), or show 404."""
    connection = get_connection()
    row = connection.execute(SESSION_SELECT + "WHERE study_sessions.id = ? AND study_sessions.subject_id = ?",
                             (session_id, subject_id)).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


def session_items_of(session_id):
    """A session's flow (tasks and breaks), in order."""
    connection = get_connection()
    rows = connection.execute("SELECT * FROM session_items WHERE session_id = ? ORDER BY position, id",
                              (session_id,)).fetchall()
    connection.close()
    return rows


def item_place(item):
    """Where a task is filed, as the dropdowns' value: "topic-3",
    "subtopic-7" or "" (none chosen)."""
    if item["subtopic_id"]:
        return f"subtopic-{item['subtopic_id']}"
    if item["topic_id"]:
        return f"topic-{item['topic_id']}"
    return ""


def session_item(subject_id, item):
    """One task or break as the plan page (session_plan.js) needs it."""
    try:
        todos = json.loads(item["todos"] or "[]")
    except ValueError:
        todos = []
    return {
        "id": item["id"], "kind": item["kind"], "name": item["name"], "minutes": item["minutes"],
        "destination": item["destination"], "set_id": item["set_id"], "place": item_place(item),
        "todos": todos,
        "save_url": url_for("save_session_item", subject_id=subject_id, item_id=item["id"]),
        "delete_url": url_for("delete_session_item", subject_id=subject_id, item_id=item["id"]),
    }


def session_minutes(items):
    """How long a flow is altogether, in minutes (tasks AND breaks)."""
    return sum(item["minutes"] or 0 for item in items)


def minutes_text(minutes):
    """A number of minutes in words: "45 min", "1 h", "1 h 35 min"."""
    hours, mins = divmod(int(minutes or 0), 60)
    if hours and mins:
        return f"{hours} h {mins} min"
    return f"{hours} h" if hours else f"{mins} min"
app.add_template_global(minutes_text)


def session_row(subject_id, session):
    """One session for the Sessions tab's lists, with its times in words."""
    items = session_items_of(session["id"])
    total = session_minutes(items)
    start = datetime.fromisoformat(session["planned_start"]) if session["planned_start"] else None
    return {
        "session": session,
        "tasks": sum(1 for item in items if item["kind"] == "task"),
        "total": total,
        # e.g. "17:00–18:35" (UK time)
        "times": (f"{uk_time(session['planned_start'])}–"
                  f"{uk_time((start + timedelta(minutes=total)).isoformat())}") if start else "",
    }


# The Sessions tab: Coming up (today onwards, soonest first) and Past (most
# recent first). ?binned=5 = a session just moved to the Bin ("Undo").
@app.route("/subjects/<int:subject_id>/sessions")
def sessions(subject_id):
    """List this subject's sessions."""
    subject = get_subject(subject_id)
    connection = get_connection()
    rows = connection.execute(SESSION_SELECT + "WHERE study_sessions.subject_id = ? "
                              "AND study_sessions.deleted_at IS NULL ORDER BY study_sessions.planned_start",
                              (subject_id,)).fetchall()
    binned = None
    binned_id = request.args.get("binned", type=int)
    if binned_id:
        binned = connection.execute("SELECT id, title FROM study_sessions WHERE id = ? AND subject_id = ? "
                                    "AND deleted_at IS NOT NULL", (binned_id, subject_id)).fetchone()
    connection.close()
    # The start of today in the UK, as UTC text (saved times are UTC text,
    # which sorts in time order, so comparing the text works)
    today_start = uk_to_utc(today_uk().isoformat(), "00:00")
    # Running or paused (S3) at the top; then Coming up (not finished)
    running = [session_row(subject_id, r) for r in rows if r["status"] in ("running", "paused")]
    coming = [session_row(subject_id, r) for r in rows
              if (r["planned_start"] or "") >= today_start and r["status"] == "planned"]
    past = [session_row(subject_id, r) for r in reversed(rows)
            if r["status"] == "finished" or ((r["planned_start"] or "") < today_start and r["status"] == "planned")]
    return render_template("sessions.html", subject=subject, coming=coming, past=past, running=running,
                           binned=binned, bin=bin_status(subject_id),
                           today=today_uk().strftime("%d/%m/%Y"))


# "+ Plan a session": a new session for the next whole hour today, then open it.
@app.route("/subjects/<int:subject_id>/sessions/new", methods=["POST"])
def new_session(subject_id):
    """Make a new session and open its plan page."""
    subject = get_subject(subject_id)
    next_hour = (datetime.now(UK) + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO study_sessions (subject_id, title, planned_start, created_at, last_edited_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (subject_id, f"{subject['name']} session",
         next_hour.astimezone(timezone.utc).isoformat(timespec="seconds"), now, now))
    connection.commit()
    session_id = cursor.lastrowid
    connection.close()
    return redirect(url_for("session_page", subject_id=subject_id, session_id=session_id))


# S6b: the "+ New session" pop-up (from the Start panel on any page, or
# from the Schedule) makes a whole session in one go. JSON:
#   title, focus ("topic-N" / "subtopic-N" / ""),
#   items: [{"kind": "task" | "break", "name", "minutes", "destination"}],
#   start: true  -> "▶ Start now": planned for NOW, marked unplanned
#   start: false -> "📅 Schedule for later": also day ("YYYY-MM-DD") and time ("HH:MM")
# Replies with the session's addresses; the pop-up then starts it with the
# usual Start route (which asks before ending another running session).
@app.route("/subjects/<int:subject_id>/sessions/quick", methods=["POST"])
def quick_session(subject_id):
    """Make a session (with its tasks and breaks) from the pop-up."""
    subject = get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    start_now = data.get("start") is True
    title = str(data.get("title", "")).strip()[:200] or f"{subject['name']} session"
    focus = read_place(subject_id, data.get("focus", "")) or (None, None)
    # The tasks and breaks: checked one by one (at most 30)
    raw_items = data.get("items") if isinstance(data.get("items"), list) else []
    items = []
    for raw in raw_items[:30]:
        if not isinstance(raw, dict):
            continue
        kind = "break" if raw.get("kind") == "break" else "task"
        try:
            minutes = int(raw.get("minutes"))
        except (TypeError, ValueError):
            minutes = 0
        if not 1 <= minutes <= 600:
            return jsonify(saved=False, error="Every task and break needs its minutes (1 to 600)."), 400
        destination = raw.get("destination", "") if kind == "task" else ""
        if destination not in SESSION_DESTINATIONS and destination != "":
            return jsonify(saved=False, error="Unknown place in the app."), 400
        name = "Break" if kind == "break" else str(raw.get("name", "")).strip()[:200]
        items.append((kind, name, minutes, destination))
    if start_now and not any(kind == "task" for kind, *rest in items):
        # The timer needs a task to time
        return jsonify(saved=False, error="Add at least one task to start the session."), 400
    if start_now:
        planned_start = now_for_saving()
    else:
        planned_start = uk_to_utc(data.get("day", ""), data.get("time", ""))
        if not planned_start:
            return jsonify(saved=False, error="Choose a date and a start time."), 400
    now = now_for_saving()
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO study_sessions (subject_id, title, planned_start, focus_topic_id, focus_subtopic_id, "
        "unplanned, created_at, last_edited_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (subject_id, title, planned_start, focus[0], focus[1], 1 if start_now else 0, now, now))
    session_id = cursor.lastrowid
    for position, (kind, name, minutes, destination) in enumerate(items, start=1):
        # Tasks are about the session's focus (like "+ Add task" on the plan page)
        connection.execute(
            "INSERT INTO session_items (session_id, position, kind, name, minutes, destination, topic_id, "
            "subtopic_id, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (session_id, position, kind, name, minutes, destination,
             focus[0] if kind == "task" else None, focus[1] if kind == "task" else None, now))
    connection.commit()
    connection.close()
    return jsonify(saved=True, id=session_id,
                   plan_url=url_for("session_page", subject_id=subject_id, session_id=session_id),
                   start_url=url_for("session_start", subject_id=subject_id, session_id=session_id),
                   # e.g. "Thu 03/12/2026 17:00", for the "Added to your schedule" message
                   when=f"{uk_day_date(planned_start)} {uk_time(planned_start)}")


def quick_session_subjects(subject_id=None):
    """The subjects the "+ New session" pop-up can make a session in, each
    with its topics and subtopics (for the focus): just this subject, or
    every subject (on the Schedule, where you choose one)."""
    connection = get_connection()
    if subject_id:
        rows = connection.execute("SELECT * FROM subjects WHERE id = ?", (subject_id,)).fetchall()
    else:
        rows = connection.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    connection.close()
    return [{"subject": row, "tree": get_folder_tree(row["id"])} for row in rows]
app.add_template_global(quick_session_subjects)


def quick_session_json(options, on_schedule):
    """What quick_session.js needs: each subject's id, name and the address
    to send its new session to, today's UK date (for the date box), and
    whether this is the Schedule page (it reloads after saving)."""
    return {
        "subjects": {str(option["subject"]["id"]): {
            "name": option["subject"]["name"],
            "url": url_for("quick_session", subject_id=option["subject"]["id"])} for option in options},
        "today": today_uk().isoformat(),
        "on_schedule": bool(on_schedule),
    }
app.add_template_global(quick_session_json)


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>")
def session_page(subject_id, session_id):
    """A session's plan page: its details and its flow. Everything autosaves."""
    subject = get_subject(subject_id)
    session = get_session(subject_id, session_id)
    if session["deleted_at"]:
        return redirect(url_for("sessions_bin", subject_id=subject_id))
    # A finished session: what happened (S5 will add much more)
    if session["status"] == "finished":
        items = session_items_of(session_id)
        spent = sum(item_seconds(item) for item in items)
        return render_template("session_done.html", subject=subject, session=session, items=items,
                               spent_minutes=round(spent / 60), item_seconds=item_seconds,
                               activity=session_activity(subject_id, session))
    day, time = uk_parts(session["planned_start"])
    focus = (f"subtopic-{session['focus_subtopic_id']}" if session["focus_subtopic_id"]
             else f"topic-{session['focus_topic_id']}" if session["focus_topic_id"] else "")
    connection = get_connection()
    question_sets = connection.execute(
        "SELECT id, title FROM question_sets WHERE subject_id = ? AND deleted_at IS NULL ORDER BY title",
        (subject_id,)).fetchall()
    connection.close()
    return render_template(
        "session_plan.html",
        subject=subject,
        session=session,
        day=day, time=time, focus=focus,
        items=[session_item(subject_id, item) for item in session_items_of(session_id)],
        tree=get_folder_tree(subject_id),
        question_sets=question_sets,
        # S2: the upcoming tasks list
        upcoming=upcoming_tasks(subject_id),
        # S5: what's been done so far (only while it's running)
        activity=session_activity(subject_id, session) if session["status"] in ("running", "paused") else None,
        today=today_uk().isoformat(),
    )


# Autosave for a session's details. session_plan.js sends JSON:
# {"title": "...", "day": "2026-12-02", "time": "17:30", "focus": "subtopic-7" or ""}
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/save", methods=["POST"])
def save_session(subject_id, session_id):
    """Save a session's title, date, start time and focus. Replies with JSON."""
    get_subject(subject_id)
    session = get_session(subject_id, session_id)
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", session["title"])).strip()[:200] or "Study session"
    old_day, old_time = uk_parts(session["planned_start"])
    planned = uk_to_utc(data.get("day", old_day), data.get("time", old_time))
    if planned is None:
        return jsonify(saved=False, error="Choose a date and a start time."), 400
    # The focus: a topic, a subtopic, or none ("")
    spot = read_place(subject_id, data.get("focus", "")) or (None, None)
    connection = get_connection()
    connection.execute(
        "UPDATE study_sessions SET title = ?, planned_start = ?, focus_topic_id = ?, focus_subtopic_id = ?, "
        "last_edited_at = ? WHERE id = ?",
        (title, planned, spot[0], spot[1], now_for_saving(), session_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()))


def get_session_item(subject_id, item_id):
    """Find a task or break (of a session in this subject), or show 404."""
    connection = get_connection()
    row = connection.execute(
        "SELECT session_items.* FROM session_items "
        "JOIN study_sessions ON session_items.session_id = study_sessions.id "
        "WHERE session_items.id = ? AND study_sessions.subject_id = ?", (item_id, subject_id)).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


# "+ Add task" / "+ Add break". JSON {"kind": "task" | "break"}.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/items/new", methods=["POST"])
def new_session_item(subject_id, session_id):
    """Add a task (25 min, about the session's focus) or a break (5 min)
    to the end of the flow. Replies with it as JSON."""
    get_subject(subject_id)
    session = get_session(subject_id, session_id)
    kind = "break" if (request.get_json(silent=True) or {}).get("kind") == "break" else "task"
    items = session_items_of(session_id)
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO session_items (session_id, position, kind, name, minutes, topic_id, subtopic_id, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (session_id, (items[-1]["position"] + 1) if items else 1, kind,
         "Break" if kind == "break" else "", 5 if kind == "break" else 25,
         None if kind == "break" else session["focus_topic_id"],
         None if kind == "break" else session["focus_subtopic_id"], now_for_saving()))
    connection.execute("UPDATE study_sessions SET last_edited_at = ? WHERE id = ?", (now_for_saving(), session_id))
    connection.commit()
    item_id = cursor.lastrowid
    connection.close()
    return jsonify(saved=True, item=session_item(subject_id, get_session_item(subject_id, item_id)))


# Autosave for one task or break. JSON with any of: name, minutes,
# destination, set_id, place, todos ([{"text", "done"}, ...]).
@app.route("/subjects/<int:subject_id>/sessions/items/<int:item_id>/save", methods=["POST"])
def save_session_item(subject_id, item_id):
    """Save a task or break. Replies with JSON."""
    get_subject(subject_id)
    item = get_session_item(subject_id, item_id)
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", item["name"])).strip()[:200]
    # Minutes: a whole number from 1 to 600 (10 hours), or empty while typing
    try:
        minutes = int(data.get("minutes", item["minutes"]))
        minutes = minutes if 1 <= minutes <= 600 else None
    except (TypeError, ValueError):
        minutes = None
    destination = data.get("destination", item["destination"])
    if destination not in SESSION_DESTINATIONS and destination != "":
        return jsonify(saved=False, error="Unknown place in the app."), 400
    # A question set only for the Training ground, and only one of this subject's
    set_id = data.get("set_id", item["set_id"]) if destination == "training" else None
    if set_id is not None:
        if not isinstance(set_id, int) or isinstance(set_id, bool):
            set_id = None
        else:
            get_set(subject_id, set_id)   # 404 if it isn't this subject's
    spot = read_place(subject_id, data.get("place", item_place(item))) or (None, None)
    # To-dos: a list of {"text", "done"}, each text cut to 300 characters
    todos = data.get("todos")
    if isinstance(todos, list):
        todos = [{"text": str(t.get("text", ""))[:300], "done": bool(t.get("done"))}
                 for t in todos[:50] if isinstance(t, dict)]
        todos_json = json.dumps(todos)
    else:
        todos_json = item["todos"]
    connection = get_connection()
    connection.execute(
        "UPDATE session_items SET name = ?, minutes = ?, destination = ?, set_id = ?, topic_id = ?, "
        "subtopic_id = ?, todos = ? WHERE id = ?",
        (name, minutes, destination, set_id, spot[0], spot[1], todos_json, item_id))
    connection.execute("UPDATE study_sessions SET last_edited_at = ? WHERE id = ?",
                       (now_for_saving(), item["session_id"]))
    connection.commit()
    connection.close()
    return jsonify(saved=True, saved_at=uk_time(now_for_saving()))


# ✕ Remove a task or break (the page asks first if it has anything in it).
@app.route("/subjects/<int:subject_id>/sessions/items/<int:item_id>/delete", methods=["POST"])
def delete_session_item(subject_id, item_id):
    get_subject(subject_id)
    item = get_session_item(subject_id, item_id)
    connection = get_connection()
    connection.execute("DELETE FROM session_items WHERE id = ?", (item_id,))
    connection.execute("UPDATE study_sessions SET last_edited_at = ? WHERE id = ?",
                       (now_for_saving(), item["session_id"]))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# ↑ ↓: the new order. JSON {"ids": [12, 9, 14]} (every item, in order).
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/order", methods=["POST"])
def order_session_items(subject_id, session_id):
    get_subject(subject_id)
    get_session(subject_id, session_id)
    ids = (request.get_json(silent=True) or {}).get("ids")
    own = {item["id"] for item in session_items_of(session_id)}
    if not isinstance(ids, list) or set(ids) != own:
        return jsonify(saved=False, error="The list has changed: reload the page."), 400
    connection = get_connection()
    for position, item_id in enumerate(ids, start=1):
        connection.execute("UPDATE session_items SET position = ? WHERE id = ?", (position, item_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# --- Phase 5, S2: the upcoming tasks list ----------------------------------------
# On a session's plan page: what's due, from things the app already knows
# (subtopic reviews, Error log retests, flashcard / blurting reviews) plus
# your own tasks. Three groups: ⚠ Overdue (red, most overdue first), Due
# today, and Later (own tasks and subtopic reviews only). "+ Add" puts one
# into the session. While that session is still to come, the task is off
# the list; if the session passes and it wasn't done, it comes back (S3/S4
# will mark tasks done).

def uk_day_of(saved_time):
    """The UK date of a saved UTC time."""
    return datetime.fromisoformat(saved_time).astimezone(UK).date()


def scheduled_sources(subject_id):
    """The list items already put into a session that's still to come (today
    or later, not finished, not in the Bin), or done in a session: they're
    off the list."""
    connection = get_connection()
    rows = connection.execute(
        "SELECT session_items.source FROM session_items "
        "JOIN study_sessions ON session_items.session_id = study_sessions.id "
        "WHERE study_sessions.subject_id = ? AND study_sessions.deleted_at IS NULL "
        "  AND study_sessions.status != 'finished' AND study_sessions.planned_start >= ? "
        "  AND session_items.source IS NOT NULL",
        (subject_id, uk_to_utc(today_uk().isoformat(), "00:00"))).fetchall()
    # Also those DONE in a session: a subtopic review done for its current
    # date, and Error log / flashcard / blurting reviews done today.
    done = connection.execute(
        "SELECT session_items.source, session_items.due_date, session_items.finished_at FROM session_items "
        "JOIN study_sessions ON session_items.session_id = study_sessions.id "
        "WHERE study_sessions.subject_id = ? AND session_items.status = 'done' AND session_items.source IS NOT NULL",
        (subject_id,)).fetchall()
    reviews = {f"review-{r['id']}": r["next_review"] for r in connection.execute(
        "SELECT subtopics.id, subtopics.next_review FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ?", (subject_id,))}
    connection.close()
    hidden = {row["source"] for row in rows}
    for row in done:
        if row["source"].startswith("review-") and reviews.get(row["source"]) == row["due_date"]:
            hidden.add(row["source"])
        elif row["source"] in ("errors", "quiz-flashcards", "quiz-blurting") and row["finished_at"] \
                and uk_day_of(row["finished_at"]) == today_uk():
            hidden.add(row["source"])
    return hidden


OWN_TASK_SELECT = (
    "SELECT own_tasks.*, topics.name AS topic_name, subtopics.name AS subtopic_name, "
    "       sub_topic.name AS sub_topic_name, sub_topic.id AS sub_topic_id "
    "FROM own_tasks "
    "LEFT JOIN topics ON own_tasks.topic_id = topics.id "
    "LEFT JOIN subtopics ON own_tasks.subtopic_id = subtopics.id "
    "LEFT JOIN topics AS sub_topic ON subtopics.topic_id = sub_topic.id "
)


def own_task_where(task):
    """Where an own task belongs, in words: "Cells › Mitosis" or "Cells"."""
    if task["subtopic_id"]:
        return f"{task['sub_topic_name']} › {task['subtopic_name']}"
    return task["topic_name"] or ""


def upcoming_tasks(subject_id):
    """The upcoming tasks list: {"overdue": [...], "today": [...], "later": [...]}.
    Each task is a dictionary: source, name, where, due (a date), due_text,
    days_late, minutes, destination, topic_id, subtopic_id, can_reschedule,
    and own_id (for your own tasks)."""
    today = today_uk()
    hidden = scheduled_sources(subject_id)
    found = []

    def add(source, name, due, destination, minutes, where="", topic_id=None, subtopic_id=None,
            can_reschedule=False, own_id=None):
        """Add one task to the list (unless it's in a session still to come)."""
        if source in hidden:
            return
        found.append({"source": source, "name": name, "where": where, "due": due,
                      "due_text": due.strftime("%d/%m/%Y"), "days_late": (today - due).days,
                      "minutes": minutes, "destination": destination, "topic_id": topic_id,
                      "subtopic_id": subtopic_id, "can_reschedule": can_reschedule, "own_id": own_id})

    connection = get_connection()
    # Subtopic reviews: one per subtopic with a review date
    for sub in connection.execute(
            "SELECT subtopics.id, subtopics.name, subtopics.next_review, topics.name AS topic_name "
            "FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
            "WHERE topics.subject_id = ? AND subtopics.next_review IS NOT NULL", (subject_id,)):
        try:
            due = date.fromisoformat(sub["next_review"][:10])
        except ValueError:
            continue   # an unreadable date: leave it out
        add(f"review-{sub['id']}", f"Subtopic review: {sub['name']}", due, "review", REVIEW_TASK_MINUTES,
            where=f"{sub['topic_name']} › {sub['name']}", subtopic_id=sub["id"], can_reschedule=True)
    # Your own tasks (not done, not in the Bin)
    for task in connection.execute(OWN_TASK_SELECT + "WHERE own_tasks.subject_id = ? AND own_tasks.done_at IS NULL "
                                   "AND own_tasks.deleted_at IS NULL", (subject_id,)).fetchall():
        add(f"own-{task['id']}", task["name"], date.fromisoformat(task["due_date"]), "", OWN_TASK_MINUTES,
            where=own_task_where(task), topic_id=task["topic_id"], subtopic_id=task["subtopic_id"],
            can_reschedule=True, own_id=task["id"])
    connection.close()

    # The Error log: every question due today or earlier, as ONE task
    due_now = due_entries(subject_id)
    if due_now:
        count = len(due_now)
        add("errors", f"Error log: {count} question{'' if count == 1 else 's'}",
            min(uk_day_of(e["due_at"]) for e in due_now), "errors", count * ERROR_MINUTES_EACH)
    # Flashcards and Blurting: one task each (due reviews + today's new cards)
    for area, area_name in QUIZ_AREAS.items():
        due_items, new_items = quiz_queue(subject_id, area)
        count = len(due_items) + len(new_items)
        if count:
            add(f"quiz-{area}", f"{area_name}: {count} card{'' if count == 1 else 's'}",
                min(uk_day_of(i["due_at"]) for i in due_items) if due_items else today, area,
                max(CARD_MINUTES_AT_LEAST, -(-count * CARD_SECONDS_EACH // 60)))   # -(-a // b) rounds up

    # Into the three groups. sorted(...) by due date: the most overdue first.
    found.sort(key=lambda task: task["due"])
    return {"overdue": [t for t in found if t["due"] < today],
            "today": [t for t in found if t["due"] == today],
            # Later: only things with a real date of their own
            "later": [t for t in found if t["due"] > today and t["can_reschedule"]]}


def find_upcoming(subject_id, source):
    """One task from the list by its source (None if it isn't on it)."""
    lists = upcoming_tasks(subject_id)
    return next((t for group in lists.values() for t in group if t["source"] == source), None)


# The list, as HTML for the plan page (session_plan.js asks for it again
# after anything changes, so it's always up to date).
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/upcoming")
def session_upcoming(subject_id, session_id):
    subject = get_subject(subject_id)
    session = get_session(subject_id, session_id)
    return render_template("upcoming_card.html", subject=subject, session=session,
                           upcoming=upcoming_tasks(subject_id), tree=get_folder_tree(subject_id),
                           today=today_uk().isoformat())


# "+ Add": put a task from the list into the session (at the end of the
# flow). JSON {"source": "errors"}. The task is looked up again here (not
# taken from the page), so it's always what the app really has due.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/upcoming/add", methods=["POST"])
def add_upcoming_to_session(subject_id, session_id):
    get_subject(subject_id)
    get_session(subject_id, session_id)
    task = find_upcoming(subject_id, (request.get_json(silent=True) or {}).get("source"))
    if task is None:
        return jsonify(saved=False, error="That task isn't on the list any more."), 400
    items = session_items_of(session_id)
    connection = get_connection()
    cursor = connection.execute(
        "INSERT INTO session_items (session_id, position, kind, name, minutes, destination, topic_id, subtopic_id, "
        "                           source, due_date, created_at) VALUES (?, ?, 'task', ?, ?, ?, ?, ?, ?, ?, ?)",
        (session_id, (items[-1]["position"] + 1) if items else 1, task["name"][:200], min(600, task["minutes"]),
         task["destination"], task["topic_id"], task["subtopic_id"], task["source"], task["due"].isoformat(),
         now_for_saving()))
    connection.execute("UPDATE study_sessions SET last_edited_at = ? WHERE id = ?", (now_for_saving(), session_id))
    connection.commit()
    item_id = cursor.lastrowid
    connection.close()
    return jsonify(saved=True, item=session_item(subject_id, get_session_item(subject_id, item_id)))


def read_day(value):
    """A date from a date box ("2026-12-03") as a date, or None."""
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


# 🔁 Reschedule an overdue own task or subtopic review: JSON {"source", "day"}.
# (Error log and flashcard reviews can't be moved: their dates come from
# spaced repetition, which picks when you're about to forget.)
@app.route("/subjects/<int:subject_id>/upcoming/reschedule", methods=["POST"])
def reschedule_upcoming(subject_id):
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    day = read_day(data.get("day"))
    if day is None or day < today_uk():
        return jsonify(saved=False, error="Choose today or a later date."), 400
    kind, _, number = str(data.get("source", "")).partition("-")
    connection = get_connection()
    if kind == "own" and number.isdigit():
        get_own_task(subject_id, int(number))
        connection.execute("UPDATE own_tasks SET due_date = ? WHERE id = ?", (day.isoformat(), int(number)))
    elif kind == "review" and number.isdigit():
        get_subtopic(subject_id, int(number))   # 404 if it isn't this subject's
        # The subtopic's review date (the same one Subtopic review shows)
        connection.execute("UPDATE subtopics SET next_review = ? WHERE id = ?", (day.isoformat(), int(number)))
    else:
        connection.close()
        return jsonify(saved=False, error="That task can't be rescheduled."), 400
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# --- Phase 5, S3: running a session --------------------------------------------
# One session can run at a time (across all subjects). Its status goes
# planned -> running (or paused) -> finished. Each task / break keeps the
# time spent on it as elapsed_seconds + (now - running_since), so the timer
# is right after a reload, on another device, or if the app was closed (it
# keeps counting real time unless you pause).

# How long before its planned start the "▶ Start … NOW" button appears
START_EARLY_MINUTES = 10


def seconds_since(saved_time):
    """Whole seconds from a saved UTC time until now."""
    return int((datetime.now(timezone.utc) - datetime.fromisoformat(saved_time)).total_seconds())


def item_seconds(item):
    """Time spent on a task or break so far, in seconds (counting the
    stretch since its timer last started, if it's running now)."""
    extra = seconds_since(item["running_since"]) if item["running_since"] else 0
    return (item["elapsed_seconds"] or 0) + max(0, extra)


def running_session():
    """The session that's running or paused right now (any subject), or None."""
    connection = get_connection()
    row = connection.execute(SESSION_SELECT + "WHERE study_sessions.status IN ('running', 'paused') "
                             "AND study_sessions.deleted_at IS NULL ORDER BY study_sessions.started_at DESC LIMIT 1"
                             ).fetchone()
    connection.close()
    return row


# Where each kind of task takes you: the page's function name in app.py,
# and the other pages that count as "being there" (for the gentle banner)
DESTINATION_PAGES = {
    "learning": {"learn"},
    "training": {"question_set_page", "training", "question_set_setup", "question_set_overview"},
    "flashcards": {"quiz_review_page"},
    "blurting": {"quiz_review_page"},
    "errors": {"error_review"},
    "notes": {"notes", "note_page", "notes_combined"},
    "meta": {"meta_questions"},
    "review": {"blurt", "blurt_subtopic"},
}


def destination_url(subject_id, session_id, item):
    """The page a task takes you to. Breaks, "off the app" tasks and tasks
    with no place chosen use the session's Now screen (a big timer)."""
    where = item["destination"] if item["kind"] == "task" else ""
    place = item_place(item)
    if where == "learning":
        return url_for("learn", subject_id=subject_id, place=place or None)
    if where == "training":
        return (url_for("question_set_page", subject_id=subject_id, set_id=item["set_id"]) if item["set_id"]
                else url_for("training", subject_id=subject_id))
    if where in ("flashcards", "blurting"):
        return url_for("quiz_review_page", subject_id=subject_id, area=where)
    if where == "errors":
        return url_for("error_review", subject_id=subject_id)
    if where == "notes":
        return url_for("notes", subject_id=subject_id, subtopic=item["subtopic_id"] or None,
                       topic=None if item["subtopic_id"] else item["topic_id"])
    if where == "meta":
        return url_for("meta_questions", subject_id=subject_id, folder=place or None)
    if where == "review":
        # Phase 7: a review of one subtopic opens its blurt page; with no
        # subtopic chosen, the Blurting tab (to pick one)
        if item["subtopic_id"]:
            return url_for("blurt_subtopic", subject_id=subject_id, subtopic_id=item["subtopic_id"])
        return url_for("blurt", subject_id=subject_id)
    return url_for("session_now", subject_id=subject_id, session_id=session_id)


def extra_minutes_of(item, seconds=None):
    """A task's extra time (ET) in minutes: time added when its time was up,
    plus, for a DONE task you went back to, the time spent since then."""
    extra = item["extra_minutes"] or 0
    if item["revisit_from"] is not None:
        spent = item_seconds(item) if seconds is None else seconds
        extra += max(0, round((spent - item["revisit_from"]) / 60))
    return extra


def duration_text(item):
    """A task's duration, with any extra time: "25 min" or "25 min + 6 min (ET)"."""
    planned = minutes_text(item["minutes"] or 0)
    extra = extra_minutes_of(item)
    return f"{planned} + {minutes_text(extra)} (ET)" if extra else planned
app.add_template_global(duration_text)


def run_state(session):
    """Everything the page needs about a running session (session_runner.js):
    the session, every task and break (with its time so far and where it
    takes you), and which one you're on."""
    subject_id = session["subject_id"]
    items = []
    for item in session_items_of(session["id"]):
        try:
            todos = json.loads(item["todos"] or "[]")
        except ValueError:
            todos = []
        items.append({
            "id": item["id"], "kind": item["kind"], "status": item["status"],
            "name": item["name"] or ("Break" if item["kind"] == "break" else "Untitled task"),
            "minutes": item["minutes"] or 0, "seconds": item_seconds(item),
            "destination": item["destination"] if item["kind"] == "task" else "",
            "where": SESSION_DESTINATIONS.get(item["destination"], "") if item["kind"] == "task" else "☕ Break",
            "todos": todos, "notice_seen": bool(item["notice_seen"]),
            # S4: extra time, skipping and going back
            "extra_minutes": item["extra_minutes"] or 0,
            "duration": duration_text(item),
            "skip_reason": item["skip_reason"] or "",
            "revisit_from": item["revisit_from"],
            # The timer's target in seconds: the planned minutes plus any
            # extra time. None for a DONE task you went back to: its timer
            # just counts the extra time up, with no "time's up" pop-up.
            "target": None if item["revisit_from"] is not None
                      else ((item["minutes"] or 0) + (item["extra_minutes"] or 0)) * 60,
            "revisit_url": url_for("session_revisit", subject_id=subject_id, session_id=session["id"], item_id=item["id"]),
            "url": destination_url(subject_id, session["id"], item),
            "todo_url": url_for("session_todo", subject_id=subject_id, item_id=item["id"]),
        })
    current = next((i for i in items if i["id"] == session["current_item_id"]), None)
    # The task that comes next (for "Upcoming:" and "Ready to move on to…?")
    following = next((i for i in items if i["status"] == "pending"), None)
    subject = get_subject(subject_id)
    return {
        "id": session["id"], "subject_id": subject_id, "subject_name": subject["name"],
        "title": session["title"], "status": session["status"], "items": items,
        "current": current, "number": items.index(current) + 1 if current else 0,
        "next": following,
        "urls": {name: url_for(f"session_{name}", subject_id=subject_id, session_id=session["id"])
                 for name in ("pause", "resume", "next", "end", "notice", "now", "extra", "skip")},
    }


def start_offer(subject_id):
    """What the Start button offers in this subject when no session is
    running: {"due": a session to start NOW (from START_EARLY_MINUTES before
    its start until its planned end), "next": the next one later today}."""
    now = datetime.now(timezone.utc)
    connection = get_connection()
    rows = connection.execute(SESSION_SELECT + "WHERE study_sessions.subject_id = ? AND study_sessions.status = 'planned' "
                              "AND study_sessions.deleted_at IS NULL AND study_sessions.planned_start >= ? "
                              "ORDER BY study_sessions.planned_start",
                              (subject_id, uk_to_utc(today_uk().isoformat(), "00:00"))).fetchall()
    connection.close()
    due = following = None
    for row in rows:
        start = datetime.fromisoformat(row["planned_start"])
        end = start + timedelta(minutes=session_minutes(session_items_of(row["id"])))
        if start - timedelta(minutes=START_EARLY_MINUTES) <= now <= max(end, start):
            due = due or row
        elif start > now and uk_day_of(row["planned_start"]) == today_uk():
            following = following or row
    return {"due": due, "next": following}


# Every page knows about the running session (for the header timer, the
# session bar, the flow panel and the gentle banner), or what the Start
# button can offer.
@app.context_processor
def add_session_info():
    # The subject this page is in: from its address (/subjects/<id>/...),
    # or, for the Schedule (S6), from ?subject_id= (the subject you came from)
    subject_id = (request.view_args or {}).get("subject_id")
    if subject_id is None and request.endpoint == "schedule":
        subject_id = request.args.get("subject_id", type=int)
    if request.args.get("embed") == "1" or subject_id is None:
        return {"run": None, "offer": None, "away": None}
    run_row = running_session()
    run = run_state(run_row) if run_row else None
    away = None
    if run and run["current"] and run["subject_id"] == subject_id:
        # The gentle banner: on a page that isn't where the current task happens
        current = run["current"]
        pages = DESTINATION_PAGES.get(current["destination"], {"session_now"})
        if request.endpoint not in pages | {"session_now", "session_page"}:
            away = current
    offer = None if run else start_offer(subject_id)
    return {"run": run, "offer": offer, "away": away}


def finish_item(connection, item, status):
    """Stop a task's timer and give it a status ("done" or "stopped").
    A done task that came from the upcoming list ticks off your own task."""
    spent = item_seconds(item)
    connection.execute("UPDATE session_items SET status = ?, elapsed_seconds = ?, running_since = NULL, "
                       "finished_at = ? WHERE id = ?", (status, spent, now_for_saving(), item["id"]))
    if status == "done" and (item["source"] or "").startswith("own-"):
        connection.execute("UPDATE own_tasks SET done_at = ? WHERE id = ? AND done_at IS NULL",
                           (now_for_saving(), int(item["source"][4:])))


def begin_item(connection, item, running):
    """Make a task the current one, and start its timer (if the session
    isn't paused)."""
    connection.execute("UPDATE session_items SET status = 'current', started_at = COALESCE(started_at, ?), "
                       "running_since = ? WHERE id = ?",
                       (now_for_saving(), now_for_saving() if running else None, item["id"]))
    connection.execute("UPDATE study_sessions SET current_item_id = ? WHERE id = ?", (item["id"], item["session_id"]))


def end_session(connection, session):
    """Finish a session: stop the current task (not done) and save the end."""
    for item in connection.execute("SELECT * FROM session_items WHERE session_id = ? AND status = 'current'",
                                   (session["id"],)).fetchall():
        finish_item(connection, item, "stopped")
    connection.execute("UPDATE study_sessions SET status = 'finished', finished_at = ?, current_item_id = NULL "
                       "WHERE id = ?", (now_for_saving(), session["id"]))


# ▶ Start. JSON {"end_other": true} ends another running session first
# (only one at a time); without it, a running one is refused (409) so the
# page can ask.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/start", methods=["POST"])
def session_start(subject_id, session_id):
    get_subject(subject_id)
    session = get_session(subject_id, session_id)
    if session["deleted_at"] or session["status"] == "finished":
        return jsonify(saved=False, error="This session can't be started."), 400
    items = session_items_of(session_id)
    if not items:
        return jsonify(saved=False, error="This session has no tasks yet: plan it first."), 400
    other = running_session()
    connection = get_connection()
    if other and other["id"] != session_id:
        if not (request.get_json(silent=True) or {}).get("end_other"):
            connection.close()
            return jsonify(saved=False, other=other["title"],
                           error=f"“{other['title']}” is still running."), 409
        end_session(connection, other)
    if session["status"] == "planned":
        connection.execute("UPDATE study_sessions SET status = 'running', started_at = ? WHERE id = ?",
                           (now_for_saving(), session_id))
        begin_item(connection, items[0], True)
    connection.commit()
    connection.close()
    # Off to the task you're on (the first one, for a session just started)
    session = get_session(subject_id, session_id)
    return jsonify(saved=True, url=destination_url(subject_id, session_id,
                                                   get_session_item(subject_id, session["current_item_id"])))


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/pause", methods=["POST"])
def session_pause(subject_id, session_id):
    """⏸ Pause: stop the current task's timer (its time so far is kept)."""
    session = get_session(subject_id, session_id)
    if session["status"] != "running":
        return jsonify(saved=False, error="This session isn't running."), 400
    connection = get_connection()
    item = connection.execute("SELECT * FROM session_items WHERE id = ?", (session["current_item_id"],)).fetchone()
    if item:
        connection.execute("UPDATE session_items SET elapsed_seconds = ?, running_since = NULL WHERE id = ?",
                           (item_seconds(item), item["id"]))
    connection.execute("UPDATE study_sessions SET status = 'paused' WHERE id = ?", (session_id,))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/resume", methods=["POST"])
def session_resume(subject_id, session_id):
    """▶ Resume: the current task's timer carries on from where it was."""
    session = get_session(subject_id, session_id)
    if session["status"] != "paused":
        return jsonify(saved=False, error="This session isn't paused."), 400
    connection = get_connection()
    connection.execute("UPDATE session_items SET running_since = ? WHERE id = ?", (now_for_saving(), session["current_item_id"]))
    connection.execute("UPDATE study_sessions SET status = 'running' WHERE id = ?", (session_id,))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# ✓ Done, next task: the current one is done; the next one starts (or the
# session finishes). Replies with where to go.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/next", methods=["POST"])
def session_next(subject_id, session_id):
    session = get_session(subject_id, session_id)
    if session["status"] not in ("running", "paused"):
        return jsonify(saved=False, error="This session isn't running."), 400
    connection = get_connection()
    current = connection.execute("SELECT * FROM session_items WHERE id = ?", (session["current_item_id"],)).fetchone()
    if current:
        finish_item(connection, current, "done")
    # The next task, or 🎉 Session complete
    url = move_to_next(connection, subject_id, session)
    connection.commit()
    connection.close()
    return jsonify(saved=True, url=url)


# ■ End session (the page asks first). Unfinished tasks go back on the
# upcoming tasks list (finished sessions don't hold on to them).
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/end", methods=["POST"])
def session_end(subject_id, session_id):
    session = get_session(subject_id, session_id)
    if session["status"] not in ("running", "paused"):
        return jsonify(saved=False, error="This session isn't running."), 400
    connection = get_connection()
    end_session(connection, session)
    connection.commit()
    connection.close()
    return jsonify(saved=True, url=url_for("session_page", subject_id=subject_id, session_id=session_id))


# The arrival notice was closed: don't show it again for this task.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/notice", methods=["POST"])
def session_notice(subject_id, session_id):
    session = get_session(subject_id, session_id)
    connection = get_connection()
    connection.execute("UPDATE session_items SET notice_seen = 1 WHERE id = ? AND session_id = ?",
                       (session["current_item_id"], session_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# Ticking a to-do off (or on again). JSON {"index": 0, "done": true}.
@app.route("/subjects/<int:subject_id>/sessions/items/<int:item_id>/todo", methods=["POST"])
def session_todo(subject_id, item_id):
    item = get_session_item(subject_id, item_id)
    data = request.get_json(silent=True) or {}
    try:
        todos = json.loads(item["todos"] or "[]")
        todos[int(data.get("index"))]["done"] = bool(data.get("done"))
    except (ValueError, TypeError, IndexError, KeyError):
        return jsonify(saved=False, error="That to-do couldn't be found."), 400
    connection = get_connection()
    connection.execute("UPDATE session_items SET todos = ? WHERE id = ?", (json.dumps(todos), item_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# --- S4: extra time, skipping and going back --------------------------------------

def current_item(session):
    """The task you're on in a session (or None)."""
    connection = get_connection()
    row = connection.execute("SELECT * FROM session_items WHERE id = ?", (session["current_item_id"],)).fetchone()
    connection.close()
    return row


# "Extra time" when time's up: JSON {"minutes": 5} (1 to 120). The task's
# time then shows as "25 min + 5 min (ET)".
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/extra", methods=["POST"])
def session_extra(subject_id, session_id):
    session = get_session(subject_id, session_id)
    item = current_item(session)
    try:
        minutes = int((request.get_json(silent=True) or {}).get("minutes"))
    except (TypeError, ValueError):
        minutes = 0
    if item is None or not 1 <= minutes <= 120:
        return jsonify(saved=False, error="Choose between 1 and 120 extra minutes."), 400
    connection = get_connection()
    connection.execute("UPDATE session_items SET extra_minutes = extra_minutes + ? WHERE id = ?", (minutes, item["id"]))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# ⏭ Skip: JSON {"reason": "..."} (a reason is required). The task's timer
# stops (its time is kept) and the next task starts.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/skip", methods=["POST"])
def session_skip(subject_id, session_id):
    session = get_session(subject_id, session_id)
    if session["status"] not in ("running", "paused"):
        return jsonify(saved=False, error="This session isn't running."), 400
    reason = str((request.get_json(silent=True) or {}).get("reason", "")).strip()[:500]
    if not reason:
        return jsonify(saved=False, error="Write why you're skipping it."), 400
    item = current_item(session)
    connection = get_connection()
    if item:
        connection.execute("UPDATE session_items SET status = 'skipped', skip_reason = ?, elapsed_seconds = ?, "
                           "running_since = NULL WHERE id = ?", (reason, item_seconds(item), item["id"]))
    url = move_to_next(connection, subject_id, session)
    connection.commit()
    connection.close()
    return jsonify(saved=True, url=url)


def move_to_next(connection, subject_id, session):
    """Start the next task still to come, or finish the session if there
    isn't one. Gives the page to go to."""
    following = connection.execute("SELECT * FROM session_items WHERE session_id = ? AND status = 'pending' "
                                   "ORDER BY position, id LIMIT 1", (session["id"],)).fetchone()
    if following:
        begin_item(connection, following, session["status"] == "running")
        return destination_url(subject_id, session["id"], following)
    end_session(connection, session)
    return url_for("session_page", subject_id=subject_id, session_id=session["id"])


# ↩ Go back to a skipped or done task (from the flow panel). The task you
# were on goes back in the queue, so you return to it after. A skipped
# task's timer carries on; a done task counts its extra time (ET).
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/revisit/<int:item_id>", methods=["POST"])
def session_revisit(subject_id, session_id, item_id):
    session = get_session(subject_id, session_id)
    if session["status"] not in ("running", "paused"):
        return jsonify(saved=False, error="This session isn't running."), 400
    target = get_session_item(subject_id, item_id)
    if target["session_id"] != session_id or target["status"] not in ("skipped", "done"):
        return jsonify(saved=False, error="Only a skipped or done task can be gone back to."), 400
    now_item = current_item(session)
    connection = get_connection()
    if now_item and now_item["id"] != item_id:
        # Back in the queue, with its time so far kept
        connection.execute("UPDATE session_items SET status = 'pending', elapsed_seconds = ?, running_since = NULL "
                           "WHERE id = ?", (item_seconds(now_item), now_item["id"]))
    if target["status"] == "done":
        # Count the extra time from now (revisit_from = its time spent so far)
        connection.execute("UPDATE session_items SET revisit_from = elapsed_seconds, notice_seen = 1 WHERE id = ?",
                           (item_id,))
    begin_item(connection, target, session["status"] == "running")
    connection.commit()
    connection.close()
    return jsonify(saved=True, url=destination_url(subject_id, session_id, target))


# The Now screen: a big timer and the to-dos, for breaks and tasks that
# don't happen in a particular part of the app.
@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/now")
def session_now(subject_id, session_id):
    subject = get_subject(subject_id)
    session = get_session(subject_id, session_id)
    if session["status"] not in ("running", "paused"):
        return redirect(url_for("session_page", subject_id=subject_id, session_id=session_id))
    return render_template("session_now.html", subject=subject, session=session)


# --- Phase 5, S5: what a session recorded ---------------------------------------
# Everything done in the session's subject between its real start and end
# (or now, while it's running) counts as done IN the session, including
# while it was paused (the user's choice). Most parts of the app already
# keep the time of every mark, review, retest and new item; notes and
# resources use the activity log (log_activity()).

def session_activity(subject_id, session):
    """What was done during a session, grouped by part of the app: a list of
    {"icon", "title", "summary", "lines": [{"text", "url", "time", "note"}]},
    leaving out parts with nothing in them."""
    if not session["started_at"]:
        return []
    start = session["started_at"]
    end = session["finished_at"] or now_for_saving()
    window = (start, end)
    # The usual way to tie an item to this subject: its subtopic's topic
    in_subject = "JOIN subtopics ON {t}.subtopic_id = subtopics.id JOIN topics ON subtopics.topic_id = topics.id"
    connection = get_connection()
    sections = []

    def section(icon, title, lines, summary=""):
        """Add a part of the app, if anything happened in it."""
        if lines or summary:
            sections.append({"icon": icon, "title": title, "summary": summary,
                             "lines": sorted(lines, key=lambda line: line["time"])})

    def line(text, url, time, note=""):
        return {"text": text, "url": url, "time": time, "note": note}

    # 📝 Notes: written (made in the session) or edited (from the log)
    notes = {}
    for row in connection.execute(
            "SELECT notes.id, notes.title, notes.created_at FROM notes " + in_subject.format(t="notes") +
            " WHERE topics.subject_id = ? AND notes.deleted_at IS NULL AND notes.created_at BETWEEN ? AND ?",
            (subject_id, *window)):
        notes[row["id"]] = line(row["title"], url_for("note_page", subject_id=subject_id, note_id=row["id"]),
                                row["created_at"], "written")
    for row in connection.execute(
            "SELECT notes.id, notes.title, MAX(activity_log.at) AS at FROM activity_log "
            "JOIN notes ON activity_log.item_id = notes.id WHERE activity_log.kind = 'note_edit' "
            "AND activity_log.subject_id = ? AND notes.deleted_at IS NULL AND activity_log.at BETWEEN ? AND ? "
            "GROUP BY notes.id", (subject_id, *window)):
        if row["id"] not in notes:
            notes[row["id"]] = line(row["title"], url_for("note_page", subject_id=subject_id, note_id=row["id"]),
                                    row["at"], "edited")
    section("📝", "Notes", list(notes.values()))

    # 📚 Resources opened (from the log)
    section("📚", "Resources opened", [
        line(row["title"], url_for("resource_page", subject_id=subject_id, resource_id=row["id"]), row["at"],
             f"opened {row['times']} times" if row["times"] > 1 else "")
        for row in connection.execute(
            "SELECT resources.id, resources.title, MIN(activity_log.at) AS at, COUNT(*) AS times FROM activity_log "
            "JOIN resources ON activity_log.item_id = resources.id WHERE activity_log.kind = 'resource_open' "
            "AND activity_log.subject_id = ? AND resources.deleted_at IS NULL AND activity_log.at BETWEEN ? AND ? "
            "GROUP BY resources.id", (subject_id, *window))])

    # 🎯 Training ground: each set worked on, its mark total, and each
    # question's mark (its LATEST mark in the session, if marked twice)
    sets = {}
    for row in connection.execute(
            "SELECT question_attempts.*, set_questions.label, question_sets.id AS set_id, question_sets.title "
            "FROM question_attempts JOIN set_questions ON question_attempts.question_id = set_questions.id "
            "JOIN question_sets ON set_questions.set_id = question_sets.id "
            "WHERE question_sets.subject_id = ? AND question_attempts.attempted_at BETWEEN ? AND ? "
            "ORDER BY question_attempts.attempted_at", (subject_id, *window)):
        group = sets.setdefault(row["set_id"], {"title": row["title"], "time": row["attempted_at"], "latest": {}})
        group["latest"][row["question_id"]] = row   # oldest first, so the last one wins
    training = []
    for set_id, group in sets.items():
        marks = list(group["latest"].values())
        scored = sum(m["marks_scored"] for m in marks)
        available = sum(m["marks_available"] for m in marks)
        # e.g. "✓ 1(a) 2/2 · ✗ 1(b) 1/3"
        each = " · ".join(f"{'✓' if m['correct'] else '✗'} {m['label']} {m['marks_scored']}/{m['marks_available']}"
                          for m in marks)
        training.append(line(f"{group['title']}: {scored} / {available} marks", url_for(
            "question_set_overview", subject_id=subject_id, set_id=set_id), group["time"], each))
    cues = connection.execute(
        "SELECT quiz_cards.id, quiz_cards.front, quiz_cards.created_at FROM quiz_cards " + in_subject.format(t="quiz_cards") +
        " WHERE topics.subject_id = ? AND quiz_cards.from_question_id IS NOT NULL AND quiz_cards.deleted_at IS NULL "
        "AND quiz_cards.created_at BETWEEN ? AND ?", (subject_id, *window)).fetchall()
    training += [line(f"Cue: {short(c['front'], 70) or '(empty card)'}",
                      url_for("quiz_card", subject_id=subject_id, card_id=c["id"]), c["created_at"]) for c in cues]
    section("🎯", "Training ground", training)

    # 🃏 / 🧠 Quiz areas: cards reviewed (right / wrong), and cards made
    for area, area_name in QUIZ_AREAS.items():
        reviewed = connection.execute(
            "SELECT COUNT(*) AS n, COALESCE(SUM(quiz_reviews.correct), 0) AS right FROM quiz_reviews "
            "JOIN quiz_items ON quiz_reviews.item_id = quiz_items.id JOIN quiz_cards ON quiz_items.card_id = quiz_cards.id "
            + in_subject.format(t="quiz_cards") +
            " WHERE topics.subject_id = ? AND quiz_cards.area = ? AND quiz_reviews.reviewed_at BETWEEN ? AND ?",
            (subject_id, area, *window)).fetchone()
        made = connection.execute(
            "SELECT quiz_cards.id, quiz_cards.front, quiz_cards.created_at FROM quiz_cards " + in_subject.format(t="quiz_cards") +
            " WHERE topics.subject_id = ? AND quiz_cards.area = ? AND quiz_cards.from_question_id IS NULL "
            "AND quiz_cards.deleted_at IS NULL AND quiz_cards.created_at BETWEEN ? AND ?",
            (subject_id, area, *window)).fetchall()
        section("🃏" if area == "flashcards" else "🧠", area_name,
                [line(f"Made: {short(c['front'], 70) or '(empty card)'}",
                      url_for("quiz_card", subject_id=subject_id, card_id=c["id"]), c["created_at"]) for c in made],
                f"{reviewed['n']} reviewed · {reviewed['right']} right · {reviewed['n'] - reviewed['right']} wrong"
                if reviewed["n"] else "")

    # ❌ Error log: retests (right / wrong) and new entries logged
    retests = connection.execute(
        "SELECT COUNT(*) AS n, COALESCE(SUM(error_reviews.correct), 0) AS right FROM error_reviews "
        "JOIN error_entries ON error_reviews.entry_id = error_entries.id " + in_subject.format(t="error_entries") +
        " WHERE topics.subject_id = ? AND error_reviews.reviewed_at BETWEEN ? AND ?", (subject_id, *window)).fetchone()
    logged = connection.execute(
        "SELECT error_entries.id, error_entries.source, error_entries.question, error_entries.created_at "
        "FROM error_entries " + in_subject.format(t="error_entries") +
        " WHERE topics.subject_id = ? AND error_entries.deleted_at IS NULL AND error_entries.created_at BETWEEN ? AND ?",
        (subject_id, *window)).fetchall()
    section("❌", "Error log", [line(f"Logged: {e['source'] or short(e['question'], 70) or 'a question'}",
                                    url_for("error_entry", subject_id=subject_id, entry_id=e["id"]), e["created_at"])
                               for e in logged],
            f"{retests['n']} retested · {retests['right']} right · {retests['n'] - retests['right']} wrong"
            if retests["n"] else "")

    # ❓ Meta-questions: written and answered
    metas = []
    for m in connection.execute(
            "SELECT meta_questions.* FROM meta_questions " + in_subject.format(t="meta_questions") +
            " WHERE topics.subject_id = ? AND meta_questions.deleted_at IS NULL "
            "AND (meta_questions.created_at BETWEEN ? AND ? OR meta_questions.answered_at BETWEEN ? AND ?)",
            (subject_id, *window, *window)):
        url = url_for("meta_questions", subject_id=subject_id, folder=f"subtopic-{m['subtopic_id']}")
        if start <= m["created_at"] <= end:
            metas.append(line(f"Wrote: {short(m['question'], 70) or '(no question yet)'}", url, m["created_at"]))
        if m["answered_at"] and start <= m["answered_at"] <= end:
            metas.append(line(f"Answered: {short(m['question'], 70) or '(no question)'}", url, m["answered_at"]))
    section("❓", "Meta-questions", metas)

    # 📋 Your own tasks ticked done
    section("📋", "Your own tasks", [
        line(f"Done: {t['name']}", url_for("sessions", subject_id=subject_id), t["done_at"])
        for t in connection.execute("SELECT * FROM own_tasks WHERE subject_id = ? AND deleted_at IS NULL "
                                    "AND done_at BETWEEN ? AND ?", (subject_id, *window))])
    connection.close()
    return sections


# --- Your own tasks ---

def get_own_task(subject_id, task_id):
    """Find one of your own tasks in this subject (in the Bin or not), or 404."""
    connection = get_connection()
    row = connection.execute(OWN_TASK_SELECT + "WHERE own_tasks.id = ? AND own_tasks.subject_id = ?",
                             (task_id, subject_id)).fetchone()
    connection.close()
    if row is None:
        abort(404)
    return row


# "+ Your own task": JSON {"name", "place" ("topic-3" / "subtopic-7"), "day"}.
@app.route("/subjects/<int:subject_id>/own-tasks/new", methods=["POST"])
def new_own_task(subject_id):
    get_subject(subject_id)
    data = request.get_json(silent=True) or {}
    name = str(data.get("name", "")).strip()[:200]
    spot = read_place(subject_id, data.get("place", ""))
    day = read_day(data.get("day"))
    if not name:
        return jsonify(saved=False, error="Type what the task is."), 400
    if spot is None:
        return jsonify(saved=False, error="Choose the topic or subtopic it's for."), 400
    if day is None:
        return jsonify(saved=False, error="Choose its due date."), 400
    connection = get_connection()
    connection.execute("INSERT INTO own_tasks (subject_id, name, topic_id, subtopic_id, due_date, created_at) "
                       "VALUES (?, ?, ?, ?, ?, ?)", (subject_id, name, spot[0], spot[1], day.isoformat(), now_for_saving()))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# ✓ Done (e.g. done outside a session): it leaves the list for good.
@app.route("/subjects/<int:subject_id>/own-tasks/<int:task_id>/done", methods=["POST"])
def own_task_done(subject_id, task_id):
    get_subject(subject_id)
    get_own_task(subject_id, task_id)
    connection = get_connection()
    connection.execute("UPDATE own_tasks SET done_at = ? WHERE id = ?", (now_for_saving(), task_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True)


# 🗑 Move to the Bin (with Undo on the plan page).
@app.route("/subjects/<int:subject_id>/own-tasks/<int:task_id>/delete", methods=["POST"])
def delete_own_task(subject_id, task_id):
    get_subject(subject_id)
    task = get_own_task(subject_id, task_id)
    connection = get_connection()
    connection.execute("UPDATE own_tasks SET deleted_at = ? WHERE id = ?", (now_for_saving(), task_id))
    connection.commit()
    connection.close()
    return jsonify(saved=True, name=task["name"],
                   undo_url=url_for("restore_own_task", subject_id=subject_id, task_id=task_id))


# Restore: from the plan page's Undo (JSON) or from a Bin page (a form,
# which goes back to that Bin page).
@app.route("/subjects/<int:subject_id>/own-tasks/<int:task_id>/restore", methods=["POST"])
def restore_own_task(subject_id, task_id):
    get_subject(subject_id)
    get_own_task(subject_id, task_id)
    connection = get_connection()
    connection.execute("UPDATE own_tasks SET deleted_at = NULL WHERE id = ?", (task_id,))
    connection.commit()
    connection.close()
    if request.is_json:
        return jsonify(saved=True)
    return back_to_bin(subject_id, "sessions")


@app.route("/subjects/<int:subject_id>/own-tasks/<int:task_id>/delete-forever", methods=["POST"])
def delete_own_task_for_good(subject_id, task_id):
    get_subject(subject_id)
    task = get_own_task(subject_id, task_id)
    if not task["deleted_at"]:
        abort(400)
    connection = get_connection()
    connection.execute("DELETE FROM own_tasks WHERE id = ?", (task_id,))
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "sessions")


def binned_own_tasks(subject_id):
    """Your own tasks in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(OWN_TASK_SELECT + "WHERE own_tasks.subject_id = ? AND own_tasks.deleted_at IS NOT NULL "
                              "ORDER BY own_tasks.deleted_at DESC", (subject_id,)).fetchall()
    connection.close()
    return rows


# --- Sessions and the Bin ---

def binned_sessions(subject_id):
    """The sessions in this subject's Bin, most recently deleted first."""
    connection = get_connection()
    rows = connection.execute(SESSION_SELECT + "WHERE study_sessions.subject_id = ? "
                              "AND study_sessions.deleted_at IS NOT NULL ORDER BY study_sessions.deleted_at DESC",
                              (subject_id,)).fetchall()
    connection.close()
    return rows


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/delete", methods=["POST"])
def delete_session(subject_id, session_id):
    """Move a session to the Bin."""
    get_subject(subject_id)
    get_session(subject_id, session_id)
    connection = get_connection()
    connection.execute("UPDATE study_sessions SET deleted_at = ? WHERE id = ?", (now_for_saving(), session_id))
    connection.commit()
    connection.close()
    return redirect(url_for("sessions", subject_id=subject_id, binned=session_id))


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/restore", methods=["POST"])
def restore_session(subject_id, session_id):
    """Take a session out of the Bin, then open it."""
    get_subject(subject_id)
    get_session(subject_id, session_id)
    connection = get_connection()
    connection.execute("UPDATE study_sessions SET deleted_at = NULL WHERE id = ?", (session_id,))
    connection.commit()
    connection.close()
    return redirect(url_for("session_page", subject_id=subject_id, session_id=session_id))


@app.route("/subjects/<int:subject_id>/sessions/<int:session_id>/delete-forever", methods=["POST"])
def delete_session_for_good(subject_id, session_id):
    """Delete one session from the Bin for good (its tasks go with it)."""
    get_subject(subject_id)
    session = get_session(subject_id, session_id)
    if not session["deleted_at"]:
        abort(400)
    connection = get_connection()
    connection.execute("DELETE FROM study_sessions WHERE id = ?", (session_id,))
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "sessions")


@app.route("/subjects/<int:subject_id>/sessions/bin")
def sessions_bin(subject_id):
    """Show the sessions in this subject's Bin."""
    subject = get_subject(subject_id)
    return render_template("sessions_bin.html", subject=subject, items=binned_sessions(subject_id),
                           own_tasks=binned_own_tasks(subject_id), bin=bin_status(subject_id))


@app.route("/subjects/<int:subject_id>/sessions/bin/empty", methods=["POST"])
def empty_sessions_bin(subject_id):
    """Delete every SESSION (and own task) in this subject's Bin for good."""
    get_subject(subject_id)
    connection = get_connection()
    connection.execute("DELETE FROM study_sessions WHERE subject_id = ? AND deleted_at IS NOT NULL", (subject_id,))
    connection.execute("DELETE FROM own_tasks WHERE subject_id = ? AND deleted_at IS NOT NULL", (subject_id,))
    connection.commit()
    connection.close()
    return back_to_bin(subject_id, "sessions")


# Give older items an estimated completion time (see the function above).
# This runs once, each time the app starts.
estimate_old_completions()


# --- Phase 5, S6: the Schedule ---------------------------------------------------
# One page for ALL subjects (/schedule), in four views: Month, 2 weeks, Week
# and Day. Every session is a "timebox": planned ones where they're planned
# (as long as their tasks and breaks add up to), finished ones where they
# REALLY happened. Opened from a subject (?subject_id=N), the page keeps
# that subject's header and menu, so you can go straight back.

SCHEDULE_VIEWS = {"month": "Month", "2weeks": "2 weeks", "week": "Week", "day": "Day"}


def subject_colour(subject):
    """A subject's colour code for the Schedule, e.g. "#2a78d6"."""
    return SUBJECT_COLOURS.get(subject["colour"], SUBJECT_COLOURS["grey"])[1]
app.add_template_global(subject_colour)
# The list of colours, for the "Change colour" buttons
app.jinja_env.globals["subject_colours"] = SUBJECT_COLOURS


def schedule_blocks(first_day, last_day):
    """Every session (all subjects, not in the Bin) that starts between two
    UK days, as timeboxes: a dictionary per session with its subject,
    colour, UK start and end times, state and tasks, sorted by start."""
    now = datetime.now(timezone.utc)
    # The days' edges in UTC (a UK day doesn't start at midnight UTC in summer)
    window_start = uk_to_utc(first_day.isoformat(), "00:00")
    window_end = uk_to_utc((last_day + timedelta(days=1)).isoformat(), "00:00")
    connection = get_connection()
    rows = connection.execute(
        SESSION_SELECT.replace("SELECT study_sessions.*,", "SELECT study_sessions.*, subjects.name AS subject_name, "
                               "subjects.colour AS subject_colour,")
        + "JOIN subjects ON study_sessions.subject_id = subjects.id "
        # Started sessions are placed by their REAL start, others by the plan
        "WHERE study_sessions.deleted_at IS NULL "
        "AND COALESCE(study_sessions.started_at, study_sessions.planned_start) >= ? "
        "AND COALESCE(study_sessions.started_at, study_sessions.planned_start) < ?",
        (window_start, window_end)).fetchall()
    connection.close()
    blocks = []
    for row in rows:
        items = session_items_of(row["id"])
        planned = timedelta(minutes=session_minutes(items))
        if row["status"] == "finished":
            # Where it really happened
            start = datetime.fromisoformat(row["started_at"])
            end = datetime.fromisoformat(row["finished_at"] or row["started_at"])
            state = "done"
        elif row["status"] in ("running", "paused"):
            # Started: from its real start to now, or its planned end if later
            start = datetime.fromisoformat(row["started_at"])
            end = max(now, start + planned)
            state = "running"
        else:
            # Planned: where it's planned. "Missed" once its end has passed
            # without it being started.
            start = datetime.fromisoformat(row["planned_start"])
            end = start + planned
            state = "missed" if end < now else "planned"
        tasks = [item for item in items if item["kind"] == "task"]
        blocks.append({
            "id": row["id"],
            "title": row["title"],
            "subject_name": row["subject_name"],
            "colour": SUBJECT_COLOURS.get(row["subject_colour"], SUBJECT_COLOURS["grey"])[1],
            "focus": session_focus(row),
            # In UK time, so the day and the times are the UK ones
            "start": start.astimezone(UK),
            "end": end.astimezone(UK),
            "state": state,
            "unplanned": row["unplanned"],   # S6b: shown as "⚡ Unplanned"
            "tasks": len(tasks),
            "done": sum(1 for item in tasks if item["status"] == "done"),
            "items": items,
            "url": url_for("session_page", subject_id=row["subject_id"], session_id=row["id"]),
        })
    return sorted(blocks, key=lambda block: block["start"])


def block_minutes(block, day):
    """Where a timebox sits on its day, in minutes after midnight: (from,
    to). A session running past midnight is cut off at the end of the day,
    and very short ones get at least 20 minutes, so they can be read."""
    start = block["start"].hour * 60 + block["start"].minute
    end = block["end"].hour * 60 + block["end"].minute if block["end"].date() == day else 24 * 60
    return start, max(end, start + 20)


def lay_out_day(blocks, day):
    """Give each timebox on a day a "lane", so sessions at the same time sit
    SIDE BY SIDE instead of on top of each other. Sessions that overlap form
    a group; each group is split into as many lanes as it needs."""
    group, group_end, lanes = [], -1, []

    def finish_group():
        # Every timebox in the group shares the width between the lanes
        for block in group:
            block["lanes"] = len(lanes)

    for block in blocks:   # already sorted by start time
        start, end = block_minutes(block, day)
        if start >= group_end:
            # Doesn't overlap the group so far: start a new group
            finish_group()
            group, lanes = [], []
        # The first lane that's free by this start time (or a new lane)
        lane = next((n for n, lane_end in enumerate(lanes) if lane_end <= start), len(lanes))
        if lane == len(lanes):
            lanes.append(end)
        else:
            lanes[lane] = end
        block["lane"] = lane
        group.append(block)
        group_end = max(group_end, end)
    finish_group()


def schedule_data(view, anchor):
    """Everything the Schedule page shows for one view around one date.
    view: "month", "2weeks", "week" or "day"; anchor: the date it's about."""
    if view == "month":
        first_of_month = anchor.replace(day=1)
        # The last day of the month: the 1st of next month, minus a day
        next_month = (first_of_month + timedelta(days=32)).replace(day=1)
        # Whole weeks, Monday to Sunday (weekday(): Monday = 0)
        first_day = first_of_month - timedelta(days=first_of_month.weekday())
        last_day = next_month - timedelta(days=1)
        last_day += timedelta(days=6 - last_day.weekday())
        title = first_of_month.strftime("%B %Y")
        previous = (first_of_month - timedelta(days=1)).replace(day=1)
        following = next_month
    elif view == "day":
        first_day = last_day = anchor
        title = anchor.strftime("%A %d/%m/%Y")
        previous, following = anchor - timedelta(days=1), anchor + timedelta(days=1)
    else:
        # A week (or two) starting on the Monday of the anchor's week
        length = 14 if view == "2weeks" else 7
        first_day = anchor - timedelta(days=anchor.weekday())
        last_day = first_day + timedelta(days=length - 1)
        title = f"{first_day.strftime('%d/%m/%Y')} – {last_day.strftime('%d/%m/%Y')}"
        previous, following = anchor - timedelta(days=length), anchor + timedelta(days=length)

    blocks = schedule_blocks(first_day, last_day)
    days = []
    day = first_day
    while day <= last_day:
        on_day = [block for block in blocks if block["start"].date() == day]
        lay_out_day(on_day, day)
        days.append({"date": day, "blocks": on_day, "in_month": view != "month" or day.month == anchor.month})
        day += timedelta(days=1)

    # The hours the time grid shows: normally SCHEDULE_FIRST_HOUR to
    # SCHEDULE_LAST_HOUR, stretched to fit any session outside them
    first_hour, last_hour = SCHEDULE_FIRST_HOUR, SCHEDULE_LAST_HOUR
    for d in days:
        for block in d["blocks"]:
            start, end = block_minutes(block, d["date"])
            first_hour = min(first_hour, start // 60)
            last_hour = max(last_hour, -(-end // 60))   # -(-x // 60) rounds UP
    total = (last_hour - first_hour) * 60
    for d in days:
        for block in d["blocks"]:
            start, end = block_minutes(block, d["date"])
            # As percentages of the grid's height and width, for the CSS
            block["top"] = round((start - first_hour * 60) / total * 100, 3)
            block["height"] = round((end - start) / total * 100, 3)
            block["width"] = round(100 / block["lanes"], 3)
            block["left"] = round(block["lane"] * 100 / block["lanes"], 3)

    return {
        "view": view, "anchor": anchor, "title": title, "days": days,
        # The grid's views show days in rows of 7 (2 weeks = two rows)
        "weeks": [days[n:n + 7] for n in range(0, len(days), 7)],
        "hours": list(range(first_hour, last_hour)),
        "previous": previous, "following": following, "today": today_uk(),
    }


@app.route("/schedule")
def schedule():
    """The Schedule: every subject's sessions, in a Month, 2 weeks, Week or
    Day view. ?view=..., ?date=YYYY-MM-DD (the day it's about; default
    today), ?subject_id=N (the subject you came from, for the header)."""
    view = request.args.get("view", "week")
    if view not in SCHEDULE_VIEWS:
        view = "week"
    try:
        anchor = date.fromisoformat(request.args.get("date", ""))
    except ValueError:
        anchor = today_uk()
    # The subject you came from (if it exists): keeps its header and menu
    subject = None
    came_from = request.args.get("subject_id", type=int)
    connection = get_connection()
    if came_from:
        subject = connection.execute("SELECT * FROM subjects WHERE id = ?", (came_from,)).fetchone()
    all_subjects = connection.execute("SELECT * FROM subjects ORDER BY name").fetchall()
    connection.close()

    def link(**changes):
        """This page's address with some parts changed, e.g. link(view="day")."""
        parts = {"view": view, "date": anchor.isoformat()}
        if subject:
            parts["subject_id"] = subject["id"]
        parts.update(changes)
        return url_for("schedule", **parts)

    return render_template("schedule.html", subject=subject, subjects=all_subjects,
                           data=schedule_data(view, anchor), views=SCHEDULE_VIEWS, link=link)


@app.route("/subjects/<int:subject_id>/colour", methods=["POST"])
def subject_colour_save(subject_id):
    """Change a subject's colour on the Schedule (a small form), then go back."""
    get_subject(subject_id)
    colour = request.form.get("colour", "")
    if colour in SUBJECT_COLOURS:
        connection = get_connection()
        connection.execute("UPDATE subjects SET colour = ? WHERE id = ?", (colour, subject_id))
        connection.commit()
        connection.close()
    # Back to the Schedule page you were on. Only an address on THIS site
    # that starts with /schedule is allowed (never another website).
    back = request.form.get("back", "")
    return redirect(back if back.startswith("/schedule") else url_for("schedule"))


# --- Start the app ---------------------------------------------------

# This part only runs when you start this file directly with  py app.py
# (not when another file imports it).
# debug=True does two helpful things while you're learning:
#   1. it restarts the app automatically when you save a code change
#   2. it shows a detailed error page if something breaks
# Only use debug=True on your own computer, never on a public website.
if __name__ == "__main__":
    app.run(debug=True)
