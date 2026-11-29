> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Fase 3.2 — Carrinho e aprovações por HTTP

Implementação de 16 de novembro de 2026, Windows/PowerShell. Esta fase acrescenta autorização humana às sessões experimentais Codex, sem alterar o agente Ollama nem o mobile. O login real no Continente continua pendente, por opção do utilizador. Nenhuma alteração a um carrinho real foi autorizada ou executada nesta validação.

## Arquitetura

```text
Cliente HTTP com Bearer do utilizador
    ↕ criar / consultar / decidir / cancelar
FastAPI — sessão + proposta imutável + Future assíncrono em memória
    ↑ POST interno loopback, segredo temporário por execução
Call2Cart MCP — cart_request_approval (aguarda decisão)
    ↕ stdio
Codex app-server — escolhe, pede autorização, executa e verifica
    ↕ ferramentas genéricas do proxy Call2Cart
Playwright MCP Microsoft → Chromium local
```

O MCP e o FastAPI são processos distintos. Não partilham objetos Python. `approvals/` define apenas o contrato e a coordenação no backend; `mcp_server/cart_approval.py` conhece HTTP e o contrato, sem importar o adaptador Codex. Não existe outro agente nem ferramenta própria de execução de carrinho.

O proxy experimental combina `create_proxy(connected_client)` com `mount(approval_server())`, sem namespace. A descoberta real inclui `cart_request_approval` e as 12 ferramentas existentes de navegação, preservando `browser_navigate`, `browser_snapshot`, etc. Continuam excluídas as ferramentas de execução arbitrária de código. O proxy legado mantém o seu arranque anterior.

Referências verificadas na versão instalada: [composição FastMCP](https://gofastmcp.com/docs/servers/composition), [configuração Codex](https://developers.openai.com/codex/config-reference/) e [cliente HTTP assíncrono HTTPX](https://www.python-httpx.org/async/). Ambiente: FastMCP 4.1.5, MCP Python 2.3.0, Playwright MCP 0.0.85, Codex CLI 0.169.0-alpha.11.1 e Python 3.11.4. Acrescentou-se `httpx==0.28.1`, com `httpcore==1.0.9` transitivo, para manter a espera HTTP assíncrona e cancelável; não se atualizaram as restantes dependências.

## Comunicação e autenticação

Cada tarefa recebe um segredo aleatório próprio, diferente do `CALL2CART_API_TOKEN` usado pelo cliente. O adaptador passa apenas ao processo MCP, por configuração `env`, `CALL2CART_APPROVAL_URL` e `CALL2CART_APPROVAL_TOKEN`. Não são argumentos da ferramenta, instruções do modelo, eventos públicos ou campos de diagnóstico. Não é necessário definir estas duas variáveis manualmente.

O MCP faz `POST /_internal/cart/{session_id}/request` para `http://127.0.0.1:<porta-do-backend>`, com o segredo temporário no Bearer e a proposta no corpo. O endpoint exige origem loopback e o segredo dessa execução, não aparece no OpenAPI, não aceita o token público e recusa cabeçalhos de encaminhamento de proxies. A sessão vem da configuração criada pelo backend, nunca de um argumento escolhido pelo modelo. O endpoint interno só cria/aguarda propostas: não aprova nada. A decisão usa a API pública autenticada com o token do cliente.

Executar uma única instância/worker, diretamente, com escuta IPv4 que inclua `127.0.0.1`. Não publicar o backend nem colocar esta rota atrás de um proxy público. A rota partilha o listener FastAPI existente, mas recusa clientes não loopback com 404, mesmo com o segredo; não se criou outro serviço ou listener MCP HTTP. Isto não isola processos com controlo administrativo do PC nem clientes que já conheçam o token do utilizador. Para este protótipo, todos os detentores desse token são clientes autorizados.

Sem configuração FastAPI, a descoberta MCP continua funcional. Chamar `cart_request_approval` devolve erro explícito de serviço não configurado; ausência, erro HTTP ou resposta inválida nunca equivalem a aprovação.

## Contrato da ferramenta

Única ferramenta própria: `cart_request_approval(proposal)`.

```json
{
  "proposal": {
    "shop": "Loja local de teste",
    "operation": "add",
    "product_name": "Leite Demo A",
    "quantity": 1,
    "package": "1 L",
    "total_price": "1.00",
    "unit_price": "1.00",
    "unit": "L",
    "currency": "EUR",
    "product_url": "http://127.0.0.1:12345/"
  }
}
```

| Campo | Significado |
| --- | --- |
| `shop` | Loja observada; obrigatório. |
| `operation` | `add`, `remove`, `set_quantity` ou `clear`. |
| `product_name` | Produto efetivamente escolhido; obrigatório exceto `clear`. |
| `quantity` | `add`: unidades a acrescentar; `set_quantity`: total final, incluindo zero; `remove`: unidades a retirar, ou omitida para retirar toda a linha. |
| `package`, `total_price`, `unit_price`, `unit`, `currency` | Dados observados opcionais; preços decimais, sem inventar valores em falta. `total_price` é o preço total da quantidade proposta. |
| `product_url`, `substitution` | URL público do produto e descrição da substituição, opcionais. Não incluir credenciais ou URLs de autenticação. |

`clear` refere-se ao carrinho inteiro, sem produto nem quantidade. Campos desconhecidos, incluindo `session_id`, são recusados. Existem limites de comprimento/valor e no máximo 64 propostas por tarefa. Estes validadores verificam a estrutura, não a veracidade da informação escolhida pelo modelo.

Resultado normal:

```json
{
  "approval_id": "identificador-gerado-pelo-backend",
  "decision": "approved",
  "proposal": {
    "shop": "Loja local de teste",
    "operation": "add",
    "product_name": "Leite Demo A",
    "quantity": 1
  }
}
```

Os campos opcionais também aparecem como `null` quando ausentes. A decisão pode ser `approved`, `rejected`, `expired` ou `cancelled`. Só `approved` permite executar exatamente a proposta devolvida, uma vez. Rejeição/expiração ignoram essa operação e permitem continuar os restantes artigos; cancelamento termina a tarefa. O identificador não serve como autorização de outra proposta.

O Codex recebe instruções para escolher alternativas comparáveis, respeitar restrições, considerar preço/quantidade e conjuntos, pedir uma aprovação por operação lógica e verificar o carrinho após executá-la. Vários cliques para a mesma quantidade não exigem várias aprovações. Antes de repetir uma mutação deve observar o estado; não há rollback automático. A resposta final deve distinguir alterações verificadas, rejeitadas e incertas.

## Endpoints e estados

Mantêm-se os campos e endpoints experimentais anteriores:

- `POST /agent/codex/sessions` — cria tarefa, 202; 409 se ocupada.
- `GET /agent/codex/sessions/{id}` — progresso e resultado.
- `POST /agent/codex/sessions/{id}/cancel` — cancela, incluindo durante a aprovação.
- **Novo:** `POST /agent/codex/sessions/{id}/approvals/{approval_id}/decision`, corpo `{"approved": true}` ou `{"approved": false}`.

Todos exigem `Authorization: Bearer <CALL2CART_API_TOKEN>`. O novo corpo exige booleano JSON, não a string `"true"`. Sem autenticação: 401; sessão desconhecida: 404; proposta inexistente, de outra sessão, já decidida, expirada ou cancelada: 409; corpo inválido: 422. A decisão apenas retira a espera; não significa que a alteração já foi executada ou verificada.

O GET acrescenta `pending_approval` e `approvals`, sem alterar `operations`, `session`, `run_id` ou `error_code`. A proposta tem `id`, `proposal`, `created_at`, `expires_at` UTC e `status`. Durante a espera, o estado da sessão é `waiting_approval`; após decidir, regressa a `running` enquanto ativa. Mantêm-se `cancelling`, `completed`, `error` e `cancelled`.

Há uma proposta pendente por sessão. O produto e a quantidade ficam imutáveis até à decisão. O prazo é controlado por relógio monotónico; timestamps UTC servem para apresentação. Cancelar resolve imediatamente o Future como `cancelled`, impede decisões tardias, interrompe o turno e limpa a árvore Codex/MCP/Playwright. O browser e o perfil continuam reservados à tarefa enquanto se espera.

## Tempos de espera

| Camada | Limite |
| --- | --- |
| Decisão humana no backend | **300 s**, sem novas chamadas ao modelo durante a espera da ferramenta. |
| HTTP MCP → FastAPI | 320 s; sem redirects nem configuração proxy herdada do ambiente. |
| Ferramenta de aprovação e envelope MCP do Codex | 330 s. |
| Navegação no proxy | **90 s**, configurável pelo `CALL2CART_CODEX_RPC_TIMEOUT` já existente. |
| RPC de controlo app-server | Mantém 90 s por defeito. |
| Execução da tarefa | Mantém 900 s de trabalho ativo; tempo humano pendente não consome esse orçamento. |

O Codex instalado só permite `tool_timeout_sec` por servidor, não por ferramenta. Por isso o envelope do servidor passa a pelo menos 330 s e o middleware do proxy conserva o limite anterior para cada chamada de navegação. Não se aumentaram indiscriminadamente as esperas de navegação. A ferramenta usa uma espera assíncrona no MCP e no FastAPI, sem polling ao LLM ou novo turno.

## Executar e decidir por HTTP

PowerShell, em `backend/`, com o Codex autenticado no ChatGPT como nas fases anteriores:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
$env:CALL2CART_CODEX_BROWSER_MODE = 'persistent'
# Usa CALL2CART_API_TOKEN do .env; não o coloques em ficheiros versionados.
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000 --workers 1 --env-file .env
```

Para uma decisão manual sem contas reais, inicia a loja de teste num segundo terminal e deixa-o aberto:

```powershell
.\.venv\Scripts\python.exe -m tests.cart_approval_smoke --serve-only
```

Num terceiro terminal, com o mesmo token do backend no ambiente, copia o URL impresso pela loja:

```powershell
$base = 'http://127.0.0.1:8000/agent/codex/sessions'
$headers = @{ Authorization = "Bearer $env:CALL2CART_API_TOKEN" }
$shopUrl = 'http://127.0.0.1:PORTA_IMPRESSA/'
$requestBody = @{ text = "Abre $shopUrl . Na loja local de teste, adiciona uma unidade de Leite Demo A, pedindo aprovação e verificando o carrinho." } | ConvertTo-Json
$job = Invoke-RestMethod -Method Post -Uri $base -Headers $headers -ContentType 'application/json' -Body $requestBody
$state = Invoke-RestMethod -Uri "$base/$($job.id)" -Headers $headers
$state.pending_approval | ConvertTo-Json -Depth 8

# Repete o GET até waiting_approval. Revê produto, quantidade, preço e prazo.
$decisionUrl = "$base/$($job.id)/approvals/$($state.pending_approval.id)/decision"
Invoke-RestMethod -Method Post -Uri $decisionUrl -Headers $headers -ContentType 'application/json' -Body '{"approved":true}'
# Para rejeitar, usa {"approved":false} em vez de aprovar. Nunca envies ambas.

# Continua a consultar até completed/error/cancelled:
Invoke-RestMethod -Uri "$base/$($job.id)" -Headers $headers
# Para cancelar:
Invoke-RestMethod -Method Post -Uri "$base/$($job.id)/cancel" -Headers $headers
```

Não iniciar uma alteração real no Continente com este exemplo. Primeiro é necessário o utilizador fazer login manual no perfil e autorizar expressamente esse teste. O comando de preparação continua documentado em [BROWSER_PERSISTENCE.md](BROWSER_PERSISTENCE.md).

## Testes e resultados

Comandos em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p 'test_*.py' -q

# Percurso do cli.js oficial já instalado; não instala outro browser:
.\.venv\Scripts\python.exe -u -m tests.cart_approval_smoke --playwright-cli $env:CALL2CART_PLAYWRIGHT_CLI
# --quick omite as esperas reais de 100/300 s e serve apenas para desenvolvimento.
```

Os testes unitários/API cobrem identidade e imutabilidade, rejeição seguida de nova proposta, relógio simulado em 300 s, duplicados, IDs inválidos/de outra sessão, autenticação, isolamento do segredo por execução, recusa de clientes remotos/proxies na rota interna, cancelamento e decisões tardias, orçamento ativo, timeouts diferenciados e diagnóstico nativo sem mensagens brutas. Cancelamento solicitado tem prioridade se o turno terminar no mesmo ciclo. Resultado da regressão: **85 testes passaram em 10,18 s**, incluindo os 68 anteriores e 17 novos. Os avisos de depreciação de WebSockets são anteriores a esta alteração. `compileall`, `pip check` e `git diff --check` também passaram.

Os resultados reais controlados são registados em `tests/artifacts/cart-approval-<UTC>/results.json` e nos diagnósticos de cada tarefa, ignorados pelo Git. A página local tem um carrinho mantido pelo seu próprio servidor HTTP. O teste verifica esse estado e o registo de mutações, independentemente do texto final do modelo. Os controlos são descobertos pelo Codex através das ferramentas genéricas; o backend não recebe seletores nem sequências de compras.

| Cenário real controlado | Resultado observado |
| --- | --- |
| MCP independente do Codex | 13 ferramentas descobertas, sem namespace; serviço de aprovação ausente recusado explicitamente. |
| Aprovar A, rejeitar B e continuar para C | Três propostas distintas; só A e C foram adicionados, uma unidade cada. Tarefa `completed`, com resposta a distinguir os artigos aprovados do rejeitado. |
| Espera superior a 90 s | Primeira aprovação decidida após **100,00 s**; chamada MCP durou **100,374 s**. Não houve mutação nem nova atividade de ferramentas durante a espera. O mesmo turno retomou com clique e leitura posterior do carrinho. |
| Alterar quantidade | Uma proposta `set_quantity`; Leite Demo A passou de 1 para 3, mantendo Massa Demo C em 1. |
| Remover artigo | Uma proposta `remove`; Massa Demo C desapareceu e Leite Demo A manteve 3. |
| Esvaziar | Uma proposta `clear`; servidor da loja confirmou `{}` e o Codex consultou o estado após o clique. |
| Expiração real | Nova tarefa aguardou **300,169 s** na chamada MCP; proposta `expired`, carrinho vazio, nenhuma mutação. Codex retomou e terminou `completed`. |
| Cancelar durante aprovação | Proposta `cancelled`, nenhuma mutação; cancelamento até estado terminal e limpeza em **547 ms**. Perfil preservado. |
| Nova tarefa após cancelamento | Outro app-server/MCP/Chromium reutilizou o mesmo diretório de perfil; consulta confirmou carrinho vazio e terminou `completed`. |

Evidência das operações e da espera de 100 s: `tests/artifacts/cart-approval-20261116T114302Z/results.json`. Evidência da expiração repetida e dos cenários restantes: `tests/artifacts/cart-approval-20261116T162847Z/results.json`. Os percursos são locais e ignorados pelo Git. Os diagnósticos registam as ferramentas, tempos, propostas/decisões e fecho de recursos; não gravam argumentos de navegação ou snapshots.

Todas estas tarefas persistentes concluídas/canceladas registaram `browser_close_ack=true`, `thread_unloaded=true` e `resources_closed=true`. Uma consulta de processos após a suite não encontrou os processos MCP ou o comando smoke dessas execuções. A medição de expiração até ao resultado final foi 303,781 s; os cerca de 3,6 s adicionais são retoma/resposta/limpeza, não uma extensão do prazo de decisão de 300 s.

**Falha observada e repetição:** a primeira execução de expiração terminou com erro nativo `execution` depois de cerca de 181,8 s à espera, antes do prazo. A proposta foi cancelada e não houve mutação; os recursos foram fechados. Essa execução ainda não guardava a categoria do erro nativo, pelo que a causa não está demonstrada. Acrescentou-se diagnóstico que conserva apenas categorias e sinais fixos, sem mensagem bruta. A reprodução mínima, sem alterar os limites, completou os 300 s e a retoma. Não se atribui falsamente uma causa nem se considera demonstrada fiabilidade absoluta do serviço Codex. Não foi aplicado um aumento global de timeout ou uma nova estratégia de polling para ocultar a falha.

Para repetir só os cenários restantes ou isolar a expiração, o smoke aceita `--case remaining`, `--case expiry` e `--case cancellation`. O primeiro inclui expiração, cancelamento e recuperação; `full` é a predefinição. O mecanismo de pausa de elicitações externas existe no esquema nativo instalado, mas não foi necessário ativá-lo para o teste completo de 300 s; a pausa do orçamento de trabalho do backend é independente e está testada.

## Ficheiros desta fase

| Ficheiro | Responsabilidade acrescentada |
| --- | --- |
| `approvals/__init__.py` | Contrato, proposta imutável, identidade, prazo, decisões e Future em memória. |
| `mcp_server/cart_approval.py` | Única ferramenta própria e cliente HTTP loopback assíncrono. |
| `mcp_server/poc.py` | Composição sem namespace e limites separados de navegação/aprovação. |
| `agents/codex.py` | Política de carrinho, configuração MCP por tarefa, envelope 330 s e categorias de erro sem mensagem bruta. |
| `api/codex.py`, `api/main.py` | Consulta/decisão/cancelamento, canal interno autenticado, pausa do orçamento e resolução no shutdown. |
| `tests/test_approvals.py`, `tests/cart_approval_smoke.py` | 17 testes novos e suite real/local com servidor de loja independente. |
| `pyproject.toml`, `.env.example`, `README.md` | Dependência HTTPX, explicação de configuração e ligação a este relatório. |

Não foram alterados os testes antigos para esconder incompatibilidades, nem o agente Ollama, a sua lógica de compras, ou os ecrãs React Native. As restantes alterações já presentes no working tree pertencem às fases anteriores e foram preservadas. Não foram feitos commits ou pushes.

## Persistência, limites e Fase 3.3

Sessões e coordenação são apenas em memória; o diagnóstico JSON conserva propostas e decisões estruturadas, métricas e estado final, sem segredo de coordenação, cookies, snapshots completos ou credenciais. O fecho normal interrompe tarefas pendentes; um reinício não recupera tarefas, decisões ou execuções. Os perfis continuam fora do repositório e a limpeza preserva o diretório persistente.

Uma aprovação registada **não prova** que o carrinho foi alterado. A verificação do website continua responsabilidade do Codex e é relatada na resposta final; não foi criado um classificador DOM, algoritmo de compras ou mecanismo de rollback.

As ferramentas genéricas de clique podem tecnicamente alterar o carrinho sem aprovação. A política do agente exige a ferramenta antes de cada operação, mas não representa uma barreira absoluta contra mutações não autorizadas. Checkout, pagamento e submissão de encomendas continuam proibidos nas instruções; não foi acrescentada uma camada extensa de classificação de todos os cliques. Conteúdo de páginas continua tratado como dados não confiáveis. A revisão automática do Codex não substitui a decisão humana.

Não foram validados login autenticado, adição, remoção, quantidades ou limpeza no Continente real. Mudanças de interface, CAPTCHAs, falhas de rede e comportamento do modelo podem impedir uma operação. Não há repetição automática de aprovações rejeitadas/expiradas nem garantia transacional entre decisão e clique.

Na **Fase 3.3**, ainda não implementada, o iPhone deverá usar as rotas experimentais, apresentar `waiting_approval` com a proposta exata e o prazo, enviar o booleano para os mesmos IDs de sessão/proposta, desativar decisões duplicadas e continuar a consultar até ao resultado verificado. Deve distinguir aprovação de execução, tratar 409/expiração/cancelamento, proteger o Bearer do cliente e permitir cancelar durante a espera. Não precisa de conhecer o endpoint interno nem o segredo MCP.
