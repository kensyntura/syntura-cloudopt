from __future__ import annotations
import json
from datetime import datetime,timezone
from pathlib import Path
def write_snapshot(root,provider,result):
 p=Path(root)/provider/'resolution_history';p.mkdir(parents=True,exist_ok=True);f=p/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'.json');f.write_text(json.dumps(result,indent=2,default=str),encoding='utf-8');return f
