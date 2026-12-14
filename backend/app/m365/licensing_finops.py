from __future__ import annotations
import json, os
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen
from urllib.parse import quote

GRAPH='https://graph.microsoft.com/v1.0'

def _get(token:str,path:str):
    req=Request(GRAPH+path,headers={'Authorization':f'Bearer {token}','Accept':'application/json'})
    with urlopen(req,timeout=90) as r:return json.loads(r.read().decode('utf-8-sig'))

def _csv(token:str,path:str):
    req=Request(GRAPH+path,headers={'Authorization':f'Bearer {token}','Accept':'text/csv'})
    with urlopen(req,timeout=120) as r:return r.read().decode('utf-8-sig')

def collect(token:str, pricing:dict[str,Any]|None=None):
    pricing=pricing or {}; skus=_get(token,'/subscribedSkus').get('value',[])
    users=[];url='/users?$select=id,userPrincipalName,accountEnabled,assignedLicenses,assignedPlans&$top=999'
    while url:
        page=_get(token,url);users+=page.get('value',[]);url=(page.get('@odata.nextLink') or '').replace(GRAPH,'') or None
    summary=[]
    for s in skus:
        sku=s.get('skuPartNumber');enabled=int((s.get('prepaidUnits') or {}).get('enabled') or 0);used=int(s.get('consumedUnits') or 0);available=max(0,enabled-used);assign=sum(1 for u in users if any(str(x.get('skuId','')).lower()==str(s.get('skuId','')).lower() for x in u.get('assignedLicenses',[])))
        price=(pricing.get('skus') or {}).get(sku,{}).get('monthly_unit_price');currency=pricing.get('currency','USD')
        annual_unused=round(available*float(price)*12,2) if price is not None else None
        summary.append({'sku_part_number':sku,'sku_id':s.get('skuId'),'purchased':enabled,'consumed':used,'assigned_users':assign,'available':available,'service_plans':len(s.get('servicePlans') or []),'monthly_unit_price':price,'currency':currency,'annual_unassigned_capacity_value':annual_unused})
    return {'source':'LIVE_MICROSOFT_GRAPH','sku_count':len(summary),'user_count':len(users),'skus':summary,'pricing_configured':bool(pricing.get('skus')),'guardrail':'Unassigned capacity value is shown only when an explicit price exists. No user licence reclaim/downgrade recommendation is made without usage and entitlement evidence.'}

def save_snapshot(data:dict[str,Any],path:Path):
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,indent=2),encoding='utf-8');return path
