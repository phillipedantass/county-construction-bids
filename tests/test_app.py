import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent/'backend'))
import app

class T(unittest.TestCase):
    def test_bad_query_rejected_not_crash(self):
        for q in ({'min_value':['abc']},{'limit':['x']},{'closing_before':['99/99/2026']},
                  {'sort':['bogus']},{'max_distance':['-1']}):
            with self.assertRaises(app.BadQuery):
                if 'limit' in q: app._int(q,'limit',0,0,500)
                else: app.filtered(q)
    def test_max_value_and_closing_after(self):
        all_jobs = app.filtered({})
        capped = app.filtered({'max_value':['100000']})
        self.assertLessEqual(len(capped), len(all_jobs))
        self.assertTrue(all((j['value_max'] or 0) <= 100000 for j in capped))
        after = app.filtered({'closing_after':['2027-01-01']})
        self.assertTrue(all(j['closing_date'] >= '2027-01-01' for j in after))
    def test_pagination_bounds(self):
        self.assertEqual(app._int({'limit':['500']},'limit',0,0,500),500)
        with self.assertRaises(app.BadQuery): app._int({'limit':['501']},'limit',0,0,500)
if __name__ == '__main__': unittest.main()
