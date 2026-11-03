# Call2Cart — Comandos rápidos no Windows


## Arrancar o backend com o .env (em backend/)

cmd no backend
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --workers 1 --env-file .env


powershell
ipconfig -> e ver o ultimo wi-fi para colocar no mobile


.\mobile
npx expo start

## Abrir o perfil do Chrome para login (com o Playwright fechado)

```powershell
& 'C:\Program Files\Google\Chrome\Application\chrome.exe' `
  '--user-data-dir=C:\Users\marco\AppData\Local\ms-playwright-mcp\mcp-chrome-0d8cbae' `
  'https://www.continente.pt/'
```

