"""Projection des tâches récurrentes et export iCalendar (.ics)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from .seed import add_interval


def occurrences(next_due: str, every_n: int, unit: str, start: date, end: date, limit: int = 400) -> list[date]:
    d = date.fromisoformat(next_due)
    out = []
    n = 0
    while d <= end and n < limit:
        if d >= start:
            out.append(d)
        d = add_interval(d, every_n, unit)
        n += 1
    return out


def events(con, start: date, end: date) -> list[dict]:
    ev = []
    for m in con.execute("SELECT m.*, e.name AS equipment FROM maintenance m LEFT JOIN equipment e ON e.id=m.equipment_id WHERE m.active=1"):
        for d in occurrences(m["next_due"], m["every_n"], m["unit"], start, end):
            ev.append({"date": d.isoformat(), "type": "maintenance", "id": m["id"], "title": m["title"],
                       "equipment": m["equipment"], "every_n": m["every_n"], "unit": m["unit"],
                       "overdue": False})
    today = date.today()
    for m in con.execute("SELECT id, title, next_due FROM maintenance WHERE active=1 AND next_due < ?", (today.isoformat(),)):
        if start <= today <= end:
            ev.append({"date": today.isoformat(), "type": "maintenance", "id": m["id"], "title": m["title"],
                       "overdue": True, "due": m["next_due"]})
    for a in con.execute("SELECT id, num, priority, title, due_date FROM actions WHERE due_date!='' AND status!='done'"):
        d = date.fromisoformat(a["due_date"])
        if start <= d <= end:
            ev.append({"date": a["due_date"], "type": "action", "id": a["id"], "num": a["num"],
                       "priority": a["priority"], "title": a["title"], "overdue": d < today})
    ev.sort(key=lambda e: (e["date"], e["type"]))
    return ev


def _esc(s: str) -> str:
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(con, house: str, months: int = 18) -> str:
    start = date.today() - timedelta(days=7)
    end = add_interval(date.today(), months, "month")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//HomeDesk//FR", "CALSCALE:GREGORIAN",
             f"X-WR-CALNAME:{_esc('HomeDesk — ' + house)}"]
    for e in events(con, start, end):
        if e.get("overdue") and e["type"] == "maintenance":
            continue
        d = date.fromisoformat(e["date"])
        uid = f"{e['type']}-{e['id']}-{d.isoformat()}@homedesk"
        title = e["title"] if e["type"] == "maintenance" else f"#{e['num']} {e['title']}"
        lines += ["BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d.strftime('%Y%m%d')}",
                  f"DTEND;VALUE=DATE:{(d + timedelta(days=1)).strftime('%Y%m%d')}",
                  f"SUMMARY:{_esc(title)}",
                  "BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_esc(title)}", "TRIGGER:-PT15H", "END:VALARM",
                  "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
