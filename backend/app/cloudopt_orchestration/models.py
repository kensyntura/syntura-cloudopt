from dataclasses import dataclass
@dataclass
class OrchestrationStage:
    name: str
    state: str = "PENDING"
