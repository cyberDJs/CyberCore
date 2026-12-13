"""Offline negative cases for canonical GitHub PR provenance preflight."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys
import unittest
from unittest.mock import patch

MODULE = pathlib.Path(__file__).with_name("remote_pr_provenance.py")
spec = importlib.util.spec_from_file_location("remote_pr_provenance", MODULE)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)

SHA = "b297dfdc05bbd960751fe0e149783faa88218d16"
BASE = "feat/aiming-ci-external-checks-v1"


def sample():
    repo = {"id": 1293457471, "full_name": "cyberDJs/CyberCore"}
    return {
        "number": 192, "state": "open", "merged": False,
        "head": {"sha": SHA, "repo": dict(repo)},
        "base": {"ref": BASE, "repo": dict(repo)},
    }


class DummyResponse:
    status = 200

    def __init__(self, value, url):
        self.raw = value
        self.url = url

    def geturl(self):
        return self.url

    def read(self, length):
        return self.raw[:length]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None


class TestProvenance(unittest.TestCase):
    def verify(self, payload=None):
        return mod.validate_response(payload=sample() if payload is None else payload,
                                     pr_number=192, expected_sha=SHA)

    def test_exact_pr_still_hold(self):
        result = self.verify()
        self.assertEqual(result.head_sha, SHA)
        self.assertEqual(result.verdict, "HOLD")

    def test_wrong_sha(self):
        x = sample()
        x["head"]["sha"] = "a"*40
        with self.assertRaisesRegex(mod.ProvenanceHold, "sha_or_base_changed"):
            self.verify(x)

    def test_changed_base(self):
        x = sample()
        x["base"]["ref"] = "main"
        with self.assertRaisesRegex(mod.ProvenanceHold, "sha_or_base_changed"):
            self.verify(x)

    def test_wrong_source_repository(self):
        x = sample()
        x["head"]["repo"]["id"] = 123
        with self.assertRaisesRegex(mod.ProvenanceHold, "wrong_repository_identity"):
            self.verify(x)

    def test_wrong_base_repository(self):
        x = sample()
        x["base"]["repo"]["full_name"] = "attacker/CyberCore"
        with self.assertRaisesRegex(mod.ProvenanceHold, "wrong_repository_identity"):
            self.verify(x)

    def test_closed_pr(self):
        x = sample()
        x["state"] = "closed"
        with self.assertRaisesRegex(mod.ProvenanceHold, "pr_not_open"):
            self.verify(x)

    def test_missing_head(self):
        x = sample()
        x["head"] = None
        with self.assertRaisesRegex(mod.ProvenanceHold, "missing_head_or_base"):
            self.verify(x)

    def test_boolean_id_fails(self):
        x = sample()
        x["head"]["repo"]["id"] = True
        with self.assertRaisesRegex(mod.ProvenanceHold, "wrong_repository_identity"):
            self.verify(x)

    def test_invalid_expected_sha(self):
        with self.assertRaisesRegex(mod.ProvenanceHold, "invalid_sha"):
            mod.validate_response(payload=sample(), pr_number=192, expected_sha="main")

    def test_no_network_for_invalid_number(self):
        with patch.object(mod.urllib.request, "build_opener") as fake:
            with self.assertRaisesRegex(mod.ProvenanceHold, "invalid_pr_number"):
                mod.fetch_and_verify(pr_number=False, expected_sha=SHA)
            fake.assert_not_called()

    def test_live_response_shape_is_still_hold(self):
        url = "https://api.github.com/repos/cyberDJs/CyberCore/pulls/192"
        raw = json.dumps(sample()).encode()
        with patch.object(mod.urllib.request, "build_opener") as patched:
            patched.return_value.open.return_value = DummyResponse(raw, url)
            result = mod.fetch_and_verify(pr_number=192, expected_sha=SHA)
        self.assertEqual(result.verdict, "HOLD")

    def test_oversized_response(self):
        url = "https://api.github.com/repos/cyberDJs/CyberCore/pulls/192"
        with patch.object(mod.urllib.request, "build_opener") as patched:
            patched.return_value.open.return_value = DummyResponse(b"x" * 70000, url)
            with self.assertRaisesRegex(mod.ProvenanceHold, "oversized_response"):
                mod.fetch_and_verify(pr_number=192, expected_sha=SHA)

    def test_redirected_endpoint_rejected(self):
        url = "https://evil.example/response"
        with patch.object(mod.urllib.request, "build_opener") as patched:
            patched.return_value.open.return_value = DummyResponse(
                json.dumps(sample()).encode(), url)
            with self.assertRaisesRegex(mod.ProvenanceHold, "unexpected_remote_response"):
                mod.fetch_and_verify(pr_number=192, expected_sha=SHA)


if __name__ == "__main__":
    unittest.main()
