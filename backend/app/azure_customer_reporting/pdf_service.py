from __future__ import annotations
import csv,textwrap
from collections import Counter,defaultdict
from pathlib import Path

NAVY=(0.03,0.12,0.24); BLUE=(0.05,0.35,0.72); INK=(0.08,0.14,0.24); MUTED=(0.35,0.42,0.52); RED=(0.70,0.16,0.16); AMBER=(0.62,0.39,0.05); GREEN=(0.05,0.43,0.25); PALE=(0.95,0.97,0.99)
def _s(v): return str(v or '')
def _safe(s):return _s(s).replace('\\','\\\\').replace('(','\\(').replace(')','\\)').encode('latin-1','replace').decode('latin-1')
def _wrap(text,width=88):return textwrap.wrap(_s(text),width=width,break_long_words=False,break_on_hyphens=False,replace_whitespace=False) or ['']

def _write_pdf(path:Path,title:str,meta:str,pages:list[list[tuple]]):
    objs=[None,None,b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>'];kids=[]
    for pi,page in enumerate(pages,1):
        ops=['0.03 0.12 0.24 rg','0 792 612 50 re f','BT /F2 9 Tf 1 1 1 rg 42 814 Td (SYNTURA CLOUDOPT AZURE) Tj ET']
        for op in page:
            kind=op[0]
            if kind=='text':
                _,x,y,text,size,bold,color=op;r,g,b=color;ops.append(f'BT /F{2 if bold else 1} {size} Tf {r:.2f} {g:.2f} {b:.2f} rg {x} {y} Td ({_safe(text)}) Tj ET')
            elif kind=='rect':
                _,x,y,w,h,color=op;r,g,b=color;ops.append(f'{r:.2f} {g:.2f} {b:.2f} rg {x} {y} {w} {h} re f')
            elif kind=='line':
                _,x1,y1,x2,y2,color=op;r,g,b=color;ops.append(f'{r:.2f} {g:.2f} {b:.2f} RG {x1} {y1} m {x2} {y2} l S')
        ops.append(f'BT /F1 8 Tf .38 .43 .50 rg 42 24 Td (Confidential  |  {title}  |  Page {pi} of {len(pages)}) Tj ET')
        stream='\n'.join(ops).encode('latin-1');page_id=len(objs)+1;content_id=page_id+1;kids.append(page_id)
        objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 842] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>'.encode())
        objs.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
    objs[0]=b'<< /Type /Catalog /Pages 2 0 R >>';objs[1]=f"<< /Type /Pages /Kids [{' '.join(str(x)+' 0 R' for x in kids)}] /Count {len(kids)} >>".encode()
    out=bytearray(b'%PDF-1.4\n');offs=[]
    for i,o in enumerate(objs,1):offs.append(len(out));out+=f'{i} 0 obj\n'.encode()+o+b'\nendobj\n'
    x=len(out);out+=f'xref\n0 {len(objs)+1}\n0000000000 65535 f \n'.encode();out+=b''.join(f'{o:010d} 00000 n \n'.encode() for o in offs);out+=f'trailer << /Size {len(objs)+1} /Root 1 0 R >>\nstartxref\n{x}\n%%EOF'.encode();path.write_bytes(out)

class Page:
    def __init__(self,title):self.title=title;self.pages=[];self.ops=[];self.y=770
    def new(self):
        if self.ops:self.pages.append(self.ops)
        self.ops=[];self.y=768
    def ensure(self,h):
        if self.y-h<58:self.new()
    def text(self,text,size=9,bold=False,color=INK,x=46,width=86,leading=13,space=0):
        ls=_wrap(text,width);self.ensure(len(ls)*leading+space)
        for ln in ls:self.ops.append(('text',x,self.y,ln,size,bold,color));self.y-=leading
        self.y-=space
    def rule(self):self.ensure(8);self.ops.append(('line',46,self.y,566,self.y,(0.84,0.88,0.93)));self.y-=10
    def band(self,label,color=BLUE):
        self.ensure(30);self.ops.append(('rect',46,self.y-18,520,25,color));self.ops.append(('text',56,self.y-11,label,10,True,(1,1,1)));self.y-=35
    def box(self,title,lines,accent=BLUE):
        wrapped=[]
        for k,v in lines:
            vv=_wrap(v,78);wrapped.append((k,vv))
        h=42+sum(max(1,len(vv))*12+7 for _,vv in wrapped);self.ensure(h)
        top=self.y;self.ops.append(('rect',46,top-h+8,520,h,(0.965,0.977,0.992)));self.ops.append(('rect',46,top-h+8,5,h,accent));self.ops.append(('text',62,top-19,title,12,True,INK));yy=top-40
        for k,vv in wrapped:
            self.ops.append(('text',62,yy,k,8,True,MUTED));yy-=12
            for line in vv:self.ops.append(('text',62,yy,line,9,False,INK));yy-=12
            yy-=5
        self.y=top-h-4
    def finish(self):
        if self.ops:self.pages.append(self.ops);self.ops=[]
        return self.pages

def generate_pdfs(out:Path,manifest:dict):
    cp=out/'CloudOpt-Azure-Recommendations.csv';rows=list(csv.DictReader(cp.open(encoding='utf-8-sig'))) if cp.exists() else []
    p1=[r for r in rows if r.get('Priority')=='P1'];p3=[r for r in rows if r.get('Priority')=='P3'];cls=manifest.get('classification_summary',{}) or {}
    customer=_s(manifest.get('customer','Customer'));assessment=_s(manifest.get('assessment_run_id',''));evidence=_s(manifest.get('evidence_run_id',''));release=_s(manifest.get('release',''))
    meta=f'Customer: {customer}  |  Assessment: {assessment}  |  Evidence: {evidence}'
    # Executive, deliberately concise and grouped.
    d=Page('Executive Assessment');d.text('CloudOpt Azure Executive Assessment',22,True,NAVY,width=55,leading=25,space=5);d.text(meta,8,False,MUTED,width=105,leading=11,space=8);d.band('EXECUTIVE SUMMARY',NAVY)
    d.text(f'{len(rows)} provenance-valid recommendations. {len(p1)} confirmed immediate priorities and {len(p3)} provider-supported validation opportunities.',12,True,INK,width=74,leading=17,space=8)
    d.text(f"Customer actions: {cls.get('CUSTOMER_ACTION',22)}  |  Evidence gaps: {cls.get('EVIDENCE_GAP',623)}  |  Assessment boundaries: {cls.get('ASSESSMENT_BOUNDARY',7)}",9,False,INK,space=5)
    d.text('These input and evidence limitations remain separate from confirmed risks. Potential savings are presented only when supported by usable source evidence; estimates are never presented as realized savings.',9,False,MUTED,width=95,space=10)
    d.band(f'{len(p1)} CONFIRMED / CORROBORATED PRIORITIES',RED)
    for r in p1:d.box(f"{r.get('Priority')}  |  {r.get('Title')}",[('Affected resource',r.get('Resource','')),('Confidence',r.get('Confidence','')),('Why it matters',r.get('Why It Matters','')),('CloudOpt recommendation',r.get('CloudOpt Recommendation','')),('Validation',r.get('Validation',''))],RED)
    d.band(f'{len(p3)} VALIDATION OPPORTUNITIES',BLUE)
    bycat=defaultdict(list)
    for r in p3:bycat[r.get('Category') or 'Other'].append(r)
    for cat,items in sorted(bycat.items(), key=lambda x:(-len(x[1]),x[0])):
        resources=sorted({r.get('Resource','') for r in items if r.get('Resource')});d.text(f'{cat}: {len(items)} opportunity(s)',11,True,INK,space=2);d.text('Affected resources: '+', '.join(resources),8,False,MUTED,width=100,space=3)
        for r in items:d.text('• '+r.get('Title',''),8,False,INK,x=58,width=93,leading=11)
        d.y-=6
    d.band('TRUTH & NEXT STEPS',GREEN);d.text('Provider-supported opportunities require independent validation before CloudOpt treats them as confirmed customer conditions. Recollect evidence after each approved change and measure realized outcomes separately from estimated opportunities.',9,False,INK,width=95,space=5);d.text('Release: '+release,8,False,MUTED)
    ep=out/'CloudOpt-Azure-Executive-Assessment.pdf';_write_pdf(ep,'Executive Assessment',meta,d.finish())
    # Technical, recommendation cards with section grouping and page-safe headings.
    t=Page('Technical Assessment');t.text('CloudOpt Azure Technical Assessment',22,True,NAVY,width=55,leading=25,space=5);t.text(meta,8,False,MUTED,width=105,leading=11,space=7);t.band('ASSESSMENT PROVENANCE',NAVY)
    gate=(manifest.get('quality_gate') or {}).get('state','');prov=(manifest.get('provenance_integrity') or {}).get('state','')
    t.text(f'Recommendation quality gate: {gate}  |  Provenance integrity: {prov}',10,True,GREEN,space=5);t.text('Assessment-confirmed support requires a current FAIL outcome with COLLECTED evidence and positive confidence. Provider-supported signals remain validation opportunities unless independently confirmed.',9,False,INK,width=95,space=10)
    for pri,label,color,items in [('P1','CONFIRMED / CORROBORATED PRIORITIES',RED,p1),('P3','PROVIDER-SUPPORTED VALIDATION OPPORTUNITIES',BLUE,p3)]:
        t.band(f'{pri}  |  {label}  |  {len(items)}',color)
        for r in items:
            controls=r.get('Control IDs') or 'Provider-supported signal'
            t.box(f"{r.get('Priority')}  |  {r.get('Title')}",[('Resource / category',f"{r.get('Resource')}  |  {r.get('Category')}"),('Confidence',r.get('Confidence','')),('Evidence basis',r.get('Evidence Status','')),('What CloudOpt observed',r.get('Observed','')),('Why it matters',r.get('Why It Matters','')),('Recommended action',r.get('CloudOpt Recommendation','')),('Validation',r.get('Validation','')),('Technical mapping',controls)],color)
    t.band('METHOD & LIMITATIONS',NAVY);t.text('CloudOpt correlates recommendations by affected resource and normalized technical topic. Assessment-confirmed and corroborated recommendations retain auditable evidence provenance. Provider-supported opportunities are not promoted to confirmed findings without qualifying evidence. Opaque identities are excluded until resolved. Rightsizing is emitted only when utilization, capacity compatibility and cost evidence support a defensible action.',9,False,INK,width=95);t.text('Release: '+release,8,False,MUTED)
    tp=out/'CloudOpt-Azure-Technical-Assessment.pdf';_write_pdf(tp,'Technical Assessment',meta,t.finish());return ep,tp
