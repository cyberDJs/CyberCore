# Central IAM v1 — initial access and identity inventory (PROPOSED)
Unknown means NOT VERIFIED; never infer production privileges from system labels.

| Principal | Type | Approved intent | Allowed MVP scope | Prohibited without independent approval |
| --- | --- | --- | --- | --- |
| Johnny | Human | Maintainer and operational owner | Design/test/review in isolated branch | Production auth changes, unattended secret extraction |
| Eimy | Human | Co-maintainer and independent reviewer | Review artifacts, own independent tests | Automatic approval attributed to Eimy |
| Johnny AI | Agent | Analysis and bounded delegated actions | Read-only metadata, synthetic PoC, draft artifacts | Human impersonation, own role promotion |
| Eimy AI | Agent | Independent review assistant | Read-only evidence, separate review proposals | Eimy human approval impersonation |
| AIMING CI runner | Workload | Execute pinned source in sandbox | Ephemeral build/test, write non-secret evidence | Production secrets, root/host Docker socket, merge |
| CyberCore trusted ingress | Workload/boundary | Enforce authority | Verify identity and signed decision binding | Trust model/tool-supplied actor fields |
| MCP worker | Workload | Bounded tool bridge | Its existing restrictive permissions | Minting admin grants or unattended SSH signing |
| CyberDJs Room | Workload | Controlled two-agent messaging | Separate state/identity, explicit channel bindings | Cross-agent privilege delegation |
| Zulip bridge | Workload | Message transport | Authenticated sender mapping | Treat transport username as sole identity |
| Break-glass | Human emergency | Recover access during outage | Separately approved offline recovery procedure | Routine CI/agent use |

## Inventory fields (metadata only)
principal_id, human/workload, owner, system, environment, purpose, existing role, key_public_fingerprint, issuer, stored_location_class, consumers, credential_type, expiry_status, MFA_status, last_review_utc, recovery_owner, audit_sink, verification_status.

## Approval rules
- Read-only design: repo maintainer authorization and review.
- Creating isolated synthetic principals: scoped sandbox approval.
- Production login, trust-anchor or permissions modification: fresh explicit admin approval and recovery test.
- Rotating/revoking production secrets: separate scoped approval, replacement coverage proof and rollback.
- Human reviews cannot be substituted by an AI's output.
