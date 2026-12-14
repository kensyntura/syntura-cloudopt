from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime,timezone
from typing import Any,Callable
@dataclass
class EvidenceEnvelope:
 key:str; provider:str; state:str; collected_at:str|None; records:list[dict[str,Any]]; reason:str|None=None; source:str|None=None; confidence:int=100
class EvidenceRegistry:
 def __init__(self):self.collectors:dict[tuple[str,str],Callable]={};self.cache:dict[tuple[str,str],EvidenceEnvelope]={}
 def register(self,provider,key,collector):self.collectors[(provider,key)]=collector
 def put(self,e:EvidenceEnvelope):self.cache[(e.provider,e.key)]=e;return e
 def get(self,provider,key):return self.cache.get((provider,key))
 def acquire(self,provider,key,context,retries=3):
  c=self.collectors.get((provider,key))
  if not c:return EvidenceEnvelope(key,provider,'COLLECTOR_MISSING',None,[],reason='No collector registered',confidence=0)
  last=None
  for n in range(1,retries+1):
   try:
    e=c(context);return self.put(e)
   except PermissionError as x:last=EvidenceEnvelope(key,provider,'PERMISSION_REQUIRED',None,[],reason=str(x),confidence=0);break
   except Exception as x:last=EvidenceEnvelope(key,provider,'COLLECTION_ERROR',None,[],reason=str(x),confidence=0)
  return last or EvidenceEnvelope(key,provider,'COLLECTION_ERROR',None,[],reason='Unknown collection error',confidence=0)
