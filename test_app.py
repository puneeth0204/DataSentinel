import json
import threading
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError
from unittest.mock import patch

import app
import engine
from common import read_csv
engine.HISTORY = ':memory:'


class WebTests(unittest.TestCase):
    def test_csv_guardrails(self):
        for csv in ['', 'a,A\n1,2','a,b\n1','col\n','a,b\n1,2,3']:
            with self.assertRaises(ValueError):
                read_csv(csv)

    def test_endpoint(self):
        with app.ThreadingHTTPServer(('127.0.0.1', 0), app.Handler) as http:
            thread = threading.Thread(target=http.serve_forever, daemon=True)
            thread.start()
            try:
                url = 'http://127.0.0.1:%d' % http.server_port
                with urlopen(url) as r:
                    self.assertIn(engine.TITLE, r.read().decode())
                with urlopen(url+'/demo') as r:
                    sample = r.read()
                def post(data):
                    return urlopen(Request(url+'/run', data, {'Content-Type':'application/json'}))
                with post(sample) as r:
                    self.assertTrue(json.load(r)['rows'])
                with self.assertRaises(HTTPError) as error:
                    post(b'{}')
                self.assertEqual(error.exception.code, 400)
            finally:
                http.shutdown()
                thread.join()

    def test_fallback(self):
        with patch('engine.local_ai', side_effect=OSError):
            self.assertIn('unavailable', engine.run(dict(app.demo(), ai=True))['mode'].lower())


class ScanTests(unittest.TestCase):
    def test_demo(self):
        result = engine.run(app.demo())
        self.assertEqual([v for k,v in result['metrics']], [80,4,4,2])
        self.assertEqual(set(dict(result['chart'])), {'Outlier','Duplicate','Blank','Type mismatch'})
        self.assertIn('Median drift', result['alerts'][1])

    def test_clean(self):
        demo = app.demo()
        demo['csv'] = demo['baseline']
        self.assertEqual(engine.run(demo)['rows'], [])

    def test_missing_column(self):
        self.assertIn('Missing column — amount', engine.run(dict(app.demo(),csv='region\nEast'))['alerts'])

    def test_overlapping_errors(self):
        result = engine.run(dict(csv='a,b\n,\n,',baseline='a,b\n1,2'))
        self.assertEqual(result['metrics'][1][1], 2)
        self.assertEqual(result['metrics'][2][1], 5)

    def test_advice(self):
        with patch('engine.local_ai', return_value={'advice':'Check currency.'}):
            self.assertIn('Check currency.',engine.run(dict(app.demo(),ai=True))['summary'])

    def test_history(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'test.db'
            for _ in range(6):
                result = engine.run(app.demo(),path)
            self.assertEqual([r[0] for r in result['more']], [6,5,4,3,2])
