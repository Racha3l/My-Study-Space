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

# --- Uploaded files as notes (added in Notes 3) -------------------------

# The kinds of file that can be uploaded as a note. For each file ending:
#   (a name to show, an icon, whether the browser can show it in the page)
# PDFs, images and text show in the page. Word and PowerPoint can't be
# shown by a browser, so those get a Download / open button instead.
NOTE_FILE_TYPES = {
    "pdf":  ("PDF", "📕", True),
    "docx": ("Word", "📘", False),
    "doc":  ("Word", "📘", False),
    "pptx": ("PowerPoint", "📙", False),
    "ppt":  ("PowerPoint", "📙", False),
    "png":  ("Image", "🖼", True),
    "jpg":  ("Image", "🖼", True),
    "jpeg": ("Image", "🖼", True),
    "gif":  ("Image", "🖼", True),
    "webp": ("Image", "🖼", True),
    "txt":  ("Text", "📄", True),
}

# The biggest file that can be uploaded as a note, in MB.
# (Images INSIDE notes keep their own, smaller limit: MAX_UPLOAD_MB above.)
MAX_NOTE_FILE_MB = 50

# --- Resources (Phase 2) ---
# The categories a resource can have: the short name saved in the database,
# and the label shown on the page. Uploaded files use the same types and
# size limit as uploaded notes (NOTE_FILE_TYPES and MAX_NOTE_FILE_MB above).
RESOURCE_CATEGORIES = {
    "textbook": "Textbook",
    "past_paper": "Past paper",
    "practice": "Practice questions",
    "mark_scheme": "Mark scheme",
    "video": "Video",
    "website": "Website or article",
    "handout": "Handout or slides",
    "other": "Other",
}

# The most that can be sent in ONE upload (e.g. several files at once), in MB.
MAX_REQUEST_MB = 200

# --- The Bin (added in Notes 3) -----------------------------------------

# Show a "Your Bin is getting full" reminder on the Notes tab when the Bin
# has at least this many notes, OR at least this many MB of uploaded files.
BIN_REMINDER_NOTES = 20
BIN_REMINDER_MB = 200

# "Remind me later" hides the reminder for this many days.
BIN_REMINDER_SNOOZE_DAYS = 7

# --- Error log retesting (added in Error log 3) ---------------------------

# The target retention for error log questions: how likely you want to be
# to get a question right when it comes back. 0.95 = 95%. Higher means
# shorter gaps and more reviews (see the table in the Error log 3 notes).
# Never set it to 1.0 (100%): that would mean reviewing everything daily.
ERROR_LOG_RETENTION = 0.95

# When an error log question counts as "Secured": this many correct
# answers in a row, AND its gap until the next review is more than this
# many days. Secured questions still come back now and then, at long gaps.
SECURED_CORRECT_IN_A_ROW = 3
SECURED_MIN_GAP_DAYS = 30

# --- Quiz reviewing (added in Quiz 2) -------------------------------------

# Target retention for quiz cards: 0.90 = 90% (Anki's default). Separate
# from the error log's 95%, because flashcards are quicker, smaller facts.
QUIZ_RETENTION = 0.90

# A card you get WRONG comes back this many minutes later, in the same
# review (like Anki), until you get it right.
QUIZ_RELEARN_MINUTES = 10

# How many NEW cards each area introduces per day, so making lots of
# cards at once doesn't swamp you. Blurting takes longer (whiteboard).
NEW_CARDS_PER_DAY = {"flashcards": 20, "blurting": 10}

# A card counts as "Known" once its gap between reviews is at least this
# many days (Anki calls these "mature" cards).
QUIZ_KNOWN_DAYS = 21

# --- Progress tracker (mastery) ---
# How many FIRST attempts a subtopic needs before its mastery percentage is
# shown. Fewer than this shows "–", so one question never shows as 0% or 100%.
MASTERY_MIN_QUESTIONS = 3

# Cautious mastery: every subtopic starts as if you'd scored
# MASTERY_PRIOR_PERCENT on MASTERY_PRIOR_MARKS imaginary marks, and your real
# marks gradually outweigh them. So a few lucky questions can't make it look
# high: 4/4 real marks shows about 64%, not 100%. Only after MANY good
# questions does it climb near your real percentage.
MASTERY_PRIOR_PERCENT = 50
MASTERY_PRIOR_MARKS = 10

# The Change tile compares your mastery in the last MASTERY_CHANGE_DAYS days
# (a ROLLING window ending today, so it never resets to empty on a Monday)
# with the same number of days just before that.
MASTERY_CHANGE_DAYS = 7

# --- Sessions: suggested minutes for tasks added from the upcoming tasks list ---
# (You can change the minutes of any task after adding it.)
REVIEW_TASK_MINUTES = 20          # a subtopic review
ERROR_MINUTES_EACH = 3            # per Error log question to retest
CARD_SECONDS_EACH = 15            # per flashcard / blurting card...
CARD_MINUTES_AT_LEAST = 5         # ...but never less than this
OWN_TASK_MINUTES = 25             # one of your own tasks

# --- The Schedule (Phase 5, S6) ---
# Each subject gets a colour label on the Schedule, picked from this list
# (the first one no other subject is using yet). You can change it on the
# Schedule page. The colours are spread out so they stay different from
# each other, and every label also shows the subject's NAME, so colour is
# never the only way to tell them apart (important for colour-blindness).
# Each entry: the colour's key (saved in the database) -> (its name, its colour code)
SUBJECT_COLOURS = {
    "blue": ("Blue", "#2a78d6"),
    "orange": ("Orange", "#eb6834"),
    "teal": ("Teal", "#12938a"),
    "purple": ("Purple", "#7b52c7"),
    "pink": ("Pink", "#cc4f9a"),
    "gold": ("Gold", "#b8860b"),
    "green": ("Green", "#3a8f4b"),
    "grey": ("Grey", "#6b7280"),
}

# The Week and Day views show these hours (UK time) to start with:
# 06:00 to 23:00. If a session starts earlier or ends later, the view
# stretches to fit it.
SCHEDULE_FIRST_HOUR = 6
SCHEDULE_LAST_HOUR = 23

# --- Core subjects (Phase 6, A2) ---
# The course types you can choose when adding a subject ("Other" lets you
# type your own, e.g. BTEC or IB).
COURSE_TYPES = ["A-Levels", "GCSEs", "SATs", "University"]

# The exam boards you can choose for A-Levels, GCSEs and "Other" courses
# ("Other" lets you type your own). University courses type the
# university's name instead, and SATs are always the College Board.
EXAM_BOARDS = ["AQA", "Edexcel (Pearson)", "Edexcel International", "OCR", "CAIE (Cambridge)",
               "WJEC / Eduqas", "CCEA"]

# SATs only have one awarding body
SAT_AWARDING_BODY = "College Board"
