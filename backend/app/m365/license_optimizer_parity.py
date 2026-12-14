from __future__ import annotations
import csv,html,json
from datetime import datetime,timezone
from pathlib import Path
from typing import Any
from .licensing_finops_complete import complete
BASE=Path(__file__).resolve().parents[2];POL=BASE/'data'/'m365_license_policy.json';CAP=BASE/'data'/'m365_sku_capabilities.json';MAIL=BASE/'data'/'m365_shared_mailboxes.json'
def load(p,d):return json.loads(p.read_text(encoding='utf-8-sig')) if p.exists() else d
def build():
 d=complete();policy=load(POL,{});caps=load(CAP,{});mail=load(MAIL,{'state':'NOT_COLLECTED','mailboxes':[]});cand=list(d['optimization']['candidates']);
 for m in mail.get('mailboxes',[]):
  if m.get('has_paid_license'):
   exceptions=[k for k in ('archive_enabled','litigation_hold','retention_hold','advanced_security_required') if m.get(k)]
   cand.append({'type':'SHARED_MAILBOX_WITH_PAID_LICENSE','scope':'MAILBOX','subject':m.get('primary_smtp_address'),'display_name':m.get('display_name'),'confidence':'HIGH' if not exceptions else 'MEDIUM','risk':'MEDIUM','status':'REVIEW','annual_savings':m.get('annual_license_value'),'currency':d['pricing']['currency'],'reason':'Shared mailbox retains a paid licence. Validate mailbox size, archive, hold, security and application dependencies before reclaim.','exceptions':exceptions})
 counts={};[counts.__setitem__(x['type'],counts.get(x['type'],0)+1) for x in cand]
 return {**d,'parity_release':'r12-license-optimizer-parity','policy':policy,'capability_catalogue':{'configured':bool(caps.get('products')),'product_count':len(caps.get('products') or {}),'guardrail':caps.get('guardrail')},'shared_mailboxes':{'state':mail.get('state'),'count':len(mail.get('mailboxes',[])),'licensed_count':sum(1 for x in mail.get('mailboxes',[]) if x.get('has_paid_license'))},'candidate_count':len(cand),'candidate_counts':counts,'candidates':cand,'right_sizing':{'state':'READY' if caps.get('products') and d['pricing']['configured'] else 'CONFIGURATION_REQUIRED','recommendations':[],'reason':'Requires configured capability map and verified prices; observed low usage alone is insufficient.'},'upgrade_paths':{'state':'READY' if caps.get('products') and d['pricing']['configured'] else 'CONFIGURATION_REQUIRED','recommendations':[]},'exports':['CSV','OFFLINE_HTML'],'guardrails':d['guardrails']+['Shared mailbox licences require exception checks.','Capability loss blocks downgrade recommendations.','Reference pricing is labelled estimate and never presented as contract savings.']}
def export(out:Path):
 d=build();out.mkdir(parents=True,exist_ok=True)
 csvp=out/'m365-license-optimization-candidates.csv'
 keys=['type','scope','subject','display_name','confidence','risk','status','annual_savings','currency','reason']
 with csvp.open('w',newline='',encoding='utf-8-sig') as f:w=csv.DictWriter(f,fieldnames=keys);w.writeheader();[w.writerow({k:x.get(k) for k in keys}) for x in d['candidates']]
 rows=''.join(f"<tr><td>{html.escape(str(x.get('type','')))}</td><td>{html.escape(str(x.get('subject','')))}</td><td>{html.escape(str(x.get('confidence','')))}</td><td>{html.escape(str(x.get('risk','')))}</td><td>{html.escape(str(x.get('annual_savings') if x.get('annual_savings') is not None else 'Price required'))}</td><td>{html.escape(str(x.get('reason','')))}</td></tr>" for x in d['candidates'])
 body=f"""<!doctype html><html><head><meta charset='utf-8'><title>CloudOpt M365 Licensing Optimization</title><style>body{{font-family:Segoe UI,Arial;margin:32px;color:#17233a}}h1{{color:#0868d7}}.k{{display:flex;gap:12px}}.k div{{padding:14px;background:#f2f6fb;border-radius:10px}}table{{border-collapse:collapse;width:100%;margin-top:20px}}th,td{{border-bottom:1px solid #ddd;padding:9px;text-align:left}}small{{color:#667}}</style></head><body><h1>CloudOpt Microsoft 365 Licensing Optimization</h1><p>Generated {datetime.now(timezone.utc).isoformat()}</p><div class='k'><div>SKUs <b>{d['sku_count']}</b></div><div>Users <b>{d['user_count']}</b></div><div>Candidates <b>{d['candidate_count']}</b></div><div>Annual opportunity <b>{d['annual_unassigned_capacity_value'] if d['annual_unassigned_capacity_value'] is not None else 'Pricing required'}</b></div></div><table><thead><tr><th>Candidate</th><th>Subject</th><th>Confidence</th><th>Risk</th><th>Opportunity</th><th>Reason</th></tr></thead><tbody>{rows}</tbody></table><p><small>{' · '.join(d['guardrails'])}</small></p></body></html>"""
 htmlp=out/'m365-license-optimization-report.html';htmlp.write_text(body,encoding='utf-8');return {'csv':str(csvp),'html':str(htmlp)}
