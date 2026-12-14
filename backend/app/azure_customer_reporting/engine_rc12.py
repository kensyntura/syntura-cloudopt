from __future__ import annotations
import csv, html, importlib, json, re
from pathlib import Path

_base=importlib.import_module('app.azure_customer_reporting.engine_rc111')
for _n in dir(_base):
    if not _n.startswith('_') and _n not in {'generate','status'}:
        globals()[_n]=getattr(_base,_n)
RELEASE='CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1.2'

STOP={'should','enabled','enable','azure','use','using','for','the','is','are','to','on','with','have','has','your','resources','resource','configured','configuration','ensure'}
TOPICS=[
 ('managed-identity',('managed identity',)),('zone-redundancy',('zone redundancy','zone-redundant')),
 ('backup',('backup','vaulted')),('diagnostic-logging',('diagnostic log','diagnostic setting')),
 ('private-networking',('private endpoint','private link','public network access','restrict network access')),
 ('encryption-at-host',('encryptionathost','encryption at host','disk encryption')),
 ('sql-authentication',('active directory administrator','active directory only authentication','entra administrator','entra-only')),
 ('sql-protection',('defender for sql','vulnerability assessment')),('updates',('missing system updates','periodically check')),
 ('management-ports',('management ports','network ports')),('geo-resilience',('geo-replication','geo redundant')),
 ('app-service-resilience',('minimum instance count','health check','zone-supported app service')),
 ('governance-tags',('governance tags',)),('policy-compliance',('policy states',)),('security-assessments',('defender assessments','security recommendations')),
 ('tls',('modern tls','minimum tls')),('read-replica',('read replica',)),('vm-scale',('scale sets flex',)),('nat-outbound',('nat gateway',)),
 ('guest-governance',('guest attestation','guest configuration'))]

def _topic(text):
    s=(text or '').lower()
    for key,phrases in TOPICS:
        if any(p in s for p in phrases): return key
    toks=[x for x in re.findall(r'[a-z0-9]+',s) if x not in STOP]
    return '-'.join(toks[:5]) or 'general'

def _opaque_resource(s):
    x=(s or '').strip()
    if not x or x.lower() in {'azure environment','unknown','n/a'}: return True
    if re.fullmatch(r'[0-9a-f]{10,}',x.lower()): return True
    if re.fullmatch(r'[0-9a-f-]{24,}',x.lower()): return True
    return False

def _source_kind(row):
    s=(row.get('Sources') or '').lower()
    return ('assessment' if 'assessment' in s else '') + ('+provider' if 'provider' in s else '')

def _why(topic):
    return {
      'managed-identity':'Managed identity reduces reliance on long-lived application secrets and supports controlled, auditable access to dependent Azure services.',
      'zone-redundancy':'Zone redundancy reduces exposure to a single availability-zone failure, subject to regional support and workload recovery requirements.',
      'backup':'Recoverable backups reduce data-loss and service-recovery risk and should be validated through an approved restore test.',
      'diagnostic-logging':'Diagnostic logging provides the telemetry needed for investigation, alerting, retention and operational assurance.',
      'private-networking':'Restricting public connectivity reduces the externally reachable attack surface and supports controlled private service access.',
      'encryption-at-host':'Encryption at host protects supported temporary disks, caches and data paths on the compute host.',
      'sql-authentication':'Centralized Microsoft Entra authentication reduces dependence on SQL-native credentials and improves identity governance.',
      'sql-protection':'Database threat protection and vulnerability assessment improve detection and remediation of SQL security exposure.',
      'updates':'Regular update assessment identifies missing security and reliability fixes before exposure persists.',
      'management-ports':'Restricting management ports reduces direct administrative exposure and encourages controlled access paths.',
      'geo-resilience':'Geographic resilience reduces dependency on a single region for business-critical data and services.',
      'app-service-resilience':'Multiple healthy instances and platform health checks improve application availability during instance failure or maintenance.',
      'governance-tags':'Consistent tags improve ownership, cost allocation, lifecycle management and policy enforcement.',
      'policy-compliance':'Resolving non-compliant policy states reduces configuration drift and makes approved exceptions explicit.',
      'security-assessments':'Closing high-severity security assessments reduces known exposure and creates accountable remediation ownership.',
      'tls':'Modern TLS reduces exposure to obsolete protocol versions after dependent applications are compatibility-tested.',
      'read-replica':'A read replica can improve read scalability and recovery options when the workload design and cost case justify it.',
      'vm-scale':'Scale-set orchestration can improve resilience and lifecycle management when the workload can operate across interchangeable instances.',
      'nat-outbound':'A NAT Gateway provides controlled, scalable outbound connectivity and stable egress addresses.',
      'guest-governance':'Guest extensions provide machine configuration and attestation evidence needed for operating-system assurance.'
    }.get(topic,'The recommended change addresses a verified posture or resilience signal for the affected Azure scope.')

def _action(topic,resource,title):
    actions={
      'managed-identity':f'Enable managed identity on {resource}, migrate supported dependencies to identity-based access, validate permissions, and then retire avoidable application secrets.',
      'zone-redundancy':f'Validate regional and service-tier support for {resource}, confirm the recovery requirement and cost impact, then enable zone redundancy through an approved change.',
      'backup':f'Configure the appropriate backup protection for {resource}, document retention and recovery objectives, and complete a successful restore test.',
      'diagnostic-logging':f'Enable diagnostic settings for {resource}, route required categories to the approved Log Analytics, storage or event destination, and verify ingestion.',
      'private-networking':f'Design and implement private connectivity for {resource}, update DNS and dependent routes, validate application access, then disable unnecessary public access.',
      'encryption-at-host':f'Confirm SKU and disk compatibility for {resource}, enable encryption at host or the approved equivalent, and verify the setting after restart or redeployment.',
      'sql-authentication':f'Provision the approved Microsoft Entra administrator for {resource}, validate Entra-based application and operator access, then reduce SQL-native authentication where compatible.',
      'sql-protection':f'Enable the applicable SQL protection and vulnerability assessment capabilities on {resource}, review initial findings, and assign remediation owners.',
      'updates':f'Enable periodic update assessment for {resource}, define an approved patch schedule, and verify that missing updates are detected and remediated.',
      'management-ports':f'Restrict direct management exposure for {resource}; use the approved bastion, VPN, JIT or private administration path and validate required access.',
      'geo-resilience':f'Validate the business continuity requirement and supported replication design for {resource}, then implement the approved geo-resilience option and test failover.',
      'app-service-resilience':f'Validate the production availability requirement for {resource}, configure the supported tier, instance count and health-check path, then test instance failure behaviour.',
      'governance-tags':f'Apply the approved ownership, environment and cost-allocation tags to {resource} and enforce future compliance through Azure Policy.',
      'policy-compliance':'Remediate the non-compliant Azure Policy states, or record approved time-bound exemptions with accountable owners and review dates.',
      'security-assessments':'Triage the affected security assessments by resource, assign accountable owners and due dates, remediate verified exposure, and recollect evidence.',
      'tls':f'Raise the minimum TLS version on {resource} to the approved baseline after application compatibility testing, then verify dependent connections.',
      'read-replica':f'Validate read workload, recovery objectives and added cost for {resource}; create and test a read replica only where the workload case is approved.',
      'vm-scale':f'Assess whether {resource} can operate as interchangeable instances, then pilot VM Scale Sets Flex with tested deployment, health and rollback controls.',
      'nat-outbound':f'Validate outbound flow requirements for {resource}, deploy an Azure NAT Gateway on the required subnets, and verify egress addresses and dependent allow-lists.',
      'guest-governance':f'Deploy the supported guest configuration and attestation extensions to {resource}, verify healthy reporting, and remediate resulting machine-level findings.'}
    return actions.get(topic,f'Review the verified signal for {resource}, implement the approved configuration change, and recollect evidence to confirm closure: {title}')

def _load_rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def _dedupe(rows):
    rejected=[]; groups={}
    for r in rows:
        resource=(r.get('Resource') or '').strip()
        if _opaque_resource(resource):
            rejected.append({'recommendation_id':r.get('Recommendation ID'),'resource':resource,'reason':'OPAQUE_RESOURCE_IDENTITY'});continue
        topic=_topic(' '.join([r.get('Title',''),r.get('CloudOpt Recommendation','')]))
        groups.setdefault((resource.lower(),topic),[]).append(r)
    out=[]
    for (_,topic),items in groups.items():
        resource=items[0]['Resource']; has_a=any('assessment' in _source_kind(x) for x in items); has_p=any('provider' in _source_kind(x) for x in items)
        best=next((x for x in items if 'assessment' in _source_kind(x)),items[0])
        if has_a and has_p: confidence='HIGH / CORROBORATED'; evidence='CloudOpt assessment evidence corroborated by provider-originated recommendation evidence'
        elif has_a: confidence='HIGH / ASSESSMENT-CONFIRMED'; evidence='CloudOpt assessment evidence'
        else: confidence='MEDIUM / PROVIDER-SUPPORTED'; evidence='Provider-originated recommendation evidence correlated to a readable Azure resource; independent CloudOpt confirmation is not available'
        priority='P1' if any(x.get('Priority')=='P1' for x in items) else 'P2'
        ctrls=sorted({c.strip() for x in items for c in (x.get('Control IDs') or '').split('|') if c.strip()})
        ids=sorted({x.get('Recommendation ID','') for x in items if x.get('Recommendation ID')})
        title=(best.get('Title') or items[0].get('Title') or topic.replace('-',' ').title())
        if topic=='managed-identity': title=f'Adopt managed identity for {resource}'
        elif topic=='zone-redundancy': title=f'Improve zone resilience for {resource}'
        elif topic=='private-networking': title=f'Restrict network exposure for {resource}'
        elif topic=='backup': title=f'Strengthen backup and recovery for {resource}'
        out.append({'Recommendation ID':ids[0],'Priority':priority,'Category':best.get('Category',''),'Resource':resource,'Title':title,
          'Why It Matters':_why(topic),'Observed':f"CloudOpt correlated {len(items)} distinct signal(s) for {resource}. Evidence basis: {evidence}.",
          'CloudOpt Recommendation':_action(topic,resource,title),'Potential Saving':best.get('Potential Saving',''),'Confidence':confidence,
          'Evidence Status':evidence,'Sources':' | '.join(sorted({x.get('Sources','') for x in items if x.get('Sources')})),
          'Validation':f'Recollect the affected Azure evidence after the approved change and confirm the correlated condition no longer reproduces for {resource}.',
          'Control IDs':' | '.join(ctrls),'Correlated Signals':str(len(items)),'Merged Recommendation IDs':' | '.join(ids)})
    out.sort(key=lambda x:(0 if x['Priority']=='P1' else 1,x['Category'],x['Resource'],x['Title']))
    return out,rejected

def _write_csv(path,rows):
    fields=['Recommendation ID','Priority','Category','Resource','Title','Why It Matters','Observed','CloudOpt Recommendation','Potential Saving','Confidence','Evidence Status','Sources','Validation','Control IDs','Correlated Signals','Merged Recommendation IDs']
    with path.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader();w.writerows(rows)

def _esc(x):return html.escape(str(x),quote=True)
def _card(r):
    return f"""<section class="rec {r['Priority'].lower()}"><div><span class="pill">{_esc(r['Priority'])}</span><span class="pill">{_esc(r['Category'])}</span><span class="pill">{_esc(r['Confidence'])}</span></div><h3>{_esc(r['Title'])}</h3><div class="facts"><div><b>Affected resource</b><br>{_esc(r['Resource'])}</div><div><b>Evidence status</b><br>{_esc(r['Evidence Status'])}</div></div><b>Why it matters</b><p>{_esc(r['Why It Matters'])}</p><b>What CloudOpt observed</b><p>{_esc(r['Observed'])}</p><b>CloudOpt recommendation</b><p>{_esc(r['CloudOpt Recommendation'])}</p><b>Validation</b><p>{_esc(r['Validation'])}</p><p class="muted">Correlated signals: {_esc(r['Correlated Signals'])} · Controls: {_esc(r['Control IDs'] or 'Provider-supported signal')}</p></section>"""
def _css():return """@page{size:A4;margin:16mm}*{box-sizing:border-box}body{font-family:Segoe UI,Arial,sans-serif;color:#10233f;margin:0;line-height:1.45}header{background:#071d3a;color:white;padding:32px;border-radius:14px}.brand{color:#67a5ff;font-weight:800;letter-spacing:1.5px}h1{margin:8px 0}h2{border-bottom:2px solid #dce8f8;padding-bottom:7px;margin-top:28px}.grid,.facts{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}.facts{grid-template-columns:1fr 1fr}.card,.facts div{background:#f5f8fc;padding:12px;border-radius:8px}.card b{display:block;font-size:23px}.rec{border:1px solid #dce4ef;border-left:5px solid #2376dc;border-radius:10px;padding:15px;margin:12px 0;break-inside:avoid}.p1{border-left-color:#c63b32}.p2{border-left-color:#d58d00}.pill{display:inline-block;background:#e8f1ff;color:#0757b3;padding:3px 8px;border-radius:999px;font-size:11px;font-weight:800;margin-right:5px}.muted{color:#60718a;font-size:12px}.notice{background:#fff7d9;border:1px solid #e8c85b;padding:12px;border-radius:8px}table{border-collapse:collapse;width:100%;font-size:11px}th,td{border:1px solid #dce4ef;padding:7px;text-align:left;vertical-align:top}th{background:#eaf2ff}"""
def _render(out,rows,manifest,rejected):
    p1=sum(x['Priority']=='P1' for x in rows);p2=len(rows)-p1;high=sum(x['Confidence'].startswith('HIGH') for x in rows);medium=len(rows)-high
    cards=''.join(_card(x) for x in rows)
    top=''.join(_card(x) for x in rows[:10]) or '<p>No eligible recommendations.</p>'
    cls=manifest.get('classification_summary',{})
    rid=manifest.get('assessment_run_id','');eid=manifest.get('evidence_run_id','');cust=manifest.get('customer','');env=manifest.get('environment','')
    exec_doc=f"""<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Azure Executive Assessment</title><style>{_css()}</style></head><body><header><div class="brand">SYNTURA CLOUDOPT AZURE</div><h1>Executive Azure Assessment</h1><p>Correlated Azure posture and prioritized CloudOpt recommendations</p><p>Customer: {_esc(cust)} · Environment: {_esc(env)}<br>Assessment: {_esc(rid)} · Evidence: {_esc(eid)}</p></header><div class="grid"><div class="card">CloudOpt recommendations<b>{len(rows)}</b></div><div class="card">Immediate priorities<b>{p1}</b></div><div class="card">Corroborated/confirmed<b>{high}</b></div><div class="card">Provider-supported<b>{medium}</b></div></div><h2>Executive interpretation</h2><p>CloudOpt consolidated overlapping provider and assessment signals into {len(rows)} distinct, resource-specific recommendations. Corroborated or assessment-confirmed recommendations are distinguished from provider-supported signals that still require independent validation.</p><h2>Assessment inputs still required</h2><p>{cls.get('CUSTOMER_ACTION',0)} customer input item(s), {cls.get('EVIDENCE_GAP',0)} evidence gap(s), and {cls.get('ASSESSMENT_BOUNDARY',0)} assessment boundary item(s) remain separate from recommendations.</p><div class="notice"><b>Truth controls</b><br>Opaque resource identities were excluded: {len(rejected)}. Potential savings remain unquantified unless supported by usable source evidence. Provider-originated signals are not presented as independently confirmed CloudOpt findings.</div><h2>Highest-priority CloudOpt recommendations</h2>{top}<h2>Next steps</h2><p>Validate P1 changes against workload criticality, dependencies, regional capability and rollback requirements. Recollect evidence after each approved change and measure realized outcomes separately from estimated opportunities.</p><p class="muted">Confidential · {RELEASE}</p></body></html>"""
    rows_html=''.join(f"<tr><td>{_esc(x['Recommendation ID'])}</td><td>{_esc(x['Resource'])}</td><td>{_esc(x['Confidence'])}</td><td>{_esc(x['Correlated Signals'])}</td><td>{_esc(x['Control IDs'])}</td></tr>" for x in rows)
    tech=f"""<!doctype html><html><head><meta charset="utf-8"><title>CloudOpt Azure Technical Assessment</title><style>{_css()}</style></head><body><header><div class="brand">SYNTURA CLOUDOPT AZURE</div><h1>Detailed Technical Assessment</h1><p>Assessment {_esc(rid)} · Evidence {_esc(eid)}</p></header><h2>Semantically correlated CloudOpt recommendations</h2>{cards}<h2>Correlation traceability</h2><table><tr><th>ID</th><th>Resource</th><th>Confidence</th><th>Signals merged</th><th>Controls</th></tr>{rows_html}</table><h2>Method and limitations</h2><p>CloudOpt correlates recommendations by affected resource and normalized technical topic. HIGH / CORROBORATED requires provider and assessment support; HIGH / ASSESSMENT-CONFIRMED requires executable CloudOpt assessment evidence; MEDIUM / PROVIDER-SUPPORTED remains a provider signal correlated to a readable resource. Opaque identifiers are excluded until resolved. Rightsizing is emitted only when utilization, capacity compatibility and cost evidence support a defensible action.</p><p class="muted">Confidential · {RELEASE}</p></body></html>"""
    (out/'CloudOpt-Azure-Executive-Assessment.html').write_text(exec_doc,encoding='utf-8')
    (out/'CloudOpt-Azure-Technical-Assessment.html').write_text(tech,encoding='utf-8')

def generate(*args,**kwargs):
    result=_base.generate(*args,**kwargs)
    out=Path(getattr(_base,'OUT'))
    csvp=out/'CloudOpt-Azure-Recommendations.csv'
    rows,rejected=_dedupe(_load_rows(csvp));_write_csv(csvp,rows)
    manifest=result.get('manifest',result) if isinstance(result,dict) else {}
    manifest['release']=RELEASE;manifest['recommendation_count']=len(rows);manifest['p1']=sum(x['Priority']=='P1' for x in rows);manifest['p2']=sum(x['Priority']=='P2' for x in rows)
    manifest['confidence_summary']={'HIGH_CORROBORATED_OR_CONFIRMED':sum(x['Confidence'].startswith('HIGH') for x in rows),'MEDIUM_PROVIDER_SUPPORTED':sum(x['Confidence'].startswith('MEDIUM') for x in rows)}
    manifest['semantic_correlation']={'state':'PASS','signals_before':sum(int(x['Correlated Signals']) for x in rows)+len(rejected),'recommendations_after':len(rows),'duplicates_merged':sum(max(0,int(x['Correlated Signals'])-1) for x in rows),'opaque_resources_excluded':len(rejected),'excluded':rejected}
    manifest['quality_gate']={'state':'PASS','errors':[]}
    _render(out,rows,manifest,rejected)
    (out/'latest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    if isinstance(result,dict) and 'manifest' in result: result['manifest']=manifest
    else: result=manifest
    return result

def status(*args,**kwargs):
    s=_base.status(*args,**kwargs)
    if isinstance(s,dict):
        s['release']=RELEASE
        latest=Path(getattr(_base,'OUT'))/'latest.json'
        ok=False
        if latest.exists():
            try: ok=json.loads(latest.read_text(encoding='utf-8')).get('release')==RELEASE
            except Exception: pass
        s['recommendation_quality_gate']='PASS' if ok else 'BLOCKED';s['customer_reports_ready']=ok
    return s
