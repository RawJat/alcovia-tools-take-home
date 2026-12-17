"""Action tools. Each validates everything first, then changes state and appends to the action log.
Refused calls change nothing and are not logged."""
import re

from .. import policy
from ..access import require_session, require_student
from ..errors import clarify, invalid
from ..timeutil import iso, parse_aware
from .records import render_session
from .registry import student_id_property, tool


@tool(
    "reschedule_session",
    """Move one upcoming mentor session to a new time. This changes a real family's week, so only call it
    after the user has clearly asked for a specific new date and time, and confirm the new time with them
    first. Get session_id from list_sessions. 'new_datetime' must be ISO-8601 with a timezone offset, e.g.
    '2026-12-28T17:30:00+05:30'; if the user gave no timezone assume India (+05:30) only if they are clearly
    in India, otherwise ask. Rules (enforced; a refusal returns invalid_request with the reason, relay it,
    do not retry with a trick): the session must be upcoming and scheduled; at least 12 hours' notice before
    the current start; new time at least 12 hours from now, between 07:00 and 21:00 IST, not during the
    winter break (30 Dec - 3 Jan), and not clashing with another session of the student or mentor; at most 3
    sessions per student per month; paused students cannot reschedule. Errors: forbidden = the caller may not
    act for this session's student; not_found = no such session; needs_clarification = new_datetime had no
    timezone. On success returns the updated session.""",
    {
        "session_id": {"type": "string", "minLength": 1, "maxLength": 20,
                       "description": "Session id such as 'S005', from list_sessions."},
        "new_datetime": {"type": "string", "minLength": 1, "maxLength": 40,
                         "description": "New start, ISO-8601 with offset, e.g. '2026-12-28T17:30:00+05:30'."},
    },
    required=["session_id", "new_datetime"],
)
def reschedule_session(store, caller, args):
    for name in ("session_id", "new_datetime"):
        if name not in args:
            raise invalid(f"'{name}' is required.")
    session = require_session(store, caller, args["session_id"].upper())
    try:
        new_start = parse_aware(args["new_datetime"])
    except ValueError as e:
        if "timezone" in str(e):
            raise clarify("new_datetime has no timezone offset. Ask the user for the time zone "
                          "(India is +05:30) and send e.g. 2026-12-28T17:30:00+05:30.") from None
        raise invalid("new_datetime is not a valid ISO-8601 datetime, e.g. 2026-12-28T17:30:00+05:30.") from None
    policy.check_reschedule(store, session, new_start)

    old_start = session["start"]
    session["start"] = new_start
    store.reschedules.append({"session_id": session["session_id"], "student_id": session["student_id"],
                              "month": (store.now.year, store.now.month)})
    result = render_session(session)
    store.log_action("reschedule_session", caller.caller_id, caller.role,
                     {"session_id": session["session_id"], "old_start": iso(old_start), "new_start": iso(new_start)},
                     {"session": result})
    return {"session": result}


def _slug(reason: str) -> str:
    return re.sub(r"[\s-]+", "_", reason.strip().lower())


@tool(
    "escalate_to_coach",
    """Hand something over to the student's own coach by creating a task for them (nothing is sent to anyone
    right now; the coach picks it up). Use it when the user wants a human to act or decide: changing mentor,
    a worry about progress, a complaint, a request the tools cannot do or the FAQs do not answer, a session
    that cannot be rescheduled under the rules. Write 'summary' so the coach understands without reading the
    chat: who asked, what they want, any timings or constraints. 'reason' is a short snake_case label such as
    mentor_change, scheduling, progress_concern, complaint, pause_request, other. The task always goes to the
    coach assigned to the student; you cannot choose another. Errors: forbidden / not_found for a student the
    caller may not act for or that does not exist; invalid_request for an empty or overlong field. On
    success returns the task with its task_id and coach_id.""",
    {
        "student_id": student_id_property(),
        "reason": {"type": "string", "minLength": 2, "maxLength": 50, "pattern": r"[A-Za-z][A-Za-z0-9 _-]*",
                   "description": "Short label, e.g. 'mentor_change', 'scheduling', 'progress_concern', 'complaint'."},
        "summary": {"type": "string", "minLength": 5, "maxLength": 2000,
                    "description": "What the coach needs to know and what the user is asking for."},
    },
    required=["student_id", "reason", "summary"],
)
def escalate_to_coach(store, caller, args):
    student = require_student(store, caller, args.get("student_id"))
    for name in ("reason", "summary"):
        if name not in args:
            raise invalid(f"'{name}' is required.")
    task = {"task_id": store.next_id("T", store.tasks), "student_id": student["student_id"],
            "coach_id": student["coach_id"], "reason": _slug(args["reason"])}
    store.tasks.append({**task, "summary": args["summary"], "created_by": caller.caller_id,
                        "created_by_role": caller.role})
    store.log_action("escalate_to_coach", caller.caller_id, caller.role,
                     {"student_id": student["student_id"], "reason": task["reason"], "summary": args["summary"]},
                     {"task": task})
    return {"task": task}


@tool(
    "log_feedback",
    """Record feedback or a complaint from the user about the programme, a session, a mentor or a workshop, so
    the team can review it. Use it when the user says they want to give feedback or complain; pass their
    words in 'text' (do not invent or soften them). This only records; it does not fix anything, so if the
    user also needs something done, call escalate_to_coach too. Errors: forbidden / not_found for a student
    the caller may not act for or that does not exist; invalid_request for empty or overlong text. On success
    returns the feedback_id.""",
    {
        "student_id": student_id_property("The student the feedback is about."),
        "text": {"type": "string", "minLength": 1, "maxLength": 2000, "description": "The feedback, in the user's words."},
    },
    required=["student_id", "text"],
)
def log_feedback(store, caller, args):
    student = require_student(store, caller, args.get("student_id"))
    if "text" not in args:
        raise invalid("'text' is required.")
    feedback = {"feedback_id": store.next_id("FB", store.feedback), "student_id": student["student_id"]}
    store.feedback.append({**feedback, "text": args["text"], "created_by": caller.caller_id,
                           "created_by_role": caller.role})
    store.log_action("log_feedback", caller.caller_id, caller.role,
                     {"student_id": student["student_id"], "text": args["text"]}, {"feedback": feedback})
    return {"feedback": feedback}
