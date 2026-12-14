from __future__ import annotations
import json
from .engine import build_federation


def main() -> None:
    doc = build_federation()
    assert doc["provider"] == "azure"
    assert doc["contract_version"] == "1.0"
    assert doc["summary"]["sources"] == 16
    assert doc["summary"]["reconciled"] is True
    assert len(doc["evidence"]) == 16
    assert all(x["provider"] == "azure" for x in doc["evidence"])
    assert all(x["state"] for x in doc["evidence"])
    assert doc["frozen_azure_assets"] == {"complete": 4144, "promoted": 4144, "bindings": 4144}
    assert doc["readiness"]["frozen_assets_preserved"] is True
    print(json.dumps({
        "state": "PASS",
        "run_id": doc["run_id"],
        "summary": doc["summary"],
        "frozen_azure_assets": doc["frozen_azure_assets"],
    }, indent=2))

if __name__ == "__main__":
    main()
