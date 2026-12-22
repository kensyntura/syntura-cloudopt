# Syntura CloudOpt 8.3.14 | Cross-chat engineering handoff

**Status:** Local candidate installed and backend/frontend checks passed on user's Windows machine. GitHub commit/push **not confirmed**. First live cross-tenant Azure assessment **not completed**. Updated 22 December 2026.

## 1. Mission and non-negotiable decisions

CloudOpt is Syntura's GUI-first proprietary multi-cloud assessment and FinOps product. Customer experience must be entirely GUI-driven: register customer, authenticate with Microsoft Entra, consent/authorize, discover subscriptions, select scope, execute existing assessment engines, review real evidence, findings and reports. No Azure CLI or PowerShell in the **customer** journey; local development/operator installation commands are acceptable. SynturaKe Experience Center is the intended permanent CloudOpt platform tenant. Syntura Internal Azure is a **separate tenant** for the first genuine cross-tenant customer simulation. Azure first, reuse provider-neutral engines for later AWS/M365.

Do not hardcode customer/tenant/subscription/run identifiers, resource counts or evidence locations in product code or tests. Resolve authorized configuration dynamically. Enforce exact customer, provider, tenant, subscription and run isolation, fail-closed access, read-only assessment, auditable real evidence. Do not fabricate savings, coverage, grants or live validation. Preserve accepted Azure Assessment, FinOps, GUI and security controls; reuse engines, avoid duplicate implementations. Jambo is a real customer and must not be hardcoded or used as generic test data. Do not treat a passing unit test as proof of a live cross-tenant assessment.

## 2. Repository and local environment

- GitHub: `kensyntura/syntura-cloudopt`
- Working branch: `feature/8.3.14-dynamic-finops` (last discussed; verify before pushing)
- Prior known commit: `aa0e6d48f624856e0ba77498f26949e5ade4ab7f` (historical reference, not necessarily current HEAD)
- Windows root: `C:\CloudOpt\cloudopt-0.2.0-alpha`
- Backend: `backend`, Python virtual environment at root `.venv`, FastAPI/Uvicorn port `8000`.
- Frontend: `frontend`, React/Vite port `5173`.
- Permanent backend startup script: `C:\CloudOpt\Build-8.3.14-Candidates\Permanent-Runtime\Start-CloudOpt-Permanent.ps1` (verify present).
- Existing customer grants registry: `backend\config\cloudopt-authz-grants.json`, schema `cloudopt.authz.v1`; last observed grants `[]`. **Never fabricate or directly seed grants to make the GUI appear to work.**

### Platform Entra identifiers (configuration references, not product constants)

- Platform tenant: `2b79aaa6-b137-4526-b9c5-e99eb4802101`
- SPA client ID: `835ae8c3-1a56-4f3b-9338-c807381bbeca`
- API app ID: `dc6147ce-5883-45b0-a7cc-e70a53e1f10a`
- API scope: `api://dc6147ce-5883-45b0-a7cc-e70a53e1f10a/CloudOpt.Read`; execute scope derived as `/CloudOpt.Execute`.
- Platform sign-in previously used: `kenadm@syntura.cloud`.
- Frontend `.env.local` confirmed these SPA and API scope values; do not commit `.env*`.
- Backend `CLOUDOPT_API_AUDIENCE` was previously adjusted to API **client GUID** after JWT audience diagnostics. Confirm deployed setting before altering.

## 3. What has been built and what is actually validated

| Area | Evidence/status | Important qualification |
| --- | --- | --- |
| Azure Assessment engines | Built, earlier tests accepted | No first live separate-tenant customer assessment yet |
| FinOps engines | Built, regression-tested | Live completeness/savings not established |
| Execution-state semantics | Installer reported `113 passed, 1153 warnings`; `EXECUTION SEMANTICS INSTALLED` | Preserve `CONDITIONAL` assessment, `PARTIAL` FinOps, `EXECUTED` separate from quality |
| Scoped environments API | Three `GET /api/v1/scoped/environments` requests returned HTTP 200 | HTTP 200 does not prove any customer grants exist |
| OAuth hardening | Earlier Windows tests reported 116 passed | Current SPA sign-in still fails with `invalid_client` |
| Pending customer registration API + GUI | Installer reported `PENDING CUSTOMER REGISTRATION INSTALLED; backend/frontend checks passed.`; Vite built in 1.35 s | Registration form visible in screenshots; not activated or live-tested |
| Vite warnings | Large chunks >500kB and lucide-react `use client` directive | Non-blocking warnings, not auth root cause |
| First cross-tenant run | NOT RUN | Acceptance pending |
| GitHub checkpoint | NOT VERIFIED | Need safe stage/review/commit/push |

## 4. Relevant code and existing contracts

- `frontend/src/components/azure/CloudOptAuth.tsx`: MSAL `PublicClientApplication`, authority `https://login.microsoftonline.com/organizations`, `redirectUri: window.location.origin`, `sessionStorage` cache; `acquireCloudOptToken('read'|'execute')`. Gets `/api/v1/scoped/environments` and only exposes authorized scopes. Current GUI displays `Authentication or authorization unavailable (invalid_client). No customer data loaded.`
- `frontend/src/components/customer-journey/AuthorizedAzureJourney.tsx`: integrates `CloudOptAuth`, `CloudOptPlanValidation`, `CloudOptOnboardingStatus`, `CloudOptExecutionControls`, `AzureProvider` and existing Azure workspace navigation.
- `frontend/src/components/customer-journey/CloudOptOnboardingStatus.tsx`: read-only `GET /api/v1/scoped/onboarding/{customer}/{tenant}/{subscription}/status` and `POST /api/v1/scoped/onboarding/plan` with read token; requires exact response scope and `READY` plus `assessment_ready`.
- `backend/app/cloudopt_execution/onboarding_api.py`: both endpoints require validated platform JWT, `CloudOpt.Read`, exact customer/tenant/subscription grant. Status currently returns `PENDING_VERIFICATION`, `assessment_ready:false`, `provisioning_enabled:false`; plan returns `PLAN_BLOCKED`. Do not weaken `_check()`.
- `backend/app/cloudopt_execution/activation.py`: API security gateway allowlist; changes must retain fail-closed behavior.
- `backend/app/cloudopt_execution/environment_router.py`, `authz.py`: scoped environment discovery and exact grants.
- `backend/app/cloudopt_execution/customer_onboarding.py`, `customer_onboarding_phase2.py` through `phase5.py`: reusable onboarding foundation; inspect before changing.
- `backend/app/cloudopt_connections/azure.py`, `token_store.py`: Azure OAuth/ARM integration, previously hardened. Inspect current working tree before modifications.
- New candidate pending-registration implementation uses an admin OID allowlist `CLOUDOPT_ONBOARDING_ADMIN_OIDS` **and** JWT `CloudOpt.Execute`; without approved configuration registration is blocked. Records are pending only; no grant mutation.

## 5. Current blockers, not guesses

**A. Platform authentication:** Browser shows `invalid_client`; a previous DevTools Issues screenshot exposed `AADSTS650052` in the redirected URL. Full `error_description` was not successfully captured. The SPA client ID and API scope in `.env.local` match the known registrations. Do not assume the exact Entra consent/service-dependency fix until error detail or Entra sign-in logs confirm it. Repeated browser/PowerShell URL capture loops were unproductive. Prefer one targeted authoritative check of Entra sign-in logs / app permissions, then implement the verified fix. No bypasses or manual grant seeding.

**B. Customer activation:** Pending-only registration exists, but there is no proven end-to-end independent tenant consent, ARM subscription discovery, RBAC validation, administrator-approved exact grant activation, and selector refresh. These are real gaps independent of the sign-in failure.

**C. Real run:** No authorized Syntura Internal separate-tenant Azure run with real scoped evidence/report has been demonstrated.

## 6. Immediate execution plan (single priority)

1. **Checkpoint safely in GitHub.** Verify branch and changed files; inspect diffs for secrets, customer data and runtime evidence. Stage only approved source/tests/docs. Commit and push to `feature/8.3.14-dynamic-finops`. Record resulting SHA here. No commit/push has been confirmed yet.
2. **Resolve platform Entra failure** using the exact AADSTS650052 detail from Microsoft Entra sign-in logs or verified error metadata. Confirm SPA API permission/consent and app resource dependencies without speculative edits. Test MSAL redirect and token acquisition.
3. **Finish secure GUI customer activation**: pending registration -> verified cross-tenant customer identity/consent -> ARM subscription discovery -> Azure RBAC verification -> explicit platform administrator approval -> atomic audited exact-scope grant -> authorized environment refresh. Enforce admin role and separate customer access, protect against replay, fail closed.
4. **Execute Syntura Internal live assessment through GUI** using existing collector/orchestrator/assessment/FinOps/reporting. Validate run-scoped evidence and execution/quality semantics; no customer data crossover.
5. **Acceptance:** GUI-only customer workflow; real Azure resources and evidence; complete honest reports; security and isolation regression pass. Record PASS/FAIL/BLOCKED with proof. Do not declare production-ready early.

## 7. Operator commands: Git checkpoint

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha'
git status --short
git branch --show-current
git diff --stat
git diff --check
```

Review and remove any secrets, `.env*`, credentials, tokens, `backend/data`, `data`, `runtime`, customer evidence, `.venv`, `node_modules`, `.git` internals and generated backup directories from staging. Prefer explicit paths over `git add .`:

```powershell
git add -u
git add backend/app frontend/src
# Add this README at the repository root once copied there:
git add CLOUDOPT_8_3_14_HANDOFF_README.md
git diff --cached --check
git diff --cached --stat
git diff --cached --name-only
# Only after reviewing staged changes:
git commit -m 'CloudOpt 8.3.14 - GUI onboarding and execution integration checkpoint'
git push origin feature/8.3.14-dynamic-finops
git rev-parse HEAD
```

If branch differs, or staged changes contain secrets/customer evidence, **stop and correct before commit**. The command `git add -u` can stage previously tracked sensitive files: inspect the staged list and diffs, not just filenames.

## 8. Local startup, validation and rollback

Backend (new PowerShell):

```powershell
& 'C:\CloudOpt\Build-8.3.14-Candidates\Permanent-Runtime\Start-CloudOpt-Permanent.ps1'
```

Frontend (separate PowerShell):

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha\frontend'
npm run dev
```

Open `http://localhost:5173`. For frontend build check:

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha\frontend'
npm run build
```

For backend tests (from root; verify interpreter and test selection in repo):

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha'
& '.\.venv\Scripts\python.exe' -m pytest backend/tests -q
```

Restart by stopping processes with Ctrl+C and rerunning startup commands. The pending-registration installer lives at `C:\CloudOpt\Build-8.3.14-Candidates\Pending-Customer-Registration\Install-Pending-Customer-Registration.ps1`; its rollback is:

```powershell
$Package='C:\CloudOpt\Build-8.3.14-Candidates\Pending-Customer-Registration'
& "$Package\Install-Pending-Customer-Registration.ps1" -Rollback
```

Stop services before rollback, restart afterward. Pending records under `backend/config/onboarding_pending` are retained by rollback, not grants. For future builds, provide exact install, backend/frontend startup, restart, tests, rollback and package-generation instructions, and complete replacement files rather than manual line edits.

## 9. Instructions to paste into a new Copilot chat

> Continue Syntura CloudOpt from `CLOUDOPT_8_3_14_HANDOFF_README.md` in GitHub repo `kensyntura/syntura-cloudopt`, branch `feature/8.3.14-dynamic-finops`. Read the README and current source first; verify current commit and status. Do not reopen completed Azure/FinOps architecture. The single priority is the first real GUI-only cross-tenant Azure assessment using Syntura Internal, a tenant separate from SynturaKe Experience Center. Platform sign-in currently fails `invalid_client` / observed `AADSTS650052`; pending customer registration GUI is installed and backend/frontend checks passed, but activation and live assessment are incomplete. Fix the verified authentication blocker, implement secure administrator-approved activation using existing engines, and execute a real scoped assessment/report. Preserve exact grants, customer isolation, honest evidence and no hardcoded identifiers. Deliver tested installable changes with full PowerShell startup, validation and rollback. Do not claim GitHub push or live run without proof.

## 10. Update this file after every milestone

Record: Git SHA, exact files changed, installer/package name, tests and counts, auth error resolution evidence, customer tenant consent and RBAC verification state (no secrets), activation audit record, real assessment run ID in **authorized scoped records only**, evidence completeness, report validation, rollback path and outstanding blockers. Never embed customer tokens, secrets or raw customer evidence in GitHub README.
