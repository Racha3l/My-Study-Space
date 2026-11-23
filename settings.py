# settings.py
# ------------------------------------------------------------------
# This file holds the numbers and settings you might want to change.
# Keeping them here means you never have to hunt through the rest of
# the code to change your review schedule.
# ------------------------------------------------------------------

# "import" loads a tool that comes with Python.
# "os" helps us work with files and folders on your computer.
import os

# REVIEW_GAPS is a "dictionary": a list of pairs written as  key: value.
# The key is the tag name, and the value is how many days to wait
# before reviewing that subtopic again.
#   Red   = you struggled, so review again soon (1 day)
#   Amber = you got some of it, so review in 3 days
#   Green = you knew it well, so review in a week
# To change your schedule, just change these numbers.
REVIEW_GAPS = {
    "Red": 1,
    "Amber": 3,
    "Green": 7,
}

# When you first add a subtopic, it's always reviewed this many days
# later, whatever tag you gave it (you chose "Option A").
# From your second blurt onwards (Step 2), REVIEW_GAPS is used instead.
FIRST_REVIEW_GAP = 1

# DATABASE_FILE is the full path to the file where your data is saved.
# Reading it from the inside out:
#   __file__                  = the path to this file (settings.py)
#   os.path.abspath(...)      = turn that into a full path, e.g. C:\Users\...\settings.py
#   os.path.dirname(...)      = keep just the folder part, e.g. C:\Users\...\My-Study-Space
#   os.path.join(..., "tracker.db") = add the file name onto the end of the folder
# The result: tracker.db is always saved in your project folder,
# no matter which folder you start the app from.
DATABASE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tracker.db")

# --- Uploads (added in Notes 2) ---------------------------------------

# The folder where uploaded files (e.g. images in notes) are saved.
# Like tracker.db, it sits in the project folder and is NOT uploaded to
# GitHub (see .gitignore), because it's your own content.
UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "uploads")

# The kinds of image that can be put in a note (the end of the file name).
NOTE_IMAGE_TYPES = {"png", "jpg", "jpeg", "gif", "webp"}

# The biggest file that can be uploaded, in megabytes (MB).
MAX_UPLOAD_MB = 10
