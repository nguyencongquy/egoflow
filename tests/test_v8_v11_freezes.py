import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.check_v8_v11 import matches_freeze


class FreezeTests(unittest.TestCase):
    def test_only_checkout_line_endings_can_differ(self):
        digest = hashlib.sha256(b"1\n2\n").hexdigest()
        with TemporaryDirectory() as folder:
            for ext in (".py", ".json", ".csv", ".npz"):
                with self.subTest(ext=ext):
                    path = Path(folder) / ("example" + ext)
                    path.write_bytes(b"1\n2\n")
                    self.assertTrue(matches_freeze(path, digest))
                    path.write_bytes(b"1\r\n2\r\n")
                    self.assertEqual(matches_freeze(path, digest), ext in (".py", ".json"))
                    path.write_bytes(b"1\r\n3\r\n")
                    self.assertFalse(matches_freeze(path, digest))
