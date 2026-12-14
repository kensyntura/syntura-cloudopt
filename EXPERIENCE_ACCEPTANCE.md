# CloudOpt 0.2.6 Experience Completion Gate

This release is the synthetic product-experience validation gate before provider collectors.

## Must validate
- Customer and global scope persist across all modules.
- Provider/environment/workload/snapshot selection never leaks another customer context.
- Assessments distinguish posture from evidence confidence.
- NOT_COLLECTED is presented as an evidence limitation, never silently as FAIL.
- Provider-specific financial and optimization views inherit global scope.
- Remediation tracks ownership, state and verification language.
- Analytics supports service-review storytelling.
- Reports inherit frozen scope and publication intent.
- All UI values are synthetic and must reconcile to the same selected scenario.

## Provider connection gate
Do not connect Microsoft 365, Azure or AWS until the user accepts this experience and the remaining report/control interactions are validated.
