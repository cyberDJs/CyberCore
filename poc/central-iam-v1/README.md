# CyberCore IAM v1 — isolated synthetic proof of concept

**Scope:** Test-only Python policy model, in-memory throwaway SSH user certificates and optional SOPS/age integration. Does not install a server, change SSH trust, grant access, or read any production secret.

## Run locally
From this directory with Python >= 3.11:

```bash
python -m pip install 'cryptography>=46,<47'
python -m unittest discover -p 'test_*.py' -v
```

The Python cryptography tests verify synthetically signed OpenSSH certificates (principal, valid period, wrong CA) but **do not** exercise a real sshd, user login, host authentication, MFA or system recovery. The policy's `ingress_verified` Boolean is explicitly a synthetic fixture; it is not an authentication mechanism. Never deploy this demo as an authorization engine.

SOPS/age integration test runs only if both `sops` and `age-keygen` binaries are installed. Otherwise unittest marks the test SKIPPED and SOPS integration is NOT VERIFIED. All generated test keys are ephemeral, placed in temporary directories, and never committed.

## Status and gates
Local reference implementation was run with 20 passing tests and one skipped SOPS test. This GitHub-published version must be run independently against its exact branch HEAD before claiming PASS for the published code. No CI/CodeQL PASS, production IAM, SSH CA setup, key distribution or human independent review has been claimed.

Read `docs/architecture/central-iam-v1/` for architecture, risk assessment, recovery and release gates.

## Security
No real credentials, private keys, ciphertext files or signed certificates belong in Git. Synthetic runtime-generated private material is never exported as an artifact.
