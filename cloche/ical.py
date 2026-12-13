"""Génération du fichier .ics (RFC 5545) à partir des cours enregistrés,
selon les réglages d'affichage de l'élève (voir PREFS).

La même mise en forme existe en JavaScript pour l'aperçu du site
(web/js/calendar-preview.js) : garder les deux identiques.
"""
import datetime as dt
import re

from .engine import TZ, removed

# Réglages d'affichage du calendrier, choisis sur la page Profil.
PREFS = {
    "canceled": False,    # garder les cours annulés / profs absents, avec leur étiquette
    "labels": True,       # « Matière (Sortie pédagogique) » pour les cours spéciaux
    "upper": True,        # matières en majuscules, comme dans Pronote
    "room": False,        # salle dans le titre (utile pour les widgets)
    "alarm": 0,           # alerte avant chaque cours, en minutes (0 = aucune)
    "firstAlarm": 0,      # alerte avant le premier cours de la journée, en minutes
}
ALARM_STEPS = range(0, 31, 5)
FIRST_ALARM_STEPS = range(0, 121, 15)

# Sigles gardés en majuscules quand les matières passent en minuscules.
ACRONYMS = {"EPS", "SVT", "SES", "NSI", "EMC", "SI", "LV", "HGGSP", "HLP", "LLCER",
            "AMC", "DNL", "SPC", "STI", "STMG", "ST2S", "TP", "TD", "PC", "MPS", "SNT", "AP"}


def clean_prefs(raw):
    """Réglages valides, complétés par les valeurs par défaut."""
    out = dict(PREFS)
    if not isinstance(raw, dict):
        return out
    for k in ("canceled", "labels", "upper", "room"):
        if isinstance(raw.get(k), bool):
            out[k] = raw[k]
    for k, steps in (("alarm", ALARM_STEPS), ("firstAlarm", FIRST_ALARM_STEPS)):
        v = raw.get(k)
        if isinstance(v, int) and not isinstance(v, bool) and v in steps:
            out[k] = v
    return out


def merge_prefs(current, changes):
    """Applique seulement les réglages valides de changes ; les autres gardent leur valeur."""
    out = clean_prefs(current)
    if isinstance(changes, dict):
        for k, v in changes.items():
            if k in PREFS and clean_prefs({k: v})[k] == v and type(v) is type(PREFS[k]):
                out[k] = v
    return out


def soften(subject):
    """« HISTOIRE-GEOGRAPHIE » -> « Histoire-geographie », sigles gardés (« EPS », « LV1 »)."""
    def word(m):
        w = m.group(0)
        return w if w in ACRONYMS or any(c.isdigit() for c in w) else w.lower()
    s = re.sub(r"[^\W_]+", word, subject)
    return s[:1].upper() + s[1:]


def lesson_title(e, prefs):
    subject = e["subject"] if prefs["upper"] else soften(e["subject"])
    status = e.get("status", "")
    if removed(e):
        label = status or "Annulé"           # toujours signalé : sinon il passerait pour un vrai cours
    else:
        label = status if prefs["labels"] else ""
    title = f"{subject} ({label})" if label else subject
    if prefs["room"] and e["room"]:
        title += f" · {e['room']}"
    return title


def shown(events, prefs):
    """Cours affichés dans le calendrier, dans l'ordre."""
    return [e for e in events if prefs["canceled"] or not removed(e)]


def first_of_day(events):
    """UID du premier vrai cours (non annulé) de chaque journée."""
    firsts = {}
    for e in sorted(events, key=lambda e: e["start"]):
        if removed(e):
            continue
        day = dt.datetime.fromisoformat(e["start"]).astimezone(TZ).date()
        firsts.setdefault(day, e["uid"])
    return set(firsts.values())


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


def local(iso):
    """Heure de Paris (« 20261215T100500 ») : avec TZID, l'iPhone n'ajoute pas « (… GMT) »
    sous chaque cours, comme il le fait pour des heures données en UTC."""
    return dt.datetime.fromisoformat(iso).astimezone(TZ).strftime("%Y%m%dT%H%M%S")


# Fuseau Europe/Paris (heure d'été du dernier dimanche de mars au dernier dimanche d'octobre).
VTIMEZONE = [
    "BEGIN:VTIMEZONE",
    "TZID:Europe/Paris",
    "BEGIN:DAYLIGHT",
    "TZOFFSETFROM:+0100",
    "TZOFFSETTO:+0200",
    "TZNAME:CEST",
    "DTSTART:19700329T020000",
    "RRULE:FREQ=YEARLY;BYMONTH=3;BYDAY=-1SU",
    "END:DAYLIGHT",
    "BEGIN:STANDARD",
    "TZOFFSETFROM:+0200",
    "TZOFFSETTO:+0100",
    "TZNAME:CET",
    "DTSTART:19701025T030000",
    "RRULE:FREQ=YEARLY;BYMONTH=10;BYDAY=-1SU",
    "END:STANDARD",
    "END:VTIMEZONE",
]


def alarm(minutes, text):
    return ["BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + escape(text),
            f"TRIGGER:-PT{minutes}M", "END:VALARM"]


def ical(state, name="Pronote", prefs=None):
    prefs = clean_prefs(prefs)
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Cloche//FR",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:" + escape(name),
        # Suggestion de rafraîchissement : iOS reste libre de l'ignorer.
        "REFRESH-INTERVAL;VALUE=DURATION:PT1H",
        "X-PUBLISHED-TTL:PT1H",
        "X-WR-TIMEZONE:Europe/Paris",
        *VTIMEZONE,
    ]
    events = state["events"] if state else []
    updated = state["updated_at"] if state else dt.datetime.now(dt.timezone.utc).isoformat()
    firsts = first_of_day(events)
    for e in shown(events, prefs):
        title = lesson_title(e, prefs)
        about = "\n".join(x for x in (e.get("status", ""), e["teacher"]) if x)
        lines += [
            "BEGIN:VEVENT",
            "UID:" + e["uid"] + "@cloche",
            "DTSTAMP:" + stamp(updated),
            "DTSTART;TZID=Europe/Paris:" + local(e["start"]),
            "DTEND;TZID=Europe/Paris:" + local(e["end"]),
            "SUMMARY:" + escape(title),
            "LOCATION:" + escape(e["room"]),
            "DESCRIPTION:" + escape(about),
        ]
        if not removed(e):
            first = e["uid"] in firsts and prefs["firstAlarm"]
            if first:
                lines += alarm(prefs["firstAlarm"], "Premier cours : " + title)
            # une seule alerte si les deux tombent au même moment
            if prefs["alarm"] and not (first and prefs["firstAlarm"] == prefs["alarm"]):
                lines += alarm(prefs["alarm"], title)
        lines.append("END:VEVENT")
    return ("\r\n".join(map(fold, lines + ["END:VCALENDAR"])) + "\r\n").encode()
