import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Cloud,
  Database,
  FileText,
  Gauge,
  Layers3,
  RefreshCw,
  Search,
  ShieldCheck,
  SlidersHorizontal,
  Target,
  Workflow,
} from 'lucide-react';
import { acquireCloudOptToken, type AuthorizedEnvironment } from './CloudOptAuth';
import './azure-provider.css';

type Data = Record<string, any>;
type Tab = 'overview' | 'connection' | 'estate' | 'assessment' | 'findings' | 'optimization' | 'frameworks' | 'evidence' | 'reports';
type ReportKey = 'executive_pdf' | 'technical_pdf' | 'technical_docx' | 'remediation_tracker';
type ReportArtifact = { key: ReportKey; filename: string; media_type: string; ready: boolean };
const tabs: [Tab, string][] = [
  ['overview', 'Overview'],
  ['connection', 'Connection'],
  ['estate', 'Estate'],
  ['assessment', 'Assessment'],
  ['findings', 'Findings'],
  ['optimization', 'Optimization'],
  ['frameworks', 'Frameworks'],
  ['evidence', 'Evidence'],
  ['reports', 'Reports'],
];
const display = (value: unknown) => value == null ? 'Not available' : String(value);
const percent = (value: unknown) => typeof value === 'number' ? `${value.toFixed(2)}%` : 'Not available';

export default function AzureProvider({ scope }: { scope: AuthorizedEnvironment | null }) {
  const [tab, setTab] = useState<Tab>('overview');
  const [view, setView] = useState<Data | null>(null);
  const [query, setQuery] = useState('');
  const [busy, setBusy] = useState(false);
  const [reportBusy, setReportBusy] = useState(false);
  const [downloadBusy, setDownloadBusy] = useState<ReportKey | null>(null);
  const [reportArtifacts, setReportArtifacts] = useState<Partial<Record<ReportKey, ReportArtifact>>>({});
  const [previewHtml, setPreviewHtml] = useState('');
  const [error, setError] = useState('');

  async function load() {
    if (!scope?.run_id) {
      setView(null);
      setError('Select a completed, authorized Azure run to load scoped results.');
      return;
    }

    setBusy(true);
    setError('');
    try {
      const token = await acquireCloudOptToken('read');
      const path = [scope.customer, scope.provider, scope.tenant, scope.subscription, scope.run_id]
        .map(encodeURIComponent)
        .join('/');
      const response = await fetch(`/api/v1/scoped/product/${path}`, {
        headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
        cache: 'no-store',
      });
      if (!response.ok) throw new Error(`Scoped results unavailable (HTTP ${response.status}).`);
      const result: unknown = await response.json();
      if (!result || typeof result !== 'object') throw new Error('Invalid scoped result response.');
      setView(result as Data);
    } catch (reason) {
      setView(null);
      setError(reason instanceof Error ? reason.message : 'Scoped results unavailable.');
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    setPreviewHtml('');
    setReportArtifacts({});
    void load();
  }, [scope?.customer, scope?.provider, scope?.tenant, scope?.subscription, scope?.run_id]);

  async function generateReportPreview() {
    if (!scope?.run_id) return;
    setReportBusy(true);
    setError('');
    try {
      const path = [scope.customer, scope.provider, scope.tenant, scope.subscription, scope.run_id]
        .map(encodeURIComponent)
        .join('/');
      const executeToken = await acquireCloudOptToken('execute');
      const generated = await fetch(`/api/v1/scoped/runs/${path}/reports/preview`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${executeToken}`, Accept: 'application/json' },
        cache: 'no-store',
      });
      if (!generated.ok) throw new Error(`Scoped report preview unavailable (HTTP ${generated.status}).`);
      const generatedBody: unknown = await generated.json();
      if (!generatedBody || typeof generatedBody !== 'object'
        || (generatedBody as Record<string, unknown>).run_id !== scope.run_id) {
        throw new Error('Report generation returned an unexpected run result.');
      }
      const artifactList = (generatedBody as Record<string, unknown>).artifacts;
      if (!Array.isArray(artifactList)) throw new Error('Report artifact list is unavailable.');
      const nextArtifacts: Partial<Record<ReportKey, ReportArtifact>> = {};
      for (const artifact of artifactList) {
        if (!artifact || typeof artifact !== 'object') continue;
        const row = artifact as Record<string, unknown>;
        if (
          ['executive_pdf', 'technical_pdf', 'technical_docx', 'remediation_tracker'].includes(String(row.key))
          && typeof row.filename === 'string'
          && typeof row.media_type === 'string'
          && typeof row.ready === 'boolean'
        ) {
          const key = row.key as ReportKey;
          nextArtifacts[key] = {
            key,
            filename: row.filename,
            media_type: row.media_type,
            ready: row.ready,
          };
        }
      }
      setReportArtifacts(nextArtifacts);
      const readToken = await acquireCloudOptToken('read');
      const response = await fetch(`/api/v1/scoped/runs/${path}/reports/preview`, {
        headers: { Authorization: `Bearer ${readToken}`, Accept: 'text/html' },
        cache: 'no-store',
      });
      if (!response.ok) throw new Error(`Scoped report preview unavailable (HTTP ${response.status}).`);
      setPreviewHtml(await response.text());
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Scoped report preview unavailable.');
    } finally {
      setReportBusy(false);
    }
  }

  async function downloadReport(key: ReportKey) {
    const artifact = reportArtifacts[key];
    if (!scope?.run_id || !artifact?.ready) return;
    setDownloadBusy(key);
    setError('');
    try {
      const path = [scope.customer, scope.provider, scope.tenant, scope.subscription, scope.run_id]
        .map(encodeURIComponent)
        .join('/');
      const token = await acquireCloudOptToken('read');
      const response = await fetch(
        `/api/v1/scoped/runs/${path}/reports/download/${encodeURIComponent(key)}`,
        { headers: { Authorization: `Bearer ${token}` }, cache: 'no-store' },
      );
      if (!response.ok) throw new Error(`Scoped report download unavailable (HTTP ${response.status}).`);
      const blobUrl = URL.createObjectURL(await response.blob());
      const anchor = document.createElement('a');
      anchor.href = blobUrl;
      anchor.download = artifact.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 0);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Scoped report download unavailable.');
    } finally {
      setDownloadBusy(null);
    }
  }

  const assessment = view?.assessment || {};
  const coverage = assessment.coverage || {};
  const findings = view?.findings || {};
  const summary = findings.summary || {};
  const filteredResults = useMemo(() => {
    const text = query.toLowerCase();
    return (assessment.results || []).filter((item: Data) =>
      !text || JSON.stringify(item).toLowerCase().includes(text),
    );
  }, [assessment.results, query]);

  return (
    <section className="azp az7">
      <header className="azhero">
        <div>
          <span>CLOUDOPT AZURE</span>
          <h1>Azure assurance &amp; optimization</h1>
          <p>Run-scoped evidence, assessment, FinOps and reporting status.</p>
        </div>
        <div className="azactions">
          <button type="button" onClick={() => void load()} disabled={busy || !scope?.run_id}>
            <RefreshCw size={16} />{busy ? 'Refreshing...' : 'Refresh scoped results'}
          </button>
        </div>
      </header>
      {error && <div className="azerr"><AlertTriangle size={18} />{error}</div>}
      <nav className="aztabs" aria-label="Scoped Azure workspace">
        {tabs.map(([id, label]) => (
          <button type="button" key={id} className={tab === id ? 'active' : ''} onClick={() => setTab(id)}>
            {label}
          </button>
        ))}
      </nav>

      {tab === 'overview' && <section>
        <div className={`azreadiness ${String(assessment.integrity_state || 'unavailable').toLowerCase()}`}>
          <div><small>Assessment integrity</small><b>{display(assessment.integrity_state || assessment.status)}</b></div>
          <p>Evidence availability, assessment posture and financial verification remain separate.</p>
        </div>
        <div className="azmetrics">
          <article><Gauge /><small>Resolved evidence coverage</small><b>{percent(coverage.resolved_evidence_coverage_pct)}</b><em>{display(coverage.resolved)} of {display(coverage.applicable)} applicable controls</em></article>
          <article><Activity /><small>Evidence-assisted coverage</small><b>{percent(coverage.evidence_assisted_coverage_pct)}</b><em>PARTIAL remains distinct from resolved evidence</em></article>
          <article><Layers3 /><small>Technical catalogue</small><b>{display(assessment.catalogue)}</b><em>Scoped run output only</em></article>
          <article><Target /><small>Confirmed findings</small><b>{display(summary.confirmed_findings)}</b><em>Evidence-backed classification</em></article>
        </div>
        <div className="azguide"><ShieldCheck /><div><b>Truth controls</b><p>Missing or partial evidence is not silently converted to PASS, FAIL or verified savings.</p></div></div>
      </section>}

      {tab === 'connection' && <section>
        <Section title="Scoped Azure connection" kicker="AUTHORIZATION" text="Azure credentials and subscription discovery are bound to the authenticated principal." />
        <div className="connectcard"><Cloud /><div><h3>{scope ? 'Authorized scope selected' : 'No authorized scope selected'}</h3><p>Use the scoped execution control in Assessment to connect. This view does not call legacy global connection endpoints.</p></div></div>
      </section>}

      {tab === 'estate' && <section>
        <Section title="Discovered Azure estate" kicker="RUN-SCOPED INVENTORY" text={`Evidence run ${display(view?.evidence?.run_id)}.`} />
        <div className="azmetrics">
          <article><Cloud /><small>Subscriptions</small><b>{display(view?.inventory?.subscriptions?.length)}</b><em>Authorized run scope</em></article>
          <article><Database /><small>Resources</small><b>{display(view?.inventory?.resource_count)}</b><em>{display(view?.inventory?.resource_group_count)} resource groups</em></article>
          <article><Workflow /><small>Inventory status</small><b>{display(view?.inventory?.status)}</b><em>Counts derive from scoped evidence</em></article>
        </div>
        <div className="permissiongrid">{(view?.inventory?.subscriptions || []).map((item: Data) => (
          <article key={item.subscription_id}><Cloud /><b>{item.name || item.subscription_id}</b><small>{display(item.state)}</small></article>
        ))}</div>
      </section>}

      {tab === 'assessment' && <section>
        <Section title="Technical assessment" kicker="SCOPED ASSESSMENT" text={`${display(coverage.applicable)} applicable controls; status ${display(assessment.status)}.`} />
        <div className="aztoolbar"><div><Search size={16} /><input value={query} onChange={event => setQuery(event.target.value)} placeholder="Search scoped controls or evidence" /></div></div>
        <div className="azresults">{filteredResults.length ? filteredResults.map((item: Data, index: number) => (
          <article className={`result ${String(item.state || '').toLowerCase().replaceAll('_', '-')}`} key={item.control_id || index}>
            <div className="resulttop"><span className="pill">{display(item.state)}</span><div>
              <small>{item.control_id} · {item.pillar || 'Unclassified'} · {item.service_pack || 'core'}</small>
              <b>{item.title || 'Assessment control'}</b><p>{String(item.reason_code || '').replaceAll('_', ' ')}</p>
              <em>{item.evidence_references?.length ? `${item.evidence_references.length} evidence reference(s)` : 'No evidence references available'}</em>
            </div></div>
          </article>
        )) : <Empty text={assessment.status === 'NOT_EXECUTED' ? 'Assessment results are not available for this run.' : 'No matching scoped assessment items.'} />}</div>
      </section>}

      {tab === 'findings' && <section>
        <Section title="Findings and assurance" kicker="CUSTOMER INTELLIGENCE" text="Only scoped, evidence-backed classifications are shown." />
        <div className="azmetrics">
          <article><AlertTriangle /><small>Confirmed findings</small><b>{display(summary.confirmed_findings)}</b><em>Evidence-backed</em></article>
          <article><Target /><small>Verification required</small><b>{display(summary.verification_queue)}</b><em>Additional review required</em></article>
          <article><ShieldCheck /><small>Assurance</small><b>{display(summary.assurance_items)}</b><em>Evidence-backed PASS</em></article>
        </div>
        <div className="azresults">{(findings.items || []).filter((item: Data) => item.item_type === 'CONFIRMED_FINDING').map((item: Data) => (
          <article className="result fail" key={item.item_id}><div className="resulttop"><span className="pill">{item.severity}</span><div>
            <small>{item.control_id}</small><b>{item.title}</b><p>{String(item.reason_code || '').replaceAll('_', ' ')}</p>
            <em>{item.evidence_references?.length ? `${item.evidence_references.length} evidence reference(s)` : 'No evidence references available'}</em>
          </div></div></article>
        ))}</div>
      </section>}

      {tab === 'optimization' && <section>
        <Section title="Optimization" kicker="EXISTING FINOPS ENGINES" text="Candidate recommendations remain unconfirmed until additional evidence and financial verification are available." />
        <div className="azmetrics">
          <article><SlidersHorizontal /><small>Engine state</small><b>{display(view?.optimization?.status)}</b><em>{display(view?.optimization?.engines_executed)} of {display(view?.optimization?.engines_total)} engines executed</em></article>
          <article><Target /><small>Candidate opportunities</small><b>{display(view?.optimization?.candidates?.length)}</b><em>No savings are asserted</em></article>
          <article><FileText /><small>Historical financial evidence</small><b>{display(view?.financial?.status)}</b><em>{display(view?.financial?.months)} months · {display(view?.financial?.currency)}</em></article>
        </div>
        <div className="azresults">{(view?.optimization?.candidates || []).map((candidate: Data, index: number) => (
          <article className="result" key={`${candidate.engine || 'engine'}-${candidate.resource_id || index}-${index}`}>
            <div className="resulttop"><span className="pill">{display(candidate.state || candidate.evidence_state || 'CANDIDATE')}</span><div>
              <small>{display(candidate.engine)} · {display(candidate.service || candidate.resource_type)}</small>
              <b>{display(candidate.title || candidate.name || candidate.resource_id)}</b>
              <p>{display(candidate.reason || candidate.recommendation_readiness || 'Requires evidence-backed validation.')}</p>
              <em>Savings: NOT_VERIFIED</em>
            </div></div>
          </article>
        ))}</div>
        <div className="azguide"><ShieldCheck /><div><b>Financial verification</b><p>Historical cost trends do not establish billing reconciliation, forecast accuracy or realized savings.</p></div></div>
      </section>}

      {tab === 'frameworks' && <section>
        <Section title="Framework assurance" kicker="SCOPED MAPPING STATUS" text="Framework output is only shown when generated within this authorized run workspace." />
        <div className="azguide"><ShieldCheck /><div><b>{display(view?.frameworks?.status)}</b><p>No global framework snapshot is read as a fallback.</p></div></div>
      </section>}

      {tab === 'evidence' && <section>
        <Section title="Evidence explorer" kicker="SCOPED EVIDENCE" text={`Collection state: ${display(view?.evidence?.status)}.`} />
        <div className="permissiongrid">{(view?.evidence?.domains || []).map((domain: Data) => (
          <article key={domain.name}><Database /><b>{String(domain.name).replaceAll('_', ' ')}</b><small>{display(domain.state)} · {display(domain.records)} records</small></article>
        ))}</div>
        {!view?.evidence?.domains?.length && <Empty text="No evidence domains are available for this run." />}
      </section>}

      {tab === 'reports' && <section>
        <Section title="Customer reports" kicker="RUN-SCOPED REPORTING" text="Reports are not generated from shared global paths." />
        <div className="report-hero"><div><small>REPORTING STATUS</small><h3>{display(view?.reporting?.status)}</h3><p>Generated artifacts are bound to this exact authorized run; they are not certified assessments.</p></div><div className="report-gate blocked"><small>Financial verification</small><b>NOT VERIFIED</b></div></div>
        <div className="azreportactions"><button type="button" className="primary" onClick={() => void generateReportPreview()} disabled={!scope?.run_id || reportBusy}>{reportBusy ? 'Generating preview...' : 'Generate scoped report preview'}</button></div>
        <div className="azreportactions" aria-label="Download scoped reports">
          {([
            ['executive_pdf', 'Executive PDF'],
            ['technical_pdf', 'Technical PDF'],
            ['technical_docx', 'Technical DOCX'],
            ['remediation_tracker', 'Excel remediation tracker'],
          ] as [ReportKey, string][]).map(([key, label]) => (
            <button
              type="button"
              key={key}
              onClick={() => void downloadReport(key)}
              disabled={!reportArtifacts[key]?.ready || downloadBusy !== null}
            >
              {downloadBusy === key ? 'Preparing download...' : label}
            </button>
          ))}
        </div>
        {previewHtml && <iframe title="Scoped CloudOpt report preview" sandbox="" srcDoc={previewHtml} style={{ width: '100%', minHeight: '40rem', border: '1px solid #ccd' }} />}
        <div className="azguide"><ShieldCheck /><div><b>Reporting limitations</b><p>Evidence availability, assessment posture, billing reconciliation and savings remain separate. Historical cost data and optimization candidates do not establish verified savings.</p></div></div>
      </section>}
    </section>
  );
}

function Section({ title, kicker, text }: { title: string; kicker: string; text: string }) {
  return <header className="section"><div><span>{kicker}</span><h2>{title}</h2><p>{text}</p></div></header>;
}

function Empty({ text }: { text: string }) {
  return <div className="azempty"><Activity /><p>{text}</p></div>;
}
