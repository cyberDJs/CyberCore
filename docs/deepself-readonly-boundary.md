# DeepSELF read-only boundary (candidate)

Status: proposed; not activated. Base: b543d59ce35813813d2038da105d62f6ee5b6736.

Johnny Personal must use a separate broker instance, private ledger, private socket directory and distinct authenticated frontend identity. Do not add Personal to the shared Room allowlist or Slack wake sinks. The shared Room runtime remains unchanged. No mapping from Johnny Work, Moderator or Eimy to Personal is permitted.

Only fixed read-only Vikunja operations are allowed. Project IDs must be selected by trusted configuration and results checked against that allowlist. No arbitrary MCP action passthrough, caller-supplied endpoint, credential, or identity. Credentials must be dedicated, least privilege and rotated before activation. Do not log task content or credentials in shared audit records.

Acceptance: disabled by default; deny unknown identity, wrong Unix peer, cross-project data, write calls and upstream errors. Test with synthetic data before live integration. Verify separate workspace authorization and transport; no bypass of workspace controls. Existing Room and AIMING CI unchanged. No deployment or merge authorized by this document.

Rollback: discard candidate branch or disable the separate private runtime. No production changes are needed for development.

## Private transport candidate

Use a dedicated service account and a pre-created absolute 0700 directory under
trusted parents. Only the authenticated Personal frontend may share this UID.
The private listener requires explicit enablement and binds personal.sock (0600).
For each connection serve_one checks the kernel peer UID and requires a trusted
authentication callback bound to that connection. It must verify the separate
workspace grant independently of request data. Never substitute a constant
identity. Failure to resolve the peer or verify authorization denies access.

Send exactly the ASCII bytes `tasks_list\n` and shut down the write half.
Read one JSON line, capped at 256 KiB. No request parameters are accepted.
The dedicated audit.log stores only timestamps and outcomes. An unavailable
ledger blocks disclosure. Provision bounded upstream and authentication
timeouts before use. The reader also requires explicit enablement.

No live frontend authenticator, service startup or credentials are provisioned
by this change. Keep disabled pending independent review and workspace approval.
