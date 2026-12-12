"""Cryptographic SSH certificate tests with freshly generated in-memory test keys."""
import unittest
from datetime import datetime, timedelta, timezone
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import SSHCertificateBuilder, SSHCertificateType

NOW = datetime(2026, 12, 12, 18, 0, tzinfo=timezone.utc)

def make_cert(principal="johnny-test"):
    ca = Ed25519PrivateKey.generate()
    subject = Ed25519PrivateKey.generate()
    cert = (SSHCertificateBuilder().public_key(subject.public_key())
            .type(SSHCertificateType.USER).valid_principals([principal.encode()])
            .valid_after(int(NOW.timestamp()))
            .valid_before(int((NOW + timedelta(minutes=15)).timestamp()))
            .serial(1).key_id(b"test-only").sign(ca))
    return cert, ca.public_key()

def check(cert, trusted_ca, principal, now):
    if cert.signature_key() != trusted_ca:
        return False
    try:
        cert.verify_cert_signature()
    except Exception:
        return False
    return (cert.type == SSHCertificateType.USER
            and principal.encode() in cert.valid_principals
            and cert.valid_after <= int(now.timestamp()) < cert.valid_before)

class CertTests(unittest.TestCase):
    def test_valid_johnny(self):
        cert, ca = make_cert()
        self.assertTrue(check(cert, ca, "johnny-test", NOW))
    def test_valid_eimy(self):
        cert, ca = make_cert("eimy-test")
        self.assertTrue(check(cert, ca, "eimy-test", NOW))
    def test_wrong_principal(self):
        cert, ca = make_cert()
        self.assertFalse(check(cert, ca, "eimy-test", NOW))
    def test_expired(self):
        cert, ca = make_cert()
        self.assertFalse(check(cert, ca, "johnny-test", NOW + timedelta(minutes=16)))
    def test_not_yet_valid(self):
        cert, ca = make_cert()
        self.assertFalse(check(cert, ca, "johnny-test", NOW - timedelta(seconds=1)))
    def test_wrong_ca(self):
        cert, _ = make_cert()
        self.assertFalse(check(cert, Ed25519PrivateKey.generate().public_key(), "johnny-test", NOW))

if __name__ == "__main__":
    unittest.main()
