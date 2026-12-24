# Setup

[Português](../pt/setup.md) · [Documentation index](README.md)

Call2Cart runs on a Windows PC and an iPhone on the same local network. The commands are for PowerShell. Other operating systems were not tested.

## Requirements

- Python 3.11 or later, and Node.js with npm
- Google Chrome, used by Playwright MCP
- An iPhone with Expo Go for SDK 58
- For the Codex agent: the [Codex CLI](https://developers.openai.com/codex/cli/) in the `PATH` and a ChatGPT account with access to Codex
- For the local agent: [Ollama](https://ollama.com). The tests used an RTX 4060 laptop GPU with 8 GB

Versions used in the project: Python 3.11.4, Playwright MCP 0.0.85, FastMCP 4.1.5, Expo SDK 58 and React Native 0.88.1. The benchmark records list the versions of each run.

## 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Set `CALL2CART_API_TOKEN` to a private value of your choice. The other settings have defaults.

## 2. Models

**Codex.** Choose the ChatGPT login, no API key is needed:

```powershell
codex login
codex login status
```

**Ollama.** Install the models listed in `backend/models.toml` that you want to use, for example:

```powershell
ollama pull qwen3.5:9b-q4_K_M
```

The backend does not start Ollama. Larger models than the GPU memory run partly on the CPU and are much slower.

## 3. Voice

In `backend/`, once:

```powershell
New-Item -ItemType Directory -Force .models | Out-Null
curl.exe -fL -o .models/parakeet-v3.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
if ($LASTEXITCODE -eq 0) { tar.exe -xf .models/parakeet-v3.tar.bz2 -C .models }
```

Without this step, text requests still work.

## 4. Start

Terminal 1, at the repository root:

```powershell
.\backend\start.cmd
```

Terminal 2:

```powershell
cd mobile
npm ci
npx expo start --lan
```

Open the app with Expo Go. In **Definições** (Settings) enter `http://PC-IP:8000` and the token from `.env`. `ipconfig` shows the IP of the PC. The list of models appears once the connection works.

## 5. Shops that need a login

By default each task uses a throwaway browser. To keep a session, set this in `backend/.env`:

```text
CALL2CART_BROWSER_MODE=persistent
```

Then log in once, with no task running. In `backend/`:

```powershell
.\.venv\Scripts\python.exe -m mcp_server.browser.prepare --url https://www.continente.pt/
```

Log in in the window that opens and press Enter **in the terminal** to save the session. Do not close the window with the X. The profile is stored in `%LOCALAPPDATA%\Call2Cart\browser-profile`.

## 6. Agent login (optional)

This lets the agent log in with credentials kept on the iPhone. It needs HTTPS and Ollama with the model set in `backend/login.toml`.

1. Install mkcert and create the local authority:

   ```powershell
   winget install FiloSottile.mkcert
   ```

   ```powershell
   mkcert -install
   ```

2. Create the certificate, replacing the IP with the one of your PC:

   ```powershell
   New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Call2Cart\tls"
   ```

   ```powershell
   mkcert -cert-file "$env:LOCALAPPDATA\Call2Cart\tls\login.pem" -key-file "$env:LOCALAPPDATA\Call2Cart\tls\login-key.pem" 192.168.1.10 localhost 127.0.0.1
   ```

3. Send only `rootCA.pem`, from the folder shown by `mkcert -CAROOT`, to the iPhone. Install the profile in Settings → General → VPN & Device Management and trust it in Settings → General → About → Certificate Trust Settings. **Never share `rootCA-key.pem`.**

4. In `backend/`, in its own terminal:

   ```powershell
   .\.venv\Scripts\python.exe -m api.login_service
   ```

In the app, fill in **Login na loja** in the settings. The login always uses the persistent profile, so do not run a login and a purchase at the same time.

## Problems

| Symptom | Check |
|---|---|
| The iPhone does not reach the PC | Open `http://PC-IP:8000/health` on the iPhone. It should answer `{"status":"ok"}`. Allow port 8000 (and 8443 for the login) only on private networks in the Windows Firewall |
| "O Ollama não está a correr no PC" | Start Ollama |
| Local model extremely slow | Check with `ollama ps` that it uses the GPU |
| Browser profile busy | Close the other task or the preparation window. Never delete Chromium lock files |
| Voice fails | Repeat step 3 |
| The app asks for the token again | Expected after a reload: it is kept only in memory |
