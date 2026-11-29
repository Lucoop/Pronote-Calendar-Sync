import unittest
from datetime import datetime,timedelta
from backend.domain import *
class DomainTests(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,11,29,12,tzinfo=PARIS)
        self.event=Event('test@invalid','Mathématiques, A; B\nC',self.now,self.now+timedelta(hours=1))
    def test_window(self):
        self.assertEqual(tuple(map(str,window(self.now))),('2026-11-23','2026-12-07'))
    def test_monday(self):
        self.assertEqual(str(window(self.now+timedelta(days=1))[0]),'2026-11-30')
    def test_schedule(self):
        self.assertEqual(sum(scheduled(datetime(2026,11,23,tzinfo=PARIS)+timedelta(hours=i)) for i in range(168)),89)
    def test_weekend(self):
        self.assertTrue(scheduled(self.now.replace(hour=5)));self.assertFalse(scheduled(self.now.replace(hour=7)))
    def test_outside(self):
        self.assertEqual(visible([self.event],self.now+timedelta(days=15)),[])
    def test_cancel(self):
        from dataclasses import replace
        self.assertEqual(visible([replace(self.event,canceled=True)],self.now),[])
    def test_duplicate(self):
        with self.assertRaises(ValueError): visible([self.event,self.event],self.now)
    def test_ical(self):
        result=ical([self.event],self.now,self.now);self.assertIn('DTSTART:20261129T110000Z',result);self.assertIn('Mathématiques\\, A\\; B\\nC',result);self.assertTrue(result.endswith('END:VCALENDAR\r\n'))
    def test_fold(self):
        for line in fold('é'*100).split('\r\n'):self.assertLessEqual(len(line.encode()),75)
    def test_dst(self):
        t=datetime(2026,3,29,5,tzinfo=PARIS);self.assertTrue(scheduled(t.astimezone(UTC)))
    def test_invalid(self):
        with self.assertRaises(ValueError):Event('bad\nUID','x',self.now,self.now+timedelta(hours=1))
