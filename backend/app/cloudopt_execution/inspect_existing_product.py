"""Read-only discovery of existing GUI and assessment integration points."""
import argparse,json,pathlib,hashlib
p=argparse.ArgumentParser();p.add_argument('--root',required=True);a=p.parse_args();root=pathlib.Path(a.root)
paths=['backend/app/main.py','backend/main.py','backend/app/api','backend/app/routers','frontend/src/App.tsx','frontend/src/main.tsx','frontend/src/components','frontend/src/pages','backend/app/azure_assessment','backend/app/assessment']
items=[]
for item in paths:
 f=root/item
 items.append({'path':item,'exists':f.exists(),'kind':'directory' if f.is_dir() else 'file' if f.is_file() else 'missing','sha256':hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None})
print(json.dumps({'release':'CloudOpt 8.3.13','mode':'READ_ONLY_PRODUCT_INSPECTION','paths':items,'assessment_modified':False,'gui_modified':False},indent=2))
