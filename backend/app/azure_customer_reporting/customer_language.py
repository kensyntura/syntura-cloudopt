"""CloudOpt Azure customer-language presentation adapter. Never changes recommendation source data."""
from __future__ import annotations
import csv
import re
from pathlib import Path

REVIEW_NOTE = "Review recommended means this opportunity is Not yet confirmed as a finding. Validate the current configuration and workload requirements before approving a change."

def verification(priority='', confidence=''):
    c=str(confidence or '').upper().replace('-', '_').replace(' ', '_')
    if 'CORROBORATED' in c: return 'Corroborated'
    if 'ASSESSMENT_CONFIRMED' in c or 'ASSESSMENTCONFIRMED' in c: return 'Confirmed by CloudOpt'
    if 'PROVIDER_SUPPORTED' in c or 'PROVIDERSUPPORTED' in c: return 'Review recommended'
    return 'Confirmed by CloudOpt' if str(priority).upper()=='P1' else 'Review recommended'

def friendly(value):
    s=str(value or '')
    s=re.sub(r'HighAvailability', 'High Availability', s, flags=re.I)
    s=re.sub(r'\bHIGH\s*AVAILABILITY\b','High Availability',s,flags=re.I)
    s=s.replace('HIGH / ASSESSMENT-CONFIRMED','Confirmed by CloudOpt').replace('HIGH / ASSESSMENT_CONFIRMED','Confirmed by CloudOpt')
    s=s.replace('HIGH / CORROBORATED','Corroborated').replace('MEDIUM / PROVIDER-SUPPORTED','Review recommended').replace('MEDIUM / PROVIDER_SUPPORTED','Review recommended')
    return s

def short_title(title,resource):
    t=friendly(title);r=str(resource or '').strip()
    if r and len(r)>2:
        t=re.sub(r'\s+for\s+'+re.escape(r)+r'$', '', t, flags=re.I)
    return t

def patch_pdf_presentation():
    # Adapt only customer display functions. Original CSV and manifest remain immutable.
    from . import customer_report as cr
    if getattr(cr, '_cloudopt_language_rc1', False): return
    orig_card=cr.Doc.rec_card
    def rec_card(self, row, accent=None):
        r=dict(row)
        r['Title']=short_title(r.get('Title',''),r.get('Resource',''))
        r['Confidence']=verification(r.get('Priority'),r.get('Confidence'))
        r['Category']=friendly(r.get('Category',''))
        if accent is None: return orig_card(self,r)
        return orig_card(self,r,accent)
    cr.Doc.rec_card=rec_card
    orig_table=cr.Doc.table
    def table(self, headers, rows, widths=None):
        h=[('Verification status' if str(x).strip().lower()=='confidence' else friendly(x)) for x in headers]
        rr=[[friendly(x) for x in row] for row in rows]
        if 'Verification status' in h:
            i=h.index('Verification status')
            for row in rr:
                if i<len(row): row[i]=verification('',row[i])
        if 'CloudOpt opportunity' in h and 'Affected resource' in h:
            ri=h.index('Affected resource');ti=h.index('CloudOpt opportunity')
            for row in rr:
                if ri<len(row) and ti<len(row): row[ti]=short_title(row[ti],row[ri])
        return orig_table(self,h,rr,widths)
    cr.Doc.table=table
    orig_band=cr.Doc.band
    def band(self,label,color=None):
        if color is None: return orig_band(self,friendly(label))
        return orig_band(self,friendly(label),color)
    cr.Doc.band=band
    cr._cloudopt_language_rc1=True

def polish_html(out:Path):
    # Display-only replacements; no raw evidence or recommendation CSV edits.
    for name in ('CloudOpt-Azure-Executive-Assessment.html','CloudOpt-Azure-Technical-Assessment.html'):
        p=out/name
        if not p.exists(): continue
        text=p.read_text(encoding='utf-8-sig')
        text=text.replace('MEDIUM / PROVIDER-SUPPORTED','Review recommended').replace('HIGH / ASSESSMENT-CONFIRMED','Confirmed by CloudOpt').replace('HIGH / CORROBORATED','Corroborated')
        text=text.replace('HighAvailability','High Availability').replace('HIGHAVAILABILITY','High Availability')
        text=re.sub(r'>Confidence<', '>Verification status<', text, flags=re.I)
        if 'Review recommended' in text and REVIEW_NOTE not in text:
            text=text.replace('</body>', '<p class="verification-note">'+REVIEW_NOTE+'</p></body>')
        p.write_text(text,encoding='utf-8')

def polish_tracker(out:Path):
    p=out/'CloudOpt-Azure-Evidence-Risk-Remediation-Tracker.xlsx'
    if not p.exists(): return
    from openpyxl import load_workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    w=load_workbook(p)
    if 'Findings & Recommendations' not in w: return
    s=w['Findings & Recommendations']
    heads=[str(c.value or '') for c in s[1]]
    if 'Verification Status' in heads: return
    col=s.max_column+1
    s.cell(1,col,'Verification Status')
    s.cell(1,col).font=Font(bold=True,color='FFFFFF')
    s.cell(1,col).fill=PatternFill('solid',fgColor='0B2A4A')
    s.column_dimensions[get_column_letter(col)].width=26
    kind=heads.index('Finding Type')+1 if 'Finding Type' in heads else None
    pri=heads.index('Priority')+1 if 'Priority' in heads else None
    for i in range(2,s.max_row+1):
        k=str(s.cell(i,kind).value or '') if kind else ''
        pr=str(s.cell(i,pri).value or '') if pri else ''
        s.cell(i,col,'Review recommended' if 'opportunity' in k.lower() else verification(pr,''))
    # Preserve table validity by extending its range to include the new string header.
    # Keep existing structured table unchanged; new customer field is adjacent.
    s.auto_filter.ref=f'A1:{get_column_letter(col)}{s.max_row}'
    w.save(p)

def finalize_customer_language(out):
    out=Path(out)
    polish_html(out)
    polish_tracker(out)
