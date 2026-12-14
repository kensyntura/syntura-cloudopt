from dataclasses import dataclass
@dataclass
class AzureConnectionConfig:
    client_id: str | None
    redirect_uri: str | None
    tenant_mode: str = "organizations"
