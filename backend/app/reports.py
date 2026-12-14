from io import BytesIO
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak
from docx import Document
from openpyxl import Workbook
from html import escape as html_escape
from xml.sax.saxutils import escape as xml_escape
from .data import SNAPSHOT as d
BLUE=colors.HexColor('#153D6F');ACCENT=colors.HexColor('#2F76E8')
def pdf():
 b=BytesIO();doc=SimpleDocTemplate(b,pagesize=A4,leftMargin=38,rightMargin=38,topMargin=38,bottomMargin=38);s=getSampleStyleSheet();story=[Paragraph('CloudOpt Executive Cloud Health Report',s['Title']),Paragraph(d['customer']['name'],s['Heading2']),Paragraph(f"Assessment snapshot: {d['captured_on']} | {d['customer']['classification']}",s['Normal']),Spacer(1,18)]
 k=d['kpis'];story += [Paragraph('Executive summary',s['Heading1']),Paragraph(f"The digital estate has an overall posture of {k['posture']}% with {k['confidence']}% evidence confidence. The assessment identified {k['critical']} critical and {k['high']} high-risk observations. Current monthly cloud run-rate is ${k['monthly_spend']:,}, with ${k['potential_monthly_savings']:,} in potential monthly optimization and ${k['verified_annual_savings']:,} in verified annualized savings.",s['BodyText']),Spacer(1,12)]
 t=Table([['Metric','Current'],['Overall posture',f"{k['posture']}%"],['Evidence confidence',f"{k['confidence']}%"],['Critical risks',k['critical']],['Potential saving',f"${k['potential_monthly_savings']:,}/month"],['Verified annual saving',f"${k['verified_annual_savings']:,}"]],colWidths=[260,220]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),BLUE),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.4,colors.grey),('PADDING',(0,0),(-1,-1),7)]));story += [t,Spacer(1,16),Paragraph('Provider posture',s['Heading1'])]
 rows=[['Environment','Posture','Confidence','Critical','Optimization']]+[[x['name'],f"{x['score']}%",f"{x['confidence']}%",x['critical'],f"${x['saving']:,}/mo"] for x in d['providers']];story.append(Table(rows,colWidths=[180,65,75,60,100],repeatRows=1,style=[('BACKGROUND',(0,0),(-1,0),BLUE),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.35,colors.grey),('FONTSIZE',(0,0),(-1,-1),8),('PADDING',(0,0),(-1,-1),5)]));story += [PageBreak(),Paragraph('Priority risks',s['Heading1'])]
 for f in d['findings'][:5]:story += [Paragraph(f"{f['severity']}: {f['title']}",s['Heading2']),Paragraph(f"{f['impact']} Evidence confidence: {f['confidence']}%. Recommended action: {f['remediation']}",s['BodyText']),Spacer(1,8)]
 story += [PageBreak(),Paragraph('30/60/90-day roadmap',s['Heading1'])]
 for r in d['roadmap']:story += [Paragraph(r['period'],s['Heading2']),Paragraph(' • '.join(r['items']),s['BodyText']),Spacer(1,8)]
 story += [Paragraph('Methodology and limitation',s['Heading1']),Paragraph('CloudOpt separates posture from evidence confidence. NOT_COLLECTED outcomes are treated as evidence gaps and are not silently reported as failures. This report is frozen to the identified assessment snapshot.',s['BodyText'])];doc.build(story);return b.getvalue()
def docx_report():
 x=Document();x.add_heading('CloudOpt Technical Assessment Report',0);x.add_paragraph(d['customer']['name']);x.add_paragraph(f"Snapshot {d['snapshot_id']} | {d['captured_on']} | {d['customer']['classification']}");x.add_heading('Assessment summary',1);k=d['kpis'];x.add_paragraph(f"Posture {k['posture']}%; evidence confidence {k['confidence']}%; {k['critical']} critical findings; potential optimization ${k['potential_monthly_savings']:,}/month.")
 for f in d['findings']:x.add_heading(f"{f['severity']} | {f['title']}",2);x.add_paragraph(f"Control: {f['control']} | Provider: {f['provider']} | Domain: {f['domain']} | Outcome: {f['outcome']} | Confidence: {f['confidence']}% | Affected: {f['affected']}");x.add_paragraph('Business impact: '+f['impact']);x.add_paragraph('Evidence: '+f['evidence']);x.add_paragraph('Remediation: '+f['remediation'])
 x.add_heading('Optimization opportunities',1)
 for o in d['opportunities']:x.add_heading(o['resource'],2);x.add_paragraph(f"{o['category']}: {o['current']} to {o['recommended']}. Risk {o['risk']}; confidence {o['confidence']}%; estimated saving ${o['monthly']:,}/month.")
 b=BytesIO();x.save(b);return b.getvalue()
def xlsx_report():
 wb=Workbook();ws=wb.active;ws.title='Executive Summary';k=d['kpis'];
 for row in [('Customer',d['customer']['name']),('Snapshot',d['snapshot_id']),('Posture',k['posture']),('Evidence confidence',k['confidence']),('Critical findings',k['critical']),('Monthly spend',k['monthly_spend']),('Potential monthly savings',k['potential_monthly_savings']),('Verified annual savings',k['verified_annual_savings'])]:ws.append(row)
 fs=wb.create_sheet('Findings');fs.append(['ID','Control','Title','Provider','Domain','Severity','Outcome','Confidence','Affected','Age days','Impact','Evidence','Remediation'])
 for f in d['findings']:fs.append([f['id'],f['control'],f['title'],f['provider'],f['domain'],f['severity'],f['outcome'],f['confidence'],f['affected'],f['age'],f['impact'],f['evidence'],f['remediation']])
 os=wb.create_sheet('Optimization');os.append(['ID','Resource','Provider','Category','Current','Recommended','Risk','Confidence','Monthly saving','Annual saving','Criticality'])
 for o in d['opportunities']:os.append([o['id'],o['resource'],o['provider'],o['category'],o['current'],o['recommended'],o['risk'],o['confidence'],o['monthly'],o['annual'],o['criticality']])
 ac=wb.create_sheet('Remediation');ac.append(['Priority','Action','Owner','Due','Status','Benefit'])
 for a in d['actions']:ac.append([a['priority'],a['title'],a['owner'],a['due'],a['status'],a['benefit']])
 for sh in wb.worksheets:sh.freeze_panes='A2';sh.auto_filter.ref=sh.dimensions
 b=BytesIO();wb.save(b);return b.getvalue()

def _report_text(value):
 if value is None or value=='':return 'Not available'
 if isinstance(value,bool):return 'Yes' if value else 'No'
 return str(value)

def _report_records(value):
 return value if isinstance(value,list) else []

def _excel_value(value):
 text=_report_text(value)
 return "'"+text if text[:1] in {'=','+','-','@','\t','\r'} else text

def scoped_report_html(report):
 scope=report.get('scope') or {}
 summary=[
  ('Run state',report.get('run_state')),
  ('Inventory state',report.get('inventory',{}).get('status')),
  ('Resource count',report.get('inventory',{}).get('resource_count')),
  ('Assessment state',report.get('assessment',{}).get('status')),
  ('Integrity state',report.get('assessment',{}).get('integrity_state')),
  ('Confirmed findings',report.get('findings',{}).get('summary',{}).get('confirmed_findings')),
  ('Optimization state',report.get('optimization',{}).get('status')),
  ('Historical financial state',report.get('financial',{}).get('status')),
  ('Billing reconciliation','NOT_VERIFIED'),
  ('Savings verification','NOT_VERIFIED'),
 ]
 rows=''.join(
  '<tr><th>'+html_escape(_report_text(label))+'</th><td>'+html_escape(_report_text(value))+'</td></tr>'
  for label,value in summary
 )
 scope_rows=''.join(
  '<li><strong>'+html_escape(_report_text(label))+'</strong>: '+html_escape(_report_text(value))+'</li>'
  for label,value in (
   ('Customer',scope.get('customer')),('Provider',scope.get('provider')),
   ('Tenant',scope.get('tenant')),('Subscription',scope.get('subscription')),
   ('Run',scope.get('run_id')),
  )
 )
 return (
  '<!doctype html><html lang="en"><meta charset="utf-8"><title>CloudOpt scoped run report</title>'
  '<style>body{font-family:system-ui;max-width:960px;margin:2rem auto;padding:1rem;color:#17324d}'
  'table{border-collapse:collapse;width:100%}th,td{padding:.65rem;border-bottom:1px solid #ccd;text-align:left}'
  '.notice{background:#fff3d6;padding:1rem;margin:1rem 0}</style><h1>CloudOpt scoped run report</h1>'
  '<ul>'+scope_rows+'</ul><table>'+rows+'</table>'
  '<div class="notice"><strong>Verification boundary:</strong> Evidence availability, assessment posture, '
  'billing reconciliation, and verified savings are separate. Missing values are not inferred.</div>'
  '</html>'
 )

def _scoped_pdf_table(rows,widths):
 data=[
  [Paragraph('<b>'+xml_escape(_report_text(value))+'</b>',getSampleStyleSheet()['BodyText']) for value in rows[0]]
 ]
 data.extend([
  [Paragraph(xml_escape(_report_text(value)),getSampleStyleSheet()['BodyText']) for value in row]
  for row in rows[1:]
 ])
 table=Table(data,colWidths=widths,repeatRows=1,hAlign='LEFT')
 table.setStyle(TableStyle([
  ('BACKGROUND',(0,0),(-1,0),BLUE),('TEXTCOLOR',(0,0),(-1,0),colors.white),
  ('GRID',(0,0),(-1,-1),.35,colors.grey),('VALIGN',(0,0),(-1,-1),'TOP'),
  ('PADDING',(0,0),(-1,-1),6),
 ]))
 return table

def scoped_pdf_report(report,technical=False):
 scope=report.get('scope') or {}
 styles=getSampleStyleSheet()
 title='CloudOpt Technical Run Report' if technical else 'CloudOpt Executive Run Report'
 story=[
  Paragraph(title,styles['Title']),
  Paragraph('Run-scoped output; not a certified assessment.',styles['Heading2']),
  Spacer(1,10),
  _scoped_pdf_table(
   [['Scope','Value']]+[
    [label,scope.get(key)]
    for label,key in (
     ('Customer','customer'),('Provider','provider'),('Tenant','tenant'),
     ('Subscription','subscription'),('Run','run_id'),
    )
   ],
   [140,380],
  ),
  Spacer(1,12),
 ]
 sections=[
  ('Run state',report.get('run_state')),
  ('Inventory state',report.get('inventory',{}).get('status')),
  ('Resource count',report.get('inventory',{}).get('resource_count')),
  ('Assessment state',report.get('assessment',{}).get('status')),
  ('Integrity state',report.get('assessment',{}).get('integrity_state')),
  ('Confirmed findings',report.get('findings',{}).get('summary',{}).get('confirmed_findings')),
  ('Verification queue',report.get('findings',{}).get('summary',{}).get('verification_queue')),
  ('Optimization state',report.get('optimization',{}).get('status')),
  ('Financial evidence state',report.get('financial',{}).get('status')),
  ('Billing reconciliation','NOT_VERIFIED'),
  ('Savings verification','NOT_VERIFIED'),
 ]
 story += [
  Paragraph('Summary',styles['Heading1']),
  _scoped_pdf_table([['Measure','Value']]+[[label,value] for label,value in sections],[220,300]),
  Spacer(1,12),
 ]
 assessment=report.get('assessment') or {}
 if technical:
  story.append(Paragraph('Assessment results',styles['Heading1']))
  result_rows=[['State','Control','Title','Reason']]
  result_rows.extend([
   [item.get('state'),item.get('control_id'),item.get('title'),item.get('reason_code')]
   for item in _report_records(assessment.get('results'))
  ])
  if len(result_rows)==1:result_rows.append(['Not available','','',''])
  story.append(_scoped_pdf_table(result_rows,[75,115,190,140]))
  story.append(Spacer(1,12))
 findings=report.get('findings') or {}
 story.append(Paragraph('Customer intelligence',styles['Heading1']))
 finding_rows=[['Type','Severity','Title','State']]
 finding_rows.extend([
  [item.get('item_type'),item.get('severity'),item.get('title'),item.get('state')]
  for item in _report_records(findings.get('items'))
 ])
 if len(finding_rows)==1:finding_rows.append(['Not available','','',''])
 story.append(_scoped_pdf_table(finding_rows,[130,70,230,90]))
 story.append(Spacer(1,12))
 financial=report.get('financial') or {}
 financial_rows=[
  ['Historical financial evidence','Value'],
  ['Status',financial.get('status')],
  ['Months',financial.get('months')],
  ['Currency',financial.get('currency')],
  ['Historical total',financial.get('historical_total')],
  ['Billing reconciliation','NOT_VERIFIED'],
  ['Forecast','NOT_VERIFIED'],
  ['Savings','NOT_VERIFIED'],
 ]
 story += [
  Paragraph('Financial verification',styles['Heading1']),
  _scoped_pdf_table(financial_rows,[220,300]),
  Spacer(1,12),
  Paragraph(
   'Historical cost data does not establish invoice reconciliation, forecast accuracy, '
   'or realized savings. No savings value is asserted in this report.',
   styles['BodyText'],
  ),
 ]
 buffer=BytesIO()
 SimpleDocTemplate(buffer,pagesize=A4,leftMargin=38,rightMargin=38,topMargin=38,bottomMargin=38).build(story)
 return buffer.getvalue()

def scoped_technical_docx(report):
 document=Document()
 document.add_heading('CloudOpt Technical Run Report',0)
 document.add_paragraph('Run-scoped output; not a certified assessment.')
 scope=report.get('scope') or {}
 document.add_heading('Authorized scope',1)
 for label,key in (
  ('Customer','customer'),('Provider','provider'),('Tenant','tenant'),
  ('Subscription','subscription'),('Run','run_id'),
 ):
  document.add_paragraph(f'{label}: {_report_text(scope.get(key))}')
 document.add_heading('Assessment results',1)
 table=document.add_table(rows=1,cols=4)
 for cell,value in zip(table.rows[0].cells,('State','Control','Title','Reason')):
  cell.text=value
 for item in _report_records((report.get('assessment') or {}).get('results')):
  cells=table.add_row().cells
  for cell,key in zip(cells,('state','control_id','title','reason_code')):
   cell.text=_report_text(item.get(key))
 if len(table.rows)==1:
  table.add_row().cells[0].text='Not available'
 document.add_heading('Financial verification',1)
 financial=report.get('financial') or {}
 document.add_paragraph('Status: '+_report_text(financial.get('status')))
 document.add_paragraph('Billing reconciliation: NOT_VERIFIED')
 document.add_paragraph('Savings: NOT_VERIFIED')
 buffer=BytesIO()
 document.save(buffer)
 return buffer.getvalue()

def scoped_remediation_xlsx(report):
 workbook=Workbook()
 summary=workbook.active
 summary.title='Run Summary'
 scope=report.get('scope') or {}
 rows=[
  ('Customer',scope.get('customer')),('Provider',scope.get('provider')),
  ('Tenant',scope.get('tenant')),('Subscription',scope.get('subscription')),
  ('Run',scope.get('run_id')),('Run state',report.get('run_state')),
  ('Inventory state',(report.get('inventory') or {}).get('status')),
  ('Resource count',(report.get('inventory') or {}).get('resource_count')),
  ('Assessment state',(report.get('assessment') or {}).get('status')),
  ('Integrity state',(report.get('assessment') or {}).get('integrity_state')),
  ('Financial evidence state',(report.get('financial') or {}).get('status')),
  ('Billing reconciliation','NOT_VERIFIED'),('Savings verification','NOT_VERIFIED'),
 ]
 for row in rows:summary.append([_excel_value(value) for value in row])
 assessment=workbook.create_sheet('Assessment')
 assessment.append(['State','Control','Title','Reason','Evidence references'])
 for item in _report_records((report.get('assessment') or {}).get('results')):
  assessment.append([
   _excel_value(item.get(key)) for key in ('state','control_id','title','reason_code')
  ]+[_excel_value(', '.join(map(str,item.get('evidence_references') or [])))])
 findings=workbook.create_sheet('Findings')
 findings.append(['Type','Severity','Title','State','Evidence references','Recommendation','Verification'])
 for item in _report_records((report.get('findings') or {}).get('items')):
  findings.append([
   _excel_value(item.get(key)) for key in (
    'item_type','severity','title','state'
   )
  ]+[
   _excel_value(', '.join(map(str,item.get('evidence_references') or []))),
   _excel_value(item.get('recommendation')),
   _excel_value(item.get('verification')),
  ])
 tracker=workbook.create_sheet('Remediation Tracker')
 tracker.append(['Item type','Title','Severity','Evidence references','Recommendation','Status'])
 for item in _report_records((report.get('findings') or {}).get('items')):
  if item.get('item_type') not in {'CONFIRMED_FINDING','VERIFICATION_REQUIRED'}:continue
  tracker.append([
   _excel_value(item.get('item_type')),_excel_value(item.get('title')),
   _excel_value(item.get('severity')),
   _excel_value(', '.join(map(str,item.get('evidence_references') or []))),
   _excel_value(item.get('recommendation')),
   _excel_value('OPEN' if item.get('item_type')=='CONFIRMED_FINDING' else 'REVIEW_REQUIRED'),
  ])
 optimization=workbook.create_sheet('Optimization Candidates')
 optimization.append(['Candidate','Status','Details','Savings'])
 for candidate in _report_records((report.get('optimization') or {}).get('candidates')):
  optimization.append([
   _excel_value(candidate.get('title') or candidate.get('name') or candidate.get('resource_id')),
   _excel_value(candidate.get('state') or candidate.get('status')),
   _excel_value(candidate.get('reason') or candidate.get('recommendation')),
   'NOT_VERIFIED',
  ])
 financial=workbook.create_sheet('Financial History')
 financial.append(['Month','Actual cost','Currency','Billing reconciliation','Savings'])
 for row in _report_records((report.get('financial') or {}).get('monthly_trend')):
  financial.append([
   _excel_value(row.get('month')),_excel_value(row.get('actual_cost')),
   _excel_value((report.get('financial') or {}).get('currency')),
   'NOT_VERIFIED','NOT_VERIFIED',
  ])
 evidence=workbook.create_sheet('Evidence')
 evidence.append(['Domain','State','Records'])
 for domain in _report_records((report.get('evidence') or {}).get('domains')):
  evidence.append([
   _excel_value(domain.get('name')),_excel_value(domain.get('state')),
   _excel_value(domain.get('records')),
  ])
 for sheet in workbook.worksheets:
  sheet.freeze_panes='A2'
  if sheet.max_row>1:sheet.auto_filter.ref=sheet.dimensions
 buffer=BytesIO()
 workbook.save(buffer)
 return buffer.getvalue()
