import AuthorizedAzureJourney from '../customer-journey/AuthorizedAzureJourney';
import CloudOptPlanValidation from './CloudOptPlanValidation';
import CloudOptExecutionControls from './CloudOptExecutionControls';
import React,{useCallback,useMemo,useState} from 'react';
import AzureProvider from './AzureProvider';
import CloudOptAuth,{type AuthorizedEnvironment} from './CloudOptAuth';
import './cloudopt-shell.css';
type Provider='azure'|'m365'|'aws'|'gcp';
type Depth='quick'|'standard'|'deep'|'custom';
const domains=['security','compliance','finops','infrastructure','performance','resilience','governance','sustainability','licensing'] as const;
type Domain=typeof domains[number];
const available:Record<Provider,Domain[]>={azure:['security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'],m365:['security','compliance','finops','governance','licensing'],aws:['security','compliance','finops','infrastructure','performance','resilience','governance','sustainability'],gcp:['security','compliance','finops','infrastructure','performance','resilience','governance','sustainability']};
const label:Record<Provider,string>={azure:'Microsoft Azure',m365:'Microsoft 365',aws:'Amazon Web Services',gcp:'Google Cloud'};
const title=(v:string)=>v.charAt(0).toUpperCase()+v.slice(1);
export default function CloudOptShell(){
 const[provider,setProvider]=useState<Provider>('azure');
 const[domain,setDomain]=useState<Domain|'comprehensive'>('security');
 const[depth,setDepth]=useState<Depth>('standard');
 const[customer,setCustomer]=useState('');
 const[environment,setEnvironment]=useState('');
 const[selected,setSelected]=useState<Domain[]>(['security']);
 const[showLegacy,setShowLegacy]=useState(false);
 const[authorizedEnvironment,setAuthorizedEnvironment]=useState<AuthorizedEnvironment|null>(null);
 const[section,setSection]=useState<'overview'|'connections'|'assessments'|'optimization'|'analytics'|'reports'|'administration'>('assessments');
 const choices=available[provider];
 const chosen=useMemo<Domain[]>(()=>{if(domain==='comprehensive')return choices;if(depth==='custom')return selected.filter(d=>choices.includes(d));return choices.includes(domain)?[domain]:[]},[domain,depth,provider,selected]);
 const ready=Boolean(authorizedEnvironment&&customer.trim()&&environment.trim()&&chosen.length);
 function changeProvider(value:Provider){setProvider(value);setDomain('security');setSelected(['security']);setShowLegacy(false)}
 const handleAuthorizedEnvironment=useCallback((env:AuthorizedEnvironment|null)=>{setAuthorizedEnvironment(env);setCustomer(env?.customer??"");setEnvironment(env?.subscription??"");if(env&&["azure","m365","aws","gcp"].includes(env.provider))setProvider(env.provider as Provider)},[]);return <div className="co-shell"><header className="co-head"><div><strong>CloudOpt</strong><small>Unified cloud assessment and optimization</small></div><span className="co-badge">Assessment planning preview</span></header>
 <CloudOptAuth onEnvironment={handleAuthorizedEnvironment}/>
<details className="co-existing" aria-label="Authorized Azure customer journey">
  <summary>Open authorized Azure customer journey</summary>
  <AuthorizedAzureJourney openAzure={() => setSection('assessments')} />
</details>
 <nav className="co-nav" aria-label="CloudOpt product navigation">{(['overview','connections','assessments','optimization','analytics','reports','administration'] as const).map(item=><button type="button" key={item} aria-current={section===item?'page':undefined} onClick={()=>setSection(item)}>{title(item)}</button>)}</nav>
 <main className="co-content">{section==='assessments'?<><h1>Choose your assessment</h1><p>Configure the customer, provider, assessment focus and depth. Execution remains disabled until authenticated customer authorization and provider-specific orchestration are connected.</p>
 <div className="co-form"><label>Cloud provider<select value={provider} onChange={e=>changeProvider(e.target.value as Provider)}>{(Object.keys(label) as Provider[]).map(p=><option key={p} value={p}>{label[p]}</option>)}</select></label>
 <label>Customer reference<input value={customer} readOnly placeholder="Select authorized environment above" maxLength={128}/></label>
 <label>Environment reference<input value={environment} readOnly placeholder="Authorized subscription or account" maxLength={128}/></label>
 <label>Assessment type<select value={domain} onChange={e=>setDomain(e.target.value as Domain|'comprehensive')}><option value="comprehensive">Comprehensive assessment</option>{choices.map(d=><option key={d} value={d}>{title(d)} assessment</option>)}</select></label>
 <label>Assessment depth<select value={depth} onChange={e=>setDepth(e.target.value as Depth)}><option value="quick">Quick</option><option value="standard">Standard</option><option value="deep">Deep</option><option value="custom">Custom</option></select></label></div>
 {depth==='custom'&&domain!=='comprehensive'&&<fieldset><legend>Custom domains</legend><div className="co-checks">{choices.map(d=><label key={d}><input type="checkbox" checked={selected.includes(d)} onChange={e=>setSelected(v=>e.target.checked?[...v,d]:v.filter(x=>x!==d))}/>{title(d)}</label>)}</div></fieldset>}
 <section className="co-summary" aria-live="polite"><h2>Assessment scope</h2><p><b>Provider:</b> {label[provider]} Ã‚Â· <b>Depth:</b> {title(depth)}</p><p><b>Domains:</b> {chosen.length?chosen.map(title).join(', '):'Select at least one domain'}</p><p><b>Authorized environment:</b> {authorizedEnvironment?`${authorizedEnvironment.customer} / ${authorizedEnvironment.provider} / ${authorizedEnvironment.subscription}`:'Not selected'}</p><p><b>Configuration:</b> {ready?'Ready for authorization review':'Complete customer, environment and domain selection'}</p><CloudOptExecutionControls scope={authorizedEnvironment}/></section>
 </>:<section className="co-summary"><h1>{title(section)}</h1><p>This is the shared CloudOpt {section} workspace. Provider-specific evidence and actions will appear only after authenticated authorization and scoped backend integration are validated.</p><p className="co-warning">No customer data is loaded in this preview. No assessment, savings or remediation is implied.</p></section>}
 {authorizedEnvironment?.run_id&&<CloudOptPlanValidation scope={authorizedEnvironment} assessmentType={domain} depth={depth} domains={chosen}/>}
 {section==='assessments'&&provider==='azure'&&<section className="co-existing"><h2>Azure assurance workspace</h2><p>The existing Azure assessment presentation now reads only from the selected authorized run. Unsupported run-scoped views remain explicitly unavailable.</p><button type="button" onClick={()=>setShowLegacy(v=>!v)}>{showLegacy?'Hide':'Show'} Azure workspace</button>{showLegacy&&<div className="co-legacy"><AzureProvider scope={authorizedEnvironment}/></div>}</section>}
 {section==='assessments'&&provider!=='azure'&&<section className="co-existing"><h2>{label[provider]} integration</h2><p>Provider navigation is prepared. This provider is not connected to the assessment orchestration in this build.</p></section>}
 </main></div>;
}
