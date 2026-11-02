# Call2Cart

Aplicação mobile em desenvolvimento para simplificar compras através de pedidos por voz. A interface permite iniciar uma chamada simulada, acompanhar as etapas do agente e consultar o resumo da sessão mais recente ou o histórico.

## Estado atual

- App mobile feita com Expo SDK 58, React Native e TypeScript.
- Navegação com Expo Router: Home, Chamada, Resumo e Histórico, incluindo detalhe de cada sessão.
- Os ecrãs usam dados de demonstração locais. Ainda não existe ligação a um agente ou a um website de compras.
- Backend local FastAPI com `GET /health`, que devolve `{"status":"ok"}`. Ainda sem agente ou MCP.
- A app não executa checkout, encomendas ou pagamentos.

## Requisitos

- Node.js e npm.
- Expo Go compatível com o SDK 58 para testar num dispositivo físico.
- Python 3.11 ou superior para o backend (ambiente usado: Windows + PowerShell, Python 3.11.4).

## Executar no telemóvel

No PowerShell, a partir da pasta do repositório:

```powershell
cd mobile
npm ci
npm start
```

Abre o Expo Go no telemóvel e lê o QR apresentado no terminal ou na página do Expo. Para o dispositivo encontrar o computador, ambos devem estar na mesma rede local. Se a ligação direta não funcionar, inicia o servidor com `npx expo start --tunnel`.

## Executar o backend

No PowerShell, a partir da raiz do repositório, prepara o ambiente uma vez:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
```

Inicia o servidor a partir de `backend/`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 0.0.0.0 --port 8000
```

Não é necessário ativar o ambiente virtual nem alterar a política de execução do PowerShell. Para parar, usa `Ctrl+C`. Mantém o servidor num terminal separado do Expo. Estes comandos foram confirmados no Windows; WSL não foi validado.

Noutro terminal PowerShell, verifica a resposta:

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8000/health
```

O endpoint deve responder com HTTP `200` e JSON `{"status":"ok"}`. Indica apenas que o backend está a responder; não verifica LLM, MCP ou Continente. A documentação interativa está em [Swagger UI local](http://127.0.0.1:8000/docs).

A Fase 0 não precisa de segredos nem de variáveis de ambiente. O ficheiro `backend/.env.example` documenta isso; não é necessário copiá-lo. Os ficheiros `.env` e o ambiente `.venv` são ignorados pelo Git.

### Verificar no iPhone pela rede local

1. Liga o PC e o iPhone à mesma rede Wi-Fi confiável.
2. Executa `ipconfig` no PC e procura o IPv4 do adaptador Wi-Fi ativo (ignora os adaptadores WSL e VMware).
3. Com o backend a correr, abre no Safari `http://<IPv4-do-PC>:8000/health`, substituindo `<IPv4-do-PC>` pelo endereço encontrado. No iPhone, `localhost` aponta para o próprio iPhone.
4. Confirma que aparece `{"status":"ok"}` e verifica também que a app Expo abre no dispositivo.

O argumento `--host 0.0.0.0` permite acesso pela rede local, conforme a [documentação do Uvicorn](https://uvicorn.dev/settings/). Usa apenas uma rede privada confiável e, se o Windows pedir autorização de firewall, limita-a a redes privadas. Não configures encaminhamento de portas no router. Se não houver resposta, verifica a firewall e se a rede impede comunicação entre dispositivos. O túnel do Expo não disponibiliza este backend.

### Validação do backend

```powershell
# A partir de backend/
.\.venv\Scripts\python.exe -m pip check
```

Verificado em 2 de novembro de 2026: instalação em ambiente virtual, `pip check`, arranque do Uvicorn, `GET /health` com HTTP `200`, JSON e tipo `application/json`, presença de `/health` no OpenAPI e resposta de `/docs`. O endpoint também respondeu pelo IP Wi-Fi do PC, num pedido feito pelo próprio PC. O servidor de teste foi parado no fim.

**Fase 0 validada em 2 de novembro de 2026:** a app abre e funciona no iPhone através do Expo Go, e o endpoint `/health` respondeu no Safari do iPhone pela rede Wi-Fi local (`192.168.68.104:8000`). O utilizador confirmou ambos os testes. A app continua a usar dados simulados e ainda não chama o backend.

## Outros destinos

Executa estes comandos a partir de `mobile/`:

```powershell
npm run android
npm run web
```

`npm run ios` também está definido no projeto, mas o simulador iOS requer macOS e Xcode. Para testar num iPhone a partir do Windows, usa o Expo Go e o QR do servidor de desenvolvimento.

## Verificações do mobile

Executa a partir de `mobile/`:

```powershell
npm run lint
npx tsc --noEmit
npx expo install --check
npx expo-doctor
```

## Estrutura

```text
MechaniCall/
├── AGENTS.md                 # Arquitetura aprovada e plano de implementação
├── mobile/                   # App Expo
│   ├── src/app/               # Rotas, ecrãs e layouts do Expo Router
│   ├── src/components/        # Componentes de interface e navegação
│   ├── src/constants/         # Cores e constantes visuais
│   └── assets/                # Imagens, ícones e fundos
└── backend/
    ├── api/main.py            # FastAPI e GET /health
    ├── pyproject.toml         # Pacote Python e dependências
    └── .env.example           # Sem segredos; sem configuração obrigatória nesta fase
```

O nome apresentado pela interface é Call2Cart. A configuração Expo ainda usa `MechaniCall` como nome e identificador da aplicação.

## Próximo passo previsto

Depois de confirmar a Fase 0 no iPhone, o próximo passo é a Fase 1: validar a comunicação MCP com o Playwright MCP da Microsoft através do proxy próprio. Consulta o [AGENTS.md](AGENTS.md) para as fases, limites e decisões do projeto.

