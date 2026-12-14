from __future__ import annotations
import json
from pathlib import Path
from typing import Any

SCHEMA = 'cloudopt.azure.authoritative-semantic-enrichment.v1'
RELEASE = 'CloudOpt Azure 1.0 Authoritative Semantic Enrichment Engine'
EXECUTABLE_TYPES = {'metric_percentile','metric_threshold','utilization_threshold','property_threshold','related_resource_exists','related_resource_count','rbac_scope','privileged_access','network_rule_policy'}


def _read(path: Path, default: Any):
    if not path.exists(): return default
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _norm_operator(value):
    op = str(value or '').strip().lower()
    return {'<':'lt','<=':'lte','>':'gt','>=':'gte','==':'eq'}.get(op, op)


def validate_definition(row: dict) -> tuple[bool,list[str]]:
    missing=[]
    for k in ('control_id','semantic_type','source_authority','source_reference','source_version','review_state'):
        if not row.get(k): missing.append(k)
    st=str(row.get('semantic_type') or '')
    if st in {'metric_percentile','metric_threshold','utilization_threshold'}:
        for k in ('metric','operator','threshold','unit','aggregation','window','resource_type'):
            if row.get(k) in (None,''): missing.append(k)
        if _norm_operator(row.get('operator')) not in {'lt','lte','gt','gte','eq'}: missing.append('operator_supported')
    elif st=='property_threshold':
        for k in ('property_path','operator','threshold','resource_type'):
            if row.get(k) in (None,''): missing.append(k)
    elif st in {'related_resource_exists','related_resource_count'}:
        if not row.get('related_types'): missing.append('related_types')
    elif st in {'rbac_scope','privileged_access','network_rule_policy'}:
        if not row.get('deterministic_criterion'): missing.append('deterministic_criterion')
    return not missing, sorted(set(missing))


def load_registry(path: Path):
    raw=_read(path, {})
    rows=raw.get('definitions') if isinstance(raw,dict) else raw
    rows=rows or []
    index={}; duplicate=[]; invalid=[]; executable=[]
    for row in rows:
        cid=str(row.get('control_id') or '')
        if cid in index: duplicate.append(cid); continue
        ok,missing=validate_definition(row)
        clean=dict(row); clean['operator']=_norm_operator(clean.get('operator'))
        clean['_valid']=ok; clean['_missing']=missing
        index[cid]=clean
        if not ok: invalid.append({'control_id':cid,'missing':missing})
        elif str(clean.get('review_state')).upper()=='APPROVED' and clean.get('semantic_type') in EXECUTABLE_TYPES: executable.append(cid)
    quality={'schema':SCHEMA,'definitions':len(rows),'unique_definitions':len(index),'duplicates':sorted(set(duplicate)),'invalid':invalid,'approved_executable':len(executable),'reconciled':len(rows)==len(index) and not invalid}
    return index,quality


def enrich_control(control: dict, definition: dict|None):
    if not definition: return control, 'SEMANTIC_DEFINITION_REQUIRED'
    if not definition.get('_valid'): return control, 'SEMANTIC_DEFINITION_INVALID'
    if str(definition.get('review_state') or '').upper()!='APPROVED': return control, 'SEMANTIC_DEFINITION_NOT_APPROVED'
    st=definition.get('semantic_type'); args={}
    if st in {'metric_percentile','metric_threshold','utilization_threshold'}:
        args={'metric':definition['metric'],'operator':definition['operator'],'threshold':definition['threshold'],'unit':definition['unit'],'aggregation':definition['aggregation'],'window':definition['window'],'resource_type':definition['resource_type']}
        if definition.get('percentile') is not None: args['percentile']=definition['percentile']
    elif st=='property_threshold':
        args={'path':definition['property_path'],'operator':definition['operator'],'threshold':definition['threshold'],'resource_type':definition['resource_type']}
    elif st in {'related_resource_exists','related_resource_count'}:
        args={'related_types':definition['related_types']}
        if definition.get('minimum') is not None: args['minimum']=definition['minimum']
    else:
        args={'deterministic_criterion':definition.get('deterministic_criterion'),'semantic_definition':{k:v for k,v in definition.items() if not k.startswith('_')}}
    out=dict(control); out['evaluator']={'type':st,'args':args,'semantic_provenance':{'source_authority':definition['source_authority'],'source_reference':definition['source_reference'],'source_version':definition['source_version'],'confidence':definition.get('confidence'),'review_state':definition['review_state']}}
    return out, 'AUTHORITATIVE_SEMANTIC_ENRICHED'
