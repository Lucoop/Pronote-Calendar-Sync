import unittest, threading, json
from datetime import datetime
from urllib.request import urlopen
from http.server import ThreadingHTTPServer
from backend.demo import Handler, statistics
from backend.domain import PARIS

class DashboardTests(unittest.TestCase):
    def test_stats_only(self):
        data=statistics(datetime(2026,11,29,12,tzinfo=PARIS))
        self.assertEqual(data['event_count'],30)
        self.assertEqual(data['window_end_inclusive'],'2026-12-06')
        self.assertNotIn('events',data)
        self.assertIsNone(data['last_success_at'])
        self.assertFalse(data['scheduler_active'])
        self.assertEqual(data['next_scheduled_at'],'2026-11-29T23:00:00+00:00')
    def test_http(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        base='http://127.0.0.1:'+str(server.server_port)
        try:
            with urlopen(base+'/api/demo') as r: data=json.load(r)
            self.assertNotIn('events',data)
            with urlopen(base+'/demo.ics') as r: cal=r.read().decode()
            self.assertEqual(cal.count('BEGIN:VEVENT'),data['event_count'])
            with urlopen(base+'/') as r: html=r.read().decode()
            self.assertNotIn('id="events"',html)
        finally:
            server.shutdown();server.server_close();thread.join()
