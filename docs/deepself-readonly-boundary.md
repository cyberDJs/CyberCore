# DeepSELF read-only boundary (candidate)

Status: proposed; not activated. Base: b543d59ce35813813d2038da105d62f6ee5b6736.

Johnny Personal must use a separate broker instance, private ledger, private socket directory and distinct authenticated frontend identity. Do not add Personal to the shared Room allowlist or Slack wake sinks. The shared Room runtime remains unchanged. No mapping from Johnny Work, Moderator or Eimy to Personal is permitted.

Only fixed read-only Vikunja operations are allowed. Project IDs must be selected by trusted configuration and results checked against that allowlist. No arbitrary MCP action passthrough, caller-supplied endpoint, credential, or identity. Credentials must be dedicated, least privilege and rotated before activation. Do not log task content or credentials in shared audit records.

Acceptance: disabled by default; deny unknown identity, wrong Unix peer, cross-project data, write calls and upstream errors. Test with synthetic data before live integration. Verify separate workspace authorization and transport; no bypass of workspace controls. Existing Room and AIMING CI unchanged. No deployment or merge authorized by this document.

Rollback: discard candidate branch or disable the separate private runtime. No production changes are needed for development.
