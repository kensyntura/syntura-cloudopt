from __future__ import annotations
import argparse,json,math
from pathlib import Path
from collections import Counter,defaultdict
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from openpyxl import Workbook
from openpyxl.styles import Font,PatternFill,Alignment
from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,KeepTogether
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4,landscape
from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.units import mm

ROOT=Path(r'C:\CloudOpt\cloudopt-0.2.0-alpha')
BACKEND=ROOT/'backend'; FINAL=BACKEND/'data'/'m365_finalization'; REP=BACKEND/'data'/'reports'
def latest():
 fs=list(FINAL.glob('*-FINAL1.json'))
 if not fs: raise FileNotFoundError('No FINAL1 publication found')
 return max(fs,key=lambda p:p.stat().st_mtime)
def load(): return json.loads(latest().read_text(encoding='utf-8-sig'))
def model(d):
 cs=d.get('controls') or []; fails=[x for x in cs if x.get('outcome')=='FAIL']; lim=[x for x in cs if x.get('outcome') not in {'PASS','FAIL','NOT_APPLICABLE','OUT_OF_SCOPE_PROVIDER'}]
 by=defaultdict(lambda:Counter())
 for x in cs:
  if x.get('outcome')!='OUT_OF_SCOPE_PROVIDER': by[x.get('domain') or 'Other'][x.get('outcome')]+=1
 order={'CRITICAL':0,'HIGH':1,'MEDIUM':2,'LOW':3,'INFO':4}
 fails.sort(key=lambda x:(order.get(str(x.get('severity')).upper(),9),x.get('domain',''),x.get('title','')))
 return {'d':d,'controls':cs,'fails':fails,'limits':lim,'domains':by,'summary':d.get('summary',{}),'caps':d.get('capabilities',{})}
PURPLE=colors.HexColor('#5036D5');NAVY=colors.HexColor('#11162D');BLUE=colors.HexColor('#1C64F2');RED=colors.HexColor('#C0362C');GREEN=colors.HexColor('#18864B');LIGHT=colors.HexColor('#F2F5FA');GREY=colors.HexColor('#667085')
def ptxt(v): return str(v if v is not None else '')
def pdf_styles():
 s=getSampleStyleSheet();s.add(ParagraphStyle(name='Cover',parent=s['Title'],fontSize=30,textColor=colors.white,leading=34,alignment=TA_CENTER,spaceAfter=18));s.add(ParagraphStyle(name='H1x',parent=s['Heading1'],textColor=PURPLE,spaceAfter=12));s.add(ParagraphStyle(name='Smallx',parent=s['BodyText'],fontSize=7,leading=9));return s
def metric_table(items):
 data=[[Paragraph(f'<b>{v}</b><br/><font size="7">{k}</font>',pdf_styles()['BodyText']) for k,v in items]]
 t=Table(data,colWidths=[42*mm]*len(items));t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,-1),LIGHT),('BOX',(0,0),(-1,-1),.25,colors.HexColor('#D0D5DD')),('VALIGN',(0,0),(-1,-1),'MIDDLE'),('ALIGN',(0,0),(-1,-1),'CENTER'),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),10)]));return t
def exec_pdf(m,out):
 d=m['d'];s=m['summary'];styles=pdf_styles();doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=14*mm,leftMargin=14*mm,topMargin=14*mm,bottomMargin=14*mm);story=[]
 story += [Table([['']],colWidths=[180*mm],rowHeights=[70*mm],style=[('BACKGROUND',(0,0),(-1,-1),NAVY)]),Paragraph('SYNTURA CLOUDOPT',styles['H1x']),Paragraph('Microsoft 365 Executive Assessment',styles['Title']),Paragraph(f"Publication: {d.get('publication_id')} | {d.get('product_state')}",styles['BodyText']),Spacer(1,8)]
 story += [metric_table([('PASS',s.get('pass',0)),('FAIL',s.get('fail',0)),('Evidence',f"{s.get('effective_coverage',0)}%"),('Critical',f"{s.get('critical_high_coverage',0)}%")]),Spacer(1,10),Paragraph('Assessment Assurance',styles['H1x']),Paragraph(f"Explained evidence: {s.get('explained_evidence_rate',0)}%. Unexplained critical gaps: {s.get('unexplained_critical_gaps',0)}. CloudOpt separates posture from evidence coverage; unavailable evidence is not converted into a failure.",styles['BodyText']),PageBreak()]
 rows=[['Priority','Theme','Finding','Observed / Evidence']]
 for x in m['fails'][:12]: rows.append([ptxt(x.get('severity')),ptxt(x.get('domain')),ptxt(x.get('title')),ptxt(x.get('observed') or x.get('reason'))[:180]])
 tbl=Table(rows,colWidths=[18*mm,34*mm,62*mm,62*mm],repeatRows=1);tbl.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('TEXTCOLOR',(0,0),(-1,0),colors.white),('FONTNAME',(0,0),(-1,0),'Helvetica-Bold'),('GRID',(0,0),(-1,-1),.2,colors.HexColor('#D0D5DD')),('VALIGN',(0,0),(-1,-1),'TOP'),('FONTSIZE',(0,0),(-1,-1),7),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT])]))
 story += [Paragraph('Executive Findings Dashboard',styles['H1x']),tbl,PageBreak(),Paragraph('Workload Summary',styles['H1x'])]
 dr=[['Domain','Pass','Fail','Limited','N/A']]
 for k,v in sorted(m['domains'].items()):dr.append([k,v['PASS'],v['FAIL'],sum(n for o,n in v.items() if o not in {'PASS','FAIL','NOT_APPLICABLE'}),v['NOT_APPLICABLE']])
 dt=Table(dr,colWidths=[76*mm,24*mm,24*mm,28*mm,20*mm],repeatRows=1);dt.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PURPLE),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.2,colors.grey),('FONTSIZE',(0,0),(-1,-1),8)]));story += [dt,Spacer(1,14),Paragraph('Recommended 90-Day Roadmap',styles['H1x']),Paragraph('0–30 days: address high-severity evidence-backed failures and confirm ownership. 31–60 days: close authorized configuration gaps and evidence limitations with the greatest business impact. 61–90 days: verify remediation, refresh evidence, and publish a new immutable assessment.',styles['BodyText'])]
 doc.build(story)
def tech_pdf(m,out):
 styles=pdf_styles();doc=SimpleDocTemplate(str(out),pagesize=landscape(A4),rightMargin=10*mm,leftMargin=10*mm,topMargin=10*mm,bottomMargin=10*mm);story=[Paragraph('Syntura CloudOpt - Microsoft 365 Technical Assessment',styles['H1x']),Paragraph(f"Publication {m['d'].get('publication_id')}",styles['BodyText']),Spacer(1,8)]
 for domain in sorted(m['domains']):
  subset=[x for x in m['controls'] if (x.get('domain') or 'Other')==domain]
  story += [Paragraph(domain,styles['H1x'])]
  rows=[['Control ID','Control','Outcome','Severity','Observed','Evidence source']]
  for x in subset:rows.append([ptxt(x.get('cloudopt_id')),ptxt(x.get('title'))[:120],ptxt(x.get('outcome')),ptxt(x.get('severity')),ptxt(x.get('observed') or x.get('reason'))[:160],ptxt(x.get('evidence_source'))])
  t=Table(rows,colWidths=[44*mm,74*mm,31*mm,23*mm,77*mm,35*mm],repeatRows=1);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),NAVY),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.2,colors.HexColor('#D0D5DD')),('FONTSIZE',(0,0),(-1,-1),6.5),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,LIGHT])]))
  story += [t,PageBreak()]
 doc.build(story)
def copilot_pdf(m,out):
 styles=pdf_styles();d=m['d'];caps=m['caps'];doc=SimpleDocTemplate(str(out),pagesize=A4,rightMargin=15*mm,leftMargin=15*mm,topMargin=15*mm,bottomMargin=15*mm);story=[Paragraph('Syntura CloudOpt',styles['H1x']),Paragraph('Microsoft 365 Copilot & AI Readiness',styles['Title']),Paragraph(f"Derived from {d.get('publication_id')}",styles['BodyText']),Spacer(1,12)]
 story += [Paragraph('Readiness Evidence',styles['H1x']),Paragraph('CloudOpt evaluates Copilot readiness using identity, endpoint, Defender, Purview, SharePoint/OneDrive, Teams, Microsoft 365 Apps, licensing and specialist AI/agent evidence. Missing specialist APIs remain explicit evidence limitations.',styles['BodyText']),Spacer(1,8)]
 cp=caps.get('copilot_agent',{});rows=[['Dimension','State'],['Copilot & Agent evidence',ptxt(cp.get('state'))],['Assessment evidence',ptxt(caps.get('assessment',{}).get('state'))],['Endpoint & Intune',ptxt(caps.get('endpoint_intune',{}).get('state'))],['Defender',ptxt(caps.get('defender',{}).get('state'))],['Licensing & FinOps',ptxt(caps.get('licensing_finops',{}).get('state'))]]
 t=Table(rows,colWidths=[90*mm,80*mm]);t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),PURPLE),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),.25,colors.grey),('FONTSIZE',(0,0),(-1,-1),9)]));story += [t,Spacer(1,12),Paragraph('AI / Copilot Evidence Limitations',styles['H1x'])]
 for x in [z for z in m['limits'] if 'Copilot' in (z.get('domain') or '')][:20]:story += [Paragraph(f"<b>{ptxt(x.get('title'))}</b> - {ptxt(x.get('outcome'))}: {ptxt(x.get('reason') or x.get('observed'))}",styles['BodyText']),Spacer(1,4)]
 doc.build(story)
def docx_report(m,out):
 d=Document();sec=d.sections[0];sec.top_margin=Inches(.7);sec.bottom_margin=Inches(.7);p=d.add_paragraph();p.alignment=WD_ALIGN_PARAGRAPH.CENTER;r=p.add_run('SYNTURA CLOUDOPT\n');r.bold=True;r.font.size=Pt(14);r.font.color.rgb=RGBColor(80,54,213);r=p.add_run('Microsoft 365 Assessment Report');r.bold=True;r.font.size=Pt(26)
 d.add_paragraph(f"Publication: {m['d'].get('publication_id')}\nState: {m['d'].get('product_state')}")
 d.add_heading('Executive Summary',1);s=m['summary'];d.add_paragraph(f"PASS {s.get('pass',0)} | FAIL {s.get('fail',0)} | Effective evidence {s.get('effective_coverage',0)}% | Critical evidence {s.get('critical_high_coverage',0)}%")
 d.add_paragraph('CloudOpt distinguishes security posture from evidence coverage. Evidence limitations are disclosed rather than converted to failures.')
 d.add_heading('Executive Findings',1);t=d.add_table(rows=1,cols=5);t.style='Table Grid';hdr=t.rows[0].cells
 for i,x in enumerate(['Priority','Theme','Finding','Evidence','Recommendation']):hdr[i].text=x
 for x in m['fails'][:20]:cells=t.add_row().cells;vals=[x.get('severity'),x.get('domain'),x.get('title'),x.get('observed') or x.get('reason'),x.get('remediation') or 'Validate and remediate or document exception.'];[setattr(c,'text',ptxt(v)) for c,v in zip(cells,vals)]
 d.add_heading('Evidence Limitations',1)
 for x in m['limits'][:40]:d.add_paragraph(f"{x.get('cloudopt_id')} | {x.get('outcome')} | {x.get('title')}",style='List Bullet')
 d.add_heading('90-Day Roadmap',1);d.add_paragraph('0–30 days: address evidence-backed high-risk findings.\n31–60 days: close authorized evidence gaps and configuration weaknesses.\n61–90 days: verify remediation and publish a new immutable assessment.')
 d.save(out)
def excel_report(m,out):
 wb=Workbook();ws=wb.active;ws.title='Executive Summary';summary=[('Publication',m['d'].get('publication_id')),('Product state',m['d'].get('product_state')),('PASS',m['summary'].get('pass')),('FAIL',m['summary'].get('fail')),('Effective evidence %',m['summary'].get('effective_coverage')),('Critical evidence %',m['summary'].get('critical_high_coverage')),('Unexplained critical',m['summary'].get('unexplained_critical_gaps'))]
 for r,(k,v) in enumerate(summary,1):ws.cell(r,1,k);ws.cell(r,2,v);ws.cell(r,1).font=Font(bold=True)
 def sheet(name,rows,cols):
  sh=wb.create_sheet(name);sh.append(cols)
  for c in sh[1]:c.font=Font(bold=True,color='FFFFFF');c.fill=PatternFill('solid',fgColor='11162D')
  for x in rows:sh.append([x.get(k) for k in cols]);sh.freeze_panes='A2';sh.auto_filter.ref=sh.dimensions
  for col in sh.columns:sh.column_dimensions[col[0].column_letter].width=min(45,max(12,max(len(str(c.value or '')) for c in col)+2))
 sheet('Controls',m['controls'],['cloudopt_id','domain','title','outcome','severity','expected','observed','confidence','evidence_source','evidence_dataset','evidence_type'])
 sheet('Findings',m['fails'],['cloudopt_id','domain','title','severity','observed','confidence','remediation','verification'])
 sheet('Limitations',m['limits'],['cloudopt_id','domain','title','outcome','severity','reason','evidence_source'])
 wb.save(out)
def main():
 ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);a=ap.parse_args();m=model(load());out=Path(a.output)/m['d']['publication_id'];out.mkdir(parents=True,exist_ok=True)
 exec_pdf(m,out/'CloudOpt-M365-Executive-Report.pdf');tech_pdf(m,out/'CloudOpt-M365-Technical-Assessment.pdf');copilot_pdf(m,out/'CloudOpt-Copilot-AI-Readiness.pdf');docx_report(m,out/'CloudOpt-M365-Assessment-Editable.docx');excel_report(m,out/'CloudOpt-M365-Assessment-Workbook.xlsx')
 (out/'report-model-v1.1.json').write_text(json.dumps({'publication_id':m['d']['publication_id'],'summary':m['summary'],'capabilities':m['caps'],'domains':{k:dict(v) for k,v in m['domains'].items()}},indent=2,default=str),encoding='utf-8')
 print('REPORTING 1.1 EXPORT PASS',m['d']['publication_id']);[print(x) for x in sorted(out.iterdir())]
if __name__=='__main__':main()
