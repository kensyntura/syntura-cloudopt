from __future__ import annotations
import csv,re,textwrap
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from .report_intelligence import build_report_intelligence
NAVY=(0.03,0.12,0.24); PURPLE=(0.30,0.04,0.85); CYAN=(0.03,0.74,0.86); BLUE=(0.05,0.35,0.72); INK=(0.08,0.12,0.20); MUTED=(0.34,0.40,0.49); PALE=(0.96,0.975,0.995); GREEN=(0.04,0.43,0.25); RED=(0.72,0.16,0.20); AMBER=(0.68,0.43,0.05); WHITE=(1,1,1)
def S(v):return str(v or '')
def esc(v):return S(v).replace('\\','\\\\').replace('(','\\(').replace(')','\\)').encode('latin-1','replace').decode('latin-1')
def wrap(v,n=88):return textwrap.wrap(S(v),width=n,break_long_words=False,break_on_hyphens=False,replace_whitespace=False) or ['']
class Doc:
 def __init__(self,customer,assessment,evidence):self.customer=customer or 'Customer';self.assessment=assessment;self.evidence=evidence;self.pages=[];self.ops=[];self.y=770
 def page(self):
  if self.ops:self.pages.append(self.ops)
  self.ops=[];self.y=766
 def ensure(self,h):
  if self.y-h<55:self.page()
 def text(self,t,size=9,bold=False,color=INK,x=48,width=86,leading=13,space=0):
  ls=wrap(t,width);self.ensure(len(ls)*leading+space)
  for ln in ls:self.ops.append(('text',x,self.y,ln,size,bold,color));self.y-=leading
  self.y-=space
 def heading(self,t,sub=None):self.text(t,20,True,NAVY,width=58,leading=24,space=3);self.ops.append(('line',48,self.y,564,self.y,CYAN));self.y-=14;sub and self.text(sub,9,False,MUTED,width=96,space=8)
 def band(self,t,color=PURPLE):self.ensure(34);self.ops.append(('rect',48,self.y-20,516,27,color));self.ops.append(('text',59,self.y-12,t,10,True,WHITE));self.y-=38
 def card(self,title,value,caption,x,w,color=NAVY):
  self.ops.append(('rect',x,self.y-58,w,64,(0.95,0.97,0.995)));self.ops.append(('rect',x,self.y-58,4,64,color));self.ops.append(('text',x+13,self.y-17,title,8,True,MUTED));self.ops.append(('text',x+13,self.y-37,value,17,True,color));self.ops.append(('text',x+13,self.y-52,caption,7,False,MUTED))
 def paragraph(self,t):self.text(t,9,False,INK,width=96,leading=13,space=7)
 def table(self,headers,rows,widths=None):
  widths=widths or [int(96/len(headers))]*len(headers); self.ensure(30);x0=48;total=516;unit=total/sum(widths)
  def row(vals,bold=False,bg=None):
   nonlocal x0
   cell_lines=[wrap(v,max(8,int(widths[i]*1.02))) for i,v in enumerate(vals)];h=max(len(x) for x in cell_lines)*10+10;self.ensure(h)
   x=x0
   if bg:self.ops.append(('rect',x0,self.y-h+5,total,h,bg))
   for i,ls in enumerate(cell_lines):
    ww=widths[i]*unit
    yy=self.y-11
    for ln in ls:self.ops.append(('text',x+5,yy,ln,7,bold,WHITE if bg else INK));yy-=10
    x+=ww
   self.y-=h
  row(headers,True,PURPLE)
  for r in rows:row([S(v) for v in r])
  self.y-=8
 def rec_card(self,r,accent=BLUE):
  fields=[('Resource',r.get('Resource','')),('Confidence',r.get('Confidence','')),('Evidence',r.get('Evidence Status','')),('Why it matters',r.get('Why It Matters','')),('CloudOpt recommendation',r.get('CloudOpt Recommendation','')),('Validation',r.get('Validation',''))]
  content=[]
  for k,v in fields:content.append((k,wrap(v,78)))
  h=44+sum(15+len(ls)*11 for _,ls in content);self.ensure(h);top=self.y;self.ops.append(('rect',48,top-h+7,516,h,PALE));self.ops.append(('rect',48,top-h+7,5,h,accent));self.ops.append(('text',62,top-19,f"{r.get('Priority','')} | {r.get('Title','')}",11,True,INK));yy=top-40
  for k,ls in content:
   self.ops.append(('text',62,yy,k,7,True,MUTED));yy-=11
   for ln in ls:self.ops.append(('text',62,yy,ln,8,False,INK));yy-=11
   yy-=4
  self.y=top-h-4
 def finish(self):
  if self.ops:self.pages.append(self.ops);self.ops=[]
  return self.pages

def write_pdf(path,title,doc):
 pages=doc.finish();objs=[None,None,b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>'];kids=[]
 for pi,page in enumerate(pages,1):
  ops=['1 1 1 rg 0 0 612 842 re f','0.03 0.12 0.24 rg 0 800 612 42 re f','BT /F2 9 Tf 1 1 1 rg 46 817 Td (SYNTURA | CLOUDOPT AZURE) Tj ET']
  for o in page:
   if o[0]=='text':_,x,y,t,s,b,c=o;r,g,bb=c;ops.append(f'BT /F{2 if b else 1} {s} Tf {r:.2f} {g:.2f} {bb:.2f} rg {x:.1f} {y:.1f} Td ({esc(t)}) Tj ET')
   elif o[0]=='rect':_,x,y,w,h,c=o;r,g,bb=c;ops.append(f'{r:.2f} {g:.2f} {bb:.2f} rg {x:.1f} {y:.1f} {w:.1f} {h:.1f} re f')
   elif o[0]=='line':_,x1,y1,x2,y2,c=o;r,g,bb=c;ops.append(f'{r:.2f} {g:.2f} {bb:.2f} RG {x1:.1f} {y1:.1f} m {x2:.1f} {y2:.1f} l S')
  footer=f'Page {pi} of {len(pages)}  |  Syntura Confidential  |  {doc.customer}';ops.append(f'BT /F1 7 Tf .35 .40 .48 rg 46 24 Td ({esc(footer)}) Tj ET')
  stream='\n'.join(ops).encode('latin-1');pid=len(objs)+1;cid=pid+1;kids.append(pid);objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {cid} 0 R >>'.encode());objs.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
 objs[0]=b'<< /Type /Catalog /Pages 2 0 R >>';objs[1]=f"<< /Type /Pages /Kids [{' '.join(str(x)+' 0 R' for x in kids)}] /Count {len(kids)} >>".encode();out=bytearray(b'%PDF-1.4\n');offs=[]
 for i,o in enumerate(objs,1):offs.append(len(out));out+=f'{i} 0 obj\n'.encode()+o+b'\nendobj\n'
 start=len(out);out+=f'xref\n0 {len(objs)+1}\n0000000000 65535 f \n'.encode()+b''.join(f'{x:010d} 00000 n \n'.encode() for x in offs)+f'trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF'.encode();path.write_bytes(out)

def generate_customer_report(out:Path,manifest:dict):
 recfile=out/'CloudOpt-Azure-Recommendations.csv';rows=list(csv.DictReader(recfile.open(encoding='utf-8-sig'))) if recfile.exists() else []
 p1=[r for r in rows if r.get('Priority')=='P1'];p3=[r for r in rows if r.get('Priority')=='P3'];root=out.parents[2] if len(out.parents)>2 else out;intel=build_report_intelligence(root,out,rows);cats=Counter(r.get('Category') or 'Other' for r in rows);cls=manifest.get('classification_summary') or {};customer=S(manifest.get('customer') or 'Customer');assessment=S(manifest.get('assessment_run_id'));evidence=S(manifest.get('evidence_run_id'));release=S(manifest.get('release'));quality=S((manifest.get('quality_gate') or {}).get('state'));prov=S((manifest.get('provenance_integrity') or {}).get('state'))
 d=Doc(customer,assessment,evidence)
 # Cover
 d.ops.append(('rect',0,0,612,842,WHITE));d.ops.append(('rect',0,0,18,842,CYAN));d.ops.append(('rect',18,0,8,842,PURPLE));d.ops.append(('text',64,724,'SYNTURA',24,True,NAVY));d.ops.append(('text',64,690,'CLOUDOPT AZURE 1.0',11,True,CYAN));d.ops.append(('text',64,610,'Azure Assessment',28,True,NAVY));d.ops.append(('text',64,574,'Customer Review Report',25,True,PURPLE));d.ops.append(('text',64,500,customer,16,True,INK));d.ops.append(('text',64,466,'Provenance-validated cloud posture, recommendations and action plan',10,False,MUTED));d.ops.append(('text',64,390,f'Assessment: {assessment}',8,False,MUTED));d.ops.append(('text',64,374,f'Evidence: {evidence}',8,False,MUTED));d.ops.append(('text',64,358,f'Release: {release}',8,False,MUTED));d.ops.append(('text',64,92,'Syntura Confidential',9,True,NAVY));d.page()
 # TOC
 d.heading('Contents','Customer-facing report generated from the accepted CloudOpt Azure assessment truth model.')
 for i,t in enumerate(['Executive overview','Assessment integrity and scope','Azure estate & evidence footprint','Cloud posture','Confirmed priorities','Optimization & validation opportunities','Cost & financial evidence','Prioritized roadmap','Technical recommendation register','Evidence & limitations','Conclusion'],1):d.text(f'{i}.  {t}',11,True if i<4 else False,INK,width=80,leading=22)
 d.page()
 # Executive
 d.heading('1. Executive overview','A decision-ready summary of what is confirmed, what should be validated, and what remains outside confirmed risk.')
 d.card('RECOMMENDATIONS',str(len(rows)),'provenance-valid',48,160,NAVY);d.card('CONFIRMED PRIORITIES',str(len(p1)),'P1 immediate focus',220,160,RED);d.card('VALIDATION OPPORTUNITIES',str(len(p3)),'P3 provider-supported',392,172,BLUE);d.y-=82
 d.paragraph(f'CloudOpt identified {len(rows)} provenance-valid recommendations for {customer}. {len(p1)} are supported strongly enough to be treated as confirmed or corroborated priorities. The remaining {len(p3)} are retained as validation opportunities and are not presented as confirmed customer issues.')
 d.table(['Customer action','Evidence gap','Assessment boundary'],[[cls.get('CUSTOMER_ACTION',0),cls.get('EVIDENCE_GAP',0),cls.get('ASSESSMENT_BOUNDARY',0)]],[1,1,1])
 d.text('Financial truth',11,True,NAVY,space=3);d.paragraph('CloudOpt reports potential savings only where source evidence provides a defensible value. Provider recommendations or generic optimization potential are not represented as realized savings.')
 d.page()
 # Integrity
 d.heading('2. Assessment integrity and scope','The report distinguishes evidence-backed findings from provider guidance, missing evidence and customer actions.')
 d.table(['Control','State','Meaning'],[['Recommendation quality',quality,'Customer recommendation gate'],['Provenance integrity',prov,'Evidence-to-recommendation traceability'],['Truth model','RC1.3.1','Frozen recommendation intelligence']],[1.3,.8,2.4])
 d.paragraph('Assessment-confirmed recommendation support requires a current FAIL outcome with COLLECTED evidence and positive confidence. Provider-supported signals remain validation opportunities unless independently confirmed. Missing or permission-limited evidence is never silently converted to PASS or FAIL.')
 d.text('Assessment identifiers',11,True,NAVY,space=4);d.table(['Assessment run','Evidence run'],[[assessment,evidence]],[1,1])
 d.page()
 # Estate and posture intelligence
 d.page();d.heading('3. Azure estate & evidence footprint','A customer-facing view of the Azure evidence CloudOpt actually collected for this assessment.')
 estate=intel.get('estate',{})
 estate_rows=[['Azure resources',estate.get('resources',0)],['Resource groups',estate.get('resource_groups',0)],['Policy states',estate.get('policy_states',0)],['Defender assessments',estate.get('defender_assessments',0)],['Cost records',estate.get('cost',0)],['Monitor records',estate.get('monitor',0)],['Entra records',estate.get('entra',0)],['Backup records',estate.get('backup',0)]]
 d.table(['Evidence area','Collected records'],estate_rows,[3,1])
 d.paragraph('These values describe the evidence footprint available to CloudOpt. They are not a resource-count proxy where the collection contains events, policy states, identity objects or time-series records.')
 d.page();d.heading('4. Cloud posture','Assessment-outcome posture uses control outcomes where a current assessment file is available. Recommendation counts are shown separately and are never presented as a compliance score.')
 posture=intel.get('assessment_posture',{});domains=posture.get('domains') or []
 if domains:
  d.table(['Assessment domain','PASS','FAIL','PARTIAL','Verify','Evaluated'],[[x['domain'],x['pass'],x['fail'],x['partial'],x['verification'],x['evaluated']] for x in domains[:18]],[2.6,.6,.6,.7,.7,.8])
  d.paragraph(f"CloudOpt derived this view from {posture.get('controls',0)} distinct control outcomes. NOT_APPLICABLE controls remain outside risk and are not converted into PASS.")
 else:
  d.band('ASSESSMENT POSTURE SOURCE NOT AVAILABLE',AMBER);d.paragraph('CloudOpt could not safely derive domain-level control outcomes from a current assessment artifact. The report therefore does not invent a posture score. Confirmed recommendations and evidence status remain authoritative.')
 d.text('Recommendation concentration',11,True,NAVY,space=4)
 d.table(['Recommendation domain','Confirmed / validation signals'],[[k.replace('HighAvailability','High Availability'),v] for k,v in cats.most_common()],[3,1])
 # P1
 d.page();d.heading('5. Confirmed priorities',f'{len(p1)} recommendations currently meet the CloudOpt threshold for immediate confirmed/corroborated attention.')
 for r in p1:d.rec_card(r,RED)
 # opportunities grouped
 d.page();d.heading('6. Optimization & validation opportunities','Provider-supported signals are retained as actionable hypotheses to validate against workload requirements, service capability and cost evidence.')
 by=defaultdict(list)
 for r in p3:by[r.get('Category') or 'Other'].append(r)
 for cat,items in sorted(by.items(),key=lambda x:(-len(x[1]),x[0])):
  d.band(f'{cat.upper()}  |  {len(items)} OPPORTUNITY(S)',BLUE)
  table=[]
  for r in items:table.append([r.get('Resource',''),r.get('Title',''),r.get('Confidence','')])
  d.table(['Affected resource','CloudOpt opportunity','Confidence'],table,[1.4,3.5,1.3])
 # cost intelligence
 d.page();d.heading('7. Cost & financial evidence','CloudOpt separates collected cost evidence from defensible, validated savings. No generic provider estimate is promoted to realized value.')
 cost=intel.get('cost',{})
 d.table(['Cost evidence','Monitor evidence','Validated saving values','Financial state'],[[cost.get('cost_records',0),cost.get('monitor_records',0),cost.get('validated_saving_count',0),cost.get('state','')]], [1,1,1,2.5])
 if cost.get('validated_saving_total') is None:
  d.band('NO DEFENSIBLE SAVINGS TOTAL YET',AMBER);d.paragraph('Cost evidence is present, but the retained recommendation set does not contain validated saving amounts. CloudOpt therefore does not manufacture a monthly or annual saving figure. The next financial closure step is to bind cost records and utilization evidence to specific rightsizing, idle-resource or commitment opportunities.')
 else:
  d.band('VALIDATED SAVINGS EVIDENCE AVAILABLE',GREEN);d.paragraph(f"The retained recommendations contain {cost.get('validated_saving_count',0)} validated saving values totaling {cost.get('validated_saving_total',0):,.2f} in their source currency. Currency normalization must be confirmed before cross-currency aggregation.")
 d.page();d.heading('8. Prioritized roadmap','A time-phased customer action plan derived from confirmed priorities, validation opportunities and evidence limitations.')
 d.table(['Horizon','Focus','Items','Customer action'],[[x['horizon'],x['focus'],x['items'],x['action']] for x in intel.get('roadmap',[])],[1,1.4,.5,4])
 # action plan retained as operating method
 d.heading('Implementation method','Use normal change governance and preserve evidence lineage through every remediation and validation step.')
 actions=[('1','Confirm ownership','Assign accountable owners to the three confirmed priorities and agree approved change paths.'),('2','Remediate confirmed priorities','Address the P1 conditions through normal change control, then recollect evidence.'),('3','Validate P3 opportunities','Test provider-supported recommendations against actual workload architecture, service tier, utilization, recovery requirements and cost.'),('4','Close evidence gaps','Provide customer-controlled or permission-limited evidence where it materially affects a decision.'),('5','Reassess and measure','Run CloudOpt again after approved changes; track realized outcomes separately from estimated savings.')]
 for n,t,body in actions:d.band(f'STEP {n}  |  {t}',NAVY);d.paragraph(body)
 # full register
 d.page();d.heading('9. Technical recommendation register','All retained recommendations, grouped by priority and preserving resource identity, evidence basis and validation guidance.')
 for pri,items,color in [('P1',p1,RED),('P3',p3,BLUE)]:
  d.band(f'{pri} RECOMMENDATIONS  |  {len(items)}',color)
  for r in items:d.rec_card(r,color)
 # evidence
 d.page();d.heading('10. Evidence & limitations','Customer-report truth controls are part of the deliverable, not hidden implementation detail.')
 d.paragraph('CloudOpt separates collected evidence, customer actions, evidence gaps and assessment boundaries. Only provenance-valid evidence can support a confirmed recommendation. Provider-supported recommendations retain their validation status until qualifying evidence is collected.')
 evfile=out/'CloudOpt-Azure-Evidence-Appendix.csv'
 if evfile.exists():
  ev=list(csv.DictReader(evfile.open(encoding='utf-8-sig')))
  if ev:
   cols=list(ev[0].keys())[:4];d.text('Evidence appendix sample',11,True,NAVY,space=5);d.table(cols,[[r.get(c,'') for c in cols] for r in ev[:12]],[1]*len(cols))
 d.text('Report limitations',11,True,NAVY,space=5);d.paragraph('This report reflects the evidence available to the assessment run identified above. Recommendations that depend on unavailable evidence, customer assertions, unsupported resource identities or unverified provider guidance are not promoted to confirmed findings.')
 # conclusion
 d.page();d.heading('11. Conclusion','A customer-ready summary for executive and technical stakeholders.')
 d.paragraph(f'{customer} has {len(p1)} confirmed/corroborated priorities that warrant focused action and {len(p3)} provider-supported opportunities that should be validated before implementation. The recommended next step is to remediate the confirmed priorities, validate the opportunity set against workload and cost conditions, recollect evidence, and use the next CloudOpt assessment to verify closure and realized benefit.')
 d.band('CUSTOMER REPORT TRUTH',GREEN);d.paragraph('No missing evidence has been converted into a failure. No provider-supported opportunity has been presented as a confirmed customer issue. No potential saving should be treated as realized until measured after an approved change.')
 path=out/'CloudOpt-Azure-Customer-Assessment-Report.pdf';write_pdf(path,'CloudOpt Azure Assessment Report',d);return path
