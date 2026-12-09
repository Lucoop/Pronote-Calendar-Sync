import datetime as dt
import unittest

from syncp.engine import TZ, changes, normalize, reconcile, scheduled, suspicious_empty_week, window
from syncp.ical import ical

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
        self.assertEqual(tuple(map(str, window(T + dt.timedelta(days=6)))), ("2026-11-23", "2026-12-07"))

    def test_outside_window_rejected(self):
        with self.assertRaises(ValueError):
            normalize([lesson(day=9)], T)  # 9 novembre : hors fenêtre

    def test_duplicates_removed(self):
        self.assertEqual(len(events([lesson(), lesson()])), 1)

    def test_move_keeps_uid(self):
        a = events([lesson()])
        b = events([lesson(hour=10)], a)
        self.assertEqual(a[0]["uid"], b[0]["uid"])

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
        self.assertIn(b"DTSTART:20261123T080000Z", body)
        self.assertNotIn(b"BEGIN:VEVENT", ical(dict(events=events([lesson(canceled=True)]), updated_at=T.isoformat())))


if __name__ == "__main__":
    unittest.main()
