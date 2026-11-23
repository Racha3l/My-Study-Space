# app.py
# ------------------------------------------------------------------
# This is the main file: the one you run with  py app.py
# It creates the web app and decides what each web address (URL) shows.
# ------------------------------------------------------------------

# --- Imports: load the tools this file needs -----------------------

# timedelta = an amount of time, e.g. "1 day", which we can add to a date.
from datetime import timedelta

# os.path helps build file paths; uuid makes long random names, which we
# use to name uploaded files so two files can never have the same name.
import os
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

# Our own functions and settings, from our other files.
from database import create_table, get_connection
from dates import now_for_saving, today_uk, uk_date, uk_datetime, uk_time
from settings import (FIRST_REVIEW_GAP, MAX_UPLOAD_MB, NOTE_IMAGE_TYPES, REVIEW_GAPS,
                      UPLOAD_FOLDER)


# --- Set up the app -------------------------------------------------

# Create the web app. __name__ tells Flask where this file is,
# so it can find the "templates" and "static" folders next to it.
app = Flask(__name__)

# Register our date helpers as template "filters".
# A filter changes a value as it's printed into a page, using a | (pipe):
#   {{ subject["created_at"] | uk_datetime }}  shows  23/11/2026 14:05
app.add_template_filter(uk_date)
app.add_template_filter(uk_datetime)

# The biggest upload Flask will accept, in bytes (1 MB = 1024 * 1024 bytes).
# Anything bigger is refused before it's even saved.
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD_MB * 1024 * 1024

# Make sure the database tables exist before anyone loads a page.
create_table()


# If an upload is too big, Flask stops with error 413 ("too large").
# This sends a clear message back instead, as JSON, which the note editor shows.
@app.errorhandler(413)
def upload_too_large(error):
    return jsonify(saved=False, error=f"That file is too big (the limit is {MAX_UPLOAD_MB} MB)."), 413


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
#   GET  - you opened the page, so show the list of subjects
#   POST - you clicked "Add subject", so save the new one
@app.route("/", methods=["GET", "POST"])
def subjects():
    """Show every subject, and add a new one when the form is sent."""
    # error stays None (nothing) unless something goes wrong below.
    error = None

    if request.method == "POST":
        # Read the subject name from the form. .strip() removes extra spaces.
        name = request.form.get("name", "").strip()

        connection = get_connection()
        # Check whether a subject with this name already exists.
        # (The database ignores capital letters here, thanks to COLLATE NOCASE.)
        existing = connection.execute(
            "SELECT id FROM subjects WHERE name = ?", (name,)
        ).fetchone()

        if not name:
            error = "Please type a subject name."
        elif existing:
            error = f"You already have a subject called {name}."
        else:
            # Save the new subject, with the current time as created_at.
            connection.execute(
                "INSERT INTO subjects (name, created_at) VALUES (?, ?)",
                (name, now_for_saving()),
            )
            connection.commit()
            connection.close()
            # Go back to the list (a fresh GET), so refreshing the page
            # doesn't send the form again and add the subject twice.
            return redirect(url_for("subjects"))

        connection.close()

    # Get every subject, in alphabetical order, to show in the list.
    connection = get_connection()
    all_subjects = connection.execute(
        "SELECT * FROM subjects ORDER BY name"
    ).fetchall()
    connection.close()

    return render_template("subjects.html", subjects=all_subjects, error=error)


# --- Subject home: the hub for one subject ----------------------------

# <int:subject_id> is a "variable" part of the address. For /subjects/3,
# Flask runs subject_home(subject_id=3). "int" means it must be a number.
@app.route("/subjects/<int:subject_id>")
def subject_home(subject_id):
    """Show one subject's home page, with links to all its sections."""
    subject = get_subject(subject_id)
    return render_template("subject_home.html", subject=subject)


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
    """Show this subject's subtopics in a table."""
    subject = get_subject(subject_id)

    connection = get_connection()
    # Get every subtopic in this subject, with its topic's name.
    # The JOIN connects each subtopic to its topic, and the WHERE keeps only
    # topics in this subject. ORDER BY: soonest review first, then by name.
    subtopics = connection.execute(
        "SELECT subtopics.*, topics.name AS topic_name "
        "FROM subtopics JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? "
        "ORDER BY subtopics.next_review, subtopics.name",
        (subject_id,),
    ).fetchall()
    connection.close()

    return render_template("tracker.html", subject=subject, subtopics=subtopics)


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
    # This subtopic's notes, most recently edited first.
    subtopic_notes = connection.execute(
        "SELECT * FROM notes WHERE subtopic_id = ? ORDER BY last_edited_at DESC",
        (subtopic_id,),
    ).fetchall()
    connection.close()

    return render_template(
        "subtopic.html",
        subject=subject,
        subtopic=subtopic,
        topics=all_topics,
        notes=subtopic_notes,
        error=error,
        error_form=error_form,
    )


# --- Placeholder sections (not built yet) ------------------------------
# Each of these will be built properly, one at a time.
# For now they all show the same "Coming soon" page (coming_soon.html).
# Each passes in the subject, a title and a description.


@app.route("/subjects/<int:subject_id>/review")
def review(subject_id):
    """Subtopic review: will list subtopics due today or earlier."""
    return render_template(
        "coming_soon.html",
        subject=get_subject(subject_id),
        title="Subtopic review",
        description="See which subtopics are due for review today.",
    )


@app.route("/subjects/<int:subject_id>/blurt")
def blurt(subject_id):
    """Blurting: will let you check a whiteboard blurt against your notes."""
    return render_template(
        "coming_soon.html",
        subject=get_subject(subject_id),
        title="Blurting",
        # intro is an extra paragraph explaining what blurting is.
        # Only this page passes one in; the other placeholders don't need it.
        intro="Blurting means writing down everything you can remember about "
        "a subtopic from memory, then checking it against your notes to see "
        "what you missed. This app tells you when each subtopic is due, "
        "based on how well you knew it.",
        description="Blurt a subtopic on your whiteboard, check it against "
        "your notes, then choose a new Red/Amber/Green tag.",
    )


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
    # drop them). COUNT(notes.id) counts each subtopic's notes, and
    # GROUP BY makes one result row per subtopic.
    subtopics = connection.execute(
        "SELECT subtopics.id, subtopics.name, subtopics.topic_id, "
        "       COUNT(notes.id) AS note_count "
        "FROM subtopics "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "LEFT JOIN notes ON notes.subtopic_id = subtopics.id "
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
        "       subtopics.name AS subtopic_name, topics.name AS topic_name "
        "FROM notes "
        "JOIN subtopics ON notes.subtopic_id = subtopics.id "
        "JOIN topics ON subtopics.topic_id = topics.id "
        "WHERE topics.subject_id = ? "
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

    return render_template(
        "notes.html",
        subject=subject,
        tree=tree,
        notes=note_rows,
        selected_topic=selected_topic,
        selected_subtopic=selected_subtopic,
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
    """Open a note in the editor."""
    subject = get_subject(subject_id)
    note = get_note(subject_id, note_id)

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

    return render_template(
        "note.html",
        subject=subject,
        note=note,
        tree=get_folder_tree(subject_id),
        previously_opened=previously_opened,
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
    if changed:
        last_edited = now_for_saving()
        connection.execute(
            "UPDATE notes SET title = ?, content = ?, subtopic_id = ?, "
            "last_edited_at = ? WHERE id = ?",
            (title, content, subtopic_id, last_edited, note_id),
        )
        connection.commit()
    connection.close()

    # jsonify turns a Python dictionary into a JSON reply for the browser.
    # The page uses these to show "Saved 14:05" and the new "Last edited".
    return jsonify(
        saved=True,
        saved_at=uk_time(now_for_saving()),
        last_edited=uk_datetime(last_edited),
    )


# --- Images in notes ------------------------------------------------------

# note_editor.js sends an image here when you insert, paste or drag one in.
@app.route("/subjects/<int:subject_id>/notes/<int:note_id>/images", methods=["POST"])
def upload_note_image(subject_id, note_id):
    """Save an image for a note, and reply with the address to show it from."""
    get_subject(subject_id)
    get_note(subject_id, note_id)

    # request.files holds files sent with the request. "image" is the name
    # note_editor.js gives the file.
    image = request.files.get("image")
    if image is None or not image.filename:
        return jsonify(saved=False, error="No image was sent."), 400

    # The file type is the part of the name after the last dot, e.g. "png".
    # rsplit(".", 1) splits once, from the right; [-1] takes the last piece.
    file_type = image.filename.rsplit(".", 1)[-1].lower()
    if file_type not in NOTE_IMAGE_TYPES or not image.mimetype.startswith("image/"):
        return jsonify(saved=False, error="Please use a PNG, JPG, GIF or WebP image."), 400

    # Save it under a new random name (e.g. "3f9c...a1.png"), never the name
    # it came with. That way two images called "screenshot.png" can't
    # overwrite each other, and odd file names can't cause problems.
    stored_name = f"{uuid.uuid4().hex}.{file_type}"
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


@app.route("/subjects/<int:subject_id>/subtopics/<int:subtopic_id>/notes")
def notes_combined(subject_id, subtopic_id):
    """Show all of a subtopic's notes together, as one long page."""
    subject = get_subject(subject_id)
    subtopic = get_subtopic(subject_id, subtopic_id)

    connection = get_connection()
    # Oldest first, so the page reads in the order you wrote the notes.
    subtopic_notes = connection.execute(
        "SELECT * FROM notes WHERE subtopic_id = ? ORDER BY created_at",
        (subtopic_id,),
    ).fetchall()
    connection.close()

    return render_template(
        "notes_combined.html",
        subject=subject,
        subtopic=subtopic,
        notes=subtopic_notes,
    )


# The function is called error_log, not errors, so its name says
# clearly what it is. Its web address still ends in /errors.
@app.route("/subjects/<int:subject_id>/errors")
def error_log(subject_id):
    """Error log: will store exam and practice questions you got wrong."""
    return render_template(
        "coming_soon.html",
        subject=get_subject(subject_id),
        title="Error log",
        description="Keep the exam and practice questions you got wrong, "
        "and retest them so the same mistakes don't happen again.",
    )


@app.route("/subjects/<int:subject_id>/quiz")
def quiz(subject_id):
    """Quiz: will be flashcards using the FSRS spaced repetition algorithm."""
    return render_template(
        "coming_soon.html",
        subject=get_subject(subject_id),
        title="Quiz",
        description="Flashcards that use FSRS, the same spaced repetition "
        "algorithm as Anki, with filters and progress charts.",
    )


# --- Start the app ---------------------------------------------------

# This part only runs when you start this file directly with  py app.py
# (not when another file imports it).
# debug=True does two helpful things while you're learning:
#   1. it restarts the app automatically when you save a code change
#   2. it shows a detailed error page if something breaks
# Only use debug=True on your own computer, never on a public website.
if __name__ == "__main__":
    app.run(debug=True)
