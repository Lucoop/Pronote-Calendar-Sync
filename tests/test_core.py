import datetime as dt, tempfile, unittest, threading, urllib.request, urllib.error, json
from pathlib import Path
from unittest.mock import patch, MagicMock
from src.core import Store, TZ, window, scheduled, importance
from src.calendar import ical
from src.server import make_server
from src.notify import publish
T=dt.datetime(2026,11,23,5,tzinfo=TZ)
def lesson(day=23,hour=9,**kw):
    return dict(subject='Mathématiques',start=dt.datetime(2026,11,day,hour,tzinfo=TZ).isoformat(),end=dt.datetime(2026,11,day,hour+1,tzinfo=TZ).isoformat(),room='B204',**kw)
class Core(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory();self.store=Store(Path(self.tmp.name)/'db')
    def tearDown(self): self.tmp.cleanup()
    def test_schedule(self):
        self.assertEqual(sum(scheduled(T+dt.timedelta(hours=h)) for h in range(168)),89)
        self.assertTrue(scheduled(T));self.assertFalse(scheduled(T.replace(hour=4)))
        self.assertTrue(scheduled(T+dt.timedelta(days=5,hours=5)))
    def test_window(self): self.assertEqual(tuple(map(str,window(T+dt.timedelta(days=6)))),('2026-11-23','2026-12-07'))
    def test_duplicate(self):
        a=self.store.apply([lesson(),lesson()],T);b=self.store.apply([lesson()],T+dt.timedelta(hours=2));self.assertEqual(a['version'],b['version']);self.assertEqual(len(b['events']),1)
    def test_move(self):
        a=self.store.apply([lesson()],T);b=self.store.apply([lesson(hour=10)],T+dt.timedelta(hours=2));self.assertEqual(a['events'][0]['uid'],b['events'][0]['uid']);self.assertEqual(self.store.pending()[0][1],4)
    def test_room(self):
        self.store.apply([lesson()],T);e=lesson();e['room']='A1';self.store.apply([e],T+dt.timedelta(hours=2));self.assertEqual(self.store.pending()[0][1],3)
    def test_cancel(self):
        self.store.apply([lesson()],T);b=self.store.apply([lesson(canceled=True)],T+dt.timedelta(hours=2));self.assertNotIn(b'BEGIN:VEVENT',ical(b));self.assertEqual(self.store.pending()[0][1],4)
    def test_future_silent(self):
        self.store.apply([lesson(day=27)],T);self.store.apply([lesson(day=27,hour=10)],T+dt.timedelta(hours=2));self.assertEqual(self.store.pending(),[])
    def test_teacher_silent(self):
        self.store.apply([lesson()],T);self.store.apply([lesson(teacher='X')],T+dt.timedelta(hours=2));self.assertEqual(self.store.pending(),[])
    def test_baseline(self):
        a=self.store.apply([lesson()],T);b=self.store.apply([lesson(hour=10)],T+dt.timedelta(hours=2));self.assertEqual(b['baseline']['version'],a['version']);c=self.store.apply([lesson(hour=10)],T+dt.timedelta(days=1));self.assertEqual(c['baseline']['version'],c['version'])
    def test_failure(self):
        a=self.store.apply([lesson()],T);self.store.fail('auth');self.store.fail('auth');self.assertEqual(self.store.get()['version'],a['version']);self.assertEqual(len(self.store.pending()),1)
    def test_empty(self):
        a=self.store.apply([lesson()],T)
        with self.assertRaises(ValueError): self.store.apply([],T)
        self.assertEqual(self.store.get()['version'],a['version']);self.assertEqual(self.store.apply([],T,True)['events'],[])
    def test_rollover(self):
        self.store.apply([lesson()],T);b=self.store.apply([],T+dt.timedelta(days=7));self.assertEqual(b['events'],[])
    def test_outbox_persistence(self):
        self.store.apply([lesson()],T);self.store.apply([lesson(hour=10)],T);s=Store(self.store.path);id=s.pending()[0][0];s.ack(id);self.assertEqual(s.pending(),[])
    def test_ical(self):
        e=lesson();e['subject']='é'*100+';\nhello';b=ical(self.store.apply([e],T));self.assertTrue(all(len(x)<=75 for x in b.split(b'\r\n')));self.assertIn(b'\\;\\nhello',b);self.assertIn(b'DTSTART:20261123T080000Z',b)
    def test_http(self):
        self.store.apply([lesson()],T);server=make_server(self.store,'secret',0,'127.0.0.1');thread=threading.Thread(target=server.serve_forever);thread.start();base=f'http://127.0.0.1:{server.server_port}'
        try:
            with self.assertRaises(urllib.error.HTTPError) as err: urllib.request.urlopen(base+'/api/snapshot')
            self.assertEqual(err.exception.code,404)
            with urllib.request.urlopen(urllib.request.Request(base+'/api/snapshot',headers={'Authorization':'Bearer secret'})) as r: self.assertEqual(json.load(r)['schema'],1)
            url=base+'/calendar/secret/pronote.ics'
            with urllib.request.urlopen(url) as r: tag=r.headers['ETag'];self.assertIn(b'BEGIN:VEVENT',r.read())
            with self.assertRaises(urllib.error.HTTPError) as err: urllib.request.urlopen(urllib.request.Request(url,headers={'If-None-Match':tag}))
            self.assertEqual(err.exception.code,304)
        finally: server.shutdown();thread.join();server.server_close()
    @patch('src.notify.urllib.request.urlopen')
    def test_notification(self,urlopen):
        urlopen.return_value.__enter__.return_value.status=200;publish('a'*64,4,'change');req=urlopen.call_args.args[0];self.assertEqual(req.get_header('Priority'),'4');self.assertNotIn('Math',req.data.decode());self.assertEqual(req.get_header('Cache'),'no')
if __name__=='__main__': unittest.main()
