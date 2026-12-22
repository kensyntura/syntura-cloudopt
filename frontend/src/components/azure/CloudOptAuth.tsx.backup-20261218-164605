import React, { useCallback, useEffect, useRef, useState } from 'react';
import { PublicClientApplication, InteractionRequiredAuthError, type AccountInfo } from '@azure/msal-browser';

const CLIENT_ID = String(import.meta.env.VITE_ENTRA_CLIENT_ID ?? '').trim();
const API_SCOPE = String(import.meta.env.VITE_ENTRA_API_SCOPE ?? '').trim();
if (!/^[0-9a-fA-F-]{36}$/.test(CLIENT_ID) || !API_SCOPE.startsWith('api://') || !API_SCOPE.endsWith('/CloudOpt.Read')) {
  throw new Error('CloudOpt Entra client ID and delegated API scope must be configured for this deployment');
}
const API_EXECUTE_SCOPE = API_SCOPE.replace(/\/CloudOpt\.Read$/, '/CloudOpt.Execute');
const msal = new PublicClientApplication({
  auth: { clientId: CLIENT_ID, authority: 'https://login.microsoftonline.com/organizations', redirectUri: window.location.origin },
  cache: { cacheLocation: 'sessionStorage' }
});
let initialization: Promise<void> | undefined;
function initialize(): Promise<void> {
  if (!initialization) {
    initialization = (async () => {
      await msal.initialize();
      const redirect = await msal.handleRedirectPromise();
      if (redirect?.account) msal.setActiveAccount(redirect.account);
    })().catch(error => { initialization = undefined; throw error; });
  }
  return initialization;
}
export type AuthorizedEnvironment = { customer: string; provider: string; tenant: string; subscription: string; run_id: string; display_name?: string; can_create_run?: boolean; state?: string };
type State = { account: AccountInfo | null; environments: AuthorizedEnvironment[]; status: string; loading: boolean };
const key = (e: AuthorizedEnvironment) => [e.customer, e.provider, e.tenant, e.subscription, e.run_id].join('|');
export async function acquireCloudOptToken(permission: 'read' | 'execute' = 'read'): Promise<string> {
  await initialize();
  const account = msal.getActiveAccount() ?? msal.getAllAccounts()[0];
  if (!account) throw new Error('Sign in before requesting CloudOpt access');
  msal.setActiveAccount(account);
  const scopes = [permission === 'execute' ? API_EXECUTE_SCOPE : API_SCOPE];
  try {
    return (await msal.acquireTokenSilent({ account, scopes })).accessToken;
  } catch (error) {
    if (!(error instanceof InteractionRequiredAuthError)) throw error;
    return (await msal.acquireTokenPopup({ account, scopes })).accessToken;
  }
}
function safeError(error: unknown): string {
  const e = error as { errorCode?: string; code?: string; name?: string } | null;
  const code = e?.errorCode || e?.code || e?.name || 'unknown_error';
  return String(code).replace(/[^a-zA-Z0-9_.-]/g, '').slice(0, 80);
}
export default function CloudOptAuth({ onEnvironment }: { onEnvironment: (environment: AuthorizedEnvironment | null) => void }) {
  const [state, setState] = useState<State>({ account: null, environments: [], status: 'Checking sign-in', loading: true });
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState('');
  const onEnvironmentRef = useRef(onEnvironment);
  useEffect(() => { onEnvironmentRef.current = onEnvironment; }, [onEnvironment]);
  const sequence = useRef(0);
  const clear = useCallback(() => { setSelected(''); onEnvironmentRef.current(null); }, []);

  useEffect(() => {
    let disposed = false;
    const id = ++sequence.current;
    const current = () => !disposed && id === sequence.current;
    async function load() {
      setState(s => ({ ...s, loading: true, status: 'Checking sign-in' }));
      try {
        await initialize();
        const account = msal.getActiveAccount() ?? msal.getAllAccounts()[0] ?? null;
        if (!current()) return;
        if (!account) {
          clear();
          setState({ account: null, environments: [], status: 'Sign in to view authorized customer environments', loading: false });
          return;
        }
        msal.setActiveAccount(account);
        let token;
        try {
          token = await msal.acquireTokenSilent({ account, scopes: [API_SCOPE] });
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
        // Preserve a restored account even when environment loading fails.
        const account = msal.getActiveAccount() ?? msal.getAllAccounts()[0] ?? null;
        setState({ account, environments: [], status: `Authentication or authorization unavailable (${safeError(error)}). No customer data loaded.`, loading: false });
      }
    }
    void load();
    return () => { disposed = true; };
  }, [refresh, clear]);

  async function signIn() {
    try { await initialize(); await msal.loginRedirect({ scopes: [API_SCOPE] }); }
    catch (error) { setState(s => ({ ...s, status: `Sign-in could not be started (${safeError(error)})`, loading: false })); }
  }
  async function signOut() {
    try { await initialize(); clear(); await msal.logoutRedirect({ account: state.account ?? undefined, postLogoutRedirectUri: window.location.origin }); }
    catch (error) { setState(s => ({ ...s, status: `Sign-out failed (${safeError(error)})`, loading: false })); }
  }
  function choose(value: string) {
    setSelected(value);
    onEnvironmentRef.current(state.environments.find(e => key(e) === value) ?? null);
  }
  return <section className="co-auth" aria-label="CloudOpt authentication">
    <div><strong>Customer access</strong><p aria-live="polite">{state.status}</p>{state.account && <small>Signed in: {state.account.username}</small>}</div>
    <div className="co-auth-actions">{!state.account ?
      <button type="button" onClick={() => void signIn()} disabled={state.loading}>Sign in with Microsoft</button> : <>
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
