from __future__ import annotations
import json
from pathlib import Path
from typing import Any

def classify_connection(service: str, status: str, details: str | None) -> dict[str, Any]:
    text=(details or "").lower(); state="READY" if status.upper()=="CONNECTED" else "FAILED"; reason=None
    if state=="FAILED":
        if "method not found" in text or "pnp.framework" in text: reason="COLLECTOR_DEPENDENCY_ERROR"
        elif "permission" in text or "forbidden" in text: reason="PERMISSION_REQUIRED"
        elif "token" in text or "authentication" in text: reason="AUTHENTICATION_FAILED"
        else: reason="CONNECTION_FAILED"
    return {"service":service,"configured":True,"authenticated":state=="READY","authorized":state=="READY","collector_ready":state=="READY","state":state,"reason":reason,"details":details}

def publication_impact(health: list[dict[str,Any]], affected: dict[str,int]) -> dict[str,Any]:
    blocked=[]
    for h in health:
        if not h["collector_ready"]:
            blocked.append({"service":h["service"],"reason":h["reason"],"affected_controls":affected.get(h["service"],0),"control_outcome":"NOT_ASSESSED"})
    return {"ready":not blocked,"blocked_workloads":blocked,"principle":"Collector dependency and connection failures never become control FAIL outcomes."}
