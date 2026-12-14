import { useEffect, useState } from "react";

type Props={customerId:string;tenantId:string;tenantDomain?:string};
export default function M365ConsentCard({customerId,tenantId,tenantDomain}:Props){
 const [data,setData]=useState<any>(null); const [busy,setBusy]=useState(false);
 const api="/api/m365/consent";
 const load=()=>fetch(`${api}/status?customer_id=${encodeURIComponent(customerId)}&tenant_id=${encodeURIComponent(tenantId)}`).then(r=>r.json()).then(setData);
 useEffect(()=>{load()},[customerId,tenantId]);
 async function authorize(){setBusy(true);try{const r=await fetch(`${api}/authorize`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({customer_id:customerId,tenant_id:tenantId,tenant_domain:tenantDomain,return_path:window.location.pathname})});const j=await r.json();window.location.assign(j.authorization_url)}finally{setBusy(false)}}
 async function revoke(){setBusy(true);try{await fetch(`${api}/revoke?customer_id=${encodeURIComponent(customerId)}&tenant_id=${encodeURIComponent(tenantId)}`,{method:"POST"});await load()}finally{setBusy(false)}}
 const auth=data?.authorization; const ready=data?.can_run_assessment;
 return <section className="rounded-xl border p-5 space-y-4">
  <div><h3 className="text-lg font-semibold">Microsoft 365 Authorization</h3><p className="text-sm opacity-75">Customer consent is granted once. Assessments then run unattended with least-privileged application access.</p></div>
  <div className="grid grid-cols-2 gap-3 text-sm"><div>Consent</div><strong>{auth?.consent_state||"NOT_AUTHORIZED"}</strong><div>Assessment readiness</div><strong>{ready?"READY":"BLOCKED"}</strong><div>Tenant</div><span>{tenantDomain||tenantId}</span><div>Credential</div><span>{auth?.credential_reference?"CONFIGURED":"NOT CONFIGURED"}</span></div>
  {!!data?.blockers?.length&&<div><h4 className="font-medium">Blockers</h4><ul className="list-disc pl-5 text-sm">{data.blockers.map((x:string)=><li key={x}>{x}</li>)}</ul></div>}
  <details><summary className="cursor-pointer font-medium">Permissions and purpose</summary><ul className="mt-2 space-y-2 text-sm">{data?.permissions_disclosure?.map((p:any)=><li key={p.capability}><strong>{p.capability}:</strong> {p.purpose}</li>)}</ul></details>
  <div className="flex gap-2"><button type="button" disabled={busy} onClick={authorize} className="rounded bg-blue-600 px-4 py-2 text-white">Authorize CloudOpt</button>{auth&&<button type="button" disabled={busy} onClick={revoke} className="rounded border px-4 py-2">Revoke local connection</button>}</div>
 </section>
}
