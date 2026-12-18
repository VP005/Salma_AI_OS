Set-Location E:\Salma_AI_OS
$env:PYTHONUTF8 = "1"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

python -m py_compile salma_guard_2027.py salma_brain_bridge_2027.py salma_markets_2027.py salma_portals_2027.py
if ($LASTEXITCODE -ne 0) { throw "Syntax check failed." }

python -c "import salma_guard_2027 as g; st=g.verify_agents_lock(); assert st['ok'], st; print('AGENTS_LOCK_OK', st)"
python salma_portals_2027.py
