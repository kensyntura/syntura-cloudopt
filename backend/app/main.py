
from app.cloudopt_customer_intelligence.router import router as cloudopt_customer_intelligence_router
from app.azure_product_resolution.router import router as azure_product_resolution_router

from app.cloudopt_integrity_gate.router import router as cloudopt_integrity_gate_router
from app.azure_product_resolution.router import router as azure_product_resolution_router
from app.azure_evidence_federation.router import router as azure_evidence_federation_router
from app.azure_provider.router import router as azure_provider_router
from app.m365_complete11.router import router as m365_complete11_router
from app.m365_complete.router import router as m365_complete_router
from app.m365_final_production.router import router as m365_final_production_router
from app.m365_prod_candidate.router import router as m365_prod_candidate_router
from app.m365_customer_ready.router import router as m365_customer_ready_router
from app.m365_control_evaluation.router import router as m365_control_evaluation_router
from app.m365_evidence_enrichment.router import router as m365_evidence_enrichment_router
from app.m365_evidence_intelligence.router import router as m365_evidence_intelligence_router
from app.reporting2_ui.router import router as reporting2_ui_router
from app.m365_customer_v11.router import router as m365_customer_v11_router
from app.m365_customer.router import router as m365_customer_router
from app.m365_gui_final.router import router as m365_gui_final_router
from app.reporting.router import router as reporting_router
from app.m365_finalization.router import router as m365_finalization_router
from app.m365_federation2.router import router as m365_federation2_router
from app.m365_federation.router import router as m365_federation_router
from app.m365_consent.router import router as m365_consent_router
from app.m365.copilot_parity_api import router as m365_copilot_parity_router
from app.m365.license_optimizer_parity_api import router as m365_license_optimizer_parity_router
from app.m365.defender_production_api import router as m365_defender_router
from app.m365.endpoint_intune_production_api import router as m365_endpoint_intune_router
from app.m365.copilot_readiness_production_api import router as m365_copilot_production_router
from app.m365.licensing_finops_complete_api import router as m365_finops_complete_router
from app.m365.licensing_optimization_api import router as m365_licensing_optimization_router
from app.m365.licensing_finops_live_api import router as m365_live_finops_router
from app.m365.capability_api import router as m365_capabilities_router
from app.m365.trust_api import router as m365_trust_router
from app.m365.workload_semantics_api import router as m365_workload_semantics_router
from app.m365.evidence_closure_api import router as m365_evidence_closure_router
from app.m365.scope_api import router as m365_scope_reconciliation_router
from app.m365.reconciliation_api import router as m365_reconciliation_router
from app.m365.api_054 import router as m365_054_router
from app.m365_orchestration.router import router as m365_orchestration_router
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from .data import SNAPSHOT
from .reports import pdf,docx_report,xlsx_report
app=FastAPI(title='CloudOpt Foundation API',version='0.2.0-alpha')
app.add_middleware(CORSMiddleware,allow_origins=['*'],allow_methods=['*'],allow_headers=['*'])
from app.cloudopt_execution.activation import CloudOptAuthorizationGate
app.add_middleware(CloudOptAuthorizationGate)
@app.get('/health')
def health():return {'status':'healthy','version':'0.2.0-alpha'}
@app.get('/api/v1/snapshot')
def snapshot():return SNAPSHOT
@app.get('/api/v1/reconcile')
def reconcile():
 k=SNAPSHOT['kpis'];return {'snapshot_id':SNAPSHOT['snapshot_id'],'posture':k['posture'],'confidence':k['confidence'],'critical':sum(1 for f in SNAPSHOT['findings'] if f['severity']=='Critical'),'potential_monthly_savings':sum(o['monthly'] for o in SNAPSHOT['opportunities']),'reporting_source':'immutable_snapshot'}
@app.get('/api/v1/reports/{fmt}')
def report(fmt:str):
 if fmt=='pdf':content,media,name=pdf(),'application/pdf','cloudopt-executive-report.pdf'
 elif fmt=='docx':content,media,name=docx_report(),'application/vnd.openxmlformats-officedocument.wordprocessingml.document','cloudopt-technical-report.docx'
 elif fmt=='xlsx':content,media,name=xlsx_report(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','cloudopt-implementation-register.xlsx'
 else:return Response('Unsupported format',status_code=400)
 return Response(content,media_type=media,headers={'Content-Disposition':f'attachment; filename="{name}"'})

# CloudOpt 0.3.6 live Microsoft 365 projection endpoint
@app.get('/api/v1/live/m365')
def live_m365_projection():
    import json
    from pathlib import Path
    p = Path(__file__).with_name('m365_live_projection.json')
    if not p.exists():
        return {'integration': {'m365_identity': {'state': 'NOT_COLLECTED'}}}
    return json.loads(p.read_text(encoding='utf-8'))

@app.get('/api/v1/live/m365/findings')
def live_m365_findings():
    import json
    from pathlib import Path
    from .live_findings.evaluator import evaluate_projection
    p=Path(__file__).with_name('m365_live_projection.json')
    if not p.exists(): return {'state':'NOT_COLLECTED','finding_count':0,'findings':[]}
    return evaluate_projection(json.loads(p.read_text(encoding='utf-8')))

@app.get('/api/v1/live/m365/assessment')
def live_m365_assessment():
    import json
    from pathlib import Path
    from .live_assessment.validate import validate
    p=Path(__file__).with_name('entra_live_assessment.json')
    if not p.exists(): return {'state':'NOT_COLLECTED'}
    result=validate(p)
    return {'state':'LIVE' if result['valid'] else 'VALIDATION_FAILED', **result}

@app.get('/api/v1/live/m365/assessment/findings')
def live_m365_assessment_findings():
    result=live_m365_assessment()
    controls=result.get('controls',[])
    return {'state':result.get('state'),'summary':result.get('summary',{}),'findings':[c for c in controls if c.get('outcome') in ['FAIL','MANUAL_REVIEW','NOT_COLLECTED']]}

app.include_router(azure_provider_router)
app.include_router(m365_orchestration_router)

app.include_router(m365_054_router)
app.include_router(m365_reconciliation_router)
app.include_router(m365_scope_reconciliation_router)
app.include_router(m365_evidence_closure_router)
app.include_router(m365_workload_semantics_router)
app.include_router(m365_trust_router)
app.include_router(m365_capabilities_router)
app.include_router(m365_live_finops_router)
app.include_router(m365_licensing_optimization_router)
app.include_router(m365_finops_complete_router)
app.include_router(m365_copilot_production_router)
app.include_router(m365_endpoint_intune_router)
app.include_router(m365_defender_router)
app.include_router(m365_license_optimizer_parity_router)
app.include_router(m365_copilot_parity_router)


app.include_router(m365_consent_router)


app.include_router(m365_federation_router)


app.include_router(m365_federation2_router)


app.include_router(m365_finalization_router)


app.include_router(reporting_router)


app.include_router(m365_gui_final_router)




app.include_router(m365_customer_router)


app.include_router(m365_customer_v11_router)


app.include_router(reporting2_ui_router)


app.include_router(m365_evidence_intelligence_router)


app.include_router(m365_evidence_enrichment_router)


app.include_router(m365_control_evaluation_router)


app.include_router(m365_customer_ready_router)


app.include_router(m365_prod_candidate_router)


app.include_router(m365_final_production_router)


app.include_router(m365_complete_router)


app.include_router(m365_complete11_router)



# CloudOpt Core Build 1 - provider-neutral contracts
from app.cloudopt_core.router import router as cloudopt_core_router
app.include_router(cloudopt_core_router)

app.include_router(azure_evidence_federation_router)


app.include_router(azure_product_resolution_router)


from app.azure_framework_mapping.router import router as azure_framework_mapping_router
app.include_router(azure_framework_mapping_router)


app.include_router(cloudopt_integrity_gate_router)


app.include_router(cloudopt_customer_intelligence_router)


from app.cloudopt_connections.router import router as cloudopt_connections_router, scoped_router as cloudopt_scoped_connections_router
app.include_router(cloudopt_connections_router)
app.include_router(cloudopt_scoped_connections_router)


from app.cloudopt_product_acceptance.router import router as cloudopt_product_acceptance_router
app.include_router(cloudopt_product_acceptance_router)



from app.cloudopt_orchestration.router import router as cloudopt_orchestration_router
app.include_router(cloudopt_orchestration_router)


from app.azure_reporting.router import router as azure_reporting_router
app.include_router(azure_reporting_router)


from app.azure_provider.live_collector import router as azure_live_collection_router
app.include_router(azure_live_collection_router)


from app.azure_provider.dynamic_assessment_router import router as azure_dynamic_assessment_router
app.include_router(azure_dynamic_assessment_router)


from app.azure_provider.live_dynamic_pipeline_router import router as azure_live_dynamic_pipeline_router
app.include_router(azure_live_dynamic_pipeline_router)


from app.azure_provider.live_state_router import router as azure_live_state_router
app.include_router(azure_live_state_router)


from app.azure_customer_workflow.router import router as azure_customer_workflow_router
app.include_router(azure_customer_workflow_router)


from app.azure_product_experience.router import router as azure_product_experience_router
app.include_router(azure_product_experience_router)


from app.azure_production_a.router import router as azure_production_a_router
app.include_router(azure_production_a_router)


from app.azure_evidence_closure.router import router as azure_evidence_closure_router
app.include_router(azure_evidence_closure_router)


from app.azure_evidence_binding.router import router as azure_evidence_binding_router
app.include_router(azure_evidence_binding_router)


from app.azure_production_evidence.router import router as azure_production_evidence_router
app.include_router(azure_production_evidence_router)


from app.azure_monitor_diagnostics.router import router as azure_monitor_diagnostics_router
app.include_router(azure_monitor_diagnostics_router)


# CloudOpt Azure Entra evidence increment
from app.azure_entra_evidence.router import router as azure_entra_evidence_router
app.include_router(azure_entra_evidence_router)


# CloudOpt Monitor Metric Acquisition Expansion
from app.azure_monitor_expansion.router import router as azure_monitor_expansion_router
app.include_router(azure_monitor_expansion_router)


# CloudOpt Monitor Expansion v2
from app.azure_monitor_expansion_v2.router import router as azure_monitor_expansion_v2_router
app.include_router(azure_monitor_expansion_v2_router)


# CloudOpt Monitor Metric Capability + Semantic Mapping
from app.azure_monitor_semantic_mapping.router import router as azure_monitor_semantic_mapping_router
app.include_router(azure_monitor_semantic_mapping_router)


# CloudOpt Validated Semantic Metric Acquisition
from app.azure_validated_semantic_metrics.router import router as azure_validated_semantic_metrics_router
app.include_router(azure_validated_semantic_metrics_router)


# CloudOpt Control Semantic Contract Completion
from app.azure_semantic_contract_completion.router import router as azure_semantic_contract_completion_router
app.include_router(azure_semantic_contract_completion_router)

# CloudOpt Backup + Diagnostics Evidence Closure
from app.azure_backup_diagnostics_closure.router import router as azure_backup_diagnostics_closure_router
app.include_router(azure_backup_diagnostics_closure_router)

# CloudOpt RBAC Native Evidence
from app.azure_rbac_native.router import router as azure_rbac_native_router
app.include_router(azure_rbac_native_router)

# CloudOpt Network Native Evidence
from app.azure_network_native.router import router as azure_network_native_router
app.include_router(azure_network_native_router)


# CloudOpt Azure 1.0 Customer Intelligence & Reporting RC1
try:
    from app.azure_customer_reporting.router import router as azure_customer_reporting_router
    app.include_router(azure_customer_reporting_router)
except Exception as exc:
    print(f"CloudOpt customer reporting router unavailable: {exc}")

# CLOUDOPT_ENVIRONMENT_ROUTER_83137
from app.cloudopt_execution.environment_router import router as cloudopt_environment_router
app.include_router(cloudopt_environment_router)

# CLOUDOPT_ASSESSMENT_PLAN_83139
from app.cloudopt_execution.assessment_orchestration import router as cloudopt_assessment_plan_router
app.include_router(cloudopt_assessment_plan_router)

# CLOUDOPT_SCOPED_PRODUCT_VIEW_8314
from app.cloudopt_execution.product_view import router as cloudopt_product_view_router
app.include_router(cloudopt_product_view_router)

from app.cloudopt_execution.scoped_financial_api import router as cloudopt_scoped_financial_router
app.include_router(cloudopt_scoped_financial_router)

from app.cloudopt_execution.scoped_reporting_api import router as cloudopt_scoped_reporting_router
app.include_router(cloudopt_scoped_reporting_router)

# CLOUDOPT_8314_CONTROLLED_ONBOARDING
from app.cloudopt_execution.onboarding_api import router as cloudopt_onboarding_router
app.include_router(cloudopt_onboarding_router)
from app.cloudopt_execution.pending_registration_api import router as pending_registration_router
app.include_router(pending_registration_router)
