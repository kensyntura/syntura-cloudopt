$ErrorActionPreference='Stop';$Root='C:\CloudOpt\cloudopt-0.2.0-alpha';$Py="$Root\backend\.venv\Scripts\python.exe"
Push-Location "$Root\backend"
& $Py -c "from app.azure_provider.arg_transport import query_all; print('SHARED ARG TRANSPORT IMPORT PASS')";if($LASTEXITCODE){exit $LASTEXITCODE}
& $Py -c "from app.azure_provider.collector import RESOURCE_QUERY,selected_scope; from app.azure_provider.arg_transport import query_all; _,s=selected_scope(); r,m=query_all(s,RESOURCE_QUERY); print('SHARED ARG LIVE PASS',len(s),'subscriptions',len(r),'resources',m['transport']); assert len(s)>0 and len(r)>0";if($LASTEXITCODE){exit $LASTEXITCODE}
& $Py -m py_compile app\azure_provider\collector.py app\azure_provider\governance.py app\azure_provider\advisor.py app\azure_provider\defender.py app\azure_provider\arg_transport.py;if($LASTEXITCODE){exit $LASTEXITCODE}
Pop-Location
Write-Host 'CLOUDOPT SHARED AZ GRAPH TRANSPORT VALIDATION PASS' -ForegroundColor Green
