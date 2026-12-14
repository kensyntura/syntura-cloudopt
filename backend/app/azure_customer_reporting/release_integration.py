"""Fail-closed customer report release orchestration; presentation only."""
from pathlib import Path
import csv
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream,TextStringObject,ArrayObject
from io import BytesIO
from reportlab.pdfgen import canvas
from openpyxl import load_workbook

REPLACEMENTS=[('HIGH / ASSESSMENT-CONFIRMED','Confirmed by CloudOpt'),('HIGH / CORROBORATED','Corroborated'),('MEDIUM / PROVIDER-SUPPORTED','Review recommended'),('HIGHAVAILABILITY','High Availability'),('HighAvailability','High Availability'),('Confidence','Verification status')]
NOTE='Review recommended: not yet confirmed as a finding. Validate the current configuration and workload requirements before approving a change.'

def _guide(w,h):
 b=BytesIO();c=canvas.Canvas(b,pagesize=(float(w),float(h)))
 c.setFillColorRGB(.04,.13,.26);c.rect(0,float(h)-85,float(w),85,fill=1,stroke=0)
 c.setFillColorRGB(1,1,1);c.setFont('Helvetica-Bold',16);c.drawString(40,float(h)-50,'Verification status guide')
 c.setFillColorRGB(.09,.17,.29);c.setFont('Helvetica',10)
 for i,t in enumerate(['Confirmed by CloudOpt: qualifying assessment evidence confirms the condition.','Corroborated: independent evidence sources support the condition.',NOTE,'Priority indicates urgency. Potential risk and recommended action are separate.','Technical provenance remains unchanged in the source recommendations CSV.']):
  c.drawString(40,float(h)-135-28*i,t)
 c.save();b.seek(0);return PdfReader(b).pages[0]

def _pdf(path):
 reader=PdfReader(str(path));writer=PdfWriter();changed=0
 for original in reader.pages:
  page=writer.add_page(original);content=page.get_contents()
  if content is None:continue
  stream=ContentStream(content,reader)
  for operands,operator in stream.operations:
   if operator in (b'Tj',b"'",b'"'):
    i=2 if operator==b'"' else 0
    if len(operands)>i and isinstance(operands[i],TextStringObject):
     t=str(operands[i]);new=t
     for a,b in REPLACEMENTS:new=new.replace(a,b)
     if new!=t:operands[i]=TextStringObject(new);changed+=1
   elif operator==b'TJ' and operands and isinstance(operands[0],ArrayObject):
    for i,v in enumerate(operands[0]):
     if isinstance(v,TextStringObject):
      t=str(v);new=t
      for a,b in REPLACEMENTS:new=new.replace(a,b)
      if new!=t:operands[0][i]=TextStringObject(new);changed+=1
  page.replace_contents(stream)
 text='\n'.join(p.extract_text() or '' for p in reader.pages)
 if 'Verification status guide' not in text:
  writer.add_page(_guide(reader.pages[0].mediabox.width,reader.pages[0].mediabox.height))
 tmp=path.with_suffix('.release-tmp.pdf')
 with tmp.open('wb') as f:writer.write(f)
 check='\n'.join(p.extract_text() or '' for p in PdfReader(str(tmp)).pages)
 for a,_ in REPLACEMENTS[:5]:
  if a in check:tmp.unlink(missing_ok=True);raise ValueError(f'PDF internal label remains: {path.name}: {a}')
 if 'Verification status' not in check or 'not yet confirmed as a finding' not in check.lower():
  tmp.unlink(missing_ok=True);raise ValueError(f'PDF customer explanation missing: {path.name}')
 tmp.replace(path)
 return changed

def _html(path):
 text=path.read_text(encoding='utf-8-sig')
 for a,b in REPLACEMENTS:text=text.replace(a,b)
 text=text.replace('>Confidence<','>Verification status<')
 if 'not yet confirmed as a finding' not in text.lower():
  text=text.replace('</body>','<p class="verification-note">'+NOTE+'</p></body>')
 path.write_text(text,encoding='utf-8')

def _tracker(path):
 wb=load_workbook(path)
 ws=wb['Findings & Recommendations'];heads=[str(c.value or '') for c in ws[1]]
 required=['Primary Baseline','Full Resource ID','Mapping Status','Customer Risk Rating']
 missing=[x for x in required if x not in heads]
 if missing:raise ValueError('Tracker integrity missing: '+', '.join(missing))
 if 'Verification Status' not in heads:
  c=ws.max_column+1;ws.cell(1,c,'Verification Status');heads.append('Verification Status')
 else:c=heads.index('Verification Status')+1
 kind=heads.index('Finding Type')+1
 for row in range(2,ws.max_row+1):
  v=str(ws.cell(row,kind).value or '')
  ws.cell(row,c,'Review recommended' if 'opportunity' in v.lower() else 'Confirmed by CloudOpt')
 wb.save(path)

def finalize_and_validate(out):
 out=Path(out)
 rec=out/'CloudOpt-Azure-Recommendations.csv'
 rows=list(csv.DictReader(rec.open(encoding='utf-8-sig')))
 if len(rows)!=28 or sum(x.get('Priority')=='P1' for x in rows)!=3 or sum(x.get('Priority')=='P3' for x in rows)!=25:
  raise ValueError('Frozen RC1.3.1 28/3/25 truth gate failed')
 tracker=out/'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx'
 _tracker(tracker)
 for name in ['CloudOpt-Azure-Customer-Assessment-Report.pdf','CloudOpt-Azure-Executive-Assessment.pdf','CloudOpt-Azure-Technical-Assessment.pdf']:_pdf(out/name)
 for name in ['CloudOpt-Azure-Executive-Assessment.html','CloudOpt-Azure-Technical-Assessment.html']:_html(out/name)
 w=load_workbook(tracker,read_only=True)
 s=w['Findings & Recommendations'];h=[str(x.value or '') for x in s[1]]
 if 'Verification Status' not in h or s.max_row!=29:raise ValueError('Final tracker validation failed')
 for name in ['CloudOpt-Azure-Customer-Assessment-Report.pdf','CloudOpt-Azure-Executive-Assessment.pdf','CloudOpt-Azure-Technical-Assessment.pdf']:
  text='\n'.join(p.extract_text() or '' for p in PdfReader(str(out/name)).pages)
  if 'Verification status' not in text or 'Review recommended' not in text:raise ValueError('Final PDF validation failed: '+name)
 return {'release':'CloudOpt Azure Customer Release Integration RC1.1','recommendations':28,'P1':3,'P3':25,'status':'PRESENTATION_VALIDATED'}
