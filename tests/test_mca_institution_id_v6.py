"""The V6 MCA institution identifier is an opaque, path-safe string."""

import runpy
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/mca-institution-id-v6.py'


class InstitutionIdV6Tests(unittest.TestCase):
    def test_preserves_observed_short_numeric_and_existing_identifiers(self):
        module = runpy.run_path(str(SCRIPT))
        valid = module['is_supported_id']
        for identifier in ('7121', '13651', '0071', 'ID00001',
                           'A' * 64, 'a_b-cde'):
            with self.subTest(identifier=identifier):
                self.assertTrue(valid(identifier))

    def test_rejects_non_strings_unsupported_lengths_and_unsafe_characters(self):
        module = runpy.run_path(str(SCRIPT))
        valid = module['is_supported_id']
        for identifier in (7121, None, '', '123', '123456', 'A' * 65,
                           '１２３４', '١٢٣٤', '7121 ', ' 7121',
                           '../7121', '7121/evil', '7121' + chr(92) + 'evil',
                           'a.b.cde'):
            with self.subTest(identifier=identifier):
                self.assertFalse(valid(identifier))


if __name__ == '__main__':
    unittest.main()
