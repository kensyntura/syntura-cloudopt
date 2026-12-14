from __future__ import annotations
def determine(contract,context):
 a=contract.applicability or {};types={str(x).lower() for x in context.get('resource_types',[])}
 any_types={str(x).lower() for x in a.get('any_resource_type',[])}
 if any_types and not(types & any_types):return False,a.get('not_applicable_reason','RESOURCE_TYPE_NOT_DEPLOYED')
 if a.get('requires_feature') and not context.get('features',{}).get(a['requires_feature']):return False,a.get('not_applicable_reason','FEATURE_NOT_DEPLOYED')
 return True,'APPLICABLE'
