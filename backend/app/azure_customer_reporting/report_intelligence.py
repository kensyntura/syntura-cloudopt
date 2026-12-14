from __future__ import annotations
import csv,json
from collections import Counter,defaultdict
from pathlib import Path

def _int(v):
 try:return int(float(v or 0))
 except:return 0

def evidence_inventory(out:Path):
 p=out/'CloudOpt-Azure-Evidence-Appendix.csv'; rows=list(csv.DictReader(p.open(encoding='utf-8-sig'))) if p.exists() else []
 result=[]
 for r in rows:
  domain=r.get('Evidence Domain') or r.get('Domain') or ''
  result.append({'domain':domain.replace('_',' ').title(),'key':domain,'state':r.get('State',''),'records':_int(r.get('Records')),'error':r.get('Error','')})
 return result

def _walk(obj):
 if isinstance(obj,dict):
  yield obj
  for v in obj.values():yield from _walk(v)
 elif isinstance(obj,list):
  for v in obj:yield from _walk(v)

def _assessment_candidates(root:Path):
 pats=['backend/data/**/assessment.json','backend/data/**/latest.json','backend/data/**/live*.json']
 files=[]
 for pat in pats:
  for p in root.glob(pat):
   try:
    if p.is_file() and p.stat().st_size<50_000_000:files.append(p)
   except:pass
 return sorted(set(files),key=lambda p:p.stat().st_mtime,reverse=True)[:12]

def assessment_posture(root:Path):
 valid={'PASS','FAIL','PARTIAL','NOT_APPLICABLE','NOT_COLLECTED','PERMISSION_REQUIRED','BLOCKED'};seen={};source=''
 for p in _assessment_candidates(root):
  try:data=json.loads(p.read_text(encoding='utf-8-sig'))
  except:continue
  local=0
  for d in _walk(data):
   state=str(d.get('result') or d.get('outcome') or d.get('status') or d.get('state') or '').upper()
   cid=str(d.get('control_id') or d.get('controlId') or d.get('id') or '')
   if state not in valid or not cid:continue
   cat=str(d.get('category') or d.get('pillar') or d.get('domain') or d.get('control_family') or 'Other').replace('_',' ')
   if cid not in seen:seen[cid]=(cat,state);local+=1
  if local>=20:source=str(p);break
 counts=defaultdict(Counter)
 for cat,state in seen.values():counts[cat][state]+=1
 rows=[]
 for cat,c in sorted(counts.items(),key=lambda x:(-sum(x[1].values()),x[0])):
  rows.append({'domain':cat,'pass':c['PASS'],'fail':c['FAIL'],'partial':c['PARTIAL'],'not_applicable':c['NOT_APPLICABLE'],'verification':c['NOT_COLLECTED']+c['PERMISSION_REQUIRED']+c['BLOCKED'],'evaluated':sum(c.values())})
 return {'source':source,'controls':len(seen),'domains':rows}

def cost_intelligence(out:Path,recommendations:list[dict]):
 inv=evidence_inventory(out);cost_records=sum(x['records'] for x in inv if x['key'].lower()=='cost' and x['state']=='COLLECTED');monitor_records=sum(x['records'] for x in inv if x['key'].lower()=='monitor' and x['state']=='COLLECTED')
 vals=[]
 for r in recommendations:
  raw=str(r.get('Potential Saving') or '').strip().replace(',','').replace('$','').replace('£','').replace('€','')
  try:
   if raw:vals.append(float(raw))
  except:pass
 return {'cost_records':cost_records,'monitor_records':monitor_records,'validated_saving_count':len(vals),'validated_saving_total':sum(vals) if vals else None,'state':'VALIDATED_SAVINGS_AVAILABLE' if vals else ('COST_EVIDENCE_COLLECTED_SAVINGS_NOT_YET_VALIDATED' if cost_records else 'COST_EVIDENCE_NOT_AVAILABLE')}

def roadmap(recs:list[dict]):
 p1=[r for r in recs if r.get('Priority')=='P1'];p3=[r for r in recs if r.get('Priority')=='P3'];sec=[r for r in p3 if (r.get('Category') or '').lower()=='security'];rel=[r for r in p3 if (r.get('Category') or '').lower() in {'reliability','highavailability','high availability'}]
 return [
 {'horizon':'0-30 days','focus':'Confirmed priorities','items':len(p1),'action':'Assign owners, remediate the confirmed conditions through approved change control, then recollect Azure evidence.'},
 {'horizon':'30-60 days','focus':'Security validation','items':len(sec),'action':'Validate provider-supported security opportunities against application dependencies, identity design and network requirements before implementation.'},
 {'horizon':'30-90 days','focus':'Reliability validation','items':len(rel),'action':'Validate resilience, backup, recovery, service-tier and architecture opportunities against recovery objectives, regional capability and cost.'},
 {'horizon':'Continuous','focus':'Evidence and benefit measurement','items':len(p3),'action':'Close material evidence gaps, reassess after approved changes, and report realized benefit separately from estimated opportunity.'}]

def build_report_intelligence(root:Path,out:Path,recommendations:list[dict]):
 inv=evidence_inventory(out);by_state=Counter(x['state'] for x in inv);estate={x['key']:x['records'] for x in inv}
 return {'evidence_inventory':inv,'evidence_states':dict(by_state),'estate':estate,'assessment_posture':assessment_posture(root),'cost':cost_intelligence(out,recommendations),'roadmap':roadmap(recommendations)}
