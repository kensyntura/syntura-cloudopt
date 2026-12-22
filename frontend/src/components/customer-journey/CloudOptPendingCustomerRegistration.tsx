import React,{useState} from 'react';
import {acquireCloudOptToken} from '../azure/CloudOptAuth';
/** Registration only. Cannot grant customer access or initiate assessment. */
export default function CloudOptPendingCustomerRegistration(){
 const [customer,setCustomer]=useState('');const [name,setName]=useState('');const [tenant,setTenant]=useState('');
 const [status,setStatus]=useState('');const [busy,setBusy]=useState(false);
 async function register(){setBusy(true);setStatus('Submitting pending registration');try{
   const token=await acquireCloudOptToken('execute');
   const response=await fetch('/api/v1/scoped/onboarding/register',{method:'POST',cache:'no-store',headers:{Authorization:`Bearer ${token}`,'Content-Type':'application/json'},body:JSON.stringify({customer,display_name:name,tenant})});
   const result=await response.json().catch(()=>({}));
   if(!response.ok){setStatus(`Registration blocked (HTTP ${response.status})`);return;}
   setStatus(`Registration ${String(result.registration_id||'')} is pending verification. No customer access has been granted.`);
 }catch{setStatus('Registration unavailable. No customer access granted.');}finally{setBusy(false);}}
 return <section className="panel" aria-label="Register Azure customer"><h3>Register Azure customer</h3>
 <p>Registration does not grant access. An authorized administrator must independently verify consent, identity and RBAC.</p>
 <label>Customer key <input value={customer} onChange={e=>setCustomer(e.target.value)} /></label>
 <label>Customer display name <input value={name} onChange={e=>setName(e.target.value)} /></label>
 <label>Azure tenant ID <input value={tenant} onChange={e=>setTenant(e.target.value)} /></label>
 <button type="button" disabled={busy||!customer||!name||!tenant} onClick={()=>void register()}>Register pending customer</button>
 <p role="status" aria-live="polite">{status}</p></section>;
}
