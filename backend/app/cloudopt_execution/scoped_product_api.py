"""CloudOpt 8.3.13: explicit run-scoped read-only product integration API.
No automatic router registration. The host must enforce authorization before calling.
"""
import json,pathlib

def get_product_view(root, customer, provider, tenant, subscription, run_id, authorized_scope):
    requested=(customer,provider,tenant,subscription,run_id)
    if not isinstance(authorized_scope,(tuple,list)) or tuple(authorized_scope)!=requested:
        raise PermissionError('Authenticated principal not authorized for exact run scope')
    base=(pathlib.Path(root).resolve()/'backend/data/cloudopt_customers').resolve()
    directory=(base/customer/provider/tenant/subscription/run_id).resolve()
    if not directory.is_relative_to(base) or directory.is_symlink():raise PermissionError('Invalid workspace')
    manifest=directory/'manifest.json';handoff=directory/'product_reporting_handoff.json'
    if not manifest.is_file() or not handoff.is_file():raise FileNotFoundError('Scoped reporting evidence unavailable')
    m=json.loads(manifest.read_text(encoding='utf-8-sig'))
    r=json.loads(handoff.read_text(encoding='utf-8-sig'))
    if (m.get('customer_key'),m.get('provider'),m.get('tenant_key'),m.get('subscription_key'),m.get('run_id'))!=requested:raise PermissionError('Manifest identity mismatch')
    if (r.get('run_id'),r.get('tenant_id'),r.get('subscription_id'))!=(run_id,tenant,subscription):raise PermissionError('Reporting evidence identity mismatch')
    # Only an allowlisted, customer-friendly projection is returned.
    return {'customer':customer,'provider':provider,'tenant':tenant,'subscription':subscription,'run_id':run_id,
            'resource_count':r.get('resource_count'),'assessment':r.get('assessment'),
            'optimization':r.get('optimization'),'discovery':r.get('discovery'),
            'commercial_governance':r.get('commercial_governance'),'financial':r.get('financial'),
            'readiness':r.get('customer_report_readiness'),
            'savings_verified':False,'billing_reconciled':False}
