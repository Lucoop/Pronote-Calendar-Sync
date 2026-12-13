"""Logique pure de synchronisation : fenêtre, planning, normalisation,
rapprochement des cours et détection des modifications.

Repris de Pronote-iCal 0.2.0 (branche main), sans état ni entrée/sortie.
"""
import datetime as dt
import hashlib
import json
import uuid
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Paris")
UTC = dt.timezone.utc


def now():
    return dt.datetime.now(TZ)


def window(t):
    """Tout le mois en cours, en semaines entières (du lundi de la semaine du 1er
    au dimanche de la semaine du dernier jour), et au moins la semaine en cours
    + la suivante : en fin de mois, la semaine prochaine reste dans le calendrier.
    Renvoie [début, fin), deux lundis."""
    day = t.astimezone(TZ).date()
    monday = lambda d: d - dt.timedelta(days=d.weekday())
    first = day.replace(day=1)
    last = (first + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    return monday(first), max(monday(last) + dt.timedelta(days=7), monday(day) + dt.timedelta(days=14))


def weeks(t):
    """Lundis des semaines de la fenêtre (Pronote est interrogé semaine par semaine)."""
    a, b = window(t)
    return [a + dt.timedelta(days=d) for d in range(0, (b - a).days, 7)]


def scheduled(t):
    """89 passages par semaine : en semaine 0h, 3h, 5h, 6h, 7h–17h, 18h, 21h ;
    le week-end 5h et 10h."""
    t = t.astimezone(TZ)
    if t.minute != 0:
        return False
    if t.weekday() >= 5:
        return t.hour in {5, 10}
    return t.hour in {0, 3, 5, 6, 18, 21, *range(7, 18)}


def canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(x):
    return hashlib.sha256(canonical(x).encode()).hexdigest()


def local_date(iso):
    return dt.datetime.fromisoformat(iso).astimezone(TZ).date()


def normalize(rows, t):
    """Valide et uniformise les cours renvoyés par Pronote (dates en UTC)."""
    if not isinstance(rows, list):
        raise ValueError("invalid rows")
    a, b = window(t)
    out, seen = [], set()
    for r in rows:
        start, end = (dt.datetime.fromisoformat(r[k]) for k in ("start", "end"))
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("invalid dates")
        if not a <= start.astimezone(TZ).date() < b:
            raise ValueError("outside window")
        if not isinstance(r.get("canceled", False), bool):
            raise ValueError("invalid cancellation")
        # status : l'étiquette Pronote du cours (« Sortie pédagogique », « Cours exceptionnel »…)
        e = {k: str(r.get(k) or "").strip() for k in ("subject", "room", "teacher", "group", "status")}
        if not e["subject"]:
            raise ValueError("missing subject")
        e.update(
            start=start.astimezone(UTC).isoformat(),
            end=end.astimezone(UTC).isoformat(),
            canceled=r.get("canceled", False),
        )
        h = digest(e)
        if h not in seen:
            out.append(e)
            seen.add(h)
    return out


def reconcile(old, rows):
    """Donne à chaque cours un identifiant stable (UID iCal) : même matière,
    groupe et début d'abord, puis déplacement unique dans la même journée."""
    pool = list(old)
    result, pending = [], []

    def key(e):
        return (e["subject"], e["group"], e["start"])

    # Plusieurs cours peuvent partager la même clé : Pronote envoie par exemple
    # l'ancien cours annulé et le nouveau quand la salle change. On les apparie
    # alors au plus ressemblant, pour garder le même UID d'une synchro à l'autre.
    def likeness(a, b):
        return sum(a.get(f) == b.get(f) for f in ("room", "teacher", "end", "canceled", "status"))

    for k in dict.fromkeys(key(r) for r in rows):
        news = [r for r in rows if key(r) == k]
        olds = [e for e in pool if key(e) == k]
        pairs = sorted(((likeness(r, e), i, j) for i, r in enumerate(news) for j, e in enumerate(olds)),
                       key=lambda p: (-p[0], p[1], p[2]))
        used_new, used_old = set(), set()
        for _, i, j in pairs:
            if i in used_new or j in used_old:
                continue
            used_new.add(i)
            used_old.add(j)
            pool.remove(olds[j])
            result.append({**news[i], "uid": olds[j]["uid"]})
        pending += [r for i, r in enumerate(news) if i not in used_new]

    def day_key(e):
        return (e["subject"], e["group"], local_date(e["start"]))

    for r in pending:
        matches = [e for e in pool if day_key(e) == day_key(r)]
        peers = [e for e in pending if day_key(e) == day_key(r)]
        if len(matches) == len(peers) == 1:
            pool.remove(matches[0])
            uid = matches[0]["uid"]
        else:
            uid = str(uuid.uuid4())
        result.append({**r, "uid": uid})
    return sorted(result, key=lambda e: (e["start"], e["uid"]))


def removed(e):
    """Cours vraiment supprimé (annulé, professeur absent…) : retiré du calendrier.

    Pronote marque aussi « annulés » des cours remplacés par autre chose, comme
    une sortie pédagogique : ceux-là restent, avec leur étiquette.
    """
    status = e.get("status", "").lower()
    return e["canceled"] and (not status or "annul" in status or "absent" in status)


def active(rows):
    """Cours affichés dans le calendrier."""
    return [e for e in rows if not removed(e)]


def suspicious_empty_week(old, rows, start):
    """Une semaine qui avait des cours et revient entièrement vide est
    probablement une réponse incomplète de Pronote : on bloque."""
    def week(e):
        return (local_date(e["start"]) - start).days // 7
    return bool({week(e) for e in active(old)} - {week(e) for e in rows})


def _hours(e):
    f = lambda iso: dt.datetime.fromisoformat(iso).astimezone(TZ).strftime("%H:%M")
    return f"{f(e['start'])} – {f(e['end'])}"


def changes(old, new, t):
    """Liste des modifications visibles par l'élève entre deux versions.

    Ne compare que les cours à venir (fin après t). Chaque élément :
    {subject, courseAt, kind, before, after}.
    """
    t_utc = t.astimezone(UTC)
    upcoming = lambda e: dt.datetime.fromisoformat(e["end"]) > t_utc
    old_by = {e["uid"]: e for e in old if upcoming(e)}
    new_by = {e["uid"]: e for e in new if upcoming(e)}
    out = []

    def add(e, kind, before, after):
        out.append(dict(subject=e["subject"], courseAt=e["start"], kind=kind, before=before, after=after))

    for uid in sorted(old_by.keys() | new_by.keys()):
        a, b = old_by.get(uid), new_by.get(uid)
        if a == b:
            continue
        if a is None:
            if not removed(b):
                add(b, b["status"] or "Cours ajouté", "—", _hours(b))
            continue
        if b is None:
            if not removed(a):
                add(a, "Cours supprimé", _hours(a), "Supprimé")
            continue
        if removed(b) != removed(a):
            if removed(b):
                add(b, "Cours annulé", _hours(a), b["status"] or "Annulé")
            else:
                add(b, b["status"] or "Cours rétabli", "Annulé", _hours(b))
            continue
        if removed(b):
            continue
        logged = len(out)
        if (a["start"], a["end"]) != (b["start"], b["end"]):
            if local_date(a["start"]) != local_date(b["start"]):
                fmt = lambda e: dt.datetime.fromisoformat(e["start"]).astimezone(TZ).strftime("%d/%m ") + _hours(e)
                add(b, "Changement d'horaire", fmt(a), fmt(b))
            else:
                add(b, "Changement d'horaire", _hours(a), _hours(b))
        if a["room"] != b["room"]:
            add(b, "Changement de salle", a["room"] or "—", b["room"] or "—")
        if a["teacher"] != b["teacher"]:
            add(b, "Changement d'enseignant", a["teacher"] or "—", b["teacher"] or "—")
        # nouvelle étiquette (sortie pédagogique, cours exceptionnel…) sans autre changement noté
        if len(out) == logged and b["status"] and a.get("status", "") != b["status"]:
            add(b, b["status"], a.get("status") or "Cours normal", b["status"])
    return sorted(out, key=lambda c: c["courseAt"])
