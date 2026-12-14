from .engine import run_preflight
if __name__ == "__main__":
    d = run_preflight()
    assert d.get("catalogue") == 4144, d
    assert d.get("readiness") in ("READY", "CONDITIONAL"), d
    assert d.get("intelligence_items") == 64, d
    assert d.get("reconciled"), d
    assert len(d.get("orchestration_stages", [])) == 10, d
    print("CLOUDOPT AZURE BUILD 9 FIXED SELF TEST PASS", d["state"], d["catalogue"], len(d["orchestration_stages"]))
