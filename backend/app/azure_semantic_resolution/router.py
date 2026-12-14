from fastapi import APIRouter
from .engine import run_resolution,acquisition_plan,read,LATEST,PLAN
router=APIRouter(prefix='/semantic-resolution',tags=['CloudOpt Azure Semantic Resolution'])
@router.post('/run')
def run():return run_resolution()
@router.post('/plan')
def plan():return acquisition_plan()
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
@router.get('/acquisition-plan')
def get_plan():return read(PLAN,{'items':[]})
