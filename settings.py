# settings.py
# All the numbers you might want to change live here, in one place.

import os

# How many days to wait before the next review, based on the R/A/G tag.
# Change these numbers to change your review schedule.
REVIEW_GAPS = {
    "Red": 1,
    "Amber": 3,
    "Green": 7,
}

# A brand-new subtopic is always reviewed this many days after you add it,
# whatever its tag. After that, REVIEW_GAPS takes over.
FIRST_REVIEW_GAP = 1

# Where the SQLite database file is saved.
# This puts "tracker.db" in the same folder as this file,
# so it doesn't matter which folder you run the app from.
DATABASE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")
