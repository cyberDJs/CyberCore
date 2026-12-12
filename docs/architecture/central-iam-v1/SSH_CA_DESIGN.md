# SSH certificate authority — proposal, offline PoC only

## Model
- Separate user-signing CA from host-signing CA; this MVP covers **user CA test only**.
- Keep user CA private key on an independently secured signer, not the shared VPS, GitHub runner, MCP worker or an AI agent machine.
- Only register the CA public key on target servers after a separately approved, recoverable rollout.
- Separate Johnny and Eimy identity principals and accounts; no routine shared root.
- Cert issuance request binds verified human identity, role, host/audience, allowed principals, max TTL, unique serial/key-id, policy revision and human approval.
- Candidate human cert TTL: 15–60 minutes; actual window subject to use-case tests and security review. Do not prescribe for offline recovery.
- Deny unknown principals, wildcard targets, excessive TTL, expired identities, unmapped host certificates and stale approvals.
- Host authentication with pinned/verified known-hosts remains mandatory. Signing a user certificate does not verify destination host.

## Independent issuance / logging
1. Verified external identity and MFA; attest target and device.
2. Policy/approval decision separate from signer.
3. Sign only bounded cert; write metadata-only issuance receipt and immutable off-host audit evidence.
4. Deliver certificate to the approved human; keep private login key with that human.
5. Expire by default; emergency revocation options (KRL / trust-anchor removal) are high-impact separately authorized operations.

## No-risk synthetic PoC
Use throwaway test keypairs and a test-only sshd (container/network namespace). Do not alter production sshd_config, TrustedUserCAKeys, authorized_keys, ssh-agent or existing keys.
Verify good principal, other principal, expired cert, wrong CA, issued certificate after policy denial and signer unavailable. Confirm no productive account or credential was touched.

## Staged production decision (NOT authorized)
Back up SSH config and emergency access, validate serial console/out-of-band rescue, stage an alternate user account, install CA public key on one noncritical host only, keep current root path operational, test both admins independently, verify logging and rollback; rollout further only under fresh approval per target.
