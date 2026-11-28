# Logs de execução e limpeza de artefactos

16 de novembro de 2026 · Windows/PowerShell · base inicial limpa, commit `4480084`.

## 1. Análise inicial

`Job.event()` já recebia chamadas MCP e reunia operações/métricas, mas só havia diagnóstico final em `tests/artifacts/codex-<id>/`. O middleware MCP escrevia `metrics.jsonl`. Não existia cronologia humana incremental e os dados de utilização estavam misturados com testes.

Confirmou-se Codex CLI **0.169.0-alpha.11.1**. O esquema local dessa versão declara em `mcpToolCall` os campos `arguments`, `id`, `server`, `tool`, `status`, `durationMs` opcional e `error` opcional. As chamadas reais também confirmaram argumentos/durações. A descoberta do Playwright MCP **0.0.85** confirmou `element`, `target`, `text`, `values` e `browser_find.text/regex`; não se inferiram argumentos a partir do DOM.

Inventário inicial: **1 678 ficheiros, 495 diretórios, 70 358 353 bytes (~67,1 MiB)**, sem symlinks/junctions. Tipos: 663 JSON, 97 JSONL, 409 logs, 416 snapshots YAML, 92 Markdown e um PNG. Não havia exports nem código-fonte nessa árvore. As referências dos consumidores foram auditadas antes da migração/remoção.

## 2. Arquitetura implementada

Um módulo, `backend/sessions/session_logger.py`, fornece filtragem centralizada, seleção de argumentos e escrita append com flush por evento. As entradas são pequenas e limitadas aos campos selecionados; não há varrimento de snapshots nem reescrita da cronologia a cada evento. Não há dependências, serviços, threads de logging ou handlers adicionais.

A API cria o log antes de devolver o ID da sessão. `Job.event()` regista início/conclusão das ferramentas, com deduplicação existente. O callback de aprovação regista transições uma vez. `run_job()` regista interrupções, verificações aceites do resultado estruturado e o estado final, depois da limpeza. `AppServer` acrescenta apenas notificações locais das suas etapas reais; não persistem mensagens JSON-RPC completas.

`diagnostic.json` mantém métricas técnicas selecionadas e inclui ID completo e início com offset. `playwright/metrics.jsonl` é auxiliar, sem argumentos/conteúdo de página. Outputs brutos upstream usam pastas temporárias em ambos os modos de browser e são limpos pelo ciclo de vida existente. O MCP independente continua funcional; sem `--output-dir`, as suas métricas são temporárias em vez de criarem artefactos na pasta de testes.

Uma falha de escrita emite um aviso fixo, sem caminho/erro privado, no stderr. O logger desativa a cronologia após falha; se não conseguir criar a pasta, o agente recebe um workspace temporário. Falhas das métricas MCP também não interrompem ferramentas. Os testes verificam decisões, estado terminal, libertação do lock e encerramento dos recursos nessas condições.

## 3. Estrutura final

```text
backend/logs/2026-11-16/HH-mm-ss_<8 caracteres do ID>/
  session.log
  diagnostic.json
  playwright/metrics.jsonl

backend/tests/artifacts/cart-approval-20261116T224838Z/
  results.json
  sessions/2026-11-16/22-48-42_c5ab7e24/
    session.log
    diagnostic.json
    playwright/metrics.jsonl
```

O primeiro caminho é de utilização normal; o segundo é evidência da loja fictícia. A hora é local e cada linha contém o offset. Colisões do prefixo no mesmo segundo usam o ID completo no nome. A instância local já aberta também conserva a consola em `backend/logs/server.stdout.log` e `server.stderr.log`; o comando habitual `start.cmd` continua a usar o terminal.

## 4. Exemplo real sanitizado

Excerto de uma única execução da **loja fictícia local**, omitindo eventos intermédios. `OK` diz respeito à ferramenta; a aprovação não é apresentada como alteração executada. `VERIFIED` só aparece quando o resultado estruturado passa a validação existente.

```text
[2026-11-16 22:48:42+00:00] [INFO] Sessão iniciada
    Sessão: c5ab7e247379423fbc75bb3b7a3c1517
[2026-11-16 22:48:55+00:00] [TOOL] browser_navigate
    Chamada: exec-9c3cae19-6fff-4d4c-bc21-4a561f7642ed
    URL: http://127.0.0.1:54393/
[2026-11-16 22:48:59+00:00] [OK] browser_navigate
    Chamada: exec-9c3cae19-6fff-4d4c-bc21-4a561f7642ed
    Duração_ms: 589
    Estado: sucesso da chamada
[2026-11-16 22:49:03+00:00] [APPROVAL] Pedido de autorização
    Aprovação: 79fcbeb1baca44dc87c994248b0e838e
    Loja: Loja local Call2Cart
    Operação: add
    Produto: Leite Demo A
    Quantidade: 1
    Preço total: 1
    Preço unitário: 1
    Moeda: EUR
[2026-11-16 22:49:04+00:00] [APPROVED] Operação autorizada; execução ainda por verificar
    Aprovação: 79fcbeb1baca44dc87c994248b0e838e
    Espera_ms: 1101
[2026-11-16 22:49:32+00:00] [VERIFIED] Verificação aceite no resultado estruturado
    Operação: add
    Produto: Leite Demo A
    Quantidade_final: 1
    Aprovação: 79fcbeb1baca44dc87c994248b0e838e
[2026-11-16 22:49:32+00:00] [RESULT] Aprovados e adicionados, com verificação no carrinho: 1 unidade de Leite Demo A e 1 unidade de Massa Demo C. A adição de 1 unidade de Arroz Demo B foi rejeitada e não foi executada.
    Estado: completed
    Categoria: sem erro
    Duração_ms: 50390
    Chamadas_MCP: 9
```

## 5. Alterações ao código

- Criados `sessions/session_logger.py` e `tests/test_session_logging.py`.
- `api/codex.py`: raiz `logs/`, cronologia do Job, aprovação/cancelamento, resultado/diagnóstico e fallback de workspace. O ID público e os modelos HTTP mantêm-se.
- `agents/codex.py`: notificações locais de ciclo de vida e encaminhamento dos outputs brutos para temporário também no modo isolado. Sem alteração de prompt, modelo, catálogo, protocolo ou seleção de ferramentas.
- `mcp_server/server.py`: métricas tolerantes a falhas de escrita e saídas upstream temporárias; STDIO permanece reservado ao protocolo.
- Testes Codex, aprovações, resultados e API: root de logs temporário; verificações adicionais da cronologia. Smokes de carrinho/perfil/HTTP e fixture web: logs dentro dos respetivos artefactos e lookup do diagnóstico pela sessão, sem assumir o antigo `codex-<id>`.
- `.gitignore`: exclui `backend/logs/`. README: apenas uma secção curta de utilização/privacidade. Sem alteração ao mobile, `.env`, dependências ou relatórios anteriores.

## 6. Privacidade e nível de detalhe

Um único nível seguro, sem configuração INFO/DEBUG adicional. O pedido completo, até ao limite HTTP existente, é filtrado e escrito uma vez. Não se altera o texto enviado ao agente.

A allowlist conserva URL público, descrição de elemento e referências simples. Texto de `browser_type` só é registado quando a descrição identifica pesquisa e não um campo sensível; caso contrário é omitido. Selectors arbitrários são omitidos. Opções de dropdown só são registadas para descrições de ordenação/quantidade/tamanho/cor. `browser_find` conserva o termo filtrado. Propostas registam loja, operação, produto, quantidade e preços quando existentes.

A filtragem mascara valores conhecidos do ambiente/segredo interno e padrões de Bearer, passwords, chaves, cookies/cabeçalhos, email e sequências semelhantes a cartões. URLs perdem userinfo, fragmentos e parâmetros fora da pequena allowlist pública; destinos de autenticação são ocultados. Controlos de linha são escapados para impedir eventos forjados. Erros de ferramenta guardam apenas sinal técnico reconhecido, estado e duração, sem a mensagem bruta.

Não são persistidos reasoning/chain-of-thought, deltas privados, JSON-RPC completo, snapshots/HTML/DOM, outputs arbitrários, áudio, cookies/localStorage ou stderr nativo. **A filtragem é heurística**, não prova a semântica de um campo/elemento nem cobre qualquer segredo arbitrário; também pode ocultar dados públicos. Os pedidos e descrições continuam privados. Rever os logs antes de os partilhar. Os Markdown antigos preservados pertencem a implementações anteriores e não recebem retroativamente esta filtragem.

## 7. Testes

- Baseline: **61/61**, descoberta normal, 10,111 s.
- Regressão final: **69/69**, descoberta normal, 10,982 s. Oito novos testes cobrem pastas/data/colisões, escrita incremental antes do fim, argumentos/deduplicação, privacidade, cinco estados de aprovação, erro/cancelamento, escrita/mkdir indisponíveis, isolamento STDIO e ausência de conclusão inventada. Os testes nativos existentes verificam também o log após crash, erro de protocolo, timeout e interrupção.
- Testes específicos finais: **8/8**, incluindo um erro com sinal `timeout` sem persistir a mensagem privada.
- Comandos: `.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -q` e `-m unittest tests.test_session_logging -q`.
- Integração real: `python -m tests.cart_approval_smoke --playwright-cli CLI-OFICIAL --quick --structured-results`, **passou**. Aprovou A, rejeitou B, continuou para C; alterou A para 3, removeu C, esvaziou, cancelou na aprovação e recuperou. Estado/mutações foram verificados pelo servidor independente da loja. As seis cronologias foram verificadas contra eventos/decisões/contagem de chamadas e não contêm snapshots/HTML.
- MCP externo: descoberta de 13 ferramentas, navegação/snapshot e recusa de aprovação sem serviço mantidos pelo smoke. Sem contas nem carrinhos reais e sem modo headed.
- Não houve chamadas adicionais ao LLM para logging. Comparação AST confirmou `POLICY` e `ISOLATION_CONFIG` inalterados. Os sete caminhos OpenAPI foram confirmados; nenhum ficheiro mobile mudou, pelo que não se reconstruiu a app.
- `git diff --check`: passou. Mantêm-se avisos transitivos de depreciação WebSockets/Uvicorn; sem falhas de teste. Não se repetiu a espera humana de cinco minutos porque o mecanismo de aprovação não mudou.

Evidência nova, ignorada pelo Git: `logging-regression.log`, `logging-integration.log`, `logging-cleanup-audit.json`, `logging-cleanup-result.json` e `cart-approval-20261116T224838Z/results.json`, em `backend/tests/artifacts/`. Os testes recriaram os seus diretórios depois da limpeza. Nenhuma sessão de teste foi criada na raiz de logs de utilização real.

## 8. Limpeza

O inventário final antes de apagar tinha 1 679 ficheiros: inclui um pequeno ficheiro auxiliar criado pela descoberta MCP desta tarefa. A limpeza removeu **1 585 ficheiros e 402 diretórios vazios**, libertando **70 143 089 bytes (~66,9 MiB)**.

Preservados: **92 Markdown**, por proibição explícita de apagar relatórios; e os dois diretórios `codex-poc-42ac4d11` e `codex-poc-09160178`, ainda referenciados por processos Playwright. Não foram identificados ficheiros de natureza desconhecida. Estes diretórios ativos não foram forçados nem os seus processos interrompidos.

Antes da remoção verificaram-se raiz absoluta autorizada, reparse points, ficheiros versionados, consumidores e processos. Cada ficheiro selecionado foi verificado novamente e aberto em modo exclusivo para detetar uso; nenhuma remoção de ficheiro foi saltada por erro. Só se removeram diretórios vazios. A instância backend foi reiniciada, sem tarefas de browser, para libertar a antiga consola na pasta de artefactos.

Não foram tocados fonte/testes, documentação, `.env`, ambientes virtuais, modelos, perfis, histórico do mobile ou os novos logs. A limpeza foi única e limitada a `backend/tests/artifacts/`; não existe rotina automática de retenção. Artefactos novos desta validação permanecem nessa pasta.

## 9. Compatibilidade

Sessões, IDs, JSON HTTP, autenticação, estados, aprovações e respetivos tempos mantêm-se. O root de produção mudou para `backend/logs/`; scripts internos de teste foram atualizados. Os diagnósticos mantêm contagens/tempos/tokens/categorias/limpeza e metadados selecionados; payloads arbitrários e dados privados não são compatibilidade de logging a preservar.

O MCP continua independente do Codex e funciona por stdio. A ausência de serviço de aprovação continua a recusar alterações. Logging não concede permissões, não aprova decisões e não declara uma mutação verificada por um clique. O backend local ficou com a implementação atualizada; nenhum commit ou push foi realizado.

## 10. Utilização

Em `backend/`, localizar a execução por dia/hora/prefixo do ID. Abrir `session.log` no editor ou usar `Get-Content -LiteralPath 'CAMINHO\session.log' -Tail 30 -Wait`. O log existe desde o início; `diagnostic.json` surge após finalização/limpeza. Um processo morto abruptamente pode deixar só a cronologia parcial, sem conclusão.

Logs permanecem até remoção manual. Depois de confirmar que a sessão terminou, apagar apenas a subpasta selecionada com `Remove-Item -LiteralPath 'CAMINHO-DA-SESSÃO' -Recurse`. Não há rotação, compressão, dashboard ou serviço de manutenção. Ver também a secção curta [Logs de execução](README.md#logs-de-execução).
