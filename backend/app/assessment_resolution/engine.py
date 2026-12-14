from __future__ import annotations
from datetime import datetime,timezone
from .models import ResolutionResult,FINAL
from .applicability import determine
from .evaluators import EVALUATORS
class ResolutionEngine:
 def __init__(self,registry,customer_actions=None):self.registry=registry;self.customer_actions=customer_actions or []
 def resolve(self,contract,context):
  log=[];applies,reason=determine(contract,context)
  if not applies:return ResolutionResult(contract.control_id,'NOT_APPLICABLE',reason,'Control does not apply to this tenant.',100,resolution_log=log,recommendation=contract.recommendation)
  evidence={};unresolved=[]
  for req in contract.required_evidence:
   env=self.registry.get(req.provider,req.key)
   if not env or env.state!='COLLECTED':
    log.append({'phase':'ACQUIRE','evidence':req.key,'action':'primary_collector'})
    env=self.registry.acquire(req.provider,req.key,context,contract.resolution.retries)
   if env.state!='COLLECTED':
    for alt in req.alternate_keys:
     log.append({'phase':'ACQUIRE','evidence':req.key,'action':'alternate','alternate':alt})
     alt_env=self.registry.acquire(req.provider,alt,context,contract.resolution.retries)
     if alt_env.state=='COLLECTED':env=alt_env;break
   evidence[req.key]=env
   if req.required and env.state!='COLLECTED':unresolved.append((req,env))
  if unresolved:
   permission=next(((r,e) for r,e in unresolved if e.state=='PERMISSION_REQUIRED'),None)
   if permission:return ResolutionResult(contract.control_id,'PARTIAL','PARTIAL_PERMISSION_REQUIRED',permission[1].reason or 'Permission required',55,evidence=[e.__dict__ for _,e in unresolved],recommendation=contract.recommendation,resolution_log=log)
   if contract.resolution.allow_customer_action and contract.evaluator_args.get('business_context_key'):
    key=contract.evaluator_args['business_context_key'];action={'type':'CUSTOMER_ACTION_REQUIRED','key':key,'title':contract.title,'prompt':contract.evaluator_args.get('business_prompt','Required business context is undefined.')};self.customer_actions.append(action)
    return ResolutionResult(contract.control_id,'FAIL','CUSTOMER_ACTION_REQUIRED',action['prompt'],100,recommendation=contract.recommendation,customer_action=action,resolution_log=log)
   return ResolutionResult(contract.control_id,'PARTIAL','PARTIAL_MISSING_PROPERTY','Required technical evidence could not be resolved.',50,evidence=[e.__dict__ for _,e in unresolved],recommendation=contract.recommendation,resolution_log=log)
  fn=EVALUATORS.get(contract.evaluator)
  if not fn:return ResolutionResult(contract.control_id,'PARTIAL','PARTIAL_MANUAL_VERIFICATION',f'Unknown evaluator {contract.evaluator}',0,recommendation=contract.recommendation,resolution_log=log)
  state,observed=fn(evidence,contract.evaluator_args,context);confidence=min([x.confidence for x in evidence.values()]or[100]);reason_code='EVALUATED_'+state
  return ResolutionResult(contract.control_id,state,reason_code,'Control evaluated from its declared evidence contract.',confidence,observed,[x.__dict__ for x in evidence.values()],contract.recommendation,None,log)
 def run(self,contracts,context):
  results=[self.resolve(c,context) for c in contracts];counts={s:sum(x.state==s for x in results) for s in ['PASS','FAIL','PARTIAL','NOT_APPLICABLE']};app=sum(x.state!='NOT_APPLICABLE' for x in results);covered=sum(x.state in {'PASS','FAIL','PARTIAL'} for x in results);return {'results':[x.to_dict() for x in results],'quality':{'catalogue':len(results),'applicable':app,'catalogue_disposition':100.0 if results else 100.0,'applicable_evidence_coverage':round(covered/app*100,2) if app else 100.0,'counts':counts,'customer_actions':len(self.customer_actions),'reconciled':sum(counts.values())==len(results)},'customer_actions':self.customer_actions}
