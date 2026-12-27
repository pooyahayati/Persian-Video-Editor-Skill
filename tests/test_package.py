"""Corruption must be caught before a package is extracted or run."""
from io import BytesIO
import unittest
from zipfile import BadZipFile

from package_check import archive, verify


class ArchiveTests(unittest.TestCase):
    def test_exact_content(self):
        expected = {"skill/SKILL.md":b"skill","skill/scripts/entry.py":b"source"}
        content = archive(expected)
        verify(BytesIO(content),expected)
        self.assertEqual(archive(dict(reversed(list(expected.items())))),content)
        for bad in (content[:-12],archive({}),archive(dict(expected,extra=b"extra")),
                    archive({**expected,"skill/SKILL.md":b"changed"}),
                    archive({**expected,"../outside":b"bad"})):
            with self.assertRaises((ValueError,BadZipFile)):
                verify(BytesIO(bad),expected)
