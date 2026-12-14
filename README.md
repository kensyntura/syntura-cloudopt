# CloudOpt Foundation 0.2.0 Alpha

Clean-slate, GUI-first reference implementation for Azure, AWS, and Microsoft 365 assessment, FinOps, performance-aware optimization, analytics, remediation, and consumable reporting.

## Run locally
```powershell
Expand-Archive .\cloudopt-0.2.0-alpha.zip -DestinationPath C:\CloudOpt
cd C:\CloudOpt\cloudopt-0.2.0-alpha
Copy-Item .env.example .env
docker compose up --build
```

Open:
- GUI: http://localhost:5173
- API: http://localhost:8000/docs
- Health: http://localhost:8000/health

## Alpha scope
- Complete product navigation and coherent synthetic customer scenario
- Executive, customer, environment, assessment, FinOps, optimization, remediation, analytics, and report-centre views
- Immutable in-memory assessment snapshot served by the API
- PDF executive report, DOCX technical report, XLSX implementation register
- Dashboard/report reconciliation endpoint and tests
- No external assessment-engine names exposed in the customer GUI

## Deliberate constraints
This alpha is not for customer data or Azure deployment. It uses synthetic data to validate product experience and reporting. Real provider connectors, Entra authentication, tenant isolation, PostgreSQL migrations, job orchestration, immutable Blob evidence, control-pack completeness, and fresh Bicep-based Azure infrastructure follow after UX/report acceptance.
