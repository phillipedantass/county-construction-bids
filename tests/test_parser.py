import sys, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.parent/'backend'))
from parser import parse_txt, parse_value, parse_date
TXT=Path(__file__).parent.parent/'data'/'jobs.txt'
if not TXT.is_file(): TXT=Path(__file__).parent.parent.parent/'jobs.txt'
class T(unittest.TestCase):
 def test_210(self): self.assertEqual(len(parse_txt(TXT)),210)
 def test_fields(self):
  j=parse_txt(TXT)[0]; self.assertTrue(j['city'] and j['title'] and j['closing_date'] and j['trades'] and j['source'])
 def test_value_date(self):
  self.assertEqual(parse_date('17/12/2026'),'2026-12-17'); self.assertEqual(parse_value('US$ 397.440')[0],397440)
if __name__=='__main__': unittest.main()


from parser import parse_text, normalize_job, validate_jobs, deterministic_uid, valid_coord
class Edge(unittest.TestCase):
 def test_fake_dates_rejected(self):
  self.assertIsNone(parse_date('99/99/2026')); self.assertIsNone(parse_date('2026-02-30'))
  self.assertEqual(parse_date('2026-12-17'),'2026-12-17')
 def test_malformed_value(self):
  self.assertEqual(parse_value('US$ ..'),(None,None)); self.assertEqual(parse_value('não publicado'),(None,None))
  self.assertEqual(parse_value('US$ 1.5M')[0],1500000)
 def test_missing_fields_and_dedupe(self):
  txt="1. Plymouth | Roof\nTrades: roofing, Roofing,  sheet metal\n1. Plymouth | Roof\n"
  jobs=parse_text(txt); self.assertEqual(len(jobs),1)
  self.assertIsNone(jobs[0]['closing']); self.assertEqual(jobs[0]['trades'],['roofing','sheet metal'])
 def test_uid_deterministic_sha256(self):
  j={'title':' Roof  Job ','location':'Plymouth','city':'Plymouth','source':'https://EXAMPLE.org/x'}
  self.assertEqual(len(deterministic_uid(j)),64)
  self.assertEqual(deterministic_uid(j),deterministic_uid(dict(j,title='roof job')))
 def test_schema_coords_source(self):
  j=normalize_job({'id':'x','title':'A','city':'Nowhere','lat':0.0,'lng':0.0,'source':'javascript:alert(1)','trades':'a,A,b'})
  self.assertIsNone(j['id']); self.assertIsNone(j['lat']); self.assertIsNone(j['source'])
  self.assertEqual(j['trades'],['a','b'])
  self.assertIsNone(valid_coord(91,0)); self.assertIsNone(valid_coord('x',0))
  self.assertEqual(valid_coord(44.9,-93.2),(44.9,-93.2))
 def test_validate_dedupes(self):
  base={'title':'A','location':'Plymouth','city':'Plymouth','source':'https://example.org'}
  self.assertEqual(len(validate_jobs([base,dict(base)])),1)
