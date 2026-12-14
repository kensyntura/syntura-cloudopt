from fastapi import APIRouter
from .library import build_library,read,LIB
router=APIRouter(prefix='/complete-library',tags=['CloudOpt Azure Complete Control Library'])
@router.post('/build')
def build():return build_library()
@router.get('/library')
def library():return read(LIB,{'controls':[]})
@router.get('/summary')
def summary():return build_library()['summary']
