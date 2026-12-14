from __future__ import annotations

# Explicit native-evidence bindings. No workload-wide inference is permitted.
# A control is changed only when a binding below supplies evidence sufficient for that exact control.
BINDINGS={
 "CO-M365-END-MT-1092":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-END-MT-1093":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-END-MT-1094":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-END-MT-1095":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-END-MT-1097":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-END-MT-1102":{"resolver":"intune_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-ID-CISA-MS-AAD-5-4":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-ID-EIDSCA-CP01":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-ID-MT-1021":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-ID-MT-1049":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-ID-MT-1181":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-EXO-CISA-MS-EXO-4-2":{"resolver":"production_gate","evidence_type":"MANUAL"},
 "CO-M365-DEF-MT-1087":{"resolver":"production_gate","evidence_type":"SECURITY"},
 "CO-M365-COP-MT-1113":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-COP-MT-1114":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-COP-MT-1116":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
 "CO-M365-COP-MT-1119":{"resolver":"production_gate","evidence_type":"CONFIGURATION"},
}

AD_PREFIX="CO-M365-GOV-AD-"
AZDO_PREFIX="CO-M365-GOV-AZDO-"

def provider_scope(control_id:str):
    if control_id.startswith(AD_PREFIX): return ("OUT_OF_SCOPE_PROVIDER","ACTIVE_DIRECTORY")
    if control_id.startswith(AZDO_PREFIX): return ("OUT_OF_SCOPE_PROVIDER","AZURE_DEVOPS")
    return None
