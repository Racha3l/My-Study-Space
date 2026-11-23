# database.py
# ------------------------------------------------------------------
# This file holds everything to do with the database.
# The database is a single file (tracker.db) that stores your subtopics,
# so they're still there after you close the app.
# ------------------------------------------------------------------

# sqlite3 is the tool that comes with Python for using SQLite databases.
# No extra install is needed.
import sqlite3

# "from settings import ..." takes the DATABASE_FILE setting
# from settings.py so we can use it in this file.
from settings import DATABASE_FILE


# "def" creates a function: a named set of instructions we can run
# whenever we need them, just by writing its name, e.g. get_connection().
def get_connection():
    """Open a connection to the database file and hand it back."""

    # Open the database file. If the file doesn't exist yet,
    # SQLite creates an empty one for us.
    connection = sqlite3.connect(DATABASE_FILE)

    # By default, each row comes back as a plain list, so you'd have to
    # remember that the name is column 1, the subject is column 2, and so on.
    # This line lets us use column names instead, e.g. row["name"].
    connection.row_factory = sqlite3.Row

    # "return" hands the open connection back to whoever called this function.
    return connection


def create_table():
    """Create the app's tables, but only the ones that don't exist yet."""

    # Open the database.
    connection = get_connection()

    # .execute() runs a command written in SQL, the language databases use.
    # The three quote marks (""") let the command go over several lines.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subtopics (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT NOT NULL,
            subject      TEXT NOT NULL,
            tag          TEXT NOT NULL CHECK (tag IN ('Red', 'Amber', 'Green')),
            last_blurted TEXT,
            next_review  TEXT
        )
        """
    )
    # What that command means, line by line:
    #   CREATE TABLE IF NOT EXISTS subtopics
    #       Make a table called "subtopics", unless one is already there.
    #       That makes it safe to run every time the app starts:
    #       it never deletes your data.
    #   id INTEGER PRIMARY KEY AUTOINCREMENT
    #       A whole number that identifies each row. SQLite fills it in
    #       automatically: 1, 2, 3...
    #   name TEXT NOT NULL / subject TEXT NOT NULL
    #       Text columns. NOT NULL means they can't be left empty.
    #   tag ... CHECK (tag IN ('Red', 'Amber', 'Green'))
    #       The database refuses any tag that isn't one of these three.
    #   last_blurted TEXT / next_review TEXT
    #       Dates, saved as text like '2026-11-08'. SQLite has no date type,
    #       but writing dates as year-month-day means they sort in date order.

    # Make the subjects table. Everything in the app belongs to a subject.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created_at TEXT NOT NULL
        )
        """
    )
    # What the new parts mean:
    #   UNIQUE         no two subjects can have the same name
    #   COLLATE NOCASE when comparing names, ignore capital letters,
    #                  so "Biology" and "biology" count as the same subject
    #   created_at     when the subject was added, saved in UTC
    #                  (see now_for_saving() in dates.py)

    # .commit() saves the changes permanently. Without it, nothing is saved.
    connection.commit()

    # Close the connection now we've finished with it.
    connection.close()
