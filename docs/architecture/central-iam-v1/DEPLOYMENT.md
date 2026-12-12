# Central IAM v1 — staged deployment runbook (NO DEPLOY AUTHORIZATION)

## Phase 0 / read-only preflight
Inventory only non-secret information: verified hostname, OS/service metadata, current auth mechanisms *by name*, account names/roles when permission allows, public key fingerprints only, ingress/egress, resource headroom, backup/recovery availability and actor ownership. Avoid reading authorized_keys contents, private keys, secrets and tokens. Capture timestamps and source references.

## Phase 1 / isolated development
Separate sandbox project from existing CyberCore services and AIMING CI. All test identities, CA keys, certs and age recipients must be freshly generated **synthetic fixtures** with no overlap with real users or production public keys.

## Phase 2 / PoC
Test: a minimal policy parser/PDP (no authority to act); throwaway SSH user certificates; SOPS/age encryption and decryption of nonsensitive test data; positive/negative authorization paths; append-only audit model. Limit resources and deny production egress. Measure RAM/CPU before proposing Keycloak, Authentik, OpenBao or SPIRE.

## Promotion approval gate
Independent Eimy/Johnny review, exact commit SHA, required CI/CodeQL result or explicitly documented BLOCKED state (never bypass), threat-model regression, secret-scan review, verified recovery credentials and rollback. Separate explicit approvals for installation, SSH trust change, account creation, token issuance, rotation, vault unseal, network exposure and production deployment.

## Future staged production rollout (not performed)
One noncritical host -> two independent human login tests -> verify break-glass -> logging and audit -> monitor -> expand individually. Changes to trusted CA and IAM role mapping require current recovery proof first.

## Stop / rollback
Stop on missing owner, identity ambiguity, unverified host keys, unexpected privilege, exposed secret, insufficient capacity, loss of emergency access or evidence drift. For synthetic PoC, discard isolated fixtures. For future production changes, use per-host versioned configuration backup, out-of-band console recovery and explicit rollback approval; never blindly remove the old login path.

## Current release
Documentation-only GitHub branch; no service, key, credential, policy, account or trust-anchor mutation.
