# dates.py
# ------------------------------------------------------------------
# Small helpers for dates and times, so the whole app:
#   - SAVES times the same way (in UTC, see below), and
#   - SHOWS them the UK way: dates as DD/MM/YYYY, times on the 24-hour clock.
# Keeping this in one file means every page formats dates identically.
# ------------------------------------------------------------------

# datetime = a date AND a time; date = just a date; timezone.utc = UTC time.
from datetime import date, datetime, timezone

# ZoneInfo knows the rules for each time zone, including when the UK
# clocks change between GMT (winter) and BST (summer).
# On Windows it needs the "tzdata" library (see requirements.txt).
from zoneinfo import ZoneInfo

# The UK time zone. "Europe/London" is its official name.
UK = ZoneInfo("Europe/London")


def now_for_saving():
    """Return the current moment as text, ready to save in the database.

    We save in UTC (the world's standard time, which never changes for
    summer) rather than UK time. Why? When the UK clocks go back in October,
    the same UK time (e.g. 01:30) happens twice, which would make the order
    of saved times confusing. UTC never repeats, so saved times always sort
    in the right order. We only convert to UK time when SHOWING them.

    Example result: "2026-11-23T14:05:00+00:00"
    (the +00:00 at the end means "this is UTC").
    """
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def today_uk():
    """Return today's date in the UK (not the date wherever the computer is)."""
    return datetime.now(UK).date()


def uk_date(value):
    """Show a saved date or date-and-time as DD/MM/YYYY, e.g. "23/11/2026".

    Used in templates like this:  {{ subtopic["next_review"] | uk_date }}
    """
    # If nothing was saved, show nothing instead of crashing.
    if not value:
        return ""
    # A plain date like "2026-11-23" is exactly 10 characters long.
    if len(value) == 10:
        return date.fromisoformat(value).strftime("%d/%m/%Y")
    # Otherwise it's a date and time: convert it to UK time, then format it.
    # strftime turns a date into text: %d = day, %m = month, %Y = 4-digit year.
    return datetime.fromisoformat(value).astimezone(UK).strftime("%d/%m/%Y")


def uk_datetime(value):
    """Show a saved date-and-time as "DD/MM/YYYY HH:MM" in UK time,
    e.g. "23/11/2026 14:05". %H = hour on the 24-hour clock, %M = minutes.

    Used in templates like this:  {{ subject["created_at"] | uk_datetime }}
    """
    if not value:
        return ""
    # Some older items only saved a date (no time), e.g. "2026-11-08".
    # For those, just show the date.
    if len(value) == 10:
        return uk_date(value)
    return datetime.fromisoformat(value).astimezone(UK).strftime("%d/%m/%Y %H:%M")


def uk_time(value):
    """Show just the time of a saved date-and-time, e.g. "14:05", in UK time.
    Used for the "Saved 14:05" message on the note editor.
    """
    if not value:
        return ""
    return datetime.fromisoformat(value).astimezone(UK).strftime("%H:%M")
