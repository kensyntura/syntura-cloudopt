from __future__ import annotations
from fastapi import APIRouter,HTTPException
from .cost_collector import collect as collect_cost,LATEST as COST_LATEST
from .controls import evaluate as evaluate_controls,LATEST as CONTROLS_LATEST
import json
router=APIRouter(prefix='/gate-closure',tags=['Azure Production Gate Closure'])
@router.post('/cost/collect')
def cost_collect():return collect_cost()
@router.get('/cost')
def cost():return json.loads(COST_LATEST.read_text(encoding='utf-8-sig')) if COST_LATEST.exists() else {'state':'NOT_COLLECTED'}
@router.post('/controls/evaluate')
def controls_evaluate():return evaluate_controls()
@router.get('/controls')
def controls():return json.loads(CONTROLS_LATEST.read_text(encoding='utf-8-sig')) if CONTROLS_LATEST.exists() else {'state':'NOT_EVALUATED'}
