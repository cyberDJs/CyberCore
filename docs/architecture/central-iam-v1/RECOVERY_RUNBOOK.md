# Emergency IAM and SSH recovery — proposed

## Recovery objectives
Avoid one shared VPS, single signer, AI agent or IdP becoming the sole administrative path. Recovery must work when IAM, central network, GitHub or the target VPS is unavailable.

## Roles
- Johnny and Eimy each hold independently authenticated recovery capability appropriate to role.
- No AI can trigger break-glass or access emergency secret content on its own.
- Every emergency use requires post-event review and replacement/rotation planning.

## Before rollout (hard gate)
- Demonstrate provider console/out-of-band rescue; verify account ownership.
- Record independently stored *encrypted* recovery material location and access owners, not values or passwords.
- Back up original known-good SSH and access policy configuration with integrity hashes.
- Test independent admin paths under controlled conditions.
- Define audit event and after-action review, alerting path and restoration order.

## If IAM/CA unavailable
1. Declare incident and freeze further IAM changes.
2. Identify target and failure mode from read-only observations, preserve logs.
3. Use pretested independent out-of-band access; never paste secret into AI chat.
4. Restore last known-good policy/config only after authorized review; test one user at a time.
5. Confirm both admin paths work and production services remain healthy.
6. Record time, operator, actions, hashes, approvals and recovery validation.
7. Rebuild compromised signer only with separately approved re-key / re-trust plan.

## If CA/private signing key suspected compromised
Contain issuance, preserve evidence and notify owners. Rotating CA trust anchors may lock out all logins: do not automatically revoke or replace until replacement and out-of-band access are confirmed and separately approved.

## Recovery drill acceptance
An IAM outage does not remove existing tested emergency access; synthetic credentials can be restored without disclosure; failed restoration stops without partial trust activation; audit data is preserved.
