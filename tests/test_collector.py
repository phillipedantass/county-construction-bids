import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent/'backend'))
import collector
from collector import adapt_met_council, adapt_quest_detail, merge, identity, make_job

MET = """<table><tr><th>Division</th><th>Number</th><th>Title</th><th>Issue</th><th>Due</th><th>Type</th></tr>
<tr><td>Transit</td><td>26P300</td><td>Blue Line Station Renovation Construction</td><td>11/17/2026</td><td>12/22/2026</td><td>IFB</td></tr></table>"""
QUEST = """<html><body><h1>Fuel Tank Replacement</h1><p>Quest Number: 10455324</p>
<table><tr><td>City:</td><td>Shakopee</td></tr><tr><td>County:</td><td>Scott</td></tr>
<tr><td>State/Province:</td><td>MN</td></tr><tr><td>Closing Date:</td><td>Fri, 12/18/2026 02:00 PM CST</td></tr>
<tr><td>Est. Value:</td><td>$ 397,440.00</td></tr>
<tr><td>Project Category Code:</td><td>Excavation, Electrical</td></tr>
<tr><td>Owner Name:</td><td>Dept of Administration</td></tr></table></body></html>"""

class T(unittest.TestCase):
    def test_met_council(self):
        j = adapt_met_council(MET, "https://example.org")[0]
        self.assertEqual(j['closing_date'], '2026-12-22'); self.assertEqual(j['closing'], '22/12/2026')
    def test_quest_detail(self):
        j = adapt_quest_detail(QUEST, "https://qcpi.questcdn.com/cdn/posting/10455324/")
        self.assertEqual(j['city'], 'Shakopee'); self.assertEqual(j['value_max'], 397440)
        self.assertEqual(identity(j), 'quest:10455324')
    def test_merge_dedupe_update(self):
        old = [dict(make_job('Shakopee', 'Fuel Tank Replacement (QuestCDN 10455324)',
                             'https://qcpi.questcdn.com/cdn/posting/10455324/', closing='12/18/2026'), id=7)]
        inc = [adapt_quest_detail(QUEST, "https://qcpi.questcdn.com/cdn/posting/10455324/"),
               make_job('Minneapolis', 'Novo Projeto Real', 'https://example.org', closing='01/05/2027')]
        merged, stats = merge(old, inc)
        self.assertEqual(len(merged), 2); self.assertEqual(stats['new'], 1)
        self.assertEqual(merged[0]['id'], 7); self.assertEqual(merged[0]['value_max'], 397440)
if __name__ == '__main__': unittest.main()


import json, os, tempfile, urllib.error
from pathlib import Path as _P
from collector import fetch, atomic_write_json, us_date
import collector as collector_mod
import coords as coords_mod

class _Resp:
    def __init__(self, body=b'<html>ok</html>'): self._b=body
    def read(self, n=-1): return self._b[:n] if n and n>0 else self._b
    def __enter__(self): return self
    def __exit__(self,*a): return False

class Edge(unittest.TestCase):
    def test_us_date_fake(self):
        self.assertEqual(us_date('13/40/2026'),(None,None))
    def test_fetch_retry_backoff_then_ok(self):
        calls={'n':0}; sleeps=[]
        def opener(req, timeout=None):
            if 'robots' in req.full_url: return _Resp(b'User-agent: *\nDisallow: /private\n')
            calls['n']+=1
            if calls['n']<3: raise urllib.error.URLError('transient')
            return _Resp()
        self.assertIn('ok', fetch('https://example.org/bids', opener=opener, sleep=sleeps.append))
        self.assertEqual(calls['n'],3); self.assertEqual(len(sleeps),2)
        self.assertGreater(sleeps[1], sleeps[0]-0.6)  # exponential-ish (+jitter)
    def test_fetch_4xx_final_and_robots(self):
        collector_mod._robots_cache.clear()
        def opener404(req, timeout=None):
            if 'robots' in req.full_url: return _Resp(b'')
            raise urllib.error.HTTPError(req.full_url,404,'nf',{},None)
        with self.assertRaises(urllib.error.HTTPError):
            fetch('https://example.org/x', opener=opener404, sleep=lambda s: None)
        collector_mod._robots_cache.clear()
        def opener_robots(req, timeout=None):
            return _Resp(b'User-agent: *\nDisallow: /private\n')
        with self.assertRaises(PermissionError):
            fetch('https://example.org/private/x', opener=opener_robots, sleep=lambda s: None)
    def test_fetch_size_cap(self):
        def opener(req, timeout=None):
            return _Resp(b'') if 'robots' in req.full_url else _Resp(b'x'*100)
        with self.assertRaises(ValueError):
            fetch('https://example.org/big', opener=opener, max_bytes=10, retries=1, sleep=lambda s: None)
    def test_atomic_json_and_coords_cache(self):
        with tempfile.TemporaryDirectory() as d:
            target=_P(d)/'jobs.json'; atomic_write_json(target,[{'a':1}])
            self.assertEqual(json.loads(target.read_text()),[{'a':1}])
            self.assertEqual(list(_P(d).glob('*.tmp')),[])
            old_path, old_mem = coords_mod.CACHE_PATH, coords_mod._mem_cache
            try:
                coords_mod.CACHE_PATH=_P(d)/'coords.json'; coords_mod._mem_cache=None
                self.assertIsNone(coords_mod.remember('Nowhere',0.0,0.0))
                self.assertEqual(coords_mod.remember('Cidade Teste',44.9,-93.2),(44.9,-93.2))
                coords_mod._mem_cache=None  # reload from disk
                self.assertEqual(coords_mod.resolve('Cidade Teste'),(44.9,-93.2))
                self.assertIsNone(coords_mod.resolve('Desconhecida'))
            finally:
                coords_mod.CACHE_PATH, coords_mod._mem_cache = old_path, old_mem
    def test_merge_preserves_coords(self):
        old=[dict(make_job('Shakopee','Fuel Tank','https://example.org',closing='12/18/2026'),id=3)]
        inc=[dict(make_job('Shakopee','Fuel Tank','https://example.org',closing='12/18/2026',walkthrough='12/17/2026'),lat=None,lng=None,distance_mi=None)]
        merged,_=merge(old,inc)
        self.assertIsNotNone(merged[0]['lat']); self.assertEqual(merged[0]['walkthrough'],'12/17/2026')


class CleaningTrades(unittest.TestCase):
    def test_light_duty_cleaner_every_city(self):
        for title in ("Janitorial Services - City Hall",
                      "Light Duty Cleaner - Library",
                      "Custodial and Housekeeping Services"):
            trades = collector.infer_trades(title)
            self.assertIn("cleaning", trades)
            self.assertIn("light-duty-cleaner", trades)

    def test_sewer_cleaning_is_not_building_cleaning(self):
        trades = collector.infer_trades("Sanitary Sewer Cleaning & Televising")
        self.assertNotIn("light-duty-cleaner", trades)
