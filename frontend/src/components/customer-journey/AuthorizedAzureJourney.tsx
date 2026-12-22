import CloudOptOnboardingStatus from './CloudOptOnboardingStatus';
import CloudOptPendingCustomerRegistration from './CloudOptPendingCustomerRegistration';
import React, { useCallback, useState } from 'react';
import CloudOptAuth, { type AuthorizedEnvironment } from '../azure/CloudOptAuth';
import CloudOptExecutionControls from '../azure/CloudOptExecutionControls';
import CloudOptPlanValidation from '../azure/CloudOptPlanValidation';
import AzureProvider from '../azure/AzureProvider';

/** Additive Build 8.3.14 component. Does not replace the legacy CustomerJourney. */
export default function AuthorizedAzureJourney({ openAzure }: { openAzure: () => void }) {
  const [scope, setScope] = useState<AuthorizedEnvironment | null>(null);
  const [showResults, setShowResults] = useState(false);
  const [depth, setDepth] = useState('standard');
  const [domains, setDomains] = useState<string[]>(['security', 'governance']);
  const onEnvironment = useCallback((value: AuthorizedEnvironment | null) => {
    setScope(value?.provider === 'azure' ? value : null);
    setShowResults(false);
  }, []);
  const selected = scope?.provider === 'azure' ? scope : null;
  const options = ['security', 'governance', 'reliability', 'performance', 'finops'];
  return <section className="panel" aria-label="Authorized Azure journey">
    <h2>Azure customer journey</h2>
    <p>Choose an authorized customer and subscription, validate an assessment plan, then execute and review a scoped run.</p>
    <CloudOptAuth onEnvironment={onEnvironment} />
    <CloudOptPendingCustomerRegistration />
    {!selected ? <p role="status">Select an authorized Azure environment. No customer evidence is loaded without authorization.</p> : <>
      <h3>Authorized assessment scope</h3>
      <p>Customer: {selected.customer} | Tenant: {selected.tenant} | Subscription: {selected.subscription}</p>
      <label>Assessment depth <select value={depth} onChange={event => setDepth(event.target.value)}>
        <option value="quick">Quick</option><option value="standard">Standard</option><option value="deep">Deep</option>
      </select></label>
      <fieldset><legend>Assessment domains</legend>{options.map(domain => <label key={domain}>
        <input type="checkbox" checked={domains.includes(domain)} onChange={event => setDomains(previous => event.target.checked ? [...previous, domain] : previous.filter(item => item !== domain))}/>{domain}
      </label>)}</fieldset>
      <CloudOptPlanValidation scope={selected} assessmentType="comprehensive" depth={depth} domains={domains} />
      <h3>Azure connection and execution</h3>
      <CloudOptOnboardingStatus scope={selected} />
      <CloudOptExecutionControls scope={selected} />
      <button type="button" onClick={() => setShowResults(value => !value)}>{showResults ? 'Hide' : 'Show'} authorized run results</button>
      {showResults && <AzureProvider scope={selected} />}
      <button type="button" onClick={openAzure}>Open existing Azure workspace</button>
    </>}
  </section>;
}
