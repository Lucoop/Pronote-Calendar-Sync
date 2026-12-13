import datetime as dt
import unittest

from cloche.engine import TZ, changes, normalize, reconcile, scheduled, suspicious_empty_week, window
from cloche.ical import clean_prefs, ical, soften

T = dt.datetime(2026, 11, 23, 5, tzinfo=TZ)  # lundi


def lesson(day=23, hour=9, **kw):
    start = dt.datetime(2026, 11, day, hour, tzinfo=TZ)
    return dict(subject="Mathématiques", start=start.isoformat(),
                end=(start + dt.timedelta(hours=1)).isoformat(), room="B204", **kw)


def events(rows, old=(), t=T):
    return reconcile(list(old), normalize(rows, t))


class Engine(unittest.TestCase):
    def test_schedule_89_per_week(self):
        self.assertEqual(sum(scheduled(T + dt.timedelta(hours=h)) for h in range(168)), 89)
        self.assertFalse(scheduled(T.replace(hour=4)))

    def test_window(self):
        # novembre 2026 : du lundi 26 octobre (semaine du 1er) au lundi 7 décembre
        self.assertEqual(tuple(map(str, window(T + dt.timedelta(days=6)))), ("2026-10-26", "2026-12-07"))
        # 13 décembre : décembre entier, semaine du 31 comprise
        self.assertEqual(tuple(map(str, window(dt.datetime(2026, 12, 13, tzinfo=TZ)))), ("2026-11-30", "2027-01-04"))
        # 28 février 2027 (dimanche) : la semaine suivante est gardée, même en mars
        self.assertEqual(tuple(map(str, window(dt.datetime(2027, 2, 28, tzinfo=TZ)))), ("2027-02-01", "2027-03-08"))

    def test_outside_window_rejected(self):
        with self.assertRaises(ValueError):
            normalize([dict(lesson(), start="2026-12-08T09:00:00+01:00", end="2026-12-08T10:00:00+01:00")], T)  # hors fenêtre

    def test_duplicates_removed(self):
        self.assertEqual(len(events([lesson(), lesson()])), 1)

    def test_move_keeps_uid(self):
        a = events([lesson()])
        b = events([lesson(hour=10)], a)
        self.assertEqual(a[0]["uid"], b[0]["uid"])

    def test_room_change_pair_stable(self):
        # Pronote envoie l'ancien cours annulé et le nouveau à la même heure
        old_room = {**lesson(canceled=True, status="Cours annulé"), "room": "H103"}
        new_room = {**lesson(status="Changement de salle"), "room": "H07"}
        a = events([old_room, new_room])
        for rows in ([old_room, new_room], [new_room, old_room]):
            b = events(rows, a)
            self.assertEqual({e["room"]: e["uid"] for e in a}, {e["room"]: e["uid"] for e in b})
            self.assertEqual(changes(a, b, T), [])

    def test_changes_room_time_cancel(self):
        a = events([lesson(), lesson(day=24, hour=8, teacher="X")])
        room = dict(lesson(), room="A112")
        b = events([room, lesson(day=24, hour=10, teacher="Y")], a)
        kinds = [c["kind"] for c in changes(a, b, T)]
        self.assertEqual(kinds, ["Changement de salle", "Changement d'horaire", "Changement d'enseignant"])
        c = events([lesson(canceled=True), lesson(day=24, hour=10, teacher="Y")], b)
        cancel = changes(b, c, T)
        self.assertEqual(cancel[0]["kind"], "Cours annulé")
        self.assertEqual(cancel[0]["after"], "Annulé")
        self.assertEqual(cancel[0]["before"], "09:00 – 10:00")

    def test_past_course_changes_ignored(self):
        a = events([lesson()])
        b = events([dict(lesson(), room="A112")], a)
        self.assertEqual(changes(a, b, T.replace(hour=12)), [])

    def test_added_and_removed(self):
        a = events([lesson()])
        b = events([lesson(day=25)], [])
        kinds = sorted(c["kind"] for c in changes(a, b, T))
        self.assertEqual(kinds, ["Cours ajouté", "Cours supprimé"])

    def test_empty_week_suspicious(self):
        a = events([lesson(), lesson(day=30)])
        start, _ = window(T)
        self.assertTrue(suspicious_empty_week(a, normalize([lesson()], T), start))
        self.assertFalse(suspicious_empty_week(a, normalize([lesson(), lesson(day=30)], T), start))

    def test_ical(self):
        e = dict(lesson(), subject="é" * 100 + ";\nhello")
        body = ical(dict(events=events([e]), updated_at=T.isoformat()))
        self.assertTrue(all(len(x) <= 75 for x in body.split(b"\r\n")))
        self.assertIn(b"\\;\\nhello", body)
        self.assertIn(b"DTSTART;TZID=Europe/Paris:20261123T090000", body)
        self.assertIn(b"TZID:Europe/Paris", body)
        # heure d'été : 1er juin à 9 h à Paris = 7 h UTC, toujours écrit 9 h
        summer = dt.datetime(2026, 6, 1, 7, tzinfo=dt.timezone.utc).isoformat()
        from cloche.ical import local
        self.assertEqual(local(summer), "20260601T090000")
        self.assertNotIn(b"BEGIN:VEVENT", ical(dict(events=events([lesson(canceled=True)]), updated_at=T.isoformat())))

    def test_special_lessons_kept_with_label(self):
        """Une sortie pédagogique est « annulée » dans Pronote mais reste dans le calendrier."""
        rows = [lesson(canceled=True, status="Sortie pédagogique"),
                lesson(day=24, status="Cours exceptionnel"),
                lesson(day=25, canceled=True, status="Prof. absent"),
                lesson(day=26, canceled=True, status="Cours annulé")]
        body = ical(dict(events=events(rows), updated_at=T.isoformat())).decode()
        self.assertIn("SUMMARY:Mathématiques (Sortie pédagogique)", body)
        self.assertIn("SUMMARY:Mathématiques (Cours exceptionnel)", body)
        self.assertEqual(body.count("BEGIN:VEVENT"), 2)

    def test_outing_logged_with_its_label(self):
        a = events([lesson()])
        b = events([lesson(canceled=True, status="Sortie pédagogique")], a)
        c = changes(a, b, T)
        self.assertEqual([(x["kind"], x["after"]) for x in c], [("Sortie pédagogique", "Sortie pédagogique")])
        # ancien enregistrement : cours annulé sans étiquette, puis l'étiquette arrive
        old = events([lesson(canceled=True)])
        self.assertEqual(changes(old, events([lesson(canceled=True, status="Sortie pédagogique")], old), T)[0]["kind"],
                         "Sortie pédagogique")
        # la salle change : une seule ligne, pas de doublon avec l'étiquette
        d = events([dict(lesson(), room="A112", status="Changement de salle")], a)
        self.assertEqual([x["kind"] for x in changes(a, d, T)], ["Changement de salle"])

    def test_display_prefs(self):
        rows = [dict(lesson(hour=8), subject="HISTOIRE-GEOGRAPHIE"),
                dict(lesson(hour=10), subject="ANGLAIS LV1", canceled=True, status="Prof. absent"),
                lesson(hour=11, status="Cours exceptionnel"),
                lesson(day=24, hour=9, canceled=True, status="Cours annulé"),
                lesson(day=24, hour=13)]
        state = dict(events=events(rows), updated_at=T.isoformat())
        body = lambda **p: ical(state, prefs=p).decode()

        # par défaut : comme avant (cours annulés retirés, étiquettes, majuscules, sans alerte)
        default = body()
        self.assertEqual(default.count("BEGIN:VEVENT"), 3)
        self.assertNotIn("VALARM", default)
        self.assertIn("SUMMARY:HISTOIRE-GEOGRAPHIE\r\n", default)

        kept = body(canceled=True, labels=False, upper=False, room=True)
        self.assertEqual(kept.count("BEGIN:VEVENT"), 5)
        self.assertIn("SUMMARY:Anglais LV1 (Prof. absent) · B204", kept)   # annulé : toujours signalé
        self.assertIn("SUMMARY:Mathématiques · B204", kept)                 # étiquette spéciale masquée
        self.assertIn("SUMMARY:Histoire-geographie · B204", kept)

        # alertes : premier vrai cours de chaque jour (pas le cours annulé de 9 h le 24)
        alarms = body(canceled=True, firstAlarm=60, alarm=5)
        self.assertEqual(alarms.count("TRIGGER:-PT60M"), 2)
        self.assertEqual(alarms.count("TRIGGER:-PT5M"), 3)                 # pas sur les cours annulés
        self.assertIn("DESCRIPTION:Premier cours : HISTOIRE-GEOGRAPHIE", alarms)
        same = body(firstAlarm=15, alarm=15)
        self.assertEqual(same.count("TRIGGER:-PT15M"), 3)                  # une seule alerte quand elles coïncident

    def test_prefs_validated(self):
        self.assertEqual(clean_prefs({"alarm": 7, "firstAlarm": "60", "labels": "non", "room": True, "x": 1}),
                         dict(clean_prefs(None), room=True))
        self.assertEqual(clean_prefs({"alarm": 30, "firstAlarm": 120})["firstAlarm"], 120)
        self.assertEqual(clean_prefs({"alarm": True})["alarm"], 0)
        self.assertEqual(soften("ENS. MORAL & CIVIQUE"), "Ens. moral & civique")
        self.assertEqual(soften("EPS"), "EPS")


if __name__ == "__main__":
    unittest.main()
