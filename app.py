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


# --- Page 1: the tracker (the home page) ----------------------------

# @app.route("/") connects the web address "/" (the home page,
# http://127.0.0.1:5000/) to the function underneath it.
# Whenever someone visits that address, Flask runs tracker().
@app.route("/")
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


# --- Page 2: the add form -------------------------------------------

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


# --- Start the app ---------------------------------------------------

# This part only runs when you start this file directly with  py app.py
# (not when another file imports it).
# debug=True does two helpful things while you're learning:
#   1. it restarts the app automatically when you save a code change
#   2. it shows a detailed error page if something breaks
# Only use debug=True on your own computer, never on a public website.
if __name__ == "__main__":
    app.run(debug=True)
