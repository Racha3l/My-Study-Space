# app.py
# The Flask web app: each "route" below is one page you can visit.

from datetime import date, timedelta

from flask import Flask, redirect, render_template, request, url_for

from database import create_table, get_connection
from settings import FIRST_REVIEW_GAP, REVIEW_GAPS

app = Flask(__name__)

# Make sure the database table exists before any page is loaded.
create_table()


@app.route("/")
def tracker():
    """The tracker page: show every subtopic in a table."""
    connection = get_connection()
    # Soonest review first. If two share a date, sort them by name.
    subtopics = connection.execute(
        "SELECT * FROM subtopics ORDER BY next_review, name"
    ).fetchall()
    connection.close()
    return render_template("tracker.html", subtopics=subtopics)


@app.route("/add", methods=["GET", "POST"])
def add_subtopic():
    """The add page.

    GET  = you opened the page, so show the empty form.
    POST = you clicked Save, so store the subtopic.
    """
    # The tag choices come straight from settings, so there's only one list to update.
    tags = list(REVIEW_GAPS.keys())

    if request.method == "POST":
        # Read what was typed into the form. .strip() removes extra spaces.
        name = request.form.get("name", "").strip()
        subject = request.form.get("subject", "").strip()
        tag = request.form.get("tag", "")

        # Check the form was filled in properly before saving anything.
        if not name or not subject or tag not in tags:
            error = "Please fill in the name and subject, and choose a tag."
            return render_template("add.html", tags=tags, error=error)

        # Option A: today counts as your first blurt,
        # and every new subtopic is reviewed again after FIRST_REVIEW_GAP days.
        today = date.today()
        next_review = today + timedelta(days=FIRST_REVIEW_GAP)

        connection = get_connection()
        # The ? marks are placeholders. SQLite fills them in safely,
        # which protects against "SQL injection" (someone typing code into the form).
        connection.execute(
            "INSERT INTO subtopics (name, subject, tag, last_blurted, next_review) "
            "VALUES (?, ?, ?, ?, ?)",
            (name, subject, tag, today.isoformat(), next_review.isoformat()),
        )
        connection.commit()
        connection.close()

        # Send you back to the tracker so you can see the new row.
        return redirect(url_for("tracker"))

    # GET: just show the empty form.
    return render_template("add.html", tags=tags)


# This only runs when you start the app with "python app.py".
# debug=True reloads the app when you edit a file and shows helpful error pages.
# Only use it on your own computer.
if __name__ == "__main__":
    app.run(debug=True)
