from fastapi import APIRouter
from .collector import collect,read,LATEST as EVIDENCE
from .resolver import resolve,LATEST as ASSESSMENT
router=APIRouter(prefix='/final-evidence',tags=['Azure Final Evidence Acquisition'])
@router.post('/collect')
def api_collect():return collect()
@router.post('/resolve')
def api_resolve():return resolve()
@router.get('/latest')
def latest():return {'evidence':read(EVIDENCE,{}),'assessment':read(ASSESSMENT,{})}
