import React, { useEffect, useState } from 'react';
import { acquireCloudOptToken, type AuthorizedEnvironment } from './CloudOptAuth';

type Props = {
  scope: AuthorizedEnvironment | null;
};

function scopePath(scope: AuthorizedEnvironment): string {
  return [scope.customer, scope.provider, scope.tenant, scope.subscription]
    .map(encodeURIComponent)
    .join('/');
}

export default function CloudOptExecutionControls({ scope }: Props) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('Execution requires an authorized Azure scope.');
  const [activeRunId, setActiveRunId] = useState(scope?.run_id || '');
  const [productView, setProductView] = useState<Record<string, unknown> | null>(null);
  const [financialFile, setFinancialFile] = useState<File | null>(null);
  const [financialMessage, setFinancialMessage] = useState('');

  useEffect(() => {
    setActiveRunId(scope?.run_id || '');
    setProductView(null);
    setFinancialFile(null);
    setFinancialMessage('');
  }, [scope?.customer, scope?.provider, scope?.tenant, scope?.subscription, scope?.run_id]);

  async function loadProductView(runId: string) {
    if (!scope) return;
    const token = await acquireCloudOptToken('read');
    const path = [scope.customer, scope.provider, scope.tenant, scope.subscription, runId]
      .map(encodeURIComponent)
      .join('/');
    const response = await fetch(`/api/v1/scoped/product/${path}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
      cache: 'no-store',
    });
    if (!response.ok) {
      setProductView(null);
      setMessage(`Scoped result view unavailable (HTTP ${response.status}).`);
      return;
    }
    const result: unknown = await response.json();
    if (!result || typeof result !== 'object') throw new Error('Invalid scoped result response');
    setProductView(result as Record<string, unknown>);
  }

  async function connectOrExecute() {
    if (!scope || scope.provider !== 'azure') {
      setMessage('Select an authorized Azure environment first.');
      return;
    }

    setBusy(true);
    setMessage('Checking authorized run...');
    try {
      if (scope.run_id && scope.state && scope.state !== 'CREATED_NOT_EXECUTED') {
        setActiveRunId(scope.run_id);
        setMessage(`Run status: ${scope.state}. Loading this run's scoped results...`);
        await loadProductView(scope.run_id);
        return;
      }

      setMessage('Checking scoped Azure connection...');
      const token = await acquireCloudOptToken('execute');
      const base = `/api/v1/scoped/azure/${scopePath(scope)}/connection`;
      const statusResponse = await fetch(base, {
        headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
        cache: 'no-store',
      });
      if (!statusResponse.ok) {
        setMessage(`Azure connection check blocked (HTTP ${statusResponse.status}).`);
        return;
      }

      const status: unknown = await statusResponse.json();
      if (!status || typeof status !== 'object') throw new Error('Invalid connection response');
      const connection = status as Record<string, unknown>;
      if (connection.connected !== true) {
        const authorizeResponse = await fetch(`${base}/authorize`, {
          headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
          cache: 'no-store',
        });
        if (!authorizeResponse.ok) {
          setMessage(`Azure authorization could not be started (HTTP ${authorizeResponse.status}).`);
          return;
        }
        const authorization: unknown = await authorizeResponse.json();
        const url = authorization && typeof authorization === 'object'
          ? (authorization as Record<string, unknown>).authorization_url
          : null;
        if (typeof url !== 'string' || !url.startsWith('https://login.microsoftonline.com/')) {
          throw new Error('Invalid Microsoft authorization response');
        }
        window.location.assign(url);
        return;
      }

      let runId = scope.run_id;
      if (!runId) {
        if (scope.can_create_run !== true) {
          setMessage('This environment is not authorized to create an execution run.');
          return;
        }
        const createResponse = await fetch('/api/v1/scoped/runs', {
          method: 'POST',
          headers: {
            Authorization: `Bearer ${token}`,
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify({
            customer: scope.customer,
            provider: scope.provider,
            tenant: scope.tenant,
            subscription: scope.subscription,
            workloads: ['assessment', 'finops'],
          }),
          cache: 'no-store',
        });
        if (!createResponse.ok) {
          setMessage(`Scoped run creation failed (HTTP ${createResponse.status}).`);
          return;
        }
        const created: unknown = await createResponse.json();
        runId = created && typeof created === 'object'
          && typeof (created as Record<string, unknown>).run_id === 'string'
          ? (created as Record<string, string>).run_id
          : '';
        if (!runId) throw new Error('Run creation returned no run identifier');
      }

      const executePath = [
        scope.customer,
        scope.provider,
        scope.tenant,
        scope.subscription,
        runId,
      ].map(encodeURIComponent).join('/');
      const executeResponse = await fetch(`/api/v1/scoped/runs/${executePath}/execute`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, Accept: 'application/json' },
        cache: 'no-store',
      });
      if (!executeResponse.ok) {
        setMessage(`Scoped execution failed (HTTP ${executeResponse.status}).`);
        return;
      }
      const result: unknown = await executeResponse.json();
      if (!result || typeof result !== 'object'
        || (result as Record<string, unknown>).run_id !== runId) {
        throw new Error('Execution returned an unexpected run result');
      }
      const state = String((result as Record<string, unknown>).state || 'UNKNOWN');
      const evidence = String((result as Record<string, unknown>).evidence_state || 'UNKNOWN');
      const assessment = String((result as Record<string, unknown>).assessment_state || 'UNKNOWN');
      const finops = String((result as Record<string, unknown>).finops_state || 'UNKNOWN');
      setMessage(`Run ${state}; evidence ${evidence}; assessment ${assessment}; FinOps ${finops}. Financial verification remains separate.`);
      setActiveRunId(runId);
      await loadProductView(runId);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : 'Scoped execution unavailable.');
    } finally {
      setBusy(false);
    }
  }

  async function uploadFinancialEvidence() {
    if (!scope || !activeRunId || !financialFile) {
      setFinancialMessage('Select a completed run and a CSV export first.');
      return;
    }
    setBusy(true);
    setFinancialMessage('Importing run-scoped historical cost evidence...');
    try {
      const token = await acquireCloudOptToken('execute');
      const path = [
        scope.customer,
        scope.provider,
        scope.tenant,
        scope.subscription,
        activeRunId,
      ].map(encodeURIComponent).join('/');
      const response = await fetch(`/api/v1/scoped/runs/${path}/financial-evidence`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'text/csv', Accept: 'application/json' },
        body: financialFile,
        cache: 'no-store',
      });
      if (!response.ok) {
        setFinancialMessage(`Financial import blocked (HTTP ${response.status}).`);
        return;
      }
      const result: unknown = await response.json();
      if (!result || typeof result !== 'object'
        || (result as Record<string, unknown>).run_id !== activeRunId) {
        throw new Error('Financial import returned an unexpected run result');
      }
      const imported = result as Record<string, unknown>;
      setFinancialMessage(
        `Historical data imported: ${String(imported.month_count ?? 'unknown')} months, `
        + `${String(imported.currency ?? 'currency unavailable')}, total `
        + `${String(imported.historical_total ?? 'unavailable')}. Billing reconciliation and savings remain unverified.`,
      );
      await loadProductView(activeRunId);
    } catch (error) {
      setFinancialMessage(error instanceof Error ? error.message : 'Financial import unavailable.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <div role="region" aria-label="Scoped Azure execution">
      <button type="button" disabled={!scope || scope.provider !== 'azure' || busy} onClick={() => void connectOrExecute()}>
        {busy ? 'Working...' : 'Connect or run scoped Azure assessment'}
      </button>
      <p role="status" aria-live="polite">{message}</p>
      {productView && <section aria-label="Scoped Azure results">
        <h3>Run-scoped results</h3>
        <p>Inventory: {String((productView.inventory as Record<string, unknown> | undefined)?.resource_count ?? 'not available')}</p>
        <p>Assessment: {String((productView.assessment as Record<string, unknown> | undefined)?.status ?? 'not available')}</p>
        <p>FinOps: {String((productView.optimization as Record<string, unknown> | undefined)?.status ?? 'not available')}</p>
        <p>Financial evidence: {String((productView.financial as Record<string, unknown> | undefined)?.status ?? 'not available')}</p>
      </section>}
      {activeRunId && scope?.provider === 'azure' && <section aria-label="Historical financial evidence">
        <h3>Historical financial evidence</h3>
        <label>Cost export CSV<input type="file" accept=".csv,text/csv" onChange={event => setFinancialFile(event.target.files?.[0] ?? null)} disabled={busy}/></label>
        <button type="button" disabled={!financialFile || busy} onClick={() => void uploadFinancialEvidence()}>
          Import scoped cost history
        </button>
        <p role="status" aria-live="polite">{financialMessage || 'Historical trends remain separate from billing reconciliation and savings.'}</p>
      </section>}
    </div>
  );
}
