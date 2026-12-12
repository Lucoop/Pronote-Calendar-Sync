"""Génération du fichier .ics (RFC 5545) à partir des cours enregistrés."""
import datetime as dt

from .engine import active


def escape(s):
    return (
        str(s)
        .replace("\\", "\\\\")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def fold(line):
    """Coupe les lignes à 75 octets sans casser un caractère UTF-8."""
    out, part = [], ""
    for ch in line:
        if len((part + ch).encode()) > 75:
            out.append(part)
            part = " "
        part += ch
    return "\r\n".join(out + [part])


def stamp(iso):
    return dt.datetime.fromisoformat(iso).astimezone(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def ical(state, name="Pronote"):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//SyncP//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + escape(name),
        # Suggestion de rafraîchissement : iOS reste libre de l'ignorer.
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
    ]
    events = active(state["events"]) if state else []
    updated = state["updated_at"] if state else dt.datetime.now(dt.timezone.utc).isoformat()
    for e in events:
        status = e.get("status", "")
        title = f"{e['subject']} ({status})" if status else e["subject"]
        about = "\n".join(x for x in (status, e["teacher"]) if x)
        lines += [
            "BEGIN:VEVENT",
            "UID:" + e["uid"] + "@syncp",
            "DTSTAMP:" + stamp(updated),
            "DTSTART:" + stamp(e["start"]),
            "DTEND:" + stamp(e["end"]),
            "SUMMARY:" + escape(title),
            "LOCATION:" + escape(e["room"]),
            "DESCRIPTION:" + escape(about),
            "END:VEVENT",
        ]
    return ("\r\n".join(map(fold, lines + ["END:VCALENDAR"])) + "\r\n").encode()
