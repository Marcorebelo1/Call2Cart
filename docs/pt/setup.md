# Instalação

[English](../en/setup.md) · [Índice da documentação](README.md)

O Call2Cart corre num PC Windows e num iPhone na mesma rede local. Os comandos são para PowerShell. Outros sistemas operativos não foram testados.

## Requisitos

- Python 3.11 ou posterior, e Node.js com npm
- Google Chrome, usado pelo Playwright MCP
- Um iPhone com o Expo Go para o SDK 58
- Para o agente Codex: o [Codex CLI](https://developers.openai.com/codex/cli/) no `PATH` e uma conta ChatGPT com acesso ao Codex
- Para o agente local: o [Ollama](https://ollama.com). Os testes usaram uma RTX 4060 de portátil com 8 GB

Versões usadas no projeto: Python 3.11.4, Playwright MCP 0.0.85, FastMCP 4.1.5, Expo SDK 58 e React Native 0.88.1. Os registos do benchmark indicam as versões de cada execução.

## 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
if (!(Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

Define `CALL2CART_API_TOKEN` com um valor privado à tua escolha. As restantes opções têm valores por defeito.

## 2. Modelos

**Codex.** Escolhe o login com o ChatGPT, não é preciso chave de API:

```powershell
codex login
codex login status
```

**Ollama.** Instala os modelos de `backend/models.toml` que quiseres usar, por exemplo:

```powershell
ollama pull qwen3.5:9b-q4_K_M
```

O backend não inicia o Ollama. Os modelos maiores do que a memória da placa gráfica correm em parte no processador e ficam muito mais lentos.

## 3. Voz

Em `backend/`, uma vez:

```powershell
New-Item -ItemType Directory -Force .models | Out-Null
curl.exe -fL -o .models/parakeet-v3.tar.bz2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2
if ($LASTEXITCODE -eq 0) { tar.exe -xf .models/parakeet-v3.tar.bz2 -C .models }
```

Sem este passo, os pedidos por texto continuam a funcionar.

## 4. Iniciar

Terminal 1, na raiz do repositório:

```powershell
.\backend\start.cmd
```

Terminal 2:

```powershell
cd mobile
npm ci
npx expo start --lan
```

Abre a app com o Expo Go. Em **Definições**, escreve `http://IP-DO-PC:8000` e o token do `.env`. O `ipconfig` mostra o IP do PC. A lista de modelos aparece quando a ligação funciona.

## 5. Lojas que precisam de login

Por defeito, cada tarefa usa um browser descartável. Para manter uma sessão, define em `backend/.env`:

```text
CALL2CART_BROWSER_MODE=persistent
```

Depois faz login uma vez, sem nenhuma tarefa a correr. Em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m mcp_server.browser.prepare --url https://www.continente.pt/
```

Faz login na janela que se abre e prime Enter **no terminal** para guardar a sessão. Não feches a janela no X. O perfil fica em `%LOCALAPPDATA%\Call2Cart\browser-profile`.

## 6. Login pelo agente (opcional)

Permite que o agente faça login com credenciais guardadas no iPhone. Precisa de HTTPS e do Ollama com o modelo definido em `backend/login.toml`.

1. Instala o mkcert e cria a autoridade local:

   ```powershell
   winget install FiloSottile.mkcert
   ```

   ```powershell
   mkcert -install
   ```

2. Cria o certificado, trocando o IP pelo do teu PC:

   ```powershell
   New-Item -ItemType Directory -Force "$env:LOCALAPPDATA\Call2Cart\tls"
   ```

   ```powershell
   mkcert -cert-file "$env:LOCALAPPDATA\Call2Cart\tls\login.pem" -key-file "$env:LOCALAPPDATA\Call2Cart\tls\login-key.pem" 192.168.1.10 localhost 127.0.0.1
   ```

3. Envia para o iPhone apenas o `rootCA.pem`, da pasta indicada por `mkcert -CAROOT`. Instala o perfil em Definições → Geral → VPN e gestão de dispositivos e ativa a confiança em Definições → Geral → Informações → Definições de confiança de certificados. **Nunca partilhes o `rootCA-key.pem`.**

4. Em `backend/`, num terminal próprio:

   ```powershell
   .\.venv\Scripts\python.exe -m api.login_service
   ```

Na app, preenche **Login na loja** nas Definições. O login usa sempre o perfil persistente, por isso não corras um login e uma compra ao mesmo tempo.

## Problemas

| Sintoma | Verificar |
|---|---|
| O iPhone não chega ao PC | Abre `http://IP-DO-PC:8000/health` no iPhone. Deve responder `{"status":"ok"}`. Permite a porta 8000 (e a 8443 para o login) só nas redes privadas da Firewall do Windows |
| "O Ollama não está a correr no PC" | Inicia o Ollama |
| Modelo local extremamente lento | Confirma com `ollama ps` que usa a placa gráfica |
| Perfil do browser ocupado | Fecha a outra tarefa ou a janela de preparação. Nunca apagues os ficheiros de bloqueio do Chromium |
| A voz falha | Repete o passo 3 |
| A app volta a pedir o token | É normal depois de recarregar: só fica em memória |
