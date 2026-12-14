from __future__ import annotations
import csv,html,json,re,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from xml.sax.saxutils import escape

HEADERS=['Finding ID','Recommendation ID','Control ID','Finding Type','Priority','Security Domain','Baseline','Baseline Requirement','Assessment Outcome','Evidence State','Evidence Source','Subscription','Resource Group','Resource','Resource Type','Potential Risk','Business Impact','Likelihood','Risk Treatment','CloudOpt Recommendation','Validation Evidence','Owner','Target Date','Status','Exception Expiry','Last Updated','Closure Evidence','Reassessment Status']
STATUS=['New','Triaged','Planned','In Progress','Blocked','Risk Accepted','Resolved']
TREAT=['Remediate','Mitigate','Accept','Transfer','Validate']
LIKELIHOOD=['High','Medium','Low','Not Assessed']

def _risk(r):
 t=(r.get('Title') or '').lower();res=r.get('Resource') or 'the affected Azure scope'
 if 'network exposure' in t or 'public' in t:return f'Public or broadly reachable access to {res} may increase attack surface and permit unauthorized access attempts if credentials, firewall rules or dependent services are compromised.'
 if 'managed identity' in t:return f'Long-lived application secrets used by {res} may be exposed, copied or retained beyond their intended lifetime, creating unauthorized service-access risk.'
 if 'defender' in t:return 'Unresolved high-severity Defender for Cloud assessments may represent material exploitable conditions affecting subscription resources.'
 if 'encryption' in t:return f'Insufficient host or disk encryption on {res} may expose data in supported caches, temporary disks or compute-host data paths.'
 if 'authentication' in t or 'local key' in t:return f'Credential or shared-key authentication on {res} may weaken centralized identity governance and increase secret-compromise risk.'
 if 'diagnostic' in t or 'auditing' in t:return f'Insufficient diagnostic or audit telemetry for {res} may delay detection, investigation and evidential reconstruction of security or operational events.'
 if 'backup' in t:return f'Unproven backup and restore capability for {res} may increase data-loss duration and prevent recovery objectives from being met.'
 if 'zone' in t or 'resilience' in t or 'availability' in t:return f'Dependency on a single instance, zone or region may cause prolonged disruption if the affected service or infrastructure component fails.'
 if 'policy' in t:return 'Non-compliant policy states may allow configuration drift and leave approved governance or security requirements unenforced.'
 if 'update' in t or 'vulnerability' in t:return f'Unresolved software vulnerabilities or missing updates on {res} may be exploitable and increase compromise or service-disruption risk.'
 if 'management' in t:return f'Directly reachable administrative paths to {res} may allow brute-force or credential-based access outside approved controls.'
 return r.get('Why It Matters') or f'The observed condition may increase security, resilience, governance or operational risk for {res} and requires validation.'

def _domain(r):
 c=(r.get('Category') or '').replace('HighAvailability','High Availability')
 if c=='Security':
  t=(r.get('Title') or '').lower()
  if any(x in t for x in ['identity','authentication','key']):return 'Identity & Access'
  if any(x in t for x in ['network','private','port']):return 'Network Security'
  if any(x in t for x in ['logging','audit','diagnostic']):return 'Logging & Monitoring'
  if any(x in t for x in ['encryption','backup']):return 'Data Protection'
  return 'Security Management'
 return c or 'Other'

def _baseline(r):
 cids=r.get('Control IDs') or ''
 if cids:return 'CloudOpt Azure Technical Control Catalogue / Microsoft Cloud Security Benchmark mapping'
 return 'CloudOpt provider-signal validation baseline / Azure Well-Architected Framework mapping'

def _requirement(r):return r.get('Title') or r.get('CloudOpt Recommendation') or 'Validate the affected Azure configuration against the approved CloudOpt baseline.'
def _impact(r):return 'High' if r.get('Priority')=='P1' else 'Medium'
def _like(r):return 'High' if r.get('Priority')=='P1' and (r.get('Category') or '')=='Security' else 'Not Assessed'
def _type(r):return 'Confirmed finding' if r.get('Priority')=='P1' else 'Validation opportunity'
def _outcome(r):return 'FAIL' if r.get('Priority')=='P1' else 'VERIFY'
def _treatment(r):return 'Remediate' if r.get('Priority')=='P1' else 'Validate'
def _source(r):return r.get('Sources') or r.get('Evidence Status') or ''

def _cell(v,style=0,formula=None):
 if formula is not None:return f'<c s="{style}"><f>{escape(formula)}</f><v>0</v></c>'
 if v is None or v=='':return f'<c s="{style}"/>'
 if isinstance(v,(int,float)):return f'<c s="{style}" t="n"><v>{v}</v></c>'
 return f'<c s="{style}" t="inlineStr"><is><t xml:space="preserve">{escape(str(v))}</t></is></c>'
def _col(n):
 s=''
 while n:n,r=divmod(n-1,26);s=chr(65+r)+s
 return s

def _sheet(rows,widths=None,freeze=True,filter=True,validations=None,tab='1F4E78'):
 ncols=max((len(r) for r in rows),default=1);parts=['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>','<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">']
 if freeze:parts.append('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>')
 if widths:
  parts.append('<cols>');
  for i,w in enumerate(widths,1):parts.append(f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>')
  parts.append('</cols>')
 parts.append('<sheetData>')
 for ri,row in enumerate(rows,1):
  h='30' if ri==1 else ('48' if ncols>10 else '22');parts.append(f'<row r="{ri}" ht="{h}" customHeight="1">')
  for ci,val in enumerate(row,1):
   style=1 if ri==1 else 2
   if isinstance(val,dict) and 'formula' in val:parts.append(f'<c r="{_col(ci)}{ri}" s="{val.get("style",style)}"><f>{escape(val["formula"])}</f><v>0</v></c>')
   else:
    x=_cell(val,style);parts.append(x.replace('<c ',f'<c r="{_col(ci)}{ri}" ',1))
  parts.append('</row>')
 parts.append('</sheetData>')
 if filter and len(rows)>1:parts.append(f'<autoFilter ref="A1:{_col(ncols)}{len(rows)}"/>')
 if validations:
  parts.append(f'<dataValidations count="{len(validations)}">')
  for sqref,vals in validations:
   formula='&quot;'+','.join(vals)+'&quot;';parts.append(f'<dataValidation type="list" allowBlank="1" showErrorMessage="1" sqref="{sqref}"><formula1>{formula}</formula1></dataValidation>')
  parts.append('</dataValidations>')
 parts.append(f'<sheetPr><tabColor rgb="FF{tab}"/></sheetPr></worksheet>');return ''.join(parts)

def _risk_rows(recs,manifest):
 now=datetime.now(timezone.utc).isoformat();rows=[]
 for i,r in enumerate(recs,1):
  rows.append([f'FND-{i:04d}',r.get('Recommendation ID',''),r.get('Control IDs',''),_type(r),r.get('Priority',''),_domain(r),_baseline(r),_requirement(r),_outcome(r),r.get('Evidence Status',''),_source(r),'','',r.get('Resource',''),'',_risk(r),_impact(r),_like(r),_treatment(r),r.get('CloudOpt Recommendation',''),r.get('Validation',''),'','','New','',now,'','Not Reassessed'])
 return rows

def _dashboard_rows(recs,risk_rows,manifest):
 p1=sum(r.get('Priority')=='P1' for r in recs);p3=len(recs)-p1;security=sum((_domain(r)).lower().find('security')>=0 or (r.get('Category')=='Security') for r in recs)
 return [['CLOUDOPT AZURE EVIDENCE, RISK & REMEDIATION TRACKER','','','','','',''],['Customer',manifest.get('customer',''),'Assessment run',manifest.get('assessment_run_id',''),'Evidence run',manifest.get('evidence_run_id',''),'Baseline','CloudOpt Azure Technical Control Catalogue'],['Tracked items',len(recs),'Confirmed findings',p1,'Validation opportunities',p3,'Security-related',security],['Quality gate',(manifest.get('quality_gate') or {}).get('state',''),'Provenance',(manifest.get('provenance_integrity') or {}).get('state',''),'Recommendation release',manifest.get('release',''),'Last generated',datetime.now(timezone.utc).isoformat()],[],['STATUS SUMMARY','Count','PRIORITY SUMMARY','Count','RISK TREATMENT','Count','EVIDENCE STATE','Count'],['New',len(recs),'P1',p1,'Remediate',p1,'Collected / supported',len(recs)],['In Progress',0,'P3',p3,'Validate',p3,'Permission or customer action',0],['Resolved',0,'','', 'Risk Accepted',0,'',''],[],['CUSTOMER USE','Update Owner, Target Date, Status, Exception Expiry, Closure Evidence and Reassessment Status in the Findings & Recommendations sheet.','','','','','','']]

def generate_tracker(out:Path,manifest:dict):
 recp=out/'CloudOpt-Azure-Recommendations.csv';evp=out/'CloudOpt-Azure-Evidence-Appendix.csv'
 recs=list(csv.DictReader(recp.open(encoding='utf-8-sig'))) if recp.exists() else [];evidence=list(csv.DictReader(evp.open(encoding='utf-8-sig'))) if evp.exists() else [];risk=_risk_rows(recs,manifest)
 baseline=[['Baseline Layer','Baseline / Framework','Scope','How CloudOpt uses it','Assessment Run','Evidence Run'],['Primary','CloudOpt Azure Technical Control Catalogue','Registered technical controls','Control applicability, outcome and evidence provenance',manifest.get('assessment_run_id',''),manifest.get('evidence_run_id','')],['Assurance mapping','Microsoft Cloud Security Benchmark','Mapped security and governance controls','Customer assurance mapping where available','',''],['Architecture mapping','Azure Well-Architected Framework','Reliability, security, cost, performance and operations','Pillar-level interpretation and opportunity grouping','',''],['Optional mapping','CIS Microsoft Azure Foundations Benchmark','Mapped foundational controls','Used only where mapping exists; not implied for unmapped controls','',''],['Customer baseline','Customer policies and approved exceptions','Customer-selected requirements','Tracks exceptions, expiry and risk acceptance','','']]
 exceptions=[['Finding ID','Recommendation ID','Resource','Risk Treatment','Exception Owner','Approval Reference','Exception Expiry','Compensating Control','Review Status','Last Reviewed']]
 roadmap=[['Horizon','Finding Type','Priority','Security Domain','Recommendation ID','Resource','Action','Owner','Target Date','Status']]
 for r,rr in zip(recs,risk):roadmap.append(['0-30 days' if r.get('Priority')=='P1' else ('30-60 days' if r.get('Category')=='Security' else '30-90 days'),rr[3],rr[4],rr[5],rr[1],rr[14],rr[20],'','','New'])
 evrows=[['Evidence Domain','State','Records','Error','Contract']]+[[r.get('Evidence Domain',''),r.get('State',''),r.get('Records',''),r.get('Error',''),r.get('Contract','')] for r in evidence]
 look=[['Status','Risk Treatment','Likelihood','Business Impact','Reassessment Status'],*[[STATUS[i] if i<len(STATUS) else '',TREAT[i] if i<len(TREAT) else '',LIKELIHOOD[i] if i<len(LIKELIHOOD) else '',x,'Not Reassessed' if i==0 else ('Closed' if i==1 else '')] for i,x in enumerate(['Critical','High','Medium','Low','Informational',''])]]
 sheets=[('Executive Dashboard',_dashboard_rows(recs,risk,manifest),[23,18,23,18,24,18,24,18],False,False,[], '1F4E78'),('Findings & Recommendations',[HEADERS]+risk,[14,18,16,19,10,20,34,36,14,24,28,18,18,24,26,22,44,14,14,16,48,30,14,17,16,23,38,20],True,True,[('S2:S500',TREAT),('R2:R500',LIKELIHOOD),('X2:X500',STATUS)],'C00000'),('Evidence Inventory',evrows,[24,20,12,48,28],True,True,[],'4472C4'),('Baseline Coverage',baseline,[18,38,32,55,26,26],True,True,[],'7030A0'),('Exceptions & Risk Acceptance',exceptions,[14,18,28,18,26,24,16,40,18,16],True,True,[('D2:D500',TREAT)],'BF9000'),('Remediation Roadmap',roadmap,[16,20,10,22,18,28,50,24,16,18],True,True,[('J2:J500',STATUS)],'70AD47'),('Lookup Data',look,[20,20,18,18,22],True,False,[],'7F8C8D')]
 xlsx=out/'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx';styles="""<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="3"><font><sz val="10"/><name val="Aptos"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="10"/><name val="Aptos"/></font><font><b/><color rgb="FF1F1F1F"/><sz val="16"/><name val="Aptos Display"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF1F4E78"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFD9EAF7"/></patternFill></fill></fills><borders count="2"><border/><border><left style="thin"><color rgb="FFD9E2F3"/></left><right style="thin"><color rgb="FFD9E2F3"/></right><top style="thin"><color rgb="FFD9E2F3"/></top><bottom style="thin"><color rgb="FFD9E2F3"/></bottom></border></borders><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="1" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="center"/></xf><xf numFmtId="0" fontId="0" fillId="0" borderId="1" xfId="0" applyAlignment="1"><alignment wrapText="1" vertical="top"/></xf></cellXfs></styleSheet>"""
 with zipfile.ZipFile(xlsx,'w',zipfile.ZIP_DEFLATED) as z:
  z.writestr('[Content_Types].xml','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1))+'</Types>')
  z.writestr('_rels/.rels','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
  z.writestr('xl/workbook.xml','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(f'<sheet name="{escape(n)}" sheetId="{i}" r:id="rId{i}"/>' for i,(n,*_) in enumerate(sheets,1))+'</sheets></workbook>')
  z.writestr('xl/_rels/workbook.xml.rels','<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,len(sheets)+1))+f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
  z.writestr('xl/styles.xml',styles)
  for i,(name,rows,widths,freeze,flt,valid,tab) in enumerate(sheets,1):z.writestr(f'xl/worksheets/sheet{i}.xml',_sheet(rows,widths,freeze,flt,valid,tab))
 # CLOUDOPT_TRACKER_RC111_DIRECT_GENERATION_FIX
 from .tracker_rc118_integrity import upgrade_workbook as _cloudopt_upgrade_tracker_rc118
 _cloudopt_upgrade_tracker_rc118(xlsx, out.parent)
 return xlsx







