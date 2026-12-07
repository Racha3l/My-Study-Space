# database.py
# ------------------------------------------------------------------
# This file holds everything to do with the database.
# The database is a single file (tracker.db) that stores everything you
# add to the app, so it's still there after you close the app.
#
# How the tables link together (Subject -> Topic -> Subtopic):
#
#   subjects            topics                   subtopics
#   --------            ------                   ---------
#   id  <-----------    subject_id               topic_id  ----> topics.id
#   name                id  <------------------  (id, name, tag, dates...)
#                       name
#
# A column like topics.subject_id is called a "foreign key": it holds the id
# of a row in ANOTHER table. That's how a topic knows which subject it's in,
# and how the app can later find "everything in this topic".
# ------------------------------------------------------------------

# shutil can copy files. We use it to back up the database before changing it.
import shutil

# sqlite3 is the tool that comes with Python for using SQLite databases.
# No extra install is needed.
import sqlite3

# os.path.exists checks whether a file exists.
import os

# Our own settings and date helpers.
from dates import now_for_saving
from settings import DATABASE_FILE, SUBJECT_COLOURS


# "def" creates a function: a named set of instructions we can run
# whenever we need them, just by writing its name, e.g. get_connection().
def get_connection():
    """Open a connection to the database file and hand it back."""

    # Open the database file. If the file doesn't exist yet,
    # SQLite creates an empty one for us.
    connection = sqlite3.connect(DATABASE_FILE)

    # By default, each row comes back as a plain list, so you'd have to
    # remember that the name is column 1, and so on.
    # This line lets us use column names instead, e.g. row["name"].
    connection.row_factory = sqlite3.Row

    # SQLite only CHECKS foreign keys if you switch that on for each
    # connection. With it on, the database refuses, for example, a subtopic
    # whose topic_id points to a topic that doesn't exist.
    connection.execute("PRAGMA foreign_keys = ON")

    # "return" hands the open connection back to whoever called this function.
    return connection


def create_table():
    """Create the app's tables, but only the ones that don't exist yet.

    "CREATE TABLE IF NOT EXISTS" makes this safe to run every time the app
    starts: it only creates a table the first time, and never deletes data.
    """
    connection = get_connection()

    # --- subjects: everything in the app belongs to a subject ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subjects (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created_at TEXT NOT NULL
        )
        """
    )
    # What the parts mean:
    #   id INTEGER PRIMARY KEY AUTOINCREMENT
    #       A number that identifies each row. SQLite fills it in: 1, 2, 3...
    #   NOT NULL        the column can't be left empty
    #   UNIQUE          no two subjects can have the same name
    #   COLLATE NOCASE  when comparing names, ignore capital letters,
    #                   so "Biology" and "biology" count as the same
    #   created_at      when it was added, saved in UTC (see dates.py)

    # --- topics: each topic belongs to one subject ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS topics (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL REFERENCES subjects(id),
            name       TEXT NOT NULL COLLATE NOCASE,
            created_at TEXT NOT NULL,
            UNIQUE (subject_id, name)
        )
        """
    )
    # What the new parts mean:
    #   subject_id ... REFERENCES subjects(id)
    #       The foreign key: the id of the subject this topic is in.
    #       REFERENCES tells SQLite to check that subject really exists.
    #   UNIQUE (subject_id, name)
    #       No two topics in the SAME subject can share a name. Two different
    #       subjects CAN both have a topic called e.g. "Revision".

    # --- subtopics: each subtopic belongs to one topic ---
    # Old versions of the app had a different subtopics table (it stored the
    # subject as text and had no topic). If that old table is here, move its
    # rows into the new layout. Otherwise, just create the new table.
    if has_old_subtopics_table(connection):
        upgrade_old_subtopics(connection)
    else:
        create_subtopics_table(connection)

    # --- notes: each note belongs to one subtopic ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS notes (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            subtopic_id    INTEGER NOT NULL REFERENCES subtopics(id),
            title          TEXT NOT NULL,
            content        TEXT NOT NULL DEFAULT '',
            kind           TEXT NOT NULL DEFAULT 'text' CHECK (kind IN ('text', 'file')),
            file_name      TEXT,
            stored_file    TEXT,
            created_at     TEXT NOT NULL,
            last_opened_at TEXT,
            last_edited_at TEXT NOT NULL
        )
        """
    )
    # What the parts mean:
    #   subtopic_id ... NOT NULL REFERENCES subtopics(id)
    #       Every note MUST be in a subtopic. Its topic and subject come
    #       from the subtopic, so we don't store them again here: that way,
    #       moving a note to another subtopic can never leave it with the
    #       wrong topic.
    #   content        the note's text, saved as HTML (the same language
    #                  as web pages, so headings, bold, colours etc. are kept)
    #   DEFAULT ''     if no content is given, start with an empty note
    #   kind           'text' for notes written in the app. 'file' is ready
    #                  for uploaded files (Notes 3), which will also use
    #                  file_name (the original name, e.g. "Cells.pdf") and
    #                  stored_file (the name it's saved under on disk).
    #   created_at     when the note was created
    #   last_opened_at when the note was last opened (empty until then)
    #   last_edited_at when the note was last changed. A new note counts as
    #                  "edited" when it's created.
    #   All times are saved in UTC (see dates.py).

    # --- Notes 3: two more columns on notes ---
    # CREATE TABLE IF NOT EXISTS (above) doesn't change a table that already
    # exists, so for databases made by an older version we add the new
    # columns here, only if they're missing. Existing notes aren't touched.
    #   deleted_at  when the note was moved to the Bin. Empty (NULL) means
    #               it's NOT in the Bin.
    #   file_size   for uploaded files: the size in bytes.
    add_column_if_missing(connection, "notes", "deleted_at", "TEXT")
    add_column_if_missing(connection, "notes", "file_size", "INTEGER")

    # --- app_settings: small things the app needs to remember ---
    # Each row is a name and a value, e.g.
    #   "bin_reminder_snoozed_until:1" -> "2026-11-30T14:05:00+00:00"
    # (when the "Bin is getting full" reminder for subject 1 may show again).
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS app_settings (
            name  TEXT PRIMARY KEY,
            value TEXT
        )
        """
    )

    # --- error_types: the kinds of mistake (Error log) ---
    # Shared by every subject. You can add, rename and delete them.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS error_types (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            name       TEXT NOT NULL UNIQUE COLLATE NOCASE,
            created_at TEXT NOT NULL
        )
        """
    )
    add_default_error_types(connection)

    # --- error_entries: exam / practice questions you got wrong ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS error_entries (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            subtopic_id     INTEGER NOT NULL REFERENCES subtopics(id),
            category        TEXT NOT NULL DEFAULT 'exam' CHECK (category IN ('exam', 'practice')),
            error_type_id   INTEGER REFERENCES error_types(id) ON DELETE SET NULL,
            source          TEXT NOT NULL DEFAULT '',
            marks_scored    INTEGER,
            marks_available INTEGER,
            question        TEXT NOT NULL DEFAULT '',
            mark_scheme     TEXT NOT NULL DEFAULT '',
            model_answer    TEXT NOT NULL DEFAULT '',
            why_wrong       TEXT NOT NULL DEFAULT '',
            trigger_note    TEXT NOT NULL DEFAULT '',
            created_at      TEXT NOT NULL,
            last_edited_at  TEXT NOT NULL,
            deleted_at      TEXT
        )
        """
    )
    # What the parts mean:
    #   subtopic_id      every entry is in a subtopic, like notes
    #   category         'exam' or 'practice' (the CHECK refuses anything else)
    #   error_type_id    which kind of mistake. It CAN be empty.
    #                    ON DELETE SET NULL: if that error type is deleted,
    #                    this becomes empty instead of the entry being deleted.
    #   source           e.g. "2023 Paper 1 Q4" ('' if not filled in)
    #   marks_scored / marks_available   e.g. 2 and 4 for "2 / 4" (can be empty)
    #   question, mark_scheme, model_answer
    #                    saved as HTML from the mini editors, like notes
    #   why_wrong        plain text: why you got it wrong
    #   trigger_note     plain text: the cue for answering it correctly.
    #                    (Not called just "trigger", because TRIGGER is a
    #                    special word in SQL and can't be a column name.)
    #   deleted_at       for the Bin (Error log 2). Empty = not in the Bin.

    # --- Error log 3: retesting with FSRS ---
    # Three more columns on error_entries (added if missing):
    #   fsrs_card         FSRS's memory data for this question (difficulty,
    #                     stability...), saved as JSON text. Empty until the
    #                     entry is complete and has been scheduled.
    #   due_at            when it's next due for a retest (UTC). Kept in its
    #                     own column so the app can quickly find what's due.
    #   last_reviewed_at  when it was last retested (UTC).
    add_column_if_missing(connection, "error_entries", "fsrs_card", "TEXT")
    add_column_if_missing(connection, "error_entries", "due_at", "TEXT")
    add_column_if_missing(connection, "error_entries", "last_reviewed_at", "TEXT")

    # --- error_reviews: every retest you've done (the review history) ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS error_reviews (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            entry_id    INTEGER NOT NULL REFERENCES error_entries(id) ON DELETE CASCADE,
            correct     INTEGER NOT NULL CHECK (correct IN (0, 1)),
            reviewed_at TEXT NOT NULL,
            gap_days    INTEGER NOT NULL
        )
        """
    )
    # What the parts mean:
    #   entry_id ... ON DELETE CASCADE
    #       Which entry was retested. CASCADE: if the entry is deleted for
    #       good, its review history is deleted with it automatically.
    #   correct      1 = you got it right, 0 = wrong. (SQLite has no
    #                true/false type, so 1 and 0 are used.)
    #   reviewed_at  when you did the retest (UTC)
    #   gap_days     how many days until the next retest, after this one.
    #                The Progress tracker will use this table for accuracy.

    # --- quiz_cards: what you write for the Quiz (like an Anki "note") ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS quiz_cards (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            subtopic_id    INTEGER NOT NULL REFERENCES subtopics(id),
            area           TEXT NOT NULL DEFAULT 'flashcards'
                           CHECK (area IN ('flashcards', 'blurting', 'meta')),
            card_type      TEXT NOT NULL DEFAULT 'basic'
                           CHECK (card_type IN ('basic', 'reversed', 'cloze')),
            front          TEXT NOT NULL DEFAULT '',
            back           TEXT NOT NULL DEFAULT '',
            created_at     TEXT NOT NULL,
            last_edited_at TEXT NOT NULL,
            deleted_at     TEXT
        )
        """
    )
    # What the parts mean:
    #   subtopic_id   every card is in a subtopic (your subtopics are the "decks")
    #   area          which part of the Quiz it's in, reviewed separately:
    #                 'flashcards' (anywhere), 'blurting' (at the whiteboard),
    #                 'meta' (meta-question cues, added in a later step)
    #   card_type     'basic'    = front -> back
    #                 'reversed' = front -> back AND back -> front
    #                 'cloze'    = fill in the blanks (blanks are marked in
    #                              "front"; "back" is optional extra info)
    #   front, back   editor HTML, like notes
    #   deleted_at    for the Bin. Empty = not in the Bin.

    # --- quiz_items: the individual things you get quizzed on ---
    # One quiz_card can make several items: a reversed card makes 2
    # (front->back and back->front); a cloze card makes one per blank number.
    # Each item gets its OWN review schedule (from Quiz 2), because you might
    # know one direction or blank better than another.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS quiz_items (
            id               INTEGER PRIMARY KEY AUTOINCREMENT,
            card_id          INTEGER NOT NULL REFERENCES quiz_cards(id) ON DELETE CASCADE,
            variant          TEXT NOT NULL,
            created_at       TEXT NOT NULL,
            fsrs_card        TEXT,
            due_at           TEXT,
            last_reviewed_at TEXT,
            UNIQUE (card_id, variant)
        )
        """
    )
    # What the parts mean:
    #   card_id ... ON DELETE CASCADE
    #       which quiz card it comes from. If that card is deleted for good,
    #       its items go too, automatically.
    #   variant   which item it is: 'forward', 'reverse', or 'c1', 'c2'...
    #             for cloze blank 1, blank 2...
    #   UNIQUE (card_id, variant)  a card can't have the same item twice
    #   fsrs_card, due_at, last_reviewed_at
    #       the review schedule, filled in from Quiz 2 (like the error log)

    # --- Quiz 2: one more column on quiz_items, and the review history ---
    #   introduced_at  when the item was first reviewed (so we can count
    #                  how many NEW cards have been started today)
    add_column_if_missing(connection, "quiz_items", "introduced_at", "TEXT")

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS quiz_reviews (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            item_id     INTEGER NOT NULL REFERENCES quiz_items(id) ON DELETE CASCADE,
            correct     INTEGER NOT NULL CHECK (correct IN (0, 1)),
            reviewed_at TEXT NOT NULL,
            gap_seconds INTEGER NOT NULL
        )
        """
    )
    # Every quiz answer you give (like error_reviews, but for quiz items):
    #   item_id ... ON DELETE CASCADE  which item; deleted along with it
    #   correct       1 = right, 0 = wrong
    #   reviewed_at   when (UTC)
    #   gap_seconds   how long until it's due again, in seconds (quiz cards
    #                 can come back in minutes, so days aren't precise enough)

    # --- meta_questions: questions about a question (Meta-questions 1) ---
    # e.g. "Why are you asking that?" or "What assumption does this rely on?"
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS meta_questions (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            subtopic_id        INTEGER NOT NULL REFERENCES subtopics(id),
            note_id            INTEGER REFERENCES notes(id) ON DELETE SET NULL,
            session_id         INTEGER,
            question           TEXT NOT NULL DEFAULT '',
            answer             TEXT NOT NULL DEFAULT '',
            created_at         TEXT NOT NULL,
            question_edited_at TEXT,
            answer_edited_at   TEXT,
            deleted_at         TEXT
        )
        """
    )
    # What the parts mean:
    #   subtopic_id   every meta-question is in a subtopic, so it's never unsorted
    #   note_id       the note it was written on, or empty if it was written in
    #                 the Meta-questions tab. ON DELETE SET NULL: if that note is
    #                 deleted for good, the meta-question stays (just unlinked).
    #   session_id    empty for now. Sessions come in a later phase; this is
    #                 the space for linking a meta-question to the session it
    #                 was written in.
    #   question, answer   editor HTML from the small editors, like notes
    #   question_edited_at / answer_edited_at
    #                 when each part was last changed (UTC), kept SEPARATELY,
    #                 so you can see whether the question or the answer changed.
    #                 Empty until that part is first written.
    #   deleted_at    for the Bin. Empty = not in the Bin.

    # --- Meta-questions 2: copying a meta-question into the Quiz ---
    #   copied_from_meta_id  on quiz_cards: which meta-question the card was
    #                        copied from (empty for cards written normally).
    #                        The copy is separate: it's only a link back.
    #                        ON DELETE SET NULL: if that meta-question is
    #                        deleted for good, the card stays, unlinked.
    add_column_if_missing(connection, "quiz_cards", "copied_from_meta_id",
                          "INTEGER REFERENCES meta_questions(id) ON DELETE SET NULL")

    # --- Phase 2 day view: WHEN things became complete ---
    # So the Past work day view can show what was still incomplete at the
    # end of any day. Empty = not complete (yet). If something becomes
    # incomplete again (e.g. you delete its answer), it's emptied, and set
    # again when it's next completed. (See record_completion in app.py.)
    #   error_entries.completed_at   all four required parts filled in
    #   quiz_cards.completed_at      ready to review (front + back, or a blank)
    #   meta_questions.answered_at   first given an answer
    add_column_if_missing(connection, "error_entries", "completed_at", "TEXT")
    add_column_if_missing(connection, "quiz_cards", "completed_at", "TEXT")
    add_column_if_missing(connection, "meta_questions", "answered_at", "TEXT")

    # --- resources: source material you learn from (Phase 2) ---
    # Textbooks, past papers, mark schemes, videos, websites... Unlike notes
    # (your own writing), these are what you learn FROM.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS resources (
            id             INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id     INTEGER NOT NULL REFERENCES subjects(id),
            topic_id       INTEGER REFERENCES topics(id),
            subtopic_id    INTEGER REFERENCES subtopics(id),
            kind           TEXT NOT NULL CHECK (kind IN ('file', 'video', 'link')),
            category       TEXT NOT NULL DEFAULT 'other',
            title          TEXT NOT NULL DEFAULT '',
            description    TEXT NOT NULL DEFAULT '',
            url            TEXT,
            file_name      TEXT,
            stored_file    TEXT,
            file_size      INTEGER,
            created_at     TEXT NOT NULL,
            last_edited_at TEXT NOT NULL,
            last_opened_at TEXT,
            deleted_at     TEXT
        )
        """
    )
    # What the parts mean:
    #   subject_id    which subject it's in (always set)
    #   topic_id / subtopic_id
    #                 where it's filed. Only ONE of these is set:
    #                   topic_id    -> a topic (e.g. a textbook chapter)
    #                   subtopic_id -> a subtopic
    #                 (The app always asks for one. Neither = "Not filed
    #                 yet", only possible for resources added before that.)
    #                 (A subtopic's topic is found through the subtopic, so
    #                 it stays right if the subtopic is moved.)
    #   kind          'file' (uploaded), 'video' (a YouTube link, played in
    #                 the page) or 'link' (any other web address)
    #   category      e.g. 'textbook' or 'past_paper' (RESOURCE_CATEGORIES
    #                 in settings.py has the full list)
    #   description   optional, plain text, e.g. "Chapters 3-5"
    #   url           the web address (videos and links only)
    #   file_name, stored_file, file_size
    #                 files only: the original name, the random name it's
    #                 saved under in uploads/resources/, and its size in bytes
    #   last_opened_at  when it was last opened
    #   deleted_at    for the Bin. Empty = not in the Bin.

    # --- Training ground (Phase 3) ---------------------------------------
    # question_sets: a past paper or set of practice questions you work
    # through. Its PDFs are resources (see the resources table).
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS question_sets (
            id                    INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id            INTEGER NOT NULL REFERENCES subjects(id),
            title                 TEXT NOT NULL DEFAULT '',
            category              TEXT NOT NULL DEFAULT 'exam' CHECK (category IN ('exam', 'practice')),
            subtopic_id           INTEGER NOT NULL REFERENCES subtopics(id),
            questions_resource_id INTEGER REFERENCES resources(id) ON DELETE SET NULL,
            answers_resource_id   INTEGER REFERENCES resources(id) ON DELETE SET NULL,
            answers_same          INTEGER NOT NULL DEFAULT 0 CHECK (answers_same IN (0, 1)),
            created_at            TEXT NOT NULL,
            last_edited_at        TEXT NOT NULL,
            deleted_at            TEXT
        )
        """
    )
    # What the parts mean:
    #   category       'exam' or 'practice', for the WHOLE set: its mistakes go
    #                  into the Error log as an exam or a practice question
    #   subtopic_id    the main subtopic: new questions start in it
    #   questions_resource_id   the PDF with the questions (a resource)
    #   answers_resource_id     the PDF with the answers (mark scheme)
    #   answers_same   1 = the answers are in the SAME PDF as the questions
    #                  (then answers_resource_id is empty). Kept as its own
    #                  setting so that a mark scheme deleted for good shows
    #                  as "missing", rather than quietly becoming "same PDF".
    #   ON DELETE SET NULL: if a PDF resource is deleted for good, the set
    #                  stays (and says its PDF is missing) instead of breaking
    #   deleted_at     for the Bin. Empty = not in the Bin.

    # set_questions: the questions in a set, in order.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS set_questions (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            set_id      INTEGER NOT NULL REFERENCES question_sets(id) ON DELETE CASCADE,
            position    INTEGER NOT NULL,
            label       TEXT NOT NULL DEFAULT '',
            marks       INTEGER,
            q_from      INTEGER,
            q_to        INTEGER,
            a_from      INTEGER,
            a_to        INTEGER,
            subtopic_id INTEGER NOT NULL REFERENCES subtopics(id),
            created_at  TEXT NOT NULL
        )
        """
    )
    # What the parts mean:
    #   set_id ... ON DELETE CASCADE   which set; deleted along with the set
    #   position        its place in the list (1, 2, 3...)
    #   label           e.g. "1(a)" or "3(b)(ii)", as printed on the paper
    #   marks           how many marks it's worth
    #   q_from / q_to   the pages the QUESTION is on (e.g. 2 to 3)
    #   a_from / a_to   the pages its ANSWER is on (in the answers PDF, or in
    #                   the same PDF if the set has no separate answers PDF)
    #   subtopic_id     which subtopic it tests (for the Error log and the
    #                   Progress tracker); starts as the set's main subtopic

    # --- TG3: question_attempts: every time you mark a question ---
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS question_attempts (
            id              INTEGER PRIMARY KEY AUTOINCREMENT,
            question_id     INTEGER NOT NULL REFERENCES set_questions(id) ON DELETE CASCADE,
            marks_scored    INTEGER NOT NULL,
            marks_available INTEGER NOT NULL,
            correct         INTEGER NOT NULL CHECK (correct IN (0, 1)),
            is_first        INTEGER NOT NULL CHECK (is_first IN (0, 1)),
            attempted_at    TEXT NOT NULL,
            error_entry_id  INTEGER REFERENCES error_entries(id) ON DELETE SET NULL,
            entry_created   INTEGER NOT NULL DEFAULT 0 CHECK (entry_created IN (0, 1)),
            session_id      INTEGER
        )
        """
    )
    # What the parts mean:
    #   question_id ... ON DELETE CASCADE   which question (deleted with it)
    #   marks_scored     the marks you gave yourself, e.g. 3
    #   marks_available  what it was out of WHEN you did it (kept here, so
    #                    changing the question's marks later doesn't rewrite
    #                    your history)
    #   correct          1 = full marks (a tick), 0 = any mark lost (a cross)
    #   is_first         1 = your FIRST attempt at this question. The Progress
    #                    tracker measures mastery from first attempts only.
    #   attempted_at     when (UTC)
    #   error_entry_id   the Error log entry for a cross (made for it, or an
    #                    existing one it was linked to). SET NULL: if that
    #                    entry is deleted for good, the attempt stays.
    #   entry_created    1 = THIS attempt made that entry (so changing the
    #                    mark to full marks can move it to the Bin)
    #   session_id       empty for now: sessions come in Phase 5

    # --- TG4a: notes and meta-questions on each Training ground question ---
    #   set_questions.question_notes / answer_notes
    #        your notes on the question, and on its mark scheme answer, as
    #        small-editor HTML. They belong to the QUESTION, so they're the
    #        same every time you come back to it.
    #   set_questions.notes_edited_at   when either was last changed (UTC)
    add_column_if_missing(connection, "set_questions", "question_notes", "TEXT NOT NULL DEFAULT ''")
    add_column_if_missing(connection, "set_questions", "answer_notes", "TEXT NOT NULL DEFAULT ''")
    add_column_if_missing(connection, "set_questions", "notes_edited_at", "TEXT")
    #   meta_questions.set_question_id   the Training ground question it was
    #        written on (ON DELETE SET NULL: if that question is removed, the
    #        meta-question stays, unlinked, like a note's)
    #   meta_questions.set_question_side  which side: 'question' (about the
    #        question) or 'answer' (about the mark scheme answer)
    add_column_if_missing(connection, "meta_questions", "set_question_id",
                          "INTEGER REFERENCES set_questions(id) ON DELETE SET NULL")
    add_column_if_missing(connection, "meta_questions", "set_question_side", "TEXT")

    # --- TG4b: cues, and sittings ---------------------------------------
    #   quiz_cards.from_question_id  the Training ground question a card was
    #        made from (a "cue"). SET NULL: if the question is removed, the
    #        card stays, unlinked.
    add_column_if_missing(connection, "quiz_cards", "from_question_id",
                          "INTEGER REFERENCES set_questions(id) ON DELETE SET NULL")

    # --- LG3: flashcards made from a note ---------------------------------
    #   quiz_cards.from_note_id  the note a card was made from (its 🃏
    #        Flashcards area). SET NULL: if the note is deleted for good, the
    #        card stays in the Quiz, just no longer linked.
    add_column_if_missing(connection, "quiz_cards", "from_note_id",
                          "INTEGER REFERENCES notes(id) ON DELETE SET NULL")

    # --- TG6a: questions found automatically ("🔍 Find questions") -------
    # Kept for each part, for its 📌 Context box in the Error log (TG6b):
    #   group_label   the question number it's a part of, e.g. "1" for 1.2
    #   stem_page / stem_top / stem_bottom
    #                 where its question's opening information is: the page,
    #                 and how far down it starts and ends (0 = top, 1 = bottom)
    #   answer_text   the text of its row in the mark scheme
    add_column_if_missing(connection, "set_questions", "group_label", "TEXT")
    add_column_if_missing(connection, "set_questions", "stem_page", "INTEGER")
    add_column_if_missing(connection, "set_questions", "stem_top", "REAL")
    add_column_if_missing(connection, "set_questions", "stem_bottom", "REAL")
    add_column_if_missing(connection, "set_questions", "answer_text", "TEXT")
    #   context_strips  (later fix) EVERY strip of the page printed before
    #                   this part that it needs, as JSON, e.g.
    #                   [{"page": 2, "top": 0.1, "bottom": 0.5}, ...]: the
    #                   opening information AND anything between earlier
    #                   parts (like "Given that..." or a figure)
    add_column_if_missing(connection, "set_questions", "context_strips", "TEXT")
    # One-click start: the questions the finder wasn't sure about, which
    # were LEFT OUT when the set was made, as a JSON list of labels, e.g.
    # ["2(b)", "5"]. The working screen says "⚠ 2 questions need checking"
    # until they're in the set (added on the Set up page).
    add_column_if_missing(connection, "question_sets", "checking_labels", "TEXT")
    # 🤖 Set up with a chatbot: the "information needed" for a part, as TEXT
    # (a chatbot can't cut pictures out of the paper). Used in the 📌 Context
    # box when there's no picture of it.
    add_column_if_missing(connection, "set_questions", "context_text", "TEXT")

    # --- TG6b: the 📌 Context box on an Error log entry -------------------
    #   error_entries.context  READ-ONLY editor HTML, made when you lose marks
    #        on a part of a question: the question's opening information (a
    #        picture cut from the paper) and the earlier parts' answers from
    #        the mark scheme. Empty for anything else.
    add_column_if_missing(connection, "error_entries", "context", "TEXT")

    # --- Phase 5, S1: planning study sessions --------------------------------
    # study_sessions: one planned study session (a timebox) in a subject.
    #   title            e.g. "Biology session"
    #   planned_start    when it's meant to start (UTC, like every saved time)
    #   focus_topic_id / focus_subtopic_id
    #                    what it's mainly about (optional): the Start button
    #                    will say e.g. "Start Biology: Mitosis session NOW"
    #   status           "planned" for now; running / paused / finished come
    #                    with S3 (running a session)
    #   started_at / finished_at  the real start and end (S3 / S5)
    #   deleted_at       NULL = not in the Bin
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS study_sessions (
            id                 INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id         INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            title              TEXT NOT NULL DEFAULT '',
            planned_start      TEXT,
            focus_topic_id     INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            focus_subtopic_id  INTEGER REFERENCES subtopics(id) ON DELETE SET NULL,
            status             TEXT NOT NULL DEFAULT 'planned',
            started_at         TEXT,
            finished_at        TEXT,
            created_at         TEXT NOT NULL,
            last_edited_at     TEXT NOT NULL,
            deleted_at         TEXT
        )
        """
    )
    # session_items: the session's FLOW, in order: tasks and breaks.
    #   kind          "task" or "break"
    #   name          what the task is, e.g. "Past paper questions on mitosis"
    #   minutes       how long it's planned to take (every task and break has one)
    #   destination   where in the app it happens (SESSION_DESTINATIONS in
    #                 app.py), e.g. "training" or "flashcards"
    #   set_id        for the Training ground: which question set (SET NULL:
    #                 if the set is deleted for good, the task stays)
    #   topic_id / subtopic_id   what it's about (optional)
    #   todos         its to-dos, as JSON: [{"text": "...", "done": false}, ...]
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS session_items (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id   INTEGER NOT NULL REFERENCES study_sessions(id) ON DELETE CASCADE,
            position     INTEGER NOT NULL,
            kind         TEXT NOT NULL DEFAULT 'task',
            name         TEXT NOT NULL DEFAULT '',
            minutes      INTEGER,
            destination  TEXT NOT NULL DEFAULT '',
            set_id       INTEGER REFERENCES question_sets(id) ON DELETE SET NULL,
            topic_id     INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            subtopic_id  INTEGER REFERENCES subtopics(id) ON DELETE SET NULL,
            todos        TEXT NOT NULL DEFAULT '[]',
            created_at   TEXT NOT NULL
        )
        """
    )

    # --- Phase 5, S2: the upcoming tasks list ---------------------------------
    # A task in a session that was taken from the upcoming tasks list
    # remembers where it came from, so it's off the list while its session
    # is still to come, and back on it if the session passes without it
    # being done:
    #   source    e.g. "review-7" (subtopic 7's review), "errors",
    #             "quiz-flashcards", "quiz-blurting", "own-12" (own task 12)
    #   due_date  its due date when it was added ("YYYY-MM-DD", UK date)
    add_column_if_missing(connection, "session_items", "source", "TEXT")
    add_column_if_missing(connection, "session_items", "due_date", "TEXT")
    # --- Phase 5, S3: running a session ----------------------------------------
    #   study_sessions.status  planned -> running (or paused) -> finished
    #   study_sessions.current_item_id  the task / break you're on
    #   session_items.status   pending (to come) / current (now) / done /
    #                          stopped (the session ended before it was done)
    #   session_items.elapsed_seconds  time spent on it so far, not counting
    #                          the stretch since running_since
    #   session_items.running_since    when its timer last started (UTC);
    #                          NULL while paused or not started. So the time
    #                          spent = elapsed_seconds + (now - running_since),
    #                          which stays right after a reload, or if you
    #                          close the app (the timer keeps counting).
    #   session_items.started_at / finished_at  the real start and end
    #   session_items.notice_seen  1 once its arrival notice has been closed
    add_column_if_missing(connection, "study_sessions", "current_item_id", "INTEGER")
    add_column_if_missing(connection, "session_items", "status", "TEXT NOT NULL DEFAULT 'pending'")
    add_column_if_missing(connection, "session_items", "elapsed_seconds", "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(connection, "session_items", "running_since", "TEXT")
    add_column_if_missing(connection, "session_items", "started_at", "TEXT")
    add_column_if_missing(connection, "session_items", "finished_at", "TEXT")
    add_column_if_missing(connection, "session_items", "notice_seen", "INTEGER NOT NULL DEFAULT 0")

    # --- Phase 5, S4: the pop-ups ------------------------------------------------
    #   session_items.status  can now also be "skipped"
    #   extra_minutes  extra time added when time was up ("+5 min" etc.)
    #   skip_reason    why it was skipped (a reason is required)
    #   revisit_from   for a DONE task you went back to: its time spent when
    #                  you went back, so the extra time since then can be
    #                  shown as "25 mins + 6 mins (ET)" (NULL = not revisited)
    add_column_if_missing(connection, "session_items", "extra_minutes", "INTEGER NOT NULL DEFAULT 0")
    add_column_if_missing(connection, "session_items", "skip_reason", "TEXT")
    add_column_if_missing(connection, "session_items", "revisit_from", "INTEGER")

    # --- Phase 5, S5: a small activity log -------------------------------------
    # Notes and resources only keep their LATEST edit / opening time, so a
    # session couldn't tell they were used in it once they're used again
    # later. This log keeps each one:
    #   kind     "note_edit" (a note was changed; at most one row per note
    #            every few minutes, see log_activity in app.py) or
    #            "resource_open" (a resource was opened)
    #   item_id  the note's or resource's id
    #   at       when (UTC)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS activity_log (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id  INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            kind        TEXT NOT NULL,
            item_id     INTEGER NOT NULL,
            at          TEXT NOT NULL
        )
        """
    )

    # --- Phase 5, S6: the Schedule --------------------------------------------
    # subjects.colour: the subject's colour label on the Schedule, a key
    # from SUBJECT_COLOURS in settings.py (e.g. "blue"). Subjects made
    # before this get one now, oldest subject first.
    add_column_if_missing(connection, "subjects", "colour", "TEXT")
    # study_sessions.unplanned: 1 = made AND started straight away from the
    # "+ New session" pop-up ("▶ Start now"), shown as "⚡ Unplanned". 0 =
    # planned ahead (the usual way).
    add_column_if_missing(connection, "study_sessions", "unplanned", "INTEGER NOT NULL DEFAULT 0")
    for row in connection.execute("SELECT id FROM subjects WHERE colour IS NULL ORDER BY id").fetchall():
        connection.execute("UPDATE subjects SET colour = ? WHERE id = ?",
                           (next_subject_colour(connection), row[0]))

    # --- Phase 6, A2: a Core subject's course details ----------------------------
    #   course_type    e.g. "A-Levels", "GCSEs", "SATs", "University", or your
    #                  own words (when "Other" was chosen)
    #   awarding_body  the exam board (e.g. "AQA"), the university's name, or
    #                  "College Board" for SATs
    # Both are NULL for subjects made before this step: the app asks for
    # them the first time each one is opened.
    add_column_if_missing(connection, "subjects", "course_type", "TEXT")
    add_column_if_missing(connection, "subjects", "awarding_body", "TEXT")

    # --- Phase 6, A3: a colour theme per subject --------------------------------
    # The theme IS subjects.colour (the same colour as on the Schedule).
    # theme_chosen: 0 = not chosen yet, so the "Choose a theme" page shows
    # the first time the subject is opened; 1 = chosen, so it opens
    # straight away (🎨 Theme in the header changes it later).
    add_column_if_missing(connection, "subjects", "theme_chosen", "INTEGER NOT NULL DEFAULT 0")

    # --- Phase 7, B1: blurting ---------------------------------------------------
    # blurts: one row each time you blurt a subtopic, so the history is
    # kept (the subtopic itself only holds its LATEST tag and dates).
    #   subtopic_id  the subtopic you blurted (ON DELETE CASCADE: if a
    #                subtopic is ever deleted for good, its blurts go too)
    #   tag          the Red / Amber / Green you chose afterwards
    #   blurted_at   when you chose it (UTC, like every saved time)
    #   next_review  the review date it set ("YYYY-MM-DD", UK date)
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS blurts (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            subtopic_id  INTEGER NOT NULL REFERENCES subtopics(id) ON DELETE CASCADE,
            tag          TEXT NOT NULL,
            blurted_at   TEXT NOT NULL,
            next_review  TEXT NOT NULL
        )
        """
    )
    # B2: a blurt now STARTS when you press "I've finished: show my notes"
    # (so cards made while comparing can belong to it) and FINISHES when
    # you choose Red / Amber / Green. While it's still going, its tag and
    # next_review are "" (empty), so anything that lists blurts must only
    # count rows with a tag (tag != '').
    #   quiz_cards.from_blurt_id  the blurt a card was made in ("Missed
    #        something?"). SET NULL: if the blurt is ever deleted, the card
    #        stays in the Quiz, just no longer linked.
    add_column_if_missing(connection, "quiz_cards", "from_blurt_id",
                          "INTEGER REFERENCES blurts(id) ON DELETE SET NULL")

    # --- Phase 6, A1: the user's name -------------------------------------------
    # Saved in app_settings as "user_name" (the arrival pages ask for it).
    # This app is personal to its owner for now: if it has ALREADY been
    # used (there are subjects) but no name is saved yet, the owner's name
    # is saved once, so the "What's your name?" page is skipped (the
    # owner's choice). A brand-new app with no subjects still asks.
    if (connection.execute("SELECT 1 FROM subjects LIMIT 1").fetchone()
            and not connection.execute("SELECT 1 FROM app_settings WHERE name = 'user_name'").fetchone()):
        connection.execute("INSERT INTO app_settings (name, value) VALUES ('user_name', 'Rachael')")

    # own_tasks: tasks you type in yourself. Each belongs to a topic OR a
    # subtopic and has a due date, so it fits the learn -> review -> retain
    # cycle (and shows in that place's "To finish" box).
    #   due_date  "YYYY-MM-DD" (a UK date, no time)
    #   done_at   when it was ticked done (NULL = not done)
    #   deleted_at  NULL = not in the Bin
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS own_tasks (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id   INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
            name         TEXT NOT NULL,
            topic_id     INTEGER REFERENCES topics(id) ON DELETE SET NULL,
            subtopic_id  INTEGER REFERENCES subtopics(id) ON DELETE SET NULL,
            due_date     TEXT NOT NULL,
            done_at      TEXT,
            created_at   TEXT NOT NULL,
            deleted_at   TEXT
        )
        """
    )

    # --- LG4: which resources a note was "taken from" ----------------------
    # One row per (note, resource) pair, so a note can have several sources
    # (e.g. a textbook chapter AND a video). PRIMARY KEY on the pair means
    # the same link can't be saved twice. CASCADE: deleting either one for
    # good removes only the link; the other is untouched.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS note_resources (
            note_id      INTEGER NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
            resource_id  INTEGER NOT NULL REFERENCES resources(id) ON DELETE CASCADE,
            linked_at    TEXT NOT NULL,
            PRIMARY KEY (note_id, resource_id)
        )
        """
    )

    # sittings: one go at working through a question set, so you can carry
    # on where you left off.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sittings (
            id                  INTEGER PRIMARY KEY AUTOINCREMENT,
            set_id              INTEGER NOT NULL REFERENCES question_sets(id) ON DELETE CASCADE,
            started_at          TEXT NOT NULL,
            last_active_at      TEXT NOT NULL,
            current_question_id INTEGER REFERENCES set_questions(id) ON DELETE SET NULL,
            finished_at         TEXT,
            session_id          INTEGER
        )
        """
    )
    # What the parts mean:
    #   set_id ... CASCADE    which set (deleted with it)
    #   last_active_at        when you last did something in it (UTC)
    #   current_question_id   the question you were on, to carry on from
    #   finished_at           empty = still open (you can continue it). Set
    #                         when every question is done, or when you choose
    #                         "Start a new sitting" instead.
    #   session_id            empty for now: sessions come in Phase 5

    # sitting_reveals: each answer you revealed in a sitting. Seeing an
    # answer means your next mark for that question isn't a FIRST attempt.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS sitting_reveals (
            sitting_id  INTEGER NOT NULL REFERENCES sittings(id) ON DELETE CASCADE,
            question_id INTEGER NOT NULL REFERENCES set_questions(id) ON DELETE CASCADE,
            revealed_at TEXT NOT NULL,
            UNIQUE (sitting_id, question_id)
        )
        """
    )
    #   UNIQUE (sitting_id, question_id): each answer counts once per sitting

    #   question_attempts.sitting_id  which sitting a mark was given in
    add_column_if_missing(connection, "question_attempts", "sitting_id",
                          "INTEGER REFERENCES sittings(id) ON DELETE SET NULL")

    # .commit() saves the changes permanently. Without it, nothing is saved.
    connection.commit()
    connection.close()


def create_subtopics_table(connection):
    """Create the (new) subtopics table if it doesn't exist yet."""
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subtopics (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            topic_id     INTEGER NOT NULL REFERENCES topics(id),
            name         TEXT NOT NULL COLLATE NOCASE,
            tag          TEXT NOT NULL CHECK (tag IN ('Red', 'Amber', 'Green')),
            last_blurted TEXT,
            next_review  TEXT,
            created_at   TEXT,
            UNIQUE (topic_id, name)
        )
        """
    )
    # What the parts mean:
    #   topic_id ... REFERENCES topics(id)
    #       The foreign key: the id of the topic this subtopic is in.
    #   tag ... CHECK (tag IN ('Red', 'Amber', 'Green'))
    #       The database refuses any tag that isn't one of these three.
    #   last_blurted / next_review
    #       Dates saved as text like '2026-11-23'. Year-month-day text
    #       sorts in date order. These are used by Blurting later.
    #   created_at
    #       When the subtopic was added. It CAN be empty (no NOT NULL),
    #       because subtopics from the old version only have a date, no time.
    #   UNIQUE (topic_id, name)
    #       No two subtopics in the same topic can share a name.


def add_default_error_types(connection):
    """Add the starting error types, but only ONCE, ever.

    If we added them whenever the table was empty, deleting all of them
    would make them come back next time the app starts. So we remember
    that it's been done, in app_settings.
    """
    done = connection.execute(
        "SELECT 1 FROM app_settings WHERE name = 'default_error_types_added'"
    ).fetchone()
    if done:
        return
    for name in ["Knowledge gap", "Application error", "Accuracy error"]:
        # INSERT OR IGNORE: skip it if a type with that name already exists.
        connection.execute(
            "INSERT OR IGNORE INTO error_types (name, created_at) VALUES (?, ?)",
            (name, now_for_saving()),
        )
    connection.execute(
        "INSERT INTO app_settings (name, value) VALUES ('default_error_types_added', 'yes')"
    )


def next_subject_colour(connection):
    """The colour for a new subject: the first colour in SUBJECT_COLOURS
    that the fewest subjects are using (so with 8 or fewer subjects, every
    subject has its own colour; after that the colours are shared out)."""
    used = [row[0] for row in connection.execute("SELECT colour FROM subjects WHERE colour IS NOT NULL")]
    # min() with key= picks the colour used the fewest times. When there's
    # a tie, it keeps the earliest one in the list.
    return min(SUBJECT_COLOURS, key=used.count)


def add_column_if_missing(connection, table, column, column_type):
    """Add a column to a table, but only if the table doesn't have it yet.

    PRAGMA table_info lists a table's columns. ALTER TABLE ... ADD COLUMN
    adds a new, empty column to every existing row. The table and column
    names here are always typed by us in this file, never by the user.
    """
    existing = [row["name"] for row in connection.execute(f"PRAGMA table_info({table})")]
    if column not in existing:
        connection.execute(f"ALTER TABLE {table} ADD COLUMN {column} {column_type}")


def has_old_subtopics_table(connection):
    """Return True if the database still has the OLD subtopics table.

    PRAGMA table_info lists a table's columns. The old table had a
    "subject" column; the new one has "topic_id" instead.
    """
    columns = connection.execute("PRAGMA table_info(subtopics)").fetchall()
    # Make a list of just the column names, e.g. ["id", "name", "subject", ...].
    # (If the table doesn't exist, the list is empty.)
    column_names = [column["name"] for column in columns]
    return "subject" in column_names


def upgrade_old_subtopics(connection):
    """Move subtopics from the old table into the new Subject -> Topic layout.

    This runs once, the first time you start the new version of the app.
    Each old subtopic goes into a topic called "Unsorted" in its subject.
    Names, tags and review dates are kept exactly as they were.
    """
    # 1. Make a backup copy of the database file first, just in case.
    #    It sits next to tracker.db, e.g. tracker-backup-before-topics.db.
    backup_file = DATABASE_FILE.replace(".db", "-backup-before-topics.db")
    if not os.path.exists(backup_file):
        shutil.copyfile(DATABASE_FILE, backup_file)

    # 2. Start a "transaction": every change from here until commit() is
    #    saved together, or (if anything goes wrong) none of them are.
    #    So the database can never be left half-changed.
    connection.execute("BEGIN")

    # 3. Rename the old table out of the way, then create the new one.
    connection.execute("ALTER TABLE subtopics RENAME TO subtopics_old")
    create_subtopics_table(connection)

    # 4. Go through every old subtopic, one at a time.
    old_rows = connection.execute("SELECT * FROM subtopics_old ORDER BY id").fetchall()
    for old in old_rows:
        # Find (or create) the subject with this name, then its "Unsorted" topic.
        subject_id = find_or_create_subject(connection, old["subject"])
        topic_id = find_or_create_topic(connection, subject_id, "Unsorted")

        # Old versions didn't stop two subtopics having the same name.
        # The new table does, so add (2), (3)... to any repeated name.
        name = unique_subtopic_name(connection, topic_id, old["name"])

        # Copy the subtopic across, KEEPING its id number, so anything that
        # pointed at it before still points at the right one.
        # created_at: the old version didn't save when a subtopic was added,
        # but a new subtopic was always "last blurted" on the day it was added,
        # so that date is the best we have (date only, no time).
        connection.execute(
            "INSERT INTO subtopics "
            "(id, topic_id, name, tag, last_blurted, next_review, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (old["id"], topic_id, name, old["tag"],
             old["last_blurted"], old["next_review"], old["last_blurted"]),
        )

    # 5. Everything has been copied, so remove the old table.
    #    (create_table() then calls commit(), which ends the transaction.)
    connection.execute("DROP TABLE subtopics_old")


def find_or_create_subject(connection, name):
    """Return the id of the subject with this name, creating it if needed."""
    row = connection.execute(
        "SELECT id FROM subjects WHERE name = ?", (name,)
    ).fetchone()
    if row:
        return row["id"]
    # .lastrowid is the id SQLite just gave the new row.
    cursor = connection.execute(
        "INSERT INTO subjects (name, created_at) VALUES (?, ?)",
        (name, now_for_saving()),
    )
    return cursor.lastrowid


def find_or_create_topic(connection, subject_id, name):
    """Return the id of this subject's topic with this name, creating it if needed."""
    row = connection.execute(
        "SELECT id FROM topics WHERE subject_id = ? AND name = ?",
        (subject_id, name),
    ).fetchone()
    if row:
        return row["id"]
    cursor = connection.execute(
        "INSERT INTO topics (subject_id, name, created_at) VALUES (?, ?, ?)",
        (subject_id, name, now_for_saving()),
    )
    return cursor.lastrowid


def unique_subtopic_name(connection, topic_id, name):
    """Return a name not already used in this topic, adding (2), (3)... if needed."""
    candidate = name
    number = 2
    # "while" repeats as long as the name is already taken in this topic.
    while connection.execute(
        "SELECT 1 FROM subtopics WHERE topic_id = ? AND name = ?",
        (topic_id, candidate),
    ).fetchone():
        candidate = f"{name} ({number})"
        number += 1
    return candidate
