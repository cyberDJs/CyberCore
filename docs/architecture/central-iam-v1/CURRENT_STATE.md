# Central IAM v1 — read-only current-state inventory (2026-12-12)

Evidence: authorized read-only SSH query to `tasks.cyberdjs.org` executed from `MacBookPro.home`. This is a point-in-time operational observation; it is **not** a production IAM configuration approval.

| Metadata | Observed value |
| --- | --- |
| Host identity | `tasks.cyberdjs.org` |
| OS | AlmaLinux 9.9 |
| SSH daemon | active |
| Docker daemon | active |
| MCP worker | active |
| Effective SSH root policy | `permitrootlogin without-password` |
| SSH public-key authentication | yes |
| SSH password authentication | no |
| Effective SSH `TrustedUserCAKeys` | none |
| Effective SSH `AuthorizedPrincipalsFile` | none |
| Physical memory total | 1707 MiB |
| Memory available at check | 798 MiB |
| Root filesystem | 38 GiB total; 8.4 GiB available; 77% used |

## Observations and boundaries

- No user-certificate trust anchor was configured in the inspected `sshd -T` output. This does not prove that no CA exists elsewhere.
- The observed effective SSH configuration permits root public-key authentication; existing root access must remain intact until an independent replacement and recovery route are proven.
- The SSH command did **not** read `authorized_keys`, any private key, passwords, API tokens, certificate contents, or vault material.
- No production configuration, account, key, permission, service, network or GitHub protection was changed.
- Identity owners, per-device public-key fingerprints, Eimy independent SSH login, MFA, backups, audit retention, GitHub service identity and break-glass recovery remain **UNKNOWN / NOT VERIFIED**.
- RAM/disk values are instantaneous headroom, not committed capacity; no new persistent IAM service should be scheduled on this VPS without a sustained resource baseline and restoration tests.

## Recommended next evidence (metadata only)

1. Identify existing human and machine principals, owners, approved scopes and expiry metadata, excluding secret values.
2. Confirm separate recovery access for Johnny and Eimy independently, without transmitting keys or credentials.
3. Reconcile read-only CyberCore identity preflight from issue #113 and existing Action Kernel contracts.
4. Test isolated synthetic SSH CA issuance and authorization before any `TrustedUserCAKeys` change.

No CI, PoC, new identity service or production trust-anchor installation was performed as part of this inventory.
