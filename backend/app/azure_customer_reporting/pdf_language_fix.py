"""Presentation-only PDF terminology normalization for CloudOpt Azure RC1.1."""
from __future__ import annotations
from io import BytesIO
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, TextStringObject, ByteStringObject, ArrayObject
from reportlab.pdfgen import canvas

REPLACEMENTS = (
    ('MEDIUM / PROVIDER-SUPPORTED', 'Review recommended'),
    ('HIGH / ASSESSMENT-CONFIRMED', 'Confirmed by CloudOpt'),
    ('HIGH / CORROBORATED', 'Corroborated'),
    ('HIGHAVAILABILITY', 'High Availability'),
    ('HighAvailability', 'High Availability'),
    ('Confidence', 'Verification status'),
)
GUIDE = (
    'Verification status explains what the collected evidence establishes, not a probability.',
    'Confirmed by CloudOpt: qualifying assessment evidence confirms the condition.',
    'Corroborated: qualifying independent evidence sources support the condition.',
    'Review recommended: not yet confirmed as a finding; validate workload requirements',
    'and current configuration before approving an implementation change.',
    'Priority indicates urgency; potential risk and recommended action are separate.',
    'Internal provenance codes remain unchanged in the recommendation CSV.',
)

def _replace(v):
    if not isinstance(v, (TextStringObject, ByteStringObject)):
        return v, 0
    text = str(v)
    count = 0
    for a, b in REPLACEMENTS:
        count += text.count(a)
        text = text.replace(a, b)
    return TextStringObject(text), count

def _guide_page(width, height):
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=(float(width), float(height)))
    c.setFillColorRGB(0.035, 0.12, 0.24)
    c.rect(0, float(height)-92, float(width), 92, stroke=0, fill=1)
    c.setFillColorRGB(1,1,1)
    c.setFont('Helvetica-Bold', 18)
    c.drawString(44, float(height)-55, 'Verification status guide')
    c.setFillColorRGB(0.10, 0.19, 0.31)
    c.setFont('Helvetica', 10)
    y = float(height)-135
    for line in GUIDE:
        c.drawString(44, y, line)
        y -= 25
    c.setFont('Helvetica', 9)
    c.drawString(44, 55, 'CloudOpt Azure | Customer presentation language | RC1.1')
    c.save()
    buf.seek(0)
    return PdfReader(buf).pages[0]

def normalize_pdf(path: Path, append_guide=True):
    if not path.exists():
        raise FileNotFoundError(path)
    reader = PdfReader(str(path))
    writer = PdfWriter()
    changes = 0
    for page in reader.pages:
        page = writer.add_page(page)
        contents = page.get_contents()
        if contents is None:
            continue
        stream = ContentStream(contents, reader)
        for operands, op in stream.operations:
            if op in (b'Tj', b"'", b'"'):
                idx = 0 if op != b'"' else 2
                if len(operands) > idx:
                    operands[idx], n = _replace(operands[idx]); changes += n
            elif op == b'TJ' and operands and isinstance(operands[0], ArrayObject):
                for i, item in enumerate(operands[0]):
                    operands[0][i], n = _replace(item); changes += n
        page.replace_contents(stream)
    if append_guide:
        # A separate page is intentional: never cover customer evidence or alter page layout.
        last = reader.pages[-1]
        writer.add_page(_guide_page(last.mediabox.width, last.mediabox.height))
    writer.add_metadata({'/Title': 'CloudOpt Azure Customer Assessment', '/Producer': 'CloudOpt RC1.1 customer language presentation'})
    tmp = path.with_name(path.stem + '.rc11-tmp.pdf')
    with tmp.open('wb') as f: writer.write(f)
    check = PdfReader(str(tmp))
    text = '\n'.join(p.extract_text() or '' for p in check.pages)
    forbidden = ('MEDIUM / PROVIDER-SUPPORTED', 'HIGH / ASSESSMENT-CONFIRMED', 'HIGH / CORROBORATED', 'HighAvailability', 'HIGHAVAILABILITY')
    bad = [x for x in forbidden if x in text]
    if bad or 'Verification status guide' not in text:
        tmp.unlink(missing_ok=True)
        raise ValueError('PDF presentation verification failed: ' + ', '.join(bad))
    tmp.replace(path)
    return changes

def finalize_pdf_language(out):
    out = Path(out)
    for name in ('CloudOpt-Azure-Customer-Assessment-Report.pdf', 'CloudOpt-Azure-Technical-Assessment.pdf'):
        normalize_pdf(out / name)
