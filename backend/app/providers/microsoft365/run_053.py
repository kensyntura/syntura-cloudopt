from __future__ import annotations
import argparse, json
from pathlib import Path
from .adapters.maester import adapt
from app.assessment.engine import run_engine

def main():
    p=argparse.ArgumentParser(); p.add_argument('--security',required=True); p.add_argument('--output-dir',required=True); a=p.parse_args()
    root=Path(__file__).parent
    security=json.loads(Path(a.security).read_text(encoding='utf-8-sig'))
    mappings=json.loads((root/'mappings/m365-0.5.3-mappings.json').read_text(encoding='utf-8'))
    baseline=json.loads((root/'baseline/m365-0.5.3.json').read_text(encoding='utf-8'))
    canonical=adapt(security,mappings)
    outdir=Path(a.output_dir); outdir.mkdir(parents=True,exist_ok=True)
    canonical_path=outdir/'m365-0.5.3-canonical-evidence.json'; canonical_path.write_text(json.dumps(canonical,indent=2,default=str),encoding='utf-8')
    assessment_id=str(canonical['context'].get('assessment_id') or 'm365-unknown').replace(':','-')
    snapshot_path=outdir/f'{assessment_id}-m365-0.5.3.json'
    snapshot=run_engine(assessment_id,baseline,canonical,snapshot_path)
    if not snapshot['scores']['reconciled']: raise SystemExit('Catalogue reconciliation failed')
    unsupported=[r for r in snapshot['results'] if r['outcome']=='FAIL' and not r.get('provenance')]
    if unsupported: raise SystemExit(f'FAIL results without provenance: {len(unsupported)}')
    print(json.dumps({'assessment_id':assessment_id,'scores':snapshot['scores'],'findings':len(snapshot['findings']),
        'canonical_evidence':str(canonical_path),'snapshot':str(snapshot_path)},indent=2))
if __name__=='__main__': main()
