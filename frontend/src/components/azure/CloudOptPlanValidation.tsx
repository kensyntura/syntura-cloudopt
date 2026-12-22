import React,{useState} from 'react';
import {acquireCloudOptToken} from './CloudOptAuth';
export type Scope={customer:string;provider:string;tenant:string;subscription:string;run_id:string};
type Props={scope:Scope|null;assessmentType:string;depth:string;domains:string[]};
export default function CloudOptPlanValidation({scope,assessmentType,depth,domains}:Props){
 const [message,setMessage]=useState('Not validated');const [busy,setBusy]=useState(false);
 async function validate(){
  if(!scope){setMessage('Select an authorized environment first');return;}
  setBusy(true);setMessage('Validating assessment plan...');
  try{
   const accessToken=await acquireCloudOptToken('read');
   const response=await fetch('/api/v1/scoped/assessment-plan',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json',Authorization:`Bearer ${accessToken}`},body:JSON.stringify({...scope,assessment_type:assessmentType,depth,domains})});
   if(!response.ok){setMessage(`Assessment planning blocked (HTTP ${response.status})`);return;}
   const result:unknown=await response.json();
   if(!result||typeof result!=='object'||(result as Record<string,unknown>).status!=='AUTHORIZED_PLAN_ONLY'||(result as Record<string,unknown>).execution_enabled!==false){throw Error('Unexpected planning response');}
   setMessage('Authorized assessment plan validated. Execution remains disabled.');
  }catch(e){setMessage(e instanceof Error?e.message:'Validation unavailable');}
  finally{setBusy(false);}
 }
 return <div role="region" aria-label="Assessment plan validation"><button type="button" disabled={!scope||busy} onClick={()=>void validate()}>Validate Assessment Plan</button><p role="status" aria-live="polite">{message}</p></div>;
}
