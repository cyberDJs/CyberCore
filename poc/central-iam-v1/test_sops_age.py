"""Synthetic-only SOPS/age round-trip. Skip explicitly if binaries unavailable."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

@unittest.skipUnless(shutil.which("sops") and shutil.which("age-keygen"),
    "SOPS/age not installed: integration NOT VERIFIED")
class SopsAgeTests(unittest.TestCase):
    def test_synthetic_round_trip(self):
        with tempfile.TemporaryDirectory(prefix="iam-synthetic-") as dirname:
            root = Path(dirname)
            key = root / "synthetic-age-identity"
            subprocess.run(["age-keygen", "-o", str(key)], check=True,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            recipient = subprocess.check_output(["age-keygen", "-y", str(key)], text=True).strip()
            plaintext = json.dumps({"synthetic": "NOT_A_REAL_SECRET"})
            enc = subprocess.run(["sops", "encrypt", "--age", recipient, "--input-type", "json",
                "--output-type", "json", "/dev/stdin"], input=plaintext,
                text=True, capture_output=True, check=True).stdout
            self.assertNotIn("NOT_A_REAL_SECRET", enc)
            filename = root / "ciphertext.json"
            filename.write_text(enc)
            decoded = subprocess.run(["sops", "decrypt", str(filename)], check=True,
                capture_output=True, text=True, env={**os.environ, "SOPS_AGE_KEY_FILE": str(key)}).stdout
            self.assertEqual(json.loads(decoded), json.loads(plaintext))
