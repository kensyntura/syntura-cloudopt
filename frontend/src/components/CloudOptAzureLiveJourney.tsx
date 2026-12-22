import React, {useState} from 'react';

type Json = Record<string, unknown>;
type Props = { apiToken: string; apiBase?: string };
const guid = /^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}$/i;
const segment = /^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$/;

/** Existing CloudOpt API only. No local storage, customer grants, or synthetic evidence. */
export default function CloudOptAzureLiveJourney({apiToken, apiBase = ''}: Props) {
  const [customer,setCustomer]=useState('');
  const [tenant,setTenant]=useState('');
  const [subscription,setSubscription]=useState('');
  const [run,setRun]=useState('');
  const [state,setState]=useState('Enter an explicitly authorized customer scope.');
  const [connection,setConnection]=useState<Json|null>(null);
  const [result,setResult]=useState<Json|null>(null);
  const [busy,setBusy]=useState(false);
  const valid = segment.test(customer) && guid.test(tenant) && guid.test(subscription);
  const base = `${apiBase.replace(/\/$/,'')}/api/v1/scoped`;
  const scope = `${encodeURIComponent(customer)}/${encodeURIComponent(tenant)}/${encodeURIComponent(subscription)}`;
  async function call(path:string, method:'GET'|'POST'='GET', body?:Json):Promise<Json> {
    if (!apiToken) throw new Error('CloudOpt sign-in required');
    const response=await fetch(`${base}${path}`,{method,headers:{Authorization:`Bearer ${apiToken}`,...(body?{'Content-Type':'application/json'}:{})},body:body?JSON.stringify(body):undefined,cache:'no-store'});
    const json=await response.json().catch(()=>({}));
    if (!response.ok) throw new Error(`CloudOpt API returned ${response.status}. ${typeof json.detail==='string'?json.detail:''}`);
    return json;
  }
  async function action(label:string, fn:()=>Promise<void>) {
    if (!valid || busy) return;
    setBusy(true);setState(`${label}…`);
    try {await fn();setState(`${label} completed. Review the returned state.`);} catch(e) {setState(e instanceof Error?e.message:'Operation failed');}
    finally {setBusy(false);}
  }
  return <section aria-label="Azure customer assessment" style={{maxWidth:720,display:'grid',gap:12}}>
    <h2>Azure customer assessment</h2>
    <p>Customer authorization and Azure consent are required. No customer grants are created by this screen.</p>
    <label>Authorized customer key <input value={customer} onChange={e=>setCustomer(e.target.value)} /></label>
    <label>Customer Azure tenant ID <input value={tenant} onChange={e=>setTenant(e.target.value)} /></label>
    <label>Authorized subscription ID <input value={subscription} onChange={e=>setSubscription(e.target.value)} /></label>
    <button type="button" disabled={!valid||busy} onClick={()=>action('Connection check',async()=>{setConnection(await call(`/azure/${scope}/connection`));})}>Check Azure connection</button>
    <button type="button" disabled={!valid||busy} onClick={()=>action('Authorization',async()=>{
      const response=await call(`/azure/${scope}/connection/authorize`);
      if(typeof response.authorization_url!=='string') throw new Error('Authorization URL unavailable');
      const url=new URL(response.authorization_url,window.location.origin);
      if(url.protocol!=='https:' || url.hostname!=='login.microsoftonline.com') throw new Error('Unexpected authorization destination');
      window.location.assign(url.href);
    })}>Connect Azure through Microsoft Entra</button>
    <button type="button" disabled={!valid||busy||connection?.connected!==true} onClick={()=>action('Run creation',async()=>{
      const response=await call('/runs','POST',{customer,provider:'azure',tenant,subscription,workloads:['assessment','finops']});
      if(typeof response.run_id!=='string' || !segment.test(response.run_id)) throw new Error('Run identifier missing');
      setRun(response.run_id);setResult(response);
    })}>Create isolated assessment run</button>
    <button type="button" disabled={!valid||busy||!segment.test(run)} onClick={()=>action('Assessment execution',async()=>{
      setResult(await call(`/runs/${scope}/${encodeURIComponent(run)}/execute`,'POST'));
    })}>Start authorized assessment</button>
    <p role="status" aria-live="polite">{state}</p>
    {connection && <p>Connection: {String(connection.state??'UNKNOWN')}; authorized subscription visible: {String(connection.connected===true)}</p>}
    {run && <p>Run: {run}</p>}
    {result && <div><h3>Execution response</h3><p>Execution: {String(result.state??'UNKNOWN')}</p><p>Evidence: {String(result.evidence_state??'UNKNOWN')}</p><p>Assessment: {String(result.assessment_state??'UNKNOWN')}</p><p>Integrity: {String(result.integrity_state??'UNKNOWN')}</p><p>FinOps: {String(result.finops_state??'UNKNOWN')}</p><p>Financial: {String(result.financial_state??'NOT_VERIFIED')}</p></div>}
  </section>;
}
