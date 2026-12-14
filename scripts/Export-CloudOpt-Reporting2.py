from __future__ import annotations
import argparse,json
from pathlib import Path
from collections import defaultdict
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,KeepTogether
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.units import mm
from docx import Document
from docx.shared import Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment,Border,Side
ROOT=Path(r'C:\CloudOpt\cloudopt-0.2.0-alpha');BACKEND=ROOT/'backend'
import sys;sys.path.insert(0,str(BACKEND))
from app.m365_customer_v11.engine import build
NAVY=colors.HexColor('#071D3C');BLUE=colors.HexColor('#1853A0');PURPLE=colors.HexColor('#5036D5');RED=colors.HexColor('#B42318');AMBER=colors.HexColor('#9A6700');GREEN=colors.HexColor('#087849');LIGHT=colors.HexColor('#F3F6FB');GREY=colors.HexColor('#667085')
def styles():
 s=getSampleStyleSheet();s.add(ParagraphStyle(name='CxTitle',parent=s['Title'],fontSize=29,leading=33,textColor=NAVY,spaceAfter=10));s.add(ParagraphStyle(name='CxH1',parent=s['Heading1'],fontSize=20,textColor=NAVY,spaceAfter=9));s.add(ParagraphStyle(name='CxH2',parent=s['Heading2'],fontSize=14,textColor=BLUE,spaceAfter=6));s.add(ParagraphStyle(name='CxBody',parent=s['BodyText'],fontSize=9.5,leading=14,textColor=colors.HexColor('#24364B')));s.add(ParagraphStyle(name='CxSmall',parent=s['BodyText'],fontSize=7.5,leading=10,textColor=GREY));return s
def metric(items):
 st=styles();t=Table([[Paragraph(f'<b>{v}</b><br/><font size="7">{k}</font>',st['CxBody']) for k,v in items]],colWidths=[34*mm]*len(items));t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.3,colors.HexColor('#D9E1EB')),('ALIGN',(0,0),(-1,-1),'CENTER'),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]));return t
def cover(st,title,subtitle,pub):
 return [Table([['']],colWidths=[180*mm],rowHeights=[38*mm],style=[('BACKGROUND',(0,0),(-1,-1),NAVY)]),Spacer(1,15),Paragraph('SYNTURA CLOUDOPT',st['CxH2']),Paragraph(title,st['CxTitle']),Paragraph(subtitle,st['CxBody']),Spacer(1,10),Paragraph(f'Assessment publication: {pub}',st['CxSmall']),PageBreak()]
def finding_block(f,st):
 col=RED if f['severity'] in {'HIGH','CRITICAL'} else AMBER
 head=Table([[f['severity'],f['classification'],f['title']]],colWidths=[24*mm,29*mm,119*mm]);head.setStyle(TableStyle([('BACKGROUND',(0,0),(0,0),col),('TEXTCOLOR',(0,0),(1,0),colors.white),('BACKGROUND',(1,0),(1,0),NAVY),('FONTNAME',(0,0),(-1,-1),'Helvetica-Bold'),('FONTSIZE',(0,0),(-1,-1),8),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('PADDING',(0,0),(-1,-1),6)]))
 rows=[]
 for k,v in [('Why it matters',f['business_impact']),('What CloudOpt observed',f['observed']),('Recommended action',f['recommendation']),('Verification',f['verification'])]:rows.append([Paragraph(f'<b>{k}</b>',st['CxBody']),Paragraph(v,st['CxBody'])])
 body=Table(rows,colWidths=[38*mm,134*mm]);body.setStyle(TableStyle([('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,0),(-1,-1),[colors.white,LIGHT]),('BOX',(0,0),(-1,-1),.25,colors.HexColor('#D9E1EB')),('INNERGRID',(0,0),(-1,-1),.15,colors.HexColor('#E6EBF2')),('PADDING',(0,0),(-1,-1),6)]))
 return KeepTogether([head,body,Spacer(1,9)])
def executive_pdf(d,out):
 st=styles();doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=14*mm,bottomMargin=14*mm);o=d['overview'];fs=d['findings'];story=cover(st,'Microsoft 365 Executive Assessment','Security, assurance, optimization and remediation priorities',d['publication_id']);story += [Paragraph('Executive summary',st['CxH1']),metric([('Confirmed findings',o['confirmed_findings']),('Potential findings',o['potential_findings']),('Evidence',f"{o['evidence_coverage']}%"),('Critical evidence',f"{o['critical_evidence']}%"),('Critical unknowns',o['critical_unknowns'])]),Spacer(1,10),Paragraph('Assessment assurance',st['CxH2']),Paragraph('CloudOpt distinguishes confirmed evidence-backed findings from potential gaps that still require customer-readable observed evidence. Evidence limitations are disclosed separately and do not become failures.',st['CxBody']),PageBreak(),Paragraph('Priority risks',st['CxH1'])]
 for f in [x for x in fs if x['classification']=='CONFIRMED'][:6]:story.append(finding_block(f,st))
 story += [PageBreak(),Paragraph('Verification-required potential gaps',st['CxH1']),Paragraph('These themes contain failed baseline controls but the frozen publication does not expose sufficient observed tenant values to make a definitive customer statement. Verify first, then remediate.',st['CxBody']),Spacer(1,8)]
 for f in [x for x in fs if x['classification']=='POTENTIAL'][:8]:story.append(finding_block(f,st))
 story += [PageBreak(),Paragraph('90-day remediation roadmap',st['CxH1'])]
 for phase in ['Immediate · 0–30 days','Near term · 31–90 days','Verification queue']:
  items=[x for x in d['remediation'] if x['phase']==phase];story += [Paragraph(phase,st['CxH2'])]
  for x in items:story += [Paragraph(f"<b>{x['title']}</b> · {x['priority']} · {x['status']}<br/>{x['action']}",st['CxBody']),Spacer(1,5)]
 story += [PageBreak(),Paragraph('Evidence limitations',st['CxH1']),Paragraph(f"{len(d['limitations'])} controls remain evidence-limited in the current publication. These are tracked separately from confirmed findings.",st['CxBody'])]
 doc.build(story)
def technical_pdf(d,out):
 st=styles();doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=14*mm,bottomMargin=14*mm);story=cover(st,'Microsoft 365 Technical Findings','Finding-oriented technical assessment with control traceability',d['publication_id'])
 for f in d['findings']:
  story += [finding_block(f,st),Paragraph('Technical mapping',st['CxH2']),Paragraph(', '.join(f['control_ids']),st['CxSmall']),Paragraph('Customer evidence source',st['CxH2']),Paragraph(', '.join(f['evidence_sources']),st['CxBody']),PageBreak()]
 story += [Paragraph('Evidence limitations appendix',st['CxH1'])]
 rows=[['Area','Status','Severity','Requirement']]+[[x['area'],x['status'],x['severity'],x['title']] for x in d['limitations'][:100]]
 t=Table(rows,colWidths=[37*mm,42*mm,20*mm,72*mm],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTSIZE',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('GRID',(0,0),(-1,-1),.2,colors.HexColor('#D9E1EB'))]));story.append(t);doc.build(story)
def copilot_pdf(d,out):
 st=styles();doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=14*mm,bottomMargin=14*mm);o=d['overview'];caps=o['capabilities'];story=cover(st,'Copilot & AI Readiness Assessment','Readiness, governance, blockers and rollout priorities',d['publication_id']);dims=[('Identity',next((f for f in d['findings'] if f['theme']=='Authentication & MFA'),None)),('Endpoint & Intune',caps.get('endpoint_intune',{})),('Defender',caps.get('defender',{})),('Data governance',next((f for f in d['findings'] if f['theme']=='Data protection & Purview'),None)),('Collaboration',next((f for f in d['findings'] if f['theme']=='External collaboration'),None)),('Licensing',caps.get('licensing_finops',{})),('AI governance',caps.get('copilot_agent',{}))]
 story += [Paragraph('Readiness dashboard',st['CxH1'])]
 rows=[['Dimension','Readiness statement']]
 for n,v in dims:
  if isinstance(v,dict) and 'classification' in v:s=f"{v['classification']} · {v['severity']}"
  elif isinstance(v,dict):s=str(v.get('state','Evidence limited')).replace('_',' ')
  else:s='No confirmed finding in current publication' if v is None else str(v)
  rows.append([n,s])
 t=Table(rows,colWidths=[58*mm,112*mm],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PURPLE),('TEXTCOLOR',(0,0),(-1,0),colors.white),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT]),('GRID',(0,0),(-1,-1),.2,colors.HexColor('#D9E1EB')),('PADDING',(0,0),(-1,-1),7)]));story += [t,PageBreak(),Paragraph('Copilot rollout blockers and governance',st['CxH1'])]
 ai=[f for f in d['findings'] if f['theme'] in {'Copilot & AI governance','Data protection & Purview','Authentication & MFA','External collaboration','Endpoint security'}]
 for f in ai[:8]:story.append(finding_block(f,st))
 story += [PageBreak(),Paragraph('Recommended rollout sequence',st['CxH1']),Paragraph('<b>1. Identity:</b> close confirmed authentication and privilege issues.<br/><b>2. Devices:</b> verify endpoint compliance and data-protection prerequisites.<br/><b>3. Data:</b> validate SharePoint sharing, Purview DLP, labels and retention.<br/><b>4. Licensing:</b> confirm eligible users and adoption cohorts.<br/><b>5. Pilot:</b> deploy to a controlled user group with governance monitoring.<br/><b>6. Scale:</b> expand only after evidence limitations affecting AI governance are understood.',st['CxBody'])]
 doc.build(story)
def word_report(d,out):
 doc=Document();p=doc.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;r=p.add_run('SYNTURA CLOUDOPT\n');r.bold=True;r.font.color.rgb=RGBColor(24,83,160);r.font.size=Pt(14);r=p.add_run('Microsoft 365 Customer Assessment');r.bold=True;r.font.size=Pt(25);doc.add_paragraph(f"Publication: {d['publication_id']}")
 o=d['overview'];doc.add_heading('Executive Summary',1);doc.add_paragraph(f"Confirmed findings: {o['confirmed_findings']} | Potential findings: {o['potential_findings']} | Evidence coverage: {o['evidence_coverage']}% | Critical evidence: {o['critical_evidence']}% | Critical unknowns: {o['critical_unknowns']}")
 for f in d['findings']:
  doc.add_heading(f["title"],2);doc.add_paragraph(f"{f['severity']} | {f['classification']} | {f['theme']}");doc.add_paragraph('Why it matters',style='Heading 3');doc.add_paragraph(f['business_impact']);doc.add_paragraph('What CloudOpt observed',style='Heading 3');doc.add_paragraph(f['observed']);doc.add_paragraph('Recommended action',style='Heading 3');doc.add_paragraph(f['recommendation']);doc.add_paragraph('Verification',style='Heading 3');doc.add_paragraph(f['verification']);doc.add_paragraph('Mapped controls: '+', '.join(f['control_ids']))
 doc.add_heading('Remediation Programme',1)
 for x in d['remediation']:doc.add_paragraph(f"{x['phase']} | {x['priority']} | {x['title']} | {x['status']}\n{x['action']}")
 doc.save(out)
def workbook(d,out):
 wb=Workbook();dash=wb.active;dash.title='Dashboard';navy='071D3C';blue='1853A0';red='B42318';amber='9A6700';green='087849';light='F3F6FB'
 dash['A1']='SYNTURA CLOUDOPT';dash['A1'].font=Font(size=16,bold=True,color='FFFFFF');dash['A1'].fill=PatternFill('solid',fgColor=navy);dash.merge_cells('A1:F1');dash['A2']='Microsoft 365 Customer Assessment';dash['A2'].font=Font(size=20,bold=True,color=navy);dash.merge_cells('A2:F2')
 o=d['overview'];metrics=[('Publication',d['publication_id']),('Confirmed findings',o['confirmed_findings']),('Potential findings',o['potential_findings']),('Evidence coverage',o['evidence_coverage']),('Critical evidence',o['critical_evidence']),('Critical unknowns',o['critical_unknowns'])]
 for r,(k,v) in enumerate(metrics,4):dash.cell(r,1,k).font=Font(bold=True);dash.cell(r,2,v)
 dash.column_dimensions['A'].width=28;dash.column_dimensions['B'].width=45
 def add(name,rows,cols):
  ws=wb.create_sheet(name);ws.append(cols)
  for c in ws[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor=navy);c.alignment=Alignment(wrap_text=True)
  for row in rows:ws.append([row.get(k) if not isinstance(row.get(k),list) else ', '.join(map(str,row.get(k))) for k in cols])
  ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
  for col in ws.columns:ws.column_dimensions[col[0].column_letter].width=min(55,max(14,max(len(str(c.value or '')) for c in col)+2))
  for row in ws.iter_rows(min_row=2):
   for c in row:c.alignment=Alignment(vertical='top',wrap_text=True)
  return ws
 add('Executive Findings',d['findings'],['finding_id','title','theme','severity','classification','status','observed','business_impact','recommendation','verification','confidence','control_count'])
 add('Remediation Plan',d['remediation'],['finding_id','phase','title','priority','confidence','effort','owner','status','action','verification'])
 add('Limitations',d['limitations'],['control_id','area','title','status','severity','explanation','next_step','source'])
 add('Technical Controls',d['technical_controls'],['control_id','area','title','status','severity','observed','expected','evidence_source','confidence','frameworks'])
 # framework mapping as finding to controls
 fmap=[]
 for f in d['findings']:
  for cid in f['control_ids']:fmap.append({'finding_id':f['finding_id'],'finding':f['title'],'control_id':cid})
 add('Framework Mapping',fmap,['finding_id','finding','control_id'])
 # optimization and copilot summary sheets
 caps=o['capabilities'];add('Optimization',[{'area':'Licensing & FinOps',**caps.get('licensing_finops',{})},{'area':'Endpoint & Intune',**caps.get('endpoint_intune',{})}],['area','state','skus','users','feature_feeds','managed_devices','compliance_policies'])
 add('Copilot Readiness',[{'dimension':'Copilot & Agent','state':caps.get('copilot_agent',{}).get('state')},{'dimension':'Endpoint & Intune','state':caps.get('endpoint_intune',{}).get('state')},{'dimension':'Defender','state':caps.get('defender',{}).get('state')},{'dimension':'Licensing & FinOps','state':caps.get('licensing_finops',{}).get('state')}],['dimension','state'])
 wb.save(out)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);a=ap.parse_args();d=build();base=Path(a.output)/d['publication_id']/'Reporting-2.0';base.mkdir(parents=True,exist_ok=True)
 executive_pdf(d,base/'CloudOpt-M365-Executive-Assessment-2.0.pdf');technical_pdf(d,base/'CloudOpt-M365-Technical-Findings-2.0.pdf');copilot_pdf(d,base/'CloudOpt-Copilot-AI-Readiness-2.0.pdf');word_report(d,base/'CloudOpt-M365-Customer-Assessment-2.0.docx');workbook(d,base/'CloudOpt-M365-Customer-Workbook-2.0.xlsx');(base/'customer-intelligence-1.1.json').write_text(json.dumps(d,indent=2,ensure_ascii=False,default=str),encoding='utf-8');print('REPORTING 2.0 EXPORT PASS',d['publication_id']);[print(x.name,x.stat().st_size) for x in sorted(base.iterdir())]
if __name__=='__main__':main()
