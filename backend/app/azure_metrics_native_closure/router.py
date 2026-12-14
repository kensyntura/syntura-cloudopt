from fastapi import APIRouter
from .engine import collect_metrics,run_closure,read,LATEST,METRICS
router=APIRouter(prefix='/metrics-native-closure',tags=['CloudOpt Azure Metrics and Native Closure'])
@router.post('/collect-metrics')
def metrics():return collect_metrics()
@router.post('/run')
def run():return run_closure()
@router.get('/latest')
def latest():return read(LATEST,{'state':'NOT_RUN'})
@router.get('/metrics')
def saved_metrics():return read(METRICS,{'records':[]})
