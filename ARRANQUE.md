# Arranque rápido

Três terminais, cada um fica aberto. Detalhes e preparação inicial no [README](README.md).

Os comandos são para PowerShell. No Git Bash, troca `\` por `/`: `./start.cmd` e `.venv/Scripts/python.exe -m api.login_service`.

## 1. Backend (compras) — porta 8000

Na pasta `backend`:

```powershell
.\start.cmd
```

## 2. Serviço de login — porta 8443 (HTTPS)

Na pasta `backend`:

```powershell
.\.venv\Scripts\python.exe -m api.login_service
python -m api.login_service
```

## 3. App (Expo Go)

Na pasta `mobile`:

```powershell
npx expo start --lan
```

## Na app

Definições:

- **Endereço do backend:** `http://IP-DO-PC:8000`
- **Token:** o token do PC
- **Endereço do login:** `https://IP-DO-PC:8443`

O Ollama tem de estar a correr no PC.
