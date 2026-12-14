import React, {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import {
  AlertCircle,
  CheckCircle2,
  Circle,
  Clock3,
  LoaderCircle,
  Play,
  RefreshCw,
  ShieldCheck,
  Wifi,
  XCircle,
} from 'lucide-react';

import './m365-orchestration.css';
import M365Complete11 from "../components/m365/M365Complete11";

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000/api/v1';
const POLL_INTERVAL_MS = 2500;

type ConnectionState = 'LOADING' | 'CONNECTED' | 'READY' | 'NEEDS_ATTENTION' | 'API_UNAVAILABLE';
type JobStatus = 'QUEUED' | 'CONNECTING' | 'COLLECTING' | 'EVALUATING' | 'NORMALIZING' | 'PERSISTING' | 'RUNNING' | 'COMPLETED' | 'FAILED' | 'CANCELLED' | string;

interface DomainProgress { domain: string; status: string; progress?: number; message?: string; }
interface AssessmentSummary {
  posture?: number; evidence_coverage?: number; confidence?: number;
  pass?: number; fail?: number; partial?: number; manual_review?: number;
  not_collected?: number; not_applicable?: number; error?: number;
  controls?: number; applicable?: number; evaluated?: number; publication_state?: string;
}
interface AssessmentJob {
  id: string; customer_id?: string; connection_id?: string; tenant_id?: string; tenant_name?: string;
  assessment_type?: string; status: JobStatus; progress?: number; stage?: string; message?: string;
  started_at?: string; updated_at?: string; completed_at?: string | null; error?: string | null;
  domains?: DomainProgress[]; summary?: AssessmentSummary | null;
}
interface M365Connection {
  id?: string; connection_id?: string; customer_id?: string; tenant_id?: string; tenant_name?: string;
  display_name?: string; state?: string; status?: string; worker_state?: string; services?: any; workloads?: any;
}
interface Workload { name: string; state: string; progress?: number; message?: string; }
interface ApiFault { endpoint: string; message: string; status?: number; }

const ACTIVE_STATES = new Set(['QUEUED','CONNECTING','COLLECTING','EVALUATING','NORMALIZING','PERSISTING','RUNNING']);
const TERMINAL_STATES = new Set(['COMPLETED','FAILED','CANCELLED']);
const DEFAULT_WORKLOADS: Workload[] = [
  {name:'Microsoft Entra ID',state:'CONNECTED'}, {name:'Microsoft Graph',state:'CONNECTED'},
  {name:'Exchange Online',state:'CONFIGURED'}, {name:'Defender',state:'CONFIGURED'},
  {name:'Intune',state:'CONFIGURED'}, {name:'SharePoint Online',state:'CONFIGURED'},
  {name:'Microsoft Teams',state:'CONFIGURED'}, {name:'Purview',state:'CONFIGURED'},
];

function normaliseStatus(value?: string): string { return String(value || '').trim().toUpperCase(); }
function isActiveJob(job?: AssessmentJob | null): boolean { return !!job && ACTIVE_STATES.has(normaliseStatus(job.status)); }
function isTerminalJob(job?: AssessmentJob | null): boolean { return !!job && TERMINAL_STATES.has(normaliseStatus(job.status)); }

async function apiRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const endpoint = `${API}${path}`;
  let response: Response;
  try {
    response = await fetch(endpoint, { ...init, headers: { Accept:'application/json', ...(init?.body ? {'Content-Type':'application/json'} : {}), ...(init?.headers || {}) } });
  } catch (error: any) {
    throw { endpoint, message: error?.message || 'CloudOpt could not reach the orchestration API.' } satisfies ApiFault;
  }
  if (!response.ok) {
    let detail = '';
    try { const body = await response.json(); detail = body?.detail || body?.message || JSON.stringify(body); }
    catch { try { detail = await response.text(); } catch { detail = ''; } }
    throw { endpoint, status: response.status, message: detail || `${response.status} ${response.statusText}` } satisfies ApiFault;
  }
  return (await response.json()) as T;
}

function formatElapsed(start?: string, end?: string | null): string {
  if (!start) return 'Not started';
  const startTime = new Date(start).getTime(); if (Number.isNaN(startTime)) return 'Unknown';
  const endTime = end ? new Date(end).getTime() : Date.now();
  const seconds = Math.max(0, Math.floor((endTime-startTime)/1000));
  const hours = Math.floor(seconds/3600), minutes = Math.floor((seconds%3600)/60), remainingSeconds=seconds%60;
  if (hours>0) return `${hours}h ${minutes}m ${remainingSeconds}s`;
  if (minutes>0) return `${minutes}m ${remainingSeconds}s`;
  return `${remainingSeconds}s`;
}
function friendlyJobState(status?: string): string {
  switch(normaliseStatus(status)) {
    case 'QUEUED': return 'ASSESSMENT QUEUED'; case 'CONNECTING': return 'CONNECTING';
    case 'COLLECTING': case 'RUNNING': return 'ASSESSMENT RUNNING'; case 'EVALUATING': return 'EVALUATING';
    case 'NORMALIZING': return 'NORMALIZING'; case 'PERSISTING': return 'SAVING ASSESSMENT';
    case 'COMPLETED': return 'ASSESSMENT COMPLETE'; case 'FAILED': return 'ASSESSMENT FAILED';
    case 'CANCELLED': return 'ASSESSMENT CANCELLED'; default: return 'MICROSOFT 365 READY';
  }
}
function statusClass(status?: string): string {
  const value=normaliseStatus(status);
  if(['CONNECTED','READY','COMPLETE','COMPLETED','PASS','PUBLICATION_READY'].includes(value)) return 'ok';
  if(['RUNNING','QUEUED','CONNECTING','COLLECTING','EVALUATING','NORMALIZING','PERSISTING','CONFIGURED','CHECKING'].includes(value)) return 'working';
  if(['FAILED','ERROR','NOT_CONNECTED','PERMISSION_REQUIRED','API_UNAVAILABLE'].includes(value)) return 'bad';
  return 'neutral';
}
function StatusIcon({status}:{status?:string}) {
  const cls=statusClass(status);
  if(cls==='ok') return <CheckCircle2 size={17}/>;
  if(cls==='bad') return <XCircle size={17}/>;
  if(cls==='working') return <LoaderCircle size={17} className="spin"/>;
  return <Circle size={17}/>;
}
function Metric({label,value,note}:{label:string;value:React.ReactNode;note?:string}) {
  return <div className="m365-metric"><span>{label}</span><strong>{value}</strong>{note&&<small>{note}</small>}</div>;
}

export default function M365Orchestration() {
  const [connection,setConnection]=useState<M365Connection|null>(null);
  const [connectionState,setConnectionState]=useState<ConnectionState>('LOADING');
  const [connectionMessage,setConnectionMessage]=useState('');
  const [job,setJob]=useState<AssessmentJob|null>(null);
  const [apiFault,setApiFault]=useState<ApiFault|null>(null);
  const [starting,setStarting]=useState(false);
  const [testing,setTesting]=useState(false);
  const [loadingAssessments,setLoadingAssessments]=useState(true);
  const [now,setNow]=useState(Date.now());
  const pollingJobId=useRef<string|null>(null);

  const readConnections=useCallback(async()=>{
    try {
      const result:any=await apiRequest('/m365/connections');
      const items=Array.isArray(result)?result:Array.isArray(result?.items)?result.items:Array.isArray(result?.connections)?result.connections:result?[result]:[];
      const preferred=items.find((item:any)=>item?.customer_id==='syntura'||item?.connection_id==='m365-syntura')||items[0]||null;
      setConnection(preferred);
      if(preferred){const state=normaliseStatus(preferred.state||preferred.status);setConnectionState(['CONNECTED','READY'].includes(state)?'CONNECTED':'READY');setConnectionMessage('');}
      else {setConnectionState('NEEDS_ATTENTION');setConnectionMessage('No Microsoft 365 connection is currently configured.');}
      return preferred;
    } catch(error:any){setConnectionState('API_UNAVAILABLE');setConnectionMessage('CloudOpt could not load the Microsoft 365 connection.');setApiFault(error as ApiFault);return null;}
  },[]);

  const readJob=useCallback(async(id:string,suppressFault=false):Promise<AssessmentJob|null>=>{
    try {const result=await apiRequest<AssessmentJob>(`/m365/assessments/${encodeURIComponent(id)}`);setJob(result);if(!suppressFault)setApiFault(null);return result;}
    catch(error:any){if(!suppressFault)setApiFault(error as ApiFault);return null;}
  },[]);

  const restoreAssessment=useCallback(async()=>{
    setLoadingAssessments(true);
    try {
      const result:any=await apiRequest('/m365/assessments');
      const items:AssessmentJob[]=Array.isArray(result)?result:Array.isArray(result?.items)?result.items:Array.isArray(result?.assessments)?result.assessments:[];
      const sorted=[...items].sort((a,b)=>new Date(b.started_at||0).getTime()-new Date(a.started_at||0).getTime());
      const latest=sorted.find(isActiveJob)||sorted[0]||null;
      if(latest?.id){const fullJob=await readJob(latest.id,true);setJob(fullJob||latest);} else setJob(null);
    } catch(error:any){setApiFault(error as ApiFault);} finally {setLoadingAssessments(false);}
  },[readJob]);

  const initialize=useCallback(async()=>{await Promise.allSettled([readConnections(),restoreAssessment()]);},[readConnections,restoreAssessment]);
  useEffect(()=>{initialize();},[initialize]);
  useEffect(()=>{const timer=window.setInterval(()=>setNow(Date.now()),1000);return()=>window.clearInterval(timer);},[]);

  useEffect(()=>{
    if(!job?.id||!isActiveJob(job)){pollingJobId.current=null;return;}
    pollingJobId.current=job.id;
    const timer=window.setInterval(async()=>{
      if(!pollingJobId.current)return;
      const updated=await readJob(pollingJobId.current,true); if(!updated)return;
      if(isTerminalJob(updated)){pollingJobId.current=null;window.clearInterval(timer);readConnections();}
    },POLL_INTERVAL_MS);
    return()=>window.clearInterval(timer);
  },[job?.id,job?.status,readConnections,readJob]);

  const testConnection=async()=>{
    setTesting(true);setConnectionMessage('Testing Microsoft 365 readiness...');
    try {
      const result:any=await apiRequest('/m365/connections/test',{method:'POST'});
      if(result?.connection)setConnection(result.connection);
      const success=result?.ready===true||result?.ok===true||['READY','CONNECTED','PASS'].includes(normaliseStatus(result?.state||result?.status));
      setConnectionState(success?'CONNECTED':'NEEDS_ATTENTION');
      setConnectionMessage(result?.message||(success?'Microsoft 365 connection readiness verified.':'Connection check completed with outstanding requirements.'));
      setApiFault(null);await readConnections();
    } catch(error:any){setConnectionState('NEEDS_ATTENTION');setConnectionMessage('Microsoft 365 connection check failed.');setApiFault(error as ApiFault);}
    finally{setTesting(false);}
  };

  const runAssessment=async()=>{
    if(isActiveJob(job)||starting)return;
    setStarting(true);setApiFault(null);
    try {
      const payload={customer_id:connection?.customer_id||'syntura',connection_id:connection?.connection_id||connection?.id||'m365-syntura',assessment_type:'FULL'};
      const result:any=await apiRequest('/m365/assessments',{method:'POST',body:JSON.stringify(payload)});
      const id=result?.id||result?.assessment_id||result?.job_id;
      if(!id)throw {endpoint:`${API}/m365/assessments`,message:'CloudOpt created an assessment response without returning an assessment ID.'} satisfies ApiFault;
      const newJob=await readJob(id,true);setJob(newJob||{...result,id,status:result?.status||'QUEUED'});
    } catch(error:any){setApiFault(error as ApiFault);} finally{setStarting(false);}
  };

  const active=isActiveJob(job);
  const completed=normaliseStatus(job?.status)==='COMPLETED';
  const failed=normaliseStatus(job?.status)==='FAILED';
  const progress=Math.max(0,Math.min(100,Number(job?.progress||0)));
  const tenantName=job?.tenant_name||connection?.tenant_name||connection?.display_name||'Microsoft 365 tenant';
  const workerState=active?normaliseStatus(job?.status):completed?'READY':connection?.worker_state?normaliseStatus(connection.worker_state):connectionState==='CONNECTED'?'READY':connectionState==='LOADING'?'CHECKING':'NEEDS ATTENTION';
  const heroState=active?friendlyJobState(job?.status):completed?'ASSESSMENT COMPLETE':connectionState==='CONNECTED'?'CONNECTED':connectionState==='LOADING'?'LOADING':'NEEDS ATTENTION';
  const summary:AssessmentSummary=job?.summary||{};
  const elapsed=useMemo(()=>formatElapsed(job?.started_at,job?.completed_at),[job?.started_at,job?.completed_at,now]);

  const workloads=useMemo(()=>{
    if(active&&job?.domains?.length)return job.domains.map(domain=>({name:domain.domain,state:domain.status,progress:domain.progress??progress,message:domain.message}));
    const serviceSource=connection?.services||connection?.workloads;
    if(Array.isArray(serviceSource))return serviceSource.map((service:any)=>({name:service.name||service.domain||service.service,state:service.state||service.status||'CONFIGURED'}));
    return DEFAULT_WORKLOADS;
  },[active,connection,job?.domains,progress]);

  return <div className="m365-orchestration">
    <section className="m365-hero">
      <div><small className="m365-eyebrow">SYNTURA CLOUDOPT</small><h1>Microsoft 365<br/>Assurance</h1><p>{tenantName}</p></div>
      <div className={`m365-state ${statusClass(heroState)}`}>
        {active&&<LoaderCircle size={22} className="spin"/>}
        {!active&&heroState==='ASSESSMENT COMPLETE'&&<CheckCircle2 size={22}/>}
        <strong>{heroState}</strong>{active&&<span>{progress}% COMPLETE</span>}
      </div>
    </section>

    {apiFault&&<section className="m365-alert"><AlertCircle size={22}/><div><strong>CloudOpt needs attention</strong><p>{apiFault.message}</p><small>{apiFault.status?`HTTP ${apiFault.status} Â· `:''}{apiFault.endpoint}</small></div><button onClick={initialize}><RefreshCw size={16}/>Retry</button></section>}

    <section className="m365-connection-card">
      <div className="m365-section-head">
        <div><h2>Microsoft 365 Connection</h2><p>Assessment worker: <strong>{workerState}</strong></p>{connectionMessage&&<p className="m365-message">{connectionMessage}</p>}</div>
        <div className="m365-actions">
          <button className="secondary" onClick={testConnection} disabled={testing||active||connectionState==='LOADING'}>{testing?<LoaderCircle size={17} className="spin"/>:<Wifi size={17}/>} {testing?'Testing...':'Test Connection'}</button>
          <button className="primary" onClick={runAssessment} disabled={starting||active||connectionState!=='CONNECTED'}>{starting?<LoaderCircle size={17} className="spin"/>:<Play size={17}/>} {active?'Assessment Running':starting?'Starting...':'Run Assessment'}</button>
        </div>
      </div>
      <div className="m365-workloads">{workloads.map(workload=><div className="m365-workload" key={workload.name}>
        <div><span>{workload.name}</span>{active&&workload.progress!==undefined&&<small>{workload.progress}%</small>}</div>
        <strong className={statusClass(workload.state)}><StatusIcon status={workload.state}/>{normaliseStatus(workload.state)}</strong>
        {active&&workload.progress!==undefined&&<div className="m365-mini-progress"><i style={{width:`${Math.max(0,Math.min(100,Number(workload.progress)))}%`}}/></div>}
        {active&&workload.message&&<small className="m365-workload-message">{workload.message}</small>}
      </div>)}</div>
    </section>

    {(active||completed||failed||loadingAssessments)&&<section className="m365-assessment-card">
      <div className="m365-section-head"><div><h2>Microsoft 365 Assessment</h2><p>{loadingAssessments&&!job?'Restoring assessment state...':friendlyJobState(job?.status)}</p></div>{job?.id&&<span className={`m365-job-status ${statusClass(job.status)}`}>{normaliseStatus(job.status)}</span>}</div>
      {active&&<><div className="m365-progress-header"><strong>{progress}% complete</strong><span>{job?.message||job?.domains?.[0]?.message||'Running Syntura CloudOpt Microsoft 365 assessment...'}</span></div><div className="m365-progress"><i style={{width:`${progress}%`}}/></div></>}
      {job&&<div className="m365-runtime"><div><Clock3 size={17}/><span>Elapsed</span><strong>{elapsed}</strong></div><div><ShieldCheck size={17}/><span>Assessment ID</span><strong>{job.id}</strong></div><div><span>Type</span><strong>{job.assessment_type||'FULL'}</strong></div></div>}
      {failed&&<div className="m365-assessment-error"><XCircle size={20}/><div><strong>Assessment failed</strong><p>{job?.error||'CloudOpt did not receive a completion result from the Microsoft 365 worker.'}</p></div></div>}
    </section>}

    {completed&&<section className="m365-results">
      <div className="m365-section-head"><div><h2>Assessment Results</h2><p>Syntura CloudOpt Microsoft 365 Assurance</p></div><span className={`m365-publication ${statusClass(summary.publication_state)}`}>{summary.publication_state||'EVIDENCE_INCOMPLETE'}</span></div>
      <div className="m365-result-grid">
        <Metric label="Posture" value={`${Number(summary.posture??0)}%`} note="Evaluated applicable controls"/>
        <Metric label="Evidence coverage" value={`${Number(summary.evidence_coverage??0)}%`} note="Applicable evidence collected"/>
        <Metric label="Confidence" value={`${Number(summary.confidence??summary.evidence_coverage??0)}%`} note="Assessment confidence"/>
        <Metric label="Evaluated" value={Number(summary.evaluated??0)} note={`${summary.controls??0} controls in assessment`}/>
      </div>
      <div className="m365-outcome-grid">
        <div className="pass"><span>PASS</span><strong>{Number(summary.pass??0)}</strong></div>
        <div className="fail"><span>FAIL</span><strong>{Number(summary.fail??0)}</strong></div>
        <div className="gap"><span>EVIDENCE GAPS</span><strong>{Number(summary.not_collected??0)}</strong></div>
        <div className="na"><span>NOT APPLICABLE</span><strong>{Number(summary.not_applicable??0)}</strong></div>
      </div>
    </section>}

    <section className="m365-product-intelligence-section">
      <M365Complete11 />
    </section>  </div>;
}









