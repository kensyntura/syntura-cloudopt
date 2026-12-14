import React,{useState} from 'react';
import {PublicClientApplication,InteractionRequiredAuthError} from '@azure/msal-browser';
export type Scope={customer:string;provider:string;tenant:string;subscription:string;run_id:string};
type Props={scope:Scope|null;assessmentType:string;depth:string;domains:string[]};
const clientId='3f171eb9-7f7d-4a83-8a47-d541b3d992b9';
const scopeName='api://3c4ac028-6232-488a-9f49-0f983f7838c2/CloudOpt.Read';
const msal=new PublicClientApplication({auth:{clientId,authority:'https://login.microsoftonline.com/organizations',redirectUri:window.location.origin},cache:{cacheLocation:'sessionStorage'}});
let ready:Promise<void>|undefined;
async function init(){ready??=(async()=>{await msal.initialize();await msal.handleRedirectPromise()})();await ready;}
export default function CloudOptPlanValidation({scope,assessmentType,depth,domains}:Props){
 const [message,setMessage]=useState('Not validated');const [busy,setBusy]=useState(false);
 async function validate(){
  if(!scope){setMessage('Select an authorized environment first');return;}
  setBusy(true);setMessage('Validating assessment plan...');
  try{
   await init();const account=msal.getActiveAccount()??msal.getAllAccounts()[0];
   if(!account)throw Error('Sign in before validating');
   let access;
   try{access=await msal.acquireTokenSilent({account,scopes:[scopeName]});}
   catch(e){if(e instanceof InteractionRequiredAuthError)throw Error('Sign-in interaction required. Refresh access and retry.');throw e;}
   const response=await fetch('/api/v1/scoped/assessment-plan',{method:'POST',cache:'no-store',headers:{'Content-Type':'application/json',Authorization:`Bearer ${access.accessToken}`},body:JSON.stringify({...scope,assessment_type:assessmentType,depth,domains})});
   if(!response.ok){setMessage(`Assessment planning blocked (HTTP ${response.status})`);return;}
   const result:unknown=await response.json();
   if(!result||typeof result!=='object'||(result as Record<string,unknown>).status!=='AUTHORIZED_PLAN_ONLY'||(result as Record<string,unknown>).execution_enabled!==false){throw Error('Unexpected planning response');}
   setMessage('Authorized assessment plan validated. Execution remains disabled.');
  }catch(e){setMessage(e instanceof Error?e.message:'Validation unavailable');}
  finally{setBusy(false);}
 }
 return <div role="region" aria-label="Assessment plan validation"><button type="button" disabled={!scope||busy} onClick={()=>void validate()}>Validate Assessment Plan</button><p role="status" aria-live="polite">{message}</p></div>;
}
