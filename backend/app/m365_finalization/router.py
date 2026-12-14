import json
from fastapi import APIRouter,HTTPException
from .finalize import OUT,finalize
router=APIRouter(prefix='/api/m365/final',tags=['M365 Finalization'])
@router.post('/publish')
def publish():
 try:d,p=finalize();return {'publication_id':d['publication_id'],'product_state':d['product_state'],'feature_freeze':d['feature_freeze'],'summary':d['summary'],'trust_gate':d['trust_gate'],'quality_target':d['quality_target'],'path':str(p),'hash':d['publication_hash']}
 except Exception as e:raise HTTPException(500,str(e))
@router.get('/latest')
def latest():
 i=OUT/'latest.json'
 if not i.exists():raise HTTPException(404,'No final publication')
 x=json.loads(i.read_text());return json.loads(open(x['path'],encoding='utf-8').read())
