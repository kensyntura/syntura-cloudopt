from __future__ import annotations
import csv,json,hashlib
from collections import Counter,defaultdict
from pathlib import Path

RELEASE='CloudOpt Azure 1.0 Native Metric Semantic Compiler'
SCHEMA='cloudopt.azure.native-metric-semantic-compiler.v1'
# These packs are not resource types with the repeated generic performance metric family.
NON_METRIC_PACKS={'entra_rbac','management_governance','defender_security','advisor','cost_management','network_core'}
# These resource types have Azure Monitor namespaces, but exact metric binding must be confirmed from discovered definitions.
RESOURCE_TYPES={
'app_service':'microsoft.web/sites','virtual_machines':'microsoft.compute/virtualmachines','sql_database':'microsoft.sql/servers/databases',
'managed_disks':'microsoft.compute/disks','application_insights':'microsoft.insights/components','log_analytics':'microsoft.operationalinsights/workspaces',
'azure_ai':'microsoft.cognitiveservices/accounts','ddos':'microsoft.network/ddosprotectionplans','public_ip':'microsoft.network/publicipaddresses',
'vnet':'microsoft.network/virtualnetworks','nsg':'microsoft.network/networksecuritygroups'}
ADVISOR={'idle_resource_detection','rightsizing','sku_efficiency'}

def classify(row,args):
    pack=row['service_pack']; metric=args.get('metric','')
    base={'control_id':row['control_id'],'service_pack':pack,'title':row['title'],'original_evaluator':row['Evaluator'],'template_metric':metric,
          'template_args':args,'source_authority':'Microsoft Azure Monitor supported metrics by resource type','source_reference':'https://learn.microsoft.com/azure/azure-monitor/reference/metrics-index','source_version':'live-reference','review_state':'REVIEW_REQUIRED'}
    if metric in ADVISOR:
        base.update(classification='ADVISOR_SEMANTIC',reason='Optimization concept requires Azure Advisor/Cost evidence; it is not approved as a platform metric.',candidate_evaluator='advisor_semantic')
    elif pack in NON_METRIC_PACKS:
        base.update(classification='NOT_APPLICABLE_METRIC',reason='The repeated performance metric template is not a valid native metric contract for this service pack.',candidate_evaluator=None)
    elif pack not in RESOURCE_TYPES:
        base.update(classification='SEMANTIC_DEFINITION_REQUIRED',reason='No resource-type mapping is registered for this service pack.',candidate_evaluator=None)
    else:
        base.update(classification='NATIVE_METRIC_CANDIDATE',reason='Resource type supports Azure Monitor discovery, but exact metric name, unit and aggregation require discovered-definition matching.',candidate_evaluator=row['Evaluator'],resource_type=RESOURCE_TYPES[pack])
    return base

def compile_csv(source:Path,out:Path):
    rows=list(csv.DictReader(source.open(encoding='utf-8-sig',newline=''))); records=[]
    for r in rows:
        try: args=json.loads(r.get('Args') or '{}')
        except Exception: args={}
        records.append(classify(r,args))
    counts=Counter(x['classification'] for x in records)
    duplicate=[k for k,v in Counter(x['control_id'] for x in records).items() if v>1]
    sha=hashlib.sha256(source.read_bytes()).hexdigest()
    doc={'schema':SCHEMA,'release':RELEASE,'source_file':source.name,'source_sha256':sha,'records':len(records),'classification_counts':dict(sorted(counts.items())),'duplicates':duplicate,
         'guardrail':'Compiler classifications do not directly produce PASS, FAIL, or NOT_APPLICABLE. REVIEW_REQUIRED records require evidence-backed approval before registry promotion.',
         'items':records}
    out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(doc,indent=2),encoding='utf-8')
    return doc

if __name__=='__main__':
 import argparse
 p=argparse.ArgumentParser(); p.add_argument('source'); p.add_argument('output'); a=p.parse_args(); d=compile_csv(Path(a.source),Path(a.output)); print(json.dumps({k:d[k] for k in ('records','classification_counts','duplicates')},indent=2))
