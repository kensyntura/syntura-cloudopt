import React, { useCallback, useEffect, useRef, useState } from 'react';
import { PublicClientApplication, InteractionRequiredAuthError, type AccountInfo } from '@azure/msal-browser';

const CLIENT_ID = String(import.meta.env.VITE_ENTRA_CLIENT_ID ?? '').trim();
const API_SCOPE = String(import.meta.env.VITE_ENTRA_API_SCOPE ?? '').trim();
const ENTRA_CONFIGURED = /^[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}$/.test(CLIENT_ID)
  && /^api:\/\/[^\s/]+\/CloudOpt\.Read$/.test(API_SCOPE);
const API_EXECUTE_SCOPE = API_SCOPE.replace(/\/CloudOpt\.Read$/, '/CloudOpt.Execute');
// No MSAL instance is constructed when deployment configuration is absent.
const msal = ENTRA_CONFIGURED ? new PublicClientApplication({
  auth: { clientId: CLIENT_ID, authority: 'https://login.microsoftonline.com/organizations', redirectUri: window.location.origin },
  cache: { cacheLocation: 'sessionStorage' }
}) : null;
let initialization: Promise<void> | undefined;
function requireMsal(): PublicClientApplication {
  if (!msal) throw new Error('CloudOpt Entra configuration required');
  return msal;
}
function initialize(): Promise<void> {
  const client = requireMsal();
  if (!initialization) {
    initialization = (async () => {
      await client.initialize();
      const redirect = await client.handleRedirectPromise();
      if (redirect?.account) client.setActiveAccount(redirect.account);
    })().catch(error => { initialization = undefined; throw error; });
  }
  return initialization;
}
export type AuthorizedEnvironment = { customer: string; provider: string; tenant: string; subscription: string; run_id: string; display_name?: string; can_create_run?: boolean; state?: string };
type State = { account: AccountInfo | null; environments: AuthorizedEnvironment[]; status: string; loading: boolean };
const key = (e: AuthorizedEnvironment) => [e.customer, e.provider, e.tenant, e.subscription, e.run_id].join('|');
export async function acquireCloudOptToken(permission: 'read' | 'execute' = 'read'): Promise<string> {
  const client = requireMsal();
  await initialize();
  const account = client.getActiveAccount() ?? client.getAllAccounts()[0];
  if (!account) throw new Error('Sign in before requesting CloudOpt access');
  client.setActiveAccount(account);
  const scopes = [permission === 'execute' ? API_EXECUTE_SCOPE : API_SCOPE];
  try {
    return (await client.acquireTokenSilent({ account, scopes })).accessToken;
  } catch (error) {
    if (!(error instanceof InteractionRequiredAuthError)) throw error;
    return (await client.acquireTokenPopup({ account, scopes })).accessToken;
  }
}
function safeError(error: unknown): string {
  const e = error as { errorCode?: string; code?: string; name?: string } | null;
  const code = e?.errorCode || e?.code || e?.name || 'unknown_error';
  return String(code).replace(/[^a-zA-Z0-9_.-]/g, '').slice(0, 80);
}
export default function CloudOptAuth({ onEnvironment }: { onEnvironment: (environment: AuthorizedEnvironment | null) => void }) {
  const [state, setState] = useState<State>({ account: null, environments: [], status: ENTRA_CONFIGURED ? 'Checking sign-in' : 'Microsoft Entra configuration required. Customer access is disabled.', loading: ENTRA_CONFIGURED });
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState('');
  const onEnvironmentRef = useRef(onEnvironment);
  useEffect(() => { onEnvironmentRef.current = onEnvironment; }, [onEnvironment]);
  const sequence = useRef(0);
  const clear = useCallback(() => { setSelected(''); onEnvironmentRef.current(null); }, []);

  useEffect(() => {
    if (!ENTRA_CONFIGURED) { clear(); return; }
    const client = requireMsal();
    let disposed = false;
    const id = ++sequence.current;
    const current = () => !disposed && id === sequence.current;
    async function load() {
      setState(s => ({ ...s, loading: true, status: 'Checking sign-in' }));
      try {
        await initialize();
        const account = client.getActiveAccount() ?? client.getAllAccounts()[0] ?? null;
        if (!current()) return;
        if (!account) {
          clear();
          setState({ account: null, environments: [], status: 'Sign in to view authorized customer environments', loading: false });
          return;
        }
        client.setActiveAccount(account);
        let token;
        try {
          token = await client.acquireTokenSilent({ account, scopes: [API_SCOPE] });
        } catch (error) {
          if (!current()) return;
          clear();
          setState({ account, environments: [], status: error instanceof InteractionRequiredAuthError ? 'Additional Microsoft sign-in or consent required' : `Token acquisition failed (${safeError(error)})`, loading: false });
          return;
        }
        const response = await fetch('/api/v1/scoped/environments', { headers: { Authorization: `Bearer ${token.accessToken}`, Accept: 'application/json' }, cache: 'no-store' });
        if (!current()) return;
        if (!response.ok) {
          clear();
          setState({ account, environments: [], status: `Authorized environment service unavailable (HTTP ${response.status}). No customer data loaded.`, loading: false });
          return;
        }
        const payload: unknown = await response.json();
        if (!Array.isArray(payload)) throw new Error('invalid_environment_response');
        const environments = payload.filter((v): v is AuthorizedEnvironment => Boolean(v && typeof v === 'object' && ['customer','provider','tenant','subscription','run_id'].every(k => typeof (v as Record<string, unknown>)[k] === 'string')));
        if (!current()) return;
        clear();
        setState({ account, environments, status: environments.length ? 'Authorized environments loaded' : 'No customer environments assigned', loading: false });
      } catch (error) {
        if (!current()) return;
        clear();
        const account = client.getActiveAccount() ?? client.getAllAccounts()[0] ?? null;
        setState({ account, environments: [], status: `Authentication or authorization unavailable (${safeError(error)}). No customer data loaded.`, loading: false });
      }
    }
    void load();
    return () => { disposed = true; };
  }, [refresh, clear]);

  async function signIn() {
    if (!ENTRA_CONFIGURED) return;
    try { await initialize(); await requireMsal().loginRedirect({ scopes: [API_SCOPE] }); }
    catch (error) { setState(s => ({ ...s, status: `Sign-in could not be started (${safeError(error)})`, loading: false })); }
  }
  async function signOut() {
    if (!ENTRA_CONFIGURED) return;
    try { await initialize(); clear(); await requireMsal().logoutRedirect({ account: state.account ?? undefined, postLogoutRedirectUri: window.location.origin }); }
    catch (error) { setState(s => ({ ...s, status: `Sign-out failed (${safeError(error)})`, loading: false })); }
  }
  function choose(value: string) {
    setSelected(value);
    onEnvironmentRef.current(state.environments.find(e => key(e) === value) ?? null);
  }
  return <section className="co-auth" aria-label="CloudOpt authentication">
    <div><strong>Customer access</strong><p aria-live="polite" role="status">{state.status}</p>{state.account && <small>Signed in: {state.account.username}</small>}</div>
    <div className="co-auth-actions">{!state.account ?
      <button type="button" onClick={() => void signIn()} disabled={state.loading || !ENTRA_CONFIGURED}>Sign in with Microsoft</button> : <>
        <label>Authorized environment<select value={selected} onChange={e => choose(e.target.value)} disabled={state.loading || !state.environments.length}>
          <option value="">Select authorized environment</option>
          {state.environments.map(e => <option key={key(e)} value={key(e)}>{e.display_name || `${e.customer} / ${e.provider} / ${e.subscription}`}</option>)}
        </select></label>
        <button type="button" onClick={() => setRefresh(n => n + 1)} disabled={state.loading}>Refresh access</button>
        <button type="button" onClick={() => void signOut()}>Sign out</button>
      </>}
    </div>
  </section>;
}
