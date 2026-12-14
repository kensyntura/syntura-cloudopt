from __future__ import annotations
from typing import Any
EVALUATORS={}
def evaluator(name):
 def wrap(fn):EVALUATORS[name]=fn;return fn
 return wrap
@evaluator('count_equals')
def count_equals(ev,args,ctx):
 rows=ev[args['evidence']].records;expected=int(args.get('expected',0));n=len(rows);return ('PASS' if n==expected else 'FAIL',{'count':n,'expected':expected})
@evaluator('count_gte')
def count_gte(ev,args,ctx):
 n=len(ev[args['evidence']].records);expected=int(args.get('expected',1));return ('PASS' if n>=expected else 'FAIL',{'count':n,'expected':expected})
@evaluator('property_predicate')
def property_predicate(ev,args,ctx):
 rows=ev[args['evidence']].records;prop=args['property'];op=args.get('operator','eq');expected=args.get('expected');bad=[]
 for x in rows:
  v=x
  for p in prop.split('.'):v=(v or {}).get(p) if isinstance(v,dict) else None
  ok=(v==expected) if op=='eq' else (v!=expected if op=='ne' else bool(v))
  if not ok:bad.append(x)
 return ('PASS' if not bad else 'FAIL',{'evaluated':len(rows),'violations':len(bad),'affected':bad[:100]})
@evaluator('component_all')
def component_all(ev,args,ctx):
 parts=[]
 for c in args.get('components',[]):
  fn=EVALUATORS[c['evaluator']];state,obs=fn(ev,c.get('args',{}),ctx);parts.append({'name':c['name'],'state':state,'observed':obs})
 states={x['state'] for x in parts};state='PASS' if states=={'PASS'} else ('FAIL' if 'FAIL'in states else 'PARTIAL');return state,{'components':parts}
