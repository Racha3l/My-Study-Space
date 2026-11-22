# app.py
# ------------------------------------------------------------------
# This is the main file: the one you run with  py app.py
# It creates the web app and decides what each web address (URL) shows.
# ------------------------------------------------------------------

# --- Imports: load the tools this file needs -----------------------

# date = today's date; timedelta = an amount of time, e.g. "1 day",
# which we can add to a date.
from datetime import date, timedelta

# Tools from Flask:
#   Flask           - creates the web app
#   render_template - fills in an HTML file from the "templates" folder
#   request         - holds what the browser sent us (e.g. form answers)
#   redirect        - sends the browser to a different page
#   url_for         - works out the web address of one of our pages
from flask import Flask, redirect, render_template, request, url_for

# Our own functions and settings, from our other files.
from database import create_table, get_connection
from settings import FIRST_REVIEW_GAP, REVIEW_GAPS


# --- Set up the app -------------------------------------------------

# Create the web app. __name__ tells Flask where this file is,
# so it can find the "templates" and "static" folders next to it.
app = Flask(__name__)

# Make sure the database table exists before anyone loads a page.
create_table()


# --- Home page: the navigation hub ----------------------------------

# @app.route("/") connects the web address "/" (the home page,
# http://127.0.0.1:5000/) to the function underneath it.
# Whenever someone visits that address, Flask runs home().
@app.route("/")
def home():
    """Show the home page, with links to every section of the app."""
    # This page doesn't need any data from the database,
    # so we just fill in home.html and send it to the browser.
    return render_template("home.html")


# --- Progress tracker -------------------------------------------------

# The tracker used to be the home page at "/". It now has its own
# address, /tracker. Every link to it uses url_for("tracker"), which looks
# the page up by its FUNCTION name, so all those links updated by themselves.
@app.route("/tracker")
def tracker():
    """Show every subtopic in a table."""

    # Open the database.
    connection = get_connection()

    # Ask the database for every subtopic.
    #   SELECT *          = give me all the columns
    #   FROM subtopics    = from the subtopics table
    #   ORDER BY next_review, name
    #                     = soonest review first; if two are due on the
    #                       same day, put them in alphabetical order
    # .fetchall() collects all the matching rows into a list.
    subtopics = connection.execute(
        "SELECT * FROM subtopics ORDER BY next_review, name"
    ).fetchall()

    # We have the data, so close the database.
    connection.close()

    # Fill in tracker.html and send it to the browser.
    # subtopics=subtopics passes the list into the template, so the
    # template can use the name "subtopics" to build the table.
    return render_template("tracker.html", subtopics=subtopics)


# --- Add a subtopic (part of the progress tracker) --------------------

# This page is at /add. methods=["GET", "POST"] means it handles both:
#   GET  - the browser is asking to SEE the page (you clicked the link)
#   POST - the browser is SENDING form answers (you clicked Save)
@app.route("/add", methods=["GET", "POST"])
def add_subtopic():
    """Show the form, or save a new subtopic when the form is sent."""

    # Get the tag names from settings: ["Red", "Amber", "Green"].
    # The dropdown and the check below both use this list, so if you ever
    # change the tags in settings.py, this page updates by itself.
    tags = list(REVIEW_GAPS.keys())

    # Did you click Save? If so, the request is a POST.
    if request.method == "POST":

        # Read each answer from the form. "name", "subject" and "tag"
        # match the name="..." of each box in add.html.
        # .get(..., "") gives an empty string if a box is missing.
        # .strip() removes spaces at the start and end, so "   "
        # counts as empty.
        name = request.form.get("name", "").strip()
        subject = request.form.get("subject", "").strip()
        tag = request.form.get("tag", "")

        # Check the answers before saving.
        # "not name" is True when name is empty.
        # "tag not in tags" is True when the tag isn't Red/Amber/Green.
        # If anything is wrong, show the form again with an error message
        # and stop here (return ends the function).
        if not name or not subject or tag not in tags:
            error = "Please fill in the name and subject, and choose a tag."
            return render_template("add.html", tags=tags, error=error)

        # Work out the dates (Option A):
        # today counts as your first blurt, and the first review is
        # FIRST_REVIEW_GAP days later (1 day, so tomorrow).
        today = date.today()
        next_review = today + timedelta(days=FIRST_REVIEW_GAP)

        # Save the new subtopic in the database.
        connection = get_connection()
        connection.execute(
            # INSERT INTO adds a new row. The ? marks are placeholders.
            "INSERT INTO subtopics (name, subject, tag, last_blurted, next_review) "
            "VALUES (?, ?, ?, ?, ?)",
            # These values fill the ? marks in order.
            # SQLite inserts them safely, so if someone types database
            # commands into the form, they're stored as plain text
            # instead of being run. (This attack is called "SQL injection".)
            # .isoformat() turns a date into text like "2026-11-08".
            (name, subject, tag, today.isoformat(), next_review.isoformat()),
        )
        connection.commit()  # save permanently
        connection.close()   # finished with the database

        # Send the browser back to the tracker so you can see the new row.
        # url_for("tracker") works out the address of the tracker() page ("/").
        return redirect(url_for("tracker"))

    # If we get here, it was a GET request: you just opened the page.
    # Show the empty form, passing in the tag names for the dropdown.
    return render_template("add.html", tags=tags)


# --- Placeholder sections (not built yet) ------------------------------
# Each of these sections will be built properly, one at a time.
# For now they all show the same "Coming soon" page (coming_soon.html).
# We pass in a title and a description, so each placeholder can say
# which section it is and what it will do.


@app.route("/review")
def review():
    """Subtopic review: will list subtopics due today or earlier."""
    return render_template(
        "coming_soon.html",
        title="Subtopic review",
        description="See which subtopics are due for review today.",
    )


@app.route("/blurt")
def blurt():
    """Blurting: will let you check a whiteboard blurt against your notes."""
    return render_template(
        "coming_soon.html",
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


@app.route("/notes")
def notes():
    """Notes: will store your note files, organised by topic and subtopic."""
    return render_template(
        "coming_soon.html",
        title="Notes",
        description="Upload your note files and organise them by "
        "subject, topic and subtopic.",
    )


# The function is called error_log, not errors, so its name says
# clearly what it is. Its web address is still /errors.
@app.route("/errors")
def error_log():
    """Error log: will store exam and practice questions you got wrong."""
    return render_template(
        "coming_soon.html",
        title="Error log",
        description="Keep the exam and practice questions you got wrong, "
        "and retest them so the same mistakes don't happen again.",
    )


@app.route("/quiz")
def quiz():
    """Quiz: details to be decided later."""
    return render_template(
        "coming_soon.html",
        title="Quiz",
        description="Test yourself with quizzes. Details to be decided.",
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
