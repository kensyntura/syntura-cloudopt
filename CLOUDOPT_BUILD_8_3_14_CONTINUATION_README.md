# Syntura CloudOpt: Build 8.3.14 Continuation and Recovery README

**Checkpoint date:** 2026-12-16 (Kenya time)
**Status:** Work in progress, **NOT production accepted**
**Repository:** `kensyntura/syntura-cloudopt` (private)
**Branch:** `feature/8.3.14-dynamic-finops`
**Local checkout:** `C:\CloudOpt\cloudopt-0.2.0-alpha`
**Last confirmed remote baseline before local changes:** `5c70e93` (verify again; not a claim about the current remote HEAD)
**Maintainer:** Kennedy Macharia

> **START HERE IN ANY NEW CHAT:** Read this entire README, inspect the current branch, working tree and most recent commit, and continue from the **Resume checklist** below. Do not start a new architecture discussion or rebuild completed phases. GitHub is the primary source of truth once the checkpoint is pushed. Treat local uncommitted work as authoritative until it has been safely reviewed and synced.

## 1. Non-negotiable architecture and development rules

1. **Azure first. Provider-neutral shared engines throughout. AWS and Microsoft 365 later.** Do not reopen this sequencing.
2. Preserve the accepted Azure Assessment, existing GUI, evidence and audit contracts. Refactor/reuse shared engines rather than duplicating.
3. No hardcoded customer, tenant, subscription, account, run, deployment app IDs, resource counts, evidence locations, or monetary savings. Resolve from authorized configuration and scoped manifests.
4. Isolate customer/tenant/subscription/run evidence. Never share customer evidence directories or infer scope from unverified token claims.
5. Fail closed for missing authentication, administrator approval, consent, Azure RBAC, workload credentials or authorization grants. Never treat an app registration's requested permissions as granted permissions.
6. Do not fabricate evidence, increase coverage by changing denominators, double-count savings, or treat missing evidence as a failure.
7. The intended customer onboarding model is **customer-owned Entra application registration**, provisioned once per authorized customer tenant after administrator approval, then reused and reverified. Sign-in initiates onboarding; it does not silently grant privileges.
8. GitHub is the primary development source. Use the connected repository before requesting manual file uploads; uploads are fallback only.
9. With every package provide exact installation, backend startup, frontend startup, restart, tests, expected results and rollback instructions. Never claim a ZIP, commit or validation exists unless verified.
10. No destructive `git clean`, `git reset --hard`, broad `git add .`, or OneDrive mirror of tenant/runtime evidence.

## 2. Current confirmed state

### Local test history

| Milestone | Verified result | Meaning |
|---|---|---|
| Initial authorization | 36/36 passing | Scoped authorization regression |
| Existing backend baseline | 62/62 passing | Before onboarding additions |
| Phase 1 | 67/67 passing | Provisioning foundation +5 tests |
| Phase 2 | 76/76 passing | Verification contracts +9 tests |
| Phase 3 | 85/85 passing | Graph/ARM read-only adapters +9 tests |
| Phase 4 | 94/94 passing | Coordinator and local registry +9 tests |
| Phase 5 | 102/102 passing | Integration facade +8 tests |
| Controlled onboarding API | **113/113 passing** | Most recent confirmed complete backend suite, 1,153 warnings, 6.61 s |
| Frontend production build | **PASS** | Vite 8.3.8, 2,293 modules, 1.03 s at last controlled API checkpoint |
| Onboarding routes | **Registered** | GET status and POST plan verified from `app.routes` |
| GUI runtime | **FAIL/BLOCKED** | Vite starts at localhost:5173 but browser shows a completely blank white page |
| GitHub checkpoint | **NOT YET CONFIRMED** | Branch confirmed; staged review/commit/push pending |

**Warnings:** FastAPI/Starlette/AnyIO deprecations; Vite ESM/CommonJS config, large bundle and lucide-react `use client` warnings. Non-failing; not proof of runtime readiness.

**Crucial qualification:** Phase 1-5 tests use synthetic inputs and injected/mocked callbacks. Live customer-owned app creation, consent, ARM RBAC, credential lifecycle and cross-tenant execution have NOT been proven. The active onboarding API deliberately returns blocked readiness. The GUI integration was added after the last fully verified backend/frontend checkpoint; its runtime is not accepted.

## 3. Implementation inventory and responsibilities

### Existing protected platform

- `backend/app/main.py`: FastAPI router registration.
- `backend/app/cloudopt_execution/activation.py`: fail-closed `CloudOptAuthorizationGate` and allowed scoped route contract.
- `backend/app/cloudopt_execution/authz.py`: JWT validation and exact scope grant checks; currently single configured identity tenant, not yet a verified multitenant trust model.
- `backend/app/cloudopt_execution/authz_router.py`: existing scoped authorization views.
- `frontend/src/components/azure/CloudOptAuth.tsx`: MSAL, sign-in, token acquisition and authorized environment discovery.
- `frontend/src/components/azure/CloudOptShell.tsx`: existing Azure shell and navigation.
- `frontend/src/components/azure/CloudOptExecutionControls.tsx`: scoped connection, run creation/execution and financial evidence.
- `frontend/src/components/azure/CloudOptPlanValidation.tsx`: existing planning component; had a pre-existing local modification, **not included in proposed checkpoint** pending review.
- `frontend/src/components/azure/AzureProvider.tsx`: scoped Azure results and report views.
- `frontend/src/components/customer-journey/CustomerJourney.tsx`: original customer journey; preserve it.

### Build 8.3.14 additions

- `backend/app/cloudopt_execution/customer_onboarding.py`: Phase 1 customer-owned application provisioning foundation, injected authorization/Graph adapter, safe planning.
- `backend/app/cloudopt_execution/customer_onboarding_phase2.py`: Phase 2 application/service-principal/consent/RBAC/credential verification contracts.
- `backend/app/cloudopt_execution/customer_onboarding_phase3.py`: Phase 3 tenant-bound read-only Graph/ARM transport and evidence adapters.
- `backend/app/cloudopt_execution/customer_onboarding_phase4.py`: Phase 4 coordinator and local SQLite connection registry. Not production-grade distributed persistence.
- `backend/app/cloudopt_execution/customer_onboarding_phase5.py`: Phase 5 integration facade; still requires real adapter wiring.
- `backend/app/cloudopt_execution/onboarding_api.py`: controlled authenticated status and planning API, no provisioning mutation.
- `backend/tests/test_customer_onboarding.py`, `_phase2.py`, `_phase3.py`, `_phase4.py`, `_phase5.py`, and `test_onboarding_api_contract.py`: added regression tests.
- `frontend/src/components/customer-journey/AuthorizedAzureJourney.tsx`: additive Azure journey using existing components.
- `frontend/src/components/customer-journey/CloudOptOnboardingStatus.tsx`: status/plan GUI panel; installation/runtime verification not yet established as PASS.
- `frontend/src/components/azure/CloudOptAuth.tsx`: removed hardcoded frontend Entra client ID and API scope; now uses `VITE_ENTRA_CLIENT_ID` and `VITE_ENTRA_API_SCOPE`, fail closed when absent.
- `scripts/Invoke-CloudOpt-Azure-Native-Backup-Collector-v2.ps1`: removed hardcoded customer/environment/root defaults; parameters mandatory, but caller still must validate authorized manifest.

### Registered API routes

```text
GET  /api/v1/scoped/onboarding/{customer}/{tenant}/{subscription}/status
POST /api/v1/scoped/onboarding/plan
```

Both require validated platform bearer identity, `CloudOpt.Read`, exact customer/tenant/subscription grant. Neither provisions apps or marks assessments ready. `POST /api/v1/scoped/onboarding/provision` is deliberately **not enabled**.

## 4. Immediate blocker: blank GUI

Vite reported `ready` and the browser reached `http://localhost:5173/`, but the page rendered completely white. This occurred after configuration-driven Entra changes and GUI integration. **The cause is not yet confirmed.** A possible module-initialization exception from missing `VITE_ENTRA_CLIENT_ID` / `VITE_ENTRA_API_SCOPE` was suspected; do not assume until the first red browser Console error is captured.

**First task on resumption:** Open Edge DevTools (F12) > Console; capture first red error and stack. Inspect `CloudOptAuth.tsx` module initialization and frontend `.env.local` presence without exposing values. Correct error while preserving fail-closed security. No live assessment merely to test navigation.

## 5. Identity and live onboarding blockers

- Frontend config: `VITE_ENTRA_CLIENT_ID`, `VITE_ENTRA_API_SCOPE`; these are public SPA configuration values, never client secrets.
- Backend config: `CLOUDOPT_IDENTITY_TENANT`, `CLOUDOPT_API_AUDIENCE`, `CLOUDOPT_AUTHZ_GRANTS`. These were missing in the checked PowerShell session; root `.env` existed but did not contain the checked values. Other process configuration is not proven.
- Verify the existing CloudOpt platform Entra SPA and protected API registrations, redirect URI and delegated scopes. Do not hardcode or invent IDs.
- Build server-side tenant-bound Graph token broker with validated issuer, audience, tenant and administrator role; avoid trusting user-supplied tenant/permission manifests.
- Wire Phase 1-5 callbacks to real, independently authorized customer-owned app creation/reuse; verify actual admin consent, service principal, secure certificate/federation, and Azure subscription RBAC separately.
- Production-grade tenant-isolated registry with idempotency and distributed locking; handle Graph/ARM pagination, throttling and eventual consistency.
- Enforce readiness in every backend assessment execution route, not only the GUI.
- Independently authorized live cross-customer and cross-run negative tests. Jambo may be used only as separately authorized real validation evidence, never hardcoded. Syntura ExpCenter is a regression baseline only.

## 6. GitHub checkpoint: exact safe sync

Branch confirmed locally: `feature/8.3.14-dynamic-finops`. At last status, modified tracked files included `main.py`, `activation.py`, `CloudOptAuth.tsx`, `CloudOptShell.tsx`, `CloudOptPlanValidation.tsx`, and the Azure backup collector. The onboarding modules, tests and GUI files were untracked. Other unrelated/untracked files exist, including `backend/config/`, `backend/app/azure_provider/baseline/`, runtime review JSON, Docker files, `frontend/$/`, `%SystemDrive%/`, `=7.4`, and M365 data. **Never stage these wholesale.**

From the checkout root:

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha'
git branch --show-current
git status --short
# Stage ONLY the intended Build 8.3.14 source files:
git add backend/app/main.py backend/app/cloudopt_execution/activation.py
git add backend/app/cloudopt_execution/customer_onboarding.py backend/app/cloudopt_execution/customer_onboarding_phase2.py backend/app/cloudopt_execution/customer_onboarding_phase3.py backend/app/cloudopt_execution/customer_onboarding_phase4.py backend/app/cloudopt_execution/customer_onboarding_phase5.py backend/app/cloudopt_execution/onboarding_api.py
git add backend/tests/test_customer_onboarding.py backend/tests/test_customer_onboarding_phase2.py backend/tests/test_customer_onboarding_phase3.py backend/tests/test_customer_onboarding_phase4.py backend/tests/test_customer_onboarding_phase5.py backend/tests/test_onboarding_api_contract.py
git add frontend/src/components/azure/CloudOptAuth.tsx frontend/src/components/azure/CloudOptShell.tsx
git add frontend/src/components/customer-journey/AuthorizedAzureJourney.tsx frontend/src/components/customer-journey/CloudOptOnboardingStatus.tsx
git add scripts/Invoke-CloudOpt-Azure-Native-Backup-Collector-v2.ps1
git add CLOUDOPT_BUILD_8_3_14_CONTINUATION_README.md
git diff --cached --stat
git diff --cached --check
git diff --cached --name-only
```

**Review** staged changes and scan for secrets/customer evidence before committing. Exclude the pre-existing `CloudOptPlanValidation.tsx` change until reviewed. Do not add `.env*`, credentials, tenant/runtime evidence or unrelated untracked files.

Only after reviewing the staged diff:

```powershell
git commit -m 'wip(8.3.14): Azure onboarding integration and continuation checkpoint'
git push origin feature/8.3.14-dynamic-finops
git rev-parse HEAD
git rev-parse origin/feature/8.3.14-dynamic-finops
git status --short
```

The two SHA values must match. If the push fails, diagnose it; do not claim sync succeeded. This README should be committed alongside the source so a new chat can retrieve it directly from GitHub.

## 7. Full local startup and restart procedure

### Backend: PowerShell window 1

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha'
& '.\.venv\Scripts\Activate.ps1'
$env:PYTHONPATH = 'backend;backend/app/cloudopt_execution'
# Ensure verified Entra tenant, audience and grants are securely loaded in THIS process.
# Do not paste secrets or grants into chat; do not use hardcoded fallbacks.
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Expected Uvicorn listening at `http://127.0.0.1:8000`. If authorization config is missing, customer-sensitive routes should fail closed (often HTTP 503), not grant access.

### Frontend: PowerShell window 2

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha\frontend'
# Ensure verified VITE_ENTRA_CLIENT_ID and VITE_ENTRA_API_SCOPE are configured before starting.
npm run dev
```

Expected Vite at `http://localhost:5173/`. Open in browser; use F12 Console if white screen. Do not expose the dev server to customer networks for live testing.

### Restart

Press `Ctrl+C` in each running window. Restart backend first, then frontend using the commands above. Vite must be restarted after changing `VITE_` settings. Do not run multiple competing servers on the same ports.

## 8. Tests, diagnostics and acceptance

```powershell
Set-Location 'C:\CloudOpt\cloudopt-0.2.0-alpha'
$env:PYTHONPATH = 'backend;backend/app/cloudopt_execution'
& '.\.venv\Scripts\python.exe' -m pytest backend/tests -q -ra
@'
from app.main import app
for r in app.routes:
    if '/scoped/onboarding' in getattr(r, 'path', ''):
        print(','.join(sorted(getattr(r, 'methods', []) or [])), r.path)
'@ | & '.\.venv\Scripts\python.exe' -
Set-Location frontend
npm run build
```

Last confirmed: 113 tests PASS, Vite build PASS, two routes registered. After new changes, re-run and report actual results, not assumed totals. Browser smoke: sign-in, authorized environment discovery, status and plan, unauthorized scope denial, original Azure workspace, no premature provisioning, no execution before readiness. Test rollback and negative cases.

## 9. Rollback and recovery

- Existing installer backups were saved under `C:\CloudOpt\Build-8.3.14-Candidates\...backup-<timestamp>`; use the **actual printed directory** for the relevant change.
- For controlled API integration, stop backend; restore only `backend/app/main.py` and `backend/app/cloudopt_execution/activation.py` from the corresponding controlled-onboarding backup; remove only `backend/app/cloudopt_execution/onboarding_api.py` and its test if not used elsewhere.
- For GUI onboarding integration, restore `AuthorizedAzureJourney.tsx` from the printed GUI backup and remove only `CloudOptOnboardingStatus.tsx` if no other imports remain.
- Do not revert unrelated files, discard untracked work, or mirror tenant evidence. Rerun backend and frontend validations after rollback.
- Git WIP checkpoint is not a release tag or deployment approval.

## 10. Resume checklist for a new Copilot chat

1. Read this README in GitHub and the latest branch commit. Ask for local `git status --short` only if needed to distinguish uncommitted work.
2. **First fix the blank white GUI** using the first browser Console error. Preserve fail-closed auth.
3. Verify exact Entra platform configuration and valid sign-in; never use placeholder or hardcoded app IDs.
4. Verify onboarding status/plan from authorized customer scope, with 401/403/503 negative cases.
5. Wire the real tenant-bound token broker, admin approval, customer-owned app provisioning, actual consent, Azure RBAC and credential lifecycle into Phases 1-5; do not add parallel engines.
6. Add production-grade isolated registry and concurrency/idempotency gates.
7. Enforce readiness server-side across every assessment execution route.
8. Run independently authorized live cross-tenant validation and Azure FinOps/reporting GUI acceptance.
9. Rerun backend/frontend tests, inspect Git diff, commit only reviewed files, verify remote SHA, and apply release gates.
10. Always include complete install, start, restart, validation and rollback commands with any next package.

**Definition of done:** An authorized customer administrator signs in, explicitly approves scoped permissions, CloudOpt creates/reuses a customer-owned application in the correct tenant, actual consent and Azure RBAC and credential access are verified, the customer selects authorized subscriptions, a dynamically scoped assessment executes with isolated evidence, and the existing Azure Assessment/FinOps/GUI/reporting flows pass regression and live isolation gates. Until then: **NOT PRODUCTION READY**.
