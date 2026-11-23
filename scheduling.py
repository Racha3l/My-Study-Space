# scheduling.py
# ------------------------------------------------------------------
# Everything to do with WHEN to retest error log questions, using FSRS
# (the "fsrs" library, the same algorithm Anki uses).
#
# How FSRS works, in short: for each question it keeps a "card" with two
# numbers it learns from your answers:
#   - difficulty: how hard this question is for you
#   - stability:  how long you're likely to remember it
# Each time you answer, it updates them and picks the next review date,
# so that you're about ERROR_LOG_RETENTION (95%) likely to still remember
# it then. Right answers make the gaps grow; wrong answers shrink them.
#
# The rest of the app only uses the functions in this file, so if we ever
# change how scheduling works, this is the only file that changes.
# ------------------------------------------------------------------

from datetime import datetime, timedelta, timezone

# Card: one question's memory data. Rating: how you answered.
# Scheduler: does the maths.
from fsrs import Card, Rating, Scheduler

from dates import UK, today_uk
from settings import ERROR_LOG_RETENTION, SECURED_CORRECT_IN_A_ROW, SECURED_MIN_GAP_DAYS

# The scheduler for error log questions.
#   desired_retention: 0.95 (from settings.py)
#   learning_steps=() and relearning_steps=(): NO repeats within minutes,
#     unlike Anki's default. A wrong answer brings the question back the
#     next day, not 10 minutes later (you've just seen the mark scheme).
ERROR_SCHEDULER = Scheduler(
    desired_retention=ERROR_LOG_RETENTION,
    learning_steps=(),
    relearning_steps=(),
)


def start_of_tomorrow_utc():
    """Midnight at the start of tomorrow, UK time, as a UTC time.
    A newly completed entry's first retest is due then (not straight away:
    you've only just written the model answer)."""
    tomorrow = today_uk() + timedelta(days=1)
    midnight_uk = datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=UK)
    return midnight_uk.astimezone(timezone.utc)


def new_card():
    """A brand-new FSRS card, first due tomorrow.
    Returns (card as JSON text, due time as text) ready to save."""
    card = Card(due=start_of_tomorrow_utc())
    return card.to_json(), card.due.isoformat(timespec="seconds")


def review(card_json, correct, now=None):
    """Record one retest. correct=True for "Correct", False for "Incorrect".

    Returns (new card JSON, new due time text, gap in days until it's due).
    "Correct" counts as FSRS's "Good" rating, "Incorrect" as "Again".
    """
    now = now or datetime.now(timezone.utc)
    card = Card.from_json(card_json)
    rating = Rating.Good if correct else Rating.Again
    # review_card works out the card's new memory data and next due date.
    # It also returns a "review log", which we don't need (we keep our own).
    card, _ = ERROR_SCHEDULER.review_card(card, rating, now)
    gap_days = max(round((card.due - now).total_seconds() / 86400), 1)
    return card.to_json(), card.due.isoformat(timespec="seconds"), gap_days


def preview_gaps(card_json, now=None):
    """How long until the next retest for each button, WITHOUT saving
    anything, so the buttons can say e.g. "Correct · 3 days".
    Returns {"correct": days, "incorrect": days}."""
    now = now or datetime.now(timezone.utc)
    gaps = {}
    for name, correct in (("correct", True), ("incorrect", False)):
        # review() makes a fresh card from the JSON each time, so the real
        # saved card is never changed here.
        gaps[name] = review(card_json, correct, now)[2]
    return gaps


def gap_text(days):
    """Show a number of days in a friendly way, e.g.
    1 -> "1 day", 12 -> "12 days", 75 -> "2 months", 400 -> "1.1 years"."""
    if days < 60:
        return f"{days} day" + ("" if days == 1 else "s")
    if days < 365:
        return f"{round(days / 30)} months"
    return f"{days / 365:.1f} years"


def is_due(due_at):
    """True if a question is due today or earlier (in UK dates).
    due_at is the saved UTC time; empty means it isn't scheduled."""
    if not due_at:
        return False
    return datetime.fromisoformat(due_at).astimezone(UK).date() <= today_uk()


def is_secured(results, due_at, last_reviewed_at):
    """True if a question counts as Secured: the last few answers were all
    correct (SECURED_CORRECT_IN_A_ROW, e.g. 3), AND the gap from the last
    retest to the next one is more than SECURED_MIN_GAP_DAYS (e.g. 30).

    results: True/False for each retest, OLDEST first.
    """
    recent = results[-SECURED_CORRECT_IN_A_ROW:]   # the last 3 answers
    if len(recent) < SECURED_CORRECT_IN_A_ROW or not all(recent):
        return False
    gap = datetime.fromisoformat(due_at) - datetime.fromisoformat(last_reviewed_at)
    return gap.days > SECURED_MIN_GAP_DAYS
