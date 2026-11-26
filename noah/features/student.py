"""Feature 11 - Student Zone: access-code login and the personal exam planner.

Honest limit: this is NOT a login to the college's own Student Login portal (that system is separate
and not connected). Staff issue access codes from the staff panel inside the widget; a code opens the
Student Zone for one class and can be revoked at any time.
"""

import re
from datetime import datetime

from .. import auth, knowledge
from ..store import StoreError
from . import events


def login(store, code):
    row = store.verify_student_code(code)
    if not row:
        return None
    return {"token": auth.student_token(row), "label": row["label"], "course": row.get("course", "")}


def _parse_day(text):
    try:
        return datetime.strptime(text, "%d.%m.%Y").date()
    except (TypeError, ValueError):
        return None


_CLASSES = (("I PUC", re.compile(r"(?<![a-z0-9])(i|1|1st|first)\s*-?\s*puc\b", re.I)),
            ("II PUC", re.compile(r"(?<![a-z0-9])(ii|2|2nd|second)\s*-?\s*puc\b", re.I)))


def class_of(text):
    """'I PUC' or 'II PUC' from labels like 'I_PUC', '1st PUC' or 'II PUC PCMB 2026-27'; '' when unclear."""
    text = str(text or "").replace("_", " ")
    hits = [name for name, rx in _CLASSES if rx.search(text)]
    return hits[0] if len(hits) == 1 else ""


def all_subjects(tt):
    seen = []
    for row in knowledge.normalise_timetable(tt).get("schedule", []):
        for s in row["subjects"]:
            if s["name"] not in seen:
                seen.append(s["name"])
    return sorted(seen)


def exam_plan(tt, subjects, now=None, course=""):
    """Personal exam list for the chosen subjects, one row per sitting, with the next exam and days left.
    `course` is the student's access-code class/label: when it names I PUC or II PUC, papers set for the
    other class are left out (papers with no class named are always shown)."""
    tt = knowledge.normalise_timetable(tt)
    now = now or datetime.now(events.IST)
    today = now.date()
    chosen = {s.lower() for s in (subjects or [])}
    mine_class = class_of(course)
    exam_dates = {r["date"] for r in tt.get("schedule", []) if r["subjects"]}
    rows, next_exam, marked = [], None, set()
    for row in tt.get("schedule", []):
        d = _parse_day(row["date"])
        if not d:
            continue
        if not row["subjects"]:
            if row["date"] in exam_dates or row["date"] in marked:
                continue                                  # e.g. "No Test" in the afternoon of an exam day
            marked.add(row["date"])
            rows.append({"date": d.isoformat(), "day": row["day"], "session": "", "holiday": row["event"] or knowledge.NO_EXAM,
                         "subjects": [], "timing": "", "days_left": (d - today).days})
            continue
        mine = [s for s in row["subjects"]
                if (not chosen or s["name"].lower() in chosen)
                and (not mine_class or class_of(s["class"]) in ("", mine_class))]
        if not mine:
            continue
        item = {"date": d.isoformat(), "day": row["day"], "session": row["session"], "subjects": mine,
                "timing": row["timing"], "holiday": None, "days_left": (d - today).days}
        rows.append(item)
        if item["days_left"] >= 0 and next_exam is None:
            next_exam = item
    exam_rows = [r for r in rows if r["subjects"]]
    return {
        "title": tt.get("title", "Exam timetable"), "term": tt.get("term", ""), "course": tt.get("course", ""),
        "timing": tt.get("exam_timing", ""), "rows": rows, "next": next_exam,
        "finished": bool(exam_rows) and next_exam is None,
        "subjects": all_subjects(tt),
    }


def timetable_for(store, raw=False):
    return knowledge.get_timetable(store, raw=raw)


def validate_timetable(obj):
    """Staff paste JSON into the widget; make sure it is usable before it replaces the bundled one."""
    if not isinstance(obj, dict) or not isinstance(obj.get("schedule"), list) or not obj["schedule"]:
        raise ValueError("timetable needs a non-empty 'schedule' list")
    for day in obj["schedule"]:
        if not isinstance(day, dict) or not _parse_day(day.get("date")):
            raise ValueError("every day needs a date like 28.09.2026")
    flat = knowledge.normalise_timetable(obj, strict=True)
    if not any(r["subjects"] for r in flat["schedule"]):
        raise ValueError("no exam subjects found. List each day's papers under \"subjects\", or inside sessions "
                         "such as \"morning_session\": {\"subjects\": [...]} or {\"I_PUC\": [...], \"II_PUC\": [...]}")
    return {k: obj.get(k, "") for k in ("title", "academic_year", "term", "course", "exam_timing")} | {"schedule": obj["schedule"]}


__all__ = ["login", "exam_plan", "all_subjects", "class_of", "timetable_for", "validate_timetable", "StoreError"]
