# database.py
# Everything to do with talking to the SQLite database.

import sqlite3

from settings import DATABASE_FILE


def get_connection():
    """Open a connection to the database file."""
    connection = sqlite3.connect(DATABASE_FILE)
    # This lets us read columns by name, e.g. row["name"], instead of row[1].
    connection.row_factory = sqlite3.Row
    return connection


def create_table():
    """Create the subtopics table if it doesn't exist yet.

    "IF NOT EXISTS" means it's safe to run this every time the app starts:
    it only creates the table the first time, and never deletes your data.
    """
    connection = get_connection()
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subtopics (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            name         TEXT NOT NULL,
            subject      TEXT NOT NULL,
            tag          TEXT NOT NULL CHECK (tag IN ('Red', 'Amber', 'Green')),
            last_blurted TEXT,   -- date as text, e.g. '2026-11-08'
            next_review  TEXT    -- date as text, e.g. '2026-11-09'
        )
        """
    )
    connection.commit()  # save the change
    connection.close()
