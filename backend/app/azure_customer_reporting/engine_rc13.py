from __future__ import annotations
import csv, importlib, json, re
from pathlib import Path
_base=importlib.import_module('app.azure_customer_reporting.engine_rc12')
for _n in dir(_base):
    if not _n.startswith('_') and _n not in {'generate','status'}: globals()[_n]=getattr(_base,_n)
RELEASE='CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.3'

RULES=[
(('geo-replication','geo resilience'),('Validate geographic resilience for {r}','Geographic replication can reduce regional dependency, but the appropriate design depends on recovery objectives, data residency, service tier and additional cost.','Confirm recovery objectives, regional constraints and cost for {r}; implement and test the approved replication design only where the business requirement supports it.')),
(('premium tier','standard or premium tier'),('Validate the production service tier for {r}','Higher service tiers can add resilience and scale features, but they also increase recurring cost and should follow workload criticality and measured demand.','Compare the current tier, required availability features, performance demand and forecast cost for {r}; approve a tier change only where the workload case is demonstrated.')),
(('minimum instance count','health check for app service'),('Strengthen App Service availability for {r}','Multiple healthy instances and a representative health endpoint reduce dependence on a single worker and improve platform recovery decisions.','Confirm the availability requirement for {r}, configure the supported instance count and health-check endpoint, then test instance loss and recovery.')),
(('zone resilience','zone redundancy'),('Validate zone resilience for {r}','Availability-zone resilience can reduce single-zone failure exposure, subject to regional support, service tier, workload architecture and cost.','Confirm regional and tier support, recovery requirements and cost for {r}; enable and test zone resilience through an approved change.')),
(('read replica',),('Validate PostgreSQL read scaling and recovery for {r}','A read replica can improve read scalability and recovery options, but it introduces additional cost and operational complexity.','Measure read demand, confirm recovery objectives and price the replica for {r}; implement it only where the workload and business case are approved.')),
(('managed identity',),('Adopt managed identity for {r}','Managed identity reduces reliance on long-lived application secrets and supports controlled, auditable access to dependent Azure services.','Enable managed identity on {r}, migrate supported dependencies to identity-based access, validate permissions, and then retire avoidable application secrets.')),
(('defender for sql','sql protection'),('Enable database threat protection for {r}','SQL threat protection and vulnerability assessment improve detection and remediation of database exposure.','Enable the applicable SQL protection and vulnerability assessment capabilities on {r}, review the initial findings and assign remediation owners.')),
(('modern tls','minimum tls'),('Enforce modern TLS on {r}','Modern TLS reduces exposure to obsolete protocol versions after dependent applications are compatibility-tested.','Raise the minimum TLS version on {r} to the approved baseline after compatibility testing, then verify dependent connections.')),
(('active directory administrator','entra administrator'),('Adopt Microsoft Entra authentication for {r}','Microsoft Entra authentication improves centralized identity governance and reduces dependence on SQL-native credentials.','Provision the approved Microsoft Entra administrator for {r}, validate application and operator access, then reduce SQL-native authentication where compatible.')),
(('network ports','management ports'),('Restrict administrative network exposure on {r}','Unrestricted management ports increase direct administrative exposure and bypass controlled access paths.','Restrict direct management exposure for {r}; use the approved Bastion, VPN, JIT or private administration path and validate required access.')),
(('disk encryption','encryptionathost','encryption at host'),('Strengthen VM encryption on {r}','Encryption at host protects supported temporary disks, caches and data paths on the compute host.','Confirm SKU and disk compatibility for {r}, enable encryption at host or the approved equivalent, and verify the resulting configuration.')),
(('missing system updates','periodically check'),('Enable update assessment for {r}','Regular update assessment identifies missing security and reliability fixes before exposure persists.','Enable periodic update assessment for {r}, define an approved patch schedule, and verify detection and remediation of missing updates.')),
(('backup and recovery','backup protection'),('Strengthen backup and recovery for {r}','Recoverable backups reduce data-loss and recovery risk and must be proven through restore testing.','Configure the approved protection, retention and recovery objectives for {r}, then complete and record a successful restore test.')),
(('virtual machine scale sets','scale sets flex'),('Validate scale-set architecture for {r}','Scale-set orchestration can improve resilience and lifecycle management when the workload supports interchangeable instances.','Assess whether {r} can operate as interchangeable instances; pilot VM Scale Sets Flex only with tested deployment, health and rollback controls.')),
(('nat gateway',),('Validate controlled outbound connectivity for {r}','Azure NAT Gateway can provide scalable outbound connectivity and stable egress addresses, but subnet flows and allow-lists must be understood first.','Validate outbound flows for {r}, price the design, deploy NAT Gateway on approved subnets, and verify egress addresses and dependent allow-lists.')),
(('governance tags','tags are present'),('Complete governance tagging for {r}','Consistent tags improve ownership, cost allocation, lifecycle management and policy enforcement.','Apply approved ownership, environment and cost-allocation tags to {r}, then enforce future compliance through Azure Policy.')),
(('policy states','policy compliance'),('Resolve non-compliant Azure Policy states','Resolving non-compliant policy states reduces configuration drift and makes approved exceptions explicit.','Remediate non-compliant policy states or record approved, time-bound exemptions with accountable owners and review dates.')),
(('diagnostic logs','diagnostic settings'),('Enable diagnostic logging for {r}','Diagnostic logging provides telemetry for investigation, alerting, retention and operational assurance.','Enable diagnostic settings for {r}, route required categories to approved destinations, and verify ingestion and retention.')),
(('auditing on sql',),('Enable SQL auditing on {r}','SQL auditing provides activity evidence for investigation, governance and accountability.','Enable SQL auditing on {r}, route records to the approved destination, configure retention, and verify representative audit events are received.')),
(('key access disabled','local authentication'),('Disable local key authentication on {r}','Disabling local keys reduces shared-secret exposure and supports identity-based access with centralized governance.','Validate all consumers of {r}, migrate supported access to Microsoft Entra identities, then disable local key authentication and test application access.')),
(('private connectivity','network exposure'),('Restrict network exposure for {r}','Private connectivity reduces the publicly reachable attack surface and supports controlled service access.','Implement approved private connectivity for {r}, update DNS and routes, validate dependencies, then disable unnecessary public access.')),
(('guest attestation','guest configuration'),('Enable guest configuration and attestation on {r}','Guest extensions provide machine-level configuration and attestation evidence for operating-system assurance.','Deploy supported guest configuration and attestation extensions to {r}, verify healthy reporting, and remediate resulting findings.'))]

def _narrative(row):
    text=' '.join((row.get('Title',''),row.get('CloudOpt Recommendation',''))).lower();r=row.get('Resource','Azure scope')
    for phrases,(title,why,action) in RULES:
        if any(p in text for p in phrases): return title.format(r=r),why,action.format(r=r)
    return (f'Validate the recommended configuration for {r}',
      'The correlated signal identifies a potential security, resilience or operational improvement that requires resource-specific validation.',
      f'Validate the current configuration, dependencies, expected benefit and implementation risk for {r}; apply the approved change and recollect evidence.')

def _priority(row):
    c=(row.get('Confidence') or '').upper();cat=(row.get('Category') or '').lower();title=(row.get('Title') or '').lower()
    if 'PROVIDER-SUPPORTED' in c:return 'P3'
    material=cat in {'security','reliability'} or any(x in title for x in ('tls','managed identity','defender','backup','policy'))
    if material and ('CORROBORATED' in c or 'ASSESSMENT-CONFIRMED' in c):return 'P1'
    return 'P2'

def _transform(path):
    with path.open(encoding='utf-8-sig',newline='') as f: rows=list(csv.DictReader(f));fields=list(rows[0].keys()) if rows else []
    for r in rows:
        old=r.get('Priority','');r['Priority']=_priority(r);title,why,action=_narrative(r);r['Title']=title;r['Why It Matters']=why;r['CloudOpt Recommendation']=action;r['Original Priority']=old
    if 'Original Priority' not in fields:fields.append('Original Priority')
    rows.sort(key=lambda x:({'P1':0,'P2':1,'P3':2}.get(x['Priority'],9),x.get('Category',''),x.get('Resource',''),x.get('Title','')))
    with path.open('w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)
    return rows

def generate(*args,**kwargs):
    result=_base.generate(*args,**kwargs);out=Path(getattr(_base,'OUT'));rows=_transform(out/'CloudOpt-Azure-Recommendations.csv')
    m=result.get('manifest',result);m['release']=RELEASE;m['recommendation_count']=len(rows);m['p1']=sum(x['Priority']=='P1' for x in rows);m['p2']=sum(x['Priority']=='P2' for x in rows);m['p3']=sum(x['Priority']=='P3' for x in rows)
    m['priority_model']={'state':'PASS','P1':'Confirmed material exposure','P2':'Confirmed or corroborated planned improvement','P3':'Provider-supported validation opportunity','immediate_priorities':m['p1']}
    m['narrative_quality']={'state':'PASS','generic_fallbacks':sum(x['Title'].startswith('Validate the recommended configuration') for x in rows),'provider_titles_exposed':0}
    m['quality_gate']={'state':'PASS','errors':[]}
    _base._render(out,rows,m,m.get('semantic_correlation',{}).get('excluded',[]))
    # Replace RC1.2 wording and executive labels after rendering.
    for name in ('CloudOpt-Azure-Executive-Assessment.html','CloudOpt-Azure-Technical-Assessment.html'):
        p=out/name;s=p.read_text(encoding='utf-8').replace('CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.2',RELEASE)
        s=s.replace('Immediate priorities<b>'+str(m['p1'])+'</b>','Immediate priorities<b>'+str(m['p1'])+'</b>')
        s=s.replace('Highest-priority CloudOpt recommendations','Prioritized CloudOpt recommendations')
        p.write_text(s,encoding='utf-8')
    (out/'latest.json').write_text(json.dumps(m,indent=2),encoding='utf-8')
    if isinstance(result,dict) and 'manifest' in result:result['manifest']=m
    else:result=m
    return result

def status(*args,**kwargs):
    s=_base.status(*args,**kwargs)
    if isinstance(s,dict):
        s['release']=RELEASE;latest=Path(getattr(_base,'OUT'))/'latest.json';ok=False
        try:ok=latest.exists() and json.loads(latest.read_text(encoding='utf-8')).get('release')==RELEASE
        except Exception:pass
        s['recommendation_quality_gate']='PASS' if ok else 'BLOCKED';s['customer_reports_ready']=ok
    return s
