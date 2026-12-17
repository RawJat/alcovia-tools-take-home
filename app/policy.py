"""Programme rules for rescheduling, in one place. Sources: FAQ F017 (current reschedule policy)
and F016 (winter break). Everything else here is a documented assumption (see README)."""
from datetime import date, datetime, time, timedelta

from .errors import invalid

MIN_NOTICE = timedelta(hours=12)       # F017: "at least 12 hours' notice"
MAX_RESCHEDULES_PER_MONTH = 3          # F017: "up to 3 sessions a month" (distinct sessions per student)
BREAK_START, BREAK_END = date(2026, 12, 30), date(2027, 1, 3)   # F016, inclusive
EARLIEST_START, LATEST_END = time(7, 0), time(21, 0)             # assumption: no 3 AM sessions


def _overlaps(start_a, end_a, start_b, end_b):
    return start_a < end_b and start_b < end_a


def check_reschedule(store, session: dict, new_start: datetime):
    """Raise invalid_request (with the reason in plain words) if this move must not happen."""
    student = store.students[session["student_id"]]
    length = timedelta(minutes=session["duration_min"])
    try:
        new_end = new_start + length
    except OverflowError:  # a start at the very end of the supported years
        raise invalid("new_datetime is outside the supported range.") from None

    if student["status"] != "active":
        raise invalid(f"{student['name']}'s programme is {student['status']}; sessions cannot be moved. Ask the coach.")
    if session["status"] != "scheduled":
        raise invalid(f"Session {session['session_id']} is {session['status']}; only upcoming scheduled "
                      "sessions can be moved.")
    if session["start"] < store.now:
        raise invalid(f"Session {session['session_id']} has already taken place; only upcoming sessions can be moved.")
    if new_start == session["start"]:
        raise invalid("The new time is the same as the current time; nothing to change.")
    if session["start"] - store.now < MIN_NOTICE:
        raise invalid("Sessions need at least 12 hours' notice to be rescheduled, and this one starts in less "
                      "than 12 hours. Suggest the user contacts their coach.")
    if new_start - store.now < MIN_NOTICE:
        raise invalid("The new time must be at least 12 hours from now.")
    if BREAK_START <= new_start.date() <= BREAK_END or BREAK_START <= new_end.date() <= BREAK_END:
        raise invalid("There are no sessions from 30 December to 3 January (winter break). Pick another date.")
    if new_start.time() < EARLIEST_START or new_end.time() > LATEST_END or new_end.date() != new_start.date():
        raise invalid("Sessions run between 07:00 and 21:00 IST. Pick a time in that window.")

    this_month = (store.now.year, store.now.month)
    moved = {r["session_id"] for r in store.reschedules
             if r["student_id"] == student["student_id"] and r["month"] == this_month}
    if session["session_id"] not in moved and len(moved) >= MAX_RESCHEDULES_PER_MONTH:
        raise invalid(f"{student['name']} has already rescheduled {MAX_RESCHEDULES_PER_MONTH} sessions this "
                      "month, which is the limit. Suggest the user contacts their coach.")

    for other in store.sessions.values():
        if other["session_id"] == session["session_id"] or other["status"] != "scheduled":
            continue
        if other["student_id"] != session["student_id"] and other["mentor_id"] != session["mentor_id"]:
            continue
        if _overlaps(new_start, new_end, other["start"], other["start"] + timedelta(minutes=other["duration_min"])):
            who = "the student" if other["student_id"] == session["student_id"] else f"{session['mentor_name']}"
            raise invalid(f"That time clashes with another session for {who}. Pick a different time.")
