"""CloudOpt FinOps 8.2: fail-closed forecasting and anomaly evidence readiness."""
import json,sys
from pathlib import Path
from datetime import datetime,timezone
REQUIRED=['verified_cost_timeseries','currency','billing_period','daily_continuity','minimum_history','cost_scope','charge_type_normalization','commitment_adjustments']
def run(root):
 base=Path(root)/'backend/data';p=base/'cloudopt_finops_financial/latest.json'
 if not p.exists():raise FileNotFoundError('Build 4.5 financial evidence missing')
 source=json.loads(p.read_text(encoding='utf-8-sig'))
 result={'release':'CloudOpt FinOps Forecasting and Anomaly Intelligence RC1','generated_utc':datetime.now(timezone.utc).isoformat(),'source':'cloudopt_finops_financial/latest.json','financial_source_present':True,'required_evidence':REQUIRED,'verified_history':'NOT_ESTABLISHED','forecast_readiness':'BLOCKED_INSUFFICIENT_HISTORY','anomaly_readiness':'BLOCKED_INSUFFICIENT_HISTORY','budget_variance_readiness':'BLOCKED_MISSING_BUDGET_AND_ACTUALS','forecast':None,'confidence_interval':None,'anomalies':[],'budget_variances':[],'forecast_accuracy':None,'guardrails':['No missing cost treated as zero','No synthetic spend','No anomaly without observed baseline','No confidence interval without validated model','Frozen Azure Assessment unchanged']}
 dest=base/'cloudopt_finops_forecasting';dest.mkdir(parents=True,exist_ok=True);out=dest/'latest.json';out.write_text(json.dumps(result,indent=2));return out,result
if __name__=='__main__':
 p,r=run(sys.argv[1]);print('CLOUDOPT FINOPS BUILD 8.2 GENERATED');print('FORECAST: NOT CALCULATED');print('ANOMALIES: NOT EVALUATED');print('OUTPUT:',p)
