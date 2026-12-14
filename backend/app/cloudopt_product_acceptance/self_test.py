from .engine import run_acceptance
if __name__ == "__main__":
    d = run_acceptance()
    assert d["technical"]["catalogue"] == 4144
    assert d["technical"]["resolved"] + d["technical"]["partial"] == d["technical"]["applicable"]
    assert d["customer_intelligence"]["items"] == d["technical"]["applicable"]
    assert d["customer_intelligence"]["reconciled"]
    assert d["reporting"]["evidence_coverage"] == "AVAILABLE"
    assert d["reconciled"]
    print("CLOUDOPT AZURE BUILD 8 FIXED SELF TEST PASS", d["state"], d["technical"]["catalogue"], d["customer_intelligence"]["items"])
