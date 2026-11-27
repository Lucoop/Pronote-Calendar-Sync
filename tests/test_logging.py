import unittest, tempfile, threading, urllib.request, urllib.error
from pathlib import Path
from src.core import Store, now
from src.server import make_server
class Logging(unittest.TestCase):
    def test_no_secret_in_http_logs(self):
        with tempfile.TemporaryDirectory() as d:
            store=Store(Path(d)/'db'); store.apply([],now())
            server=make_server(store,'secret-token',0,'127.0.0.1')
            t=threading.Thread(target=server.serve_forever);t.start()
            try:
                base=f'http://127.0.0.1:{server.server_port}'
                with self.assertLogs('pronote.http',level='INFO') as logs:
                    with urllib.request.urlopen(base+'/calendar/secret-token/pronote.ics?hidden=secret-value') as r: r.read()
                    with self.assertRaises(urllib.error.HTTPError): urllib.request.urlopen(base+'/secret-value')
                output=' '.join(logs.output)
                self.assertIn('statut=200',output);self.assertIn('statut=404',output)
                self.assertNotIn('secret-token',output);self.assertNotIn('secret-value',output)
            finally: server.shutdown();t.join();server.server_close()
