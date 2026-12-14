"""Read-only CloudOpt Azure customer release acceptance. Never changes source evidence."""
from __future__ import annotations
import csv,json,re,sys
from pathlib import Path
from pypdf import PdfReader
from openpyxl import load_workbook

ROOT=Path(sys.argv[1]) if len(sys.argv)>1 else Path(r'C:\CloudOpt\cloudopt-0.2.0-alpha')
OUT=ROOT/'backend'/'data'/'azure_customer_reporting'
checks=[]
def check(name,condition,detail=''):
    checks.append((name,bool(condition),detail))
    print(('PASS' if condition else 'FAIL')+' | '+name+((' | '+detail) if detail else ''))
def read_pdf(name):
    p=OUT/name
    if not p.exists():return ''
    return '\n'.join(x.extract_text() or '' for x in PdfReader(str(p)).pages)

rec=OUT/'CloudOpt-Azure-Recommendations.csv'
rows=list(csv.DictReader(rec.open(encoding='utf-8-sig'))) if rec.exists() else []
check('Recommendation truth 28',len(rows)==28,str(len(rows)))
check('P1 3',sum(x.get('Priority')=='P1' for x in rows)==3)
check('P3 25',sum(x.get('Priority')=='P3' for x in rows)==25)
check('No invented financial savings',all(not str(x.get('Potential Saving') or '').strip() for x in rows))

appendix=OUT/'CloudOpt-Azure-Evidence-Appendix.csv'
ev=list(csv.DictReader(appendix.open(encoding='utf-8-sig'))) if appendix.exists() else []
check('Evidence appendix present',bool(ev))
for key,state in [('pim','PERMISSION_REQUIRED'),('customer_evidence','NOT_COLLECTED')]:
    matching=[x for x in ev if x.get('Evidence Domain')==key]
    check(key+' evidence boundary',bool(matching) and matching[0].get('State')==state)

workbook=OUT/'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx'
if workbook.exists():
    w=load_workbook(workbook,read_only=True,data_only=False)
    ws=w['Findings & Recommendations']
    headers=[str(c.value or '') for c in ws[1]]
    check('Tracker 28 rows',sum(1 for _ in ws.iter_rows(min_row=2))==28)
    check('Tracker headings valid',all(headers) and len(headers)==len(set(headers)))
    for field in ['Primary Baseline','Full Resource ID','Mapping Status','Verification Status','Customer Risk Rating']:
        check('Tracker '+field,field in headers)
    if 'Verification Status' in headers:
        ci=headers.index('Verification Status')
        vals=[str(row[ci].value or '') for row in ws.iter_rows(min_row=2)]
        check('Review recommended 25',vals.count('Review recommended')==25)
    check('Evidence inventory sheet','Evidence Inventory' in w.sheetnames)
    check('Dashboard sheet','Executive Dashboard' in w.sheetnames)
else:check('Tracker generated',False)

for name in ['CloudOpt-Azure-Customer-Assessment-Report.pdf','CloudOpt-Azure-Executive-Assessment.pdf','CloudOpt-Azure-Technical-Assessment.pdf']:
    text=read_pdf(name)
    check(name+' exists',bool(text))
    if text:
        for term in ['HIGH / ASSESSMENT-CONFIRMED','HIGH / CORROBORATED','MEDIUM / PROVIDER-SUPPORTED','HighAvailability']:
            check(name+' no '+term,term not in text)
        check(name+' customer verification language','Verification status' in text and 'Review recommended' in text)
        check(name+' explains review state','not yet confirmed as a finding' in text.lower())

for name in ['CloudOpt-Azure-Executive-Assessment.html','CloudOpt-Azure-Technical-Assessment.html']:
    p=OUT/name
    text=p.read_text(encoding='utf-8-sig') if p.exists() else ''
    check(name+' exists',bool(text))
    if text:
        check(name+' no internal confidence','MEDIUM / PROVIDER-SUPPORTED' not in text and 'HIGH / ASSESSMENT-CONFIRMED' not in text)
        check(name+' no HighAvailability','HighAvailability' not in text)

failed=[n for n,ok,_ in checks if not ok]
result={'release':'CloudOpt Azure Assessment Customer Release RC1','passed':not failed,'checks':len(checks),'failed':failed,'recommendation_truth':{'total':len(rows),'P1':sum(x.get('Priority')=='P1' for x in rows),'P3':sum(x.get('Priority')=='P3' for x in rows)}}
report=Path(sys.argv[2]) if len(sys.argv)>2 else ROOT/'CloudOpt-Azure-Customer-Release-RC1-Acceptance.json'
report.write_text(json.dumps(result,indent=2),encoding='utf-8')
print('\nCUSTOMER RELEASE RC1 '+('PASS' if not failed else 'HOLD')+' | '+str(len(failed))+' failed checks')
sys.exit(0 if not failed else 2)
