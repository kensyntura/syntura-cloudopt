DOMAINS = ["Resource inventory","Azure Policy","Advisor","Defender","Cost Management","Monitor","RBAC","Backup","Sentinel","Activity Log","Diagnostic Settings","Entra","PIM","Resource Health"]
def permission_domains():
    return [{"name": x, "state": "NOT_VALIDATED"} for x in DOMAINS]
