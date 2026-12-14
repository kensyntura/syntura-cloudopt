import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from app.cloudopt_execution.paths import data_root

DATA = data_root()
RUNS = DATA / 'cloudopt_assessment_runs'


def _load(rel):
    p = DATA / rel
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding='utf-8'))


def _now():
    return datetime.now(timezone.utc).isoformat()


def build_manifest(scope=None, frameworks=None, persist=False):
    preflight = __import__('app.cloudopt_orchestration', fromlist=['run_preflight']).run_preflight()
    acceptance = _load('cloudopt_product_acceptance/latest.json')
    technical = acceptance.get('technical', {})
    ci = acceptance.get('customer_intelligence', {})

    applicable = technical.get('applicable')
    resolved = technical.get('resolved')
    partial = technical.get('partial')
    unresolved = None
    if all(isinstance(x, int) for x in (applicable, resolved, partial)):
        unresolved = applicable - resolved - partial

    run_id = 'AZRUN-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S') + '-' + uuid.uuid4().hex[:8]
    blockers = []
    if preflight.get('state') != 'PASS':
        blockers.append('build9_preflight')
    if unresolved is not None and unresolved < 0:
        blockers.append('assessment_reconciliation')

    manifest = {
        'release': 'CloudOpt Azure 1.0 Build 10',
        'run_id': run_id,
        'provider': 'azure',
        'generated_at': _now(),
        'state': 'BLOCKED' if blockers else acceptance.get('assessment_readiness', preflight.get('readiness', 'CONDITIONAL')),
        'catalogue': {
            'available': technical.get('catalogue'),
            'dynamic': True,
            'note': 'Catalogue size is versioned provenance, not a tenant assessment limit.'
        },
        'scope': scope or {'mode': 'REFERENCE_DATASET'},
        'frameworks': {
            'selected': frameworks or [],
            'requirements': None,
            'dynamic': True,
            'note': 'Framework requirements are selected by assessment scope; 209 is not a universal limit.'
        },
        'assessment': {
            'applicable': applicable,
            'resolved': resolved,
            'partial': partial,
            'unresolved': unresolved,
            'dynamic': True,
            'note': 'Applicable population is derived per tenant/scope; 64 is reference-dataset regression evidence only.'
        },
        'customer_intelligence': {
            'items': ci.get('items'),
            'classified': ci.get('classified')
        },
        'orchestration': {
            'state': preflight.get('state'),
            'stages': preflight.get('orchestration_stages', []),
            'stage_count': len(preflight.get('orchestration_stages', []))
        },
        'blockers': blockers,
        'reconciled': not blockers and (unresolved is None or unresolved >= 0),
        'truth_guardrail': 'No catalogue, framework or applicable-control count is a universal tenant limit. Missing or partial evidence is never promoted to PASS.'
    }

    if persist:
        RUNS.mkdir(parents=True, exist_ok=True)
        run_dir = RUNS / run_id
        run_dir.mkdir(parents=True, exist_ok=False)
        encoded = json.dumps(manifest, indent=2)
        (run_dir / 'manifest.json').write_text(encoded, encoding='utf-8')
        (RUNS / 'latest.json').write_text(encoded, encoding='utf-8')
    return manifest
