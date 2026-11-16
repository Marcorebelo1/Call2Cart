@echo off
setlocal
pushd "%~dp0"

if not exist ".venv\Scripts\python.exe" (
  echo Falta o ambiente Python. Em backend, executa:
  echo python -m venv .venv
  echo .venv\Scripts\python.exe -m pip install -e .
  popd
  exit /b 1
)

rem Check only public API metadata, never credentials or session contents.
".venv\Scripts\python.exe" -c "import json, urllib.request; schema=json.load(urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=2)); assert schema.get('info', {}).get('title') == 'Call2Cart' and '/agent/codex/sessions' in schema.get('paths', {})" >nul 2>&1
if not errorlevel 1 (
  echo O backend Call2Cart ja esta ativo na porta 8000.
  echo Nao foi iniciada uma segunda instancia. Podes usar a app.
  popd
  exit /b 0
)

if not exist ".env" (
  echo Falta backend\.env. Cria-o a partir de .env.example e configura CALL2CART_API_TOKEN.
  popd
  exit /b 1
)

echo A iniciar o backend na porta 8000 com backend\.env.
echo Mantem este terminal aberto. Para terminar, prime Ctrl+C.
".venv\Scripts\python.exe" -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1 --env-file .env
set "backendExitCode=%ERRORLEVEL%"
popd
exit /b %backendExitCode%
