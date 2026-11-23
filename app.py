# app.py
# ------------------------------------------------------------------
# This is the main file: the one you run with  py app.py
# It creates the web app and decides what each web address (URL) shows.
# ------------------------------------------------------------------

# --- Imports: load the tools this file needs -----------------------

# timedelta = an amount of time, e.g. "1 day", which we can add to a date.
from datetime import timedelta

# Tools from Flask:
#   Flask           - creates the web app
#   abort           - stops and shows an error page, e.g. "404 Not Found"
#   render_template - fills in an HTML file from the "templates" folder
#   request         - holds what the browser sent us (e.g. form answers)
#   redirect        - sends the browser to a different page
#   url_for         - works out the web address of one of our pages
from flask import Flask, abort, redirect, render_template, request, url_for

# Our own functions and settings, from our other files.
from database import create_table, get_connection
from dates import now_for_saving, today_uk, uk_date, uk_datetime
from settings import FIRST_REVIEW_GAP, REVIEW_GAPS


# --- Set up the app -------------------------------------------------

# Create the web app. __name__ tells Flask where this file is,
# so it can find the "templates" and "static" folders next to it.
app = Flask(__name__)

# Register our date helpers as template "filters".
# A filter changes a value as it's printed into a page, using a | (pipe):
#   {{ subject["created_at"] | uk_datetime }}  shows  23/11/2026 14:05
app.add_template_filter(uk_date)
app.add_template_filter(uk_datetime)

# Make sure the database tables exist before anyone loads a page.
create_table()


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


# --- Progress tracker -------------------------------------------------
# NOTE: this is still the OLD Red/Amber/Green subtopic table. In the next
# step (topics and subtopics) it will be reorganised, as the spec says.

@app.route("/subjects/<int:subject_id>/tracker")
def tracker(subject_id):
    """Show this subject's subtopics in a table."""
    subject = get_subject(subject_id)

    connection = get_connection()
    # Only get subtopics for THIS subject. For now, subtopics store their
    # subject as text, so we match on the subject's name.
    # ORDER BY: soonest review first; if two are due on the same day,
    # put them in alphabetical order.
    subtopics = connection.execute(
        "SELECT * FROM subtopics WHERE subject = ? COLLATE NOCASE "
        "ORDER BY next_review, name",
        (subject["name"],),
    ).fetchall()
    connection.close()

    return render_template("tracker.html", subject=subject, subtopics=subtopics)


@app.route("/subjects/<int:subject_id>/tracker/add", methods=["GET", "POST"])
def add_subtopic(subject_id):
    """Show the form, or save a new subtopic when the form is sent."""
    subject = get_subject(subject_id)

    # Get the tag names from settings: ["Red", "Amber", "Green"].
    tags = list(REVIEW_GAPS.keys())

    if request.method == "POST":
        # Read the answers from the form. The subject isn't in the form
        # any more: it comes from the subject you're inside.
        name = request.form.get("name", "").strip()
        tag = request.form.get("tag", "")

        # Check the answers before saving. If anything is wrong,
        # show the form again with an error message.
        if not name or tag not in tags:
            error = "Please type a name and choose a tag."
            return render_template(
                "add.html", subject=subject, tags=tags, error=error
            )

        # Work out the dates (Option A): today counts as your first blurt,
        # and the first review is FIRST_REVIEW_GAP days later (tomorrow).
        # today_uk() uses the UK date, wherever the computer is.
        today = today_uk()
        next_review = today + timedelta(days=FIRST_REVIEW_GAP)

        # Save the new subtopic in the database.
        connection = get_connection()
        connection.execute(
            # The ? marks are placeholders, filled in safely in order.
            # This protects against "SQL injection": anything typed into the
            # form is stored as plain text instead of being run as a command.
            "INSERT INTO subtopics (name, subject, tag, last_blurted, next_review) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, subject["name"], tag, today.isoformat(), next_review.isoformat()),
        )
        connection.commit()
        connection.close()

        # Send the browser back to this subject's tracker.
        # url_for needs the subject_id because the tracker's address has one.
        return redirect(url_for("tracker", subject_id=subject_id))

    # GET: just show the empty form.
    return render_template("add.html", subject=subject, tags=tags)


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


@app.route("/subjects/<int:subject_id>/notes")
def notes(subject_id):
    """Notes: will store your notes, organised by topic and subtopic."""
    return render_template(
        "coming_soon.html",
        subject=get_subject(subject_id),
        title="Notes",
        description="Create and upload notes, organised in folders by "
        "topic and subtopic.",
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
