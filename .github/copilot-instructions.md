# CloudOpt development instructions

## Product and architecture

- Do not hardcode customer, tenant, subscription, environment, or run identifiers, or resource counts.
- Support dynamic customer onboarding and discover environments only through authenticated authorization.
- Enforce customer, tenant, subscription, and run isolation at every API, storage, execution, and reporting boundary.
- Reuse the existing Azure Assessment and FinOps engines. Do not introduce duplicate engines or parallel architectures.
- Preserve the accepted Azure Assessment behavior and GUI. Changes to them require focused regression coverage and explicit acceptance.
- Do not fabricate evidence, findings, resource populations, recommendation outcomes, or savings.
- Keep evidence availability, assessment posture, and financial verification distinct. Missing or partial evidence must remain explicit.
- Do not regress accepted behavior without explicit acceptance.

## Data and security

- Treat `backend/data/`, `data/`, `runtime/`, customer workspaces, manifests, grants, evidence, logs, and generated reports as sensitive runtime data. Never add them to Git.
- Never read or print secret values. Do not expose credentials, tokens, certificates, customer data, or authorization grants in logs, test output, or source.
- Do not stage or commit files automatically, use `git add -A`, push to GitHub, or initialize Git without explicit user approval.
- Do not install historical CloudOpt packages or change runtime configuration unless explicitly authorized.
- Before staging, use the source staging allowlist and the read-only staged-file security validator. Review the staged names and diff; the validator is an additional check, not a substitute for review.

## Tests and changes

- Keep regression tests customer-neutral and scope-independent. Generate synthetic fixtures where necessary; do not encode customer/run identifiers or fixed customer resource counts as universal expectations.
- Prefer focused tests for the changed behavior and preserve existing accepted Azure Assessment, FinOps, GUI, and reporting contracts.
- Make precise changes, follow existing patterns, and update directly related documentation.
