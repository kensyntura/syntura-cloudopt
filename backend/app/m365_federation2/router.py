import json
from fastapi import APIRouter,HTTPException
from .engine import OUT,run
router=APIRouter(prefix='/api/m365/federation/v2',tags=['M365 Canonical Evidence Federation 2.0'])
@router.post('/publish')
def publish():
 try:d,p=run();return {'publication_id':d['publication_id'],'summary':d['summary'],'capabilities':d['capabilities'],'validation':d['validation'],'path':str(p),'hash':d['publication_hash']}
 except Exception as e:raise HTTPException(500,str(e))
@router.get('/latest')
def latest():
 idx=OUT/'latest.json'
 if not idx.exists():raise HTTPException(404,'No federation publication')
 d=json.loads(idx.read_text(encoding='utf-8'));return json.loads(open(d['path'],encoding='utf-8').read())
