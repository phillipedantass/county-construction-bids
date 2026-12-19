import sys, unittest
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'backend'))
from prospects import clean_rows

NOW = datetime(2026, 12, 19, tzinfo=timezone.utc)
FB = {'name': 'Ana', 'trade': 'Roofing', 'area': 'Bloomington, MN (in post)',
      'date': '12/18/2026', 'detail': 'Homeowner needs a roofer.',
      'budget': 'Not published', 'source': 'Facebook',
      'url': 'https://facebook.com/groups/1/permalink/2/'}


class ProspectsTest(unittest.TestCase):
    def test_keeps_real_homeowner_post(self):
        kept, dropped = clean_rows([FB], 'facebook', now=NOW)
        self.assertEqual(len(kept), 1); self.assertEqual(dropped, [])

    def test_drops_cleaning_duplicate_stale_and_bad_host(self):
        rows = [FB, dict(FB),
                dict(FB, name='Clean', trade='House cleaning',
                     detail='Looking for a house cleaner.',
                     url='https://facebook.com/groups/1/permalink/3/'),
                dict(FB, name='Old', date='09/01/2026',
                     url='https://facebook.com/groups/1/permalink/4/'),
                dict(FB, name='Spam', url='https://example.com/x')]
        kept, dropped = clean_rows(rows, 'facebook', now=NOW)
        self.assertEqual([r['name'] for r in kept], ['Ana'])
        self.assertEqual(len(dropped), 4)

    def test_nextdoor_host_only(self):
        kept, dropped = clean_rows([FB], 'nextdoor', now=NOW)
        self.assertEqual(kept, []); self.assertEqual(len(dropped), 1)


if __name__ == '__main__':
    unittest.main()
