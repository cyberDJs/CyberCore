# Central IAM v1 — Threat model (DESIGN)
Method: assets / trust boundaries / abuse cases / mitigation / verification.

## Protected assets
Human sessions, SSH CA private signing material, age identities, OpenBao root/unseal/recovery material (future), CI secrets, GitHub permissions, MCP machine credentials, evidence chains, audit events and emergency recovery paths.

## Threats and tests
| ID | Threat | Impact | Control | Negative test |
| --- | --- | --- | --- | --- |
| T01 | Agent claims Johnny/Eimy identity in tool arguments | Critical | Authenticated ingress constructs actor; LLM payload is untrusted | Forged actor_id denied |
| T02 | CI/PR gains host credentials through Docker or workspace mounts | Critical | Dedicated isolated runtime, no Docker socket/host secrets, no network by default | Attempt privileged host/token access denied |
| T03 | Stolen SSH user key gives persistent access | High | Short TTL signed certs, principal restrictions, host verification and separate signer | Wrong/expired principal denied |
| T04 | CA signing key lost or stolen | Critical | Offline signer, restricted backup, dual review, emergency CA distrust playbook | No signer key in CI or repo |
| T05 | SOPS/age private identity leaked in docs/logs | High | Never store/decrypt during inventories; secret scanners; encrypted backups | Canary material rejected without echo |
| T06 | Privilege escalation via role or approval self-edit | Critical | Policy versioning, dual approval, separation of duties | Agent cannot approve own promotion |
| T07 | Single VPS failure blocks both admins | High | Independent tested break-glass and off-host backups | Simulated IdP/CA outage recovery |
| T08 | Replay / stale approval / cross-environment reuse | High | Exact target, time, policy revision, request id, digest and one-use binding | Reuse rejected |
| T09 | Audit tampering | High | Append-only/WORM equivalent off-host evidence with hashes | Edited evidence fails verification |
| T10 | Overbroad service credentials in Zulip/MCP | High | Scoped workloads, audience validation and expiration | Wrong audience denied |

## Immediate questions
Which access is individual vs shared? Where are public key fingerprints managed? Is recovery possible if tasks VPS is offline? Who is authorized to approve new trust anchors? Which service identities can actually authenticate upstream today? Do NOT answer unknowns by guessing or reading secret values.

## Stop conditions
Any discovery of exposed live secret, unapproved production access change, unknown host target identity, stale source SHA, or audit/evidence drift => stop, preserve evidence and request bounded authorization.
