from __future__ import annotations
SEVERITY_WEIGHT={"CRITICAL":100,"HIGH":75,"MEDIUM":50,"LOW":25,"INFO":10}
TYPE_WEIGHT={"CONFIRMED_FINDING":20,"CUSTOMER_ACTION_REQUIRED":15,"CUSTOMER_ATTESTATION_REQUIRED":12,"VERIFICATION_REQUIRED":10,"EVIDENCE_GAP":8,"ASSESSMENT_ERROR":5,"ASSURANCE":0}

def priority(severity:str,item_type:str,confidence:int=100)->int:
    raw=SEVERITY_WEIGHT.get(str(severity or "MEDIUM").upper(),50)+TYPE_WEIGHT.get(item_type,0)+max(0,min(100,int(confidence or 0)))//10
    return max(1,min(100,raw))
