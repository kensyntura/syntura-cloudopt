import React, { useCallback, useEffect, useState } from 'react';
import { acquireCloudOptToken, type AuthorizedEnvironment } from '../azure/CloudOptAuth';

type OnboardingResult = {
  customer: string; tenant: string; subscription: string;
  state: string; assessment_ready: boolean; provisioning_enabled: boolean;
  reason?: string; next?: string;
};

type Props = {
  scope: AuthorizedEnvironment;
  onReadinessChange?: (ready: boolean) => void;
};

function scopeKey(s: AuthorizedEnvironment): string {
  return [s.customer, s.provider, s.tenant, s.subscription].join('|');
}
function segment(s: string): string { return encodeURIComponent(s); }

/** Read-only onboarding status and planning. Never provisions applications. */
export default function CloudOptOnboardingStatus({ scope, onReadinessChange }: Props) {
  const [status, setStatus] = useState<OnboardingResult | null>(null);
  const [plan, setPlan] = useState<OnboardingResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const key = scopeKey(scope);
  const ready = status?.assessment_ready === true && status?.state === 'READY';
  const notify = useCallback((value: boolean) => onReadinessChange?.(value), [onReadinessChange]);

  const request = useCallback(async (mode: 'status' | 'plan', signal?: AbortSignal) => {
    if (scope.provider !== 'azure') throw new Error('Only authorized Azure environments are supported');
    const token = await acquireCloudOptToken('read');
    const path = mode === 'status'
      ? `/api/v1/scoped/onboarding/${segment(scope.customer)}/${segment(scope.tenant)}/${segment(scope.subscription)}/status`
      : '/api/v1/scoped/onboarding/plan';
    const response = await fetch(path, {
      method: mode === 'status' ? 'GET' : 'POST',
      headers: { Authorization: `Bearer ${token}`, Accept: 'application/json',
        ...(mode === 'plan' ? { 'Content-Type': 'application/json' } : {}) },
      body: mode === 'plan' ? JSON.stringify({ customer: scope.customer, tenant: scope.tenant, subscription: scope.subscription }) : undefined,
      cache: 'no-store', signal,
    });
    if (!response.ok) throw new Error(`Onboarding ${mode} unavailable (HTTP ${response.status})`);
    const data = await response.json() as OnboardingResult;
    if (data.customer !== scope.customer || data.tenant !== scope.tenant || data.subscription !== scope.subscription)
      throw new Error('Onboarding response scope mismatch');
    return data;
  }, [key]);

  useEffect(() => {
    const controller = new AbortController();
    setStatus(null); setPlan(null); setError(''); notify(false);
    request('status', controller.signal)
      .then(result => { if (!controller.signal.aborted) { setStatus(result); notify(result.state === 'READY' && result.assessment_ready === true); } })
      .catch(e => { if (!controller.signal.aborted) { setError(String(e)); notify(false); } });
    return () => controller.abort();
  }, [request, notify]);

  async function refresh() {
    setBusy(true); setError(''); setStatus(null); notify(false);
    try { const result = await request('status'); setStatus(result); notify(result.state === 'READY' && result.assessment_ready === true); }
    catch (e) { setError(String(e)); } finally { setBusy(false); }
  }
  async function loadPlan() {
    setBusy(true); setError(''); setPlan(null);
    try { setPlan(await request('plan')); }
    catch (e) { setError(String(e)); } finally { setBusy(false); }
  }
  return <section className="panel" aria-label="Azure onboarding authorization" aria-live="polite">
    <h3>Azure onboarding authorization</h3>
    <p><strong>Customer:</strong> {scope.customer} · <strong>Subscription:</strong> {scope.subscription}</p>
    <p><strong>State:</strong> {status?.state || (error ? 'UNAVAILABLE' : 'CHECKING')}</p>
    <p><strong>Assessment readiness:</strong> {ready ? 'Verified' : 'Blocked until authorization is verified'}</p>
    {status?.reason && <p>{status.reason}</p>}
    {error && <p role="alert">{error}</p>}
    {plan && <p><strong>Plan:</strong> {plan.next || plan.state}. Provisioning is not enabled.</p>}
    <button type="button" onClick={refresh} disabled={busy}>Refresh authorization</button>{' '}
    <button type="button" onClick={loadPlan} disabled={busy}>Review onboarding plan</button>
    <p>Application provisioning and permission grants require separate administrator approval and are not available in this build.</p>
  </section>;
}
