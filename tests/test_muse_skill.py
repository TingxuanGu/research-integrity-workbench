"""Discover the standalone skill checks without making the inventory depend on Muse."""
from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "journal-manuscript-integrity-muse-test-v3" / "scripts"


@unittest.skipUnless(find_spec("docx") and find_spec("pdfplumber"),
                     "Optional Muse dependencies missing. See the skill setup guide.")
class MuseTests(unittest.TestCase):
    def test_skill(self):
        for name in ("doctor", "selftest", "v2_test", "private_test", "integration_test"):
            with self.subTest(name=name):
                subprocess.run([sys.executable, "-IB", SCRIPTS / f"muse_{name}.py"], check=True)
