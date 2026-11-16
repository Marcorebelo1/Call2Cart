# Call2Cart — Comandos rápidos no Windows

Para o **Codex com perfil persistente**, seguir [o novo procedimento de login manual](backend/tests/BROWSER_PERSISTENCE.md#configurar-e-fazer-login-manual). O comando de perfil antigo mais abaixo pertence ao fluxo anterior da aplicação.


## Arrancar o backend com o .env

PowerShell ou CMD, dentro de `backend/`:

```powershell
.\start.cmd
```

Da raiz do projeto: `.\backend\start.cmd`. O comando usa o ambiente `.venv` e o `.env` da pasta correta. Se o Call2Cart já estiver ativo na porta 8000, não inicia outra instância. Quando iniciar uma nova instância, mantém esse terminal aberto.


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

