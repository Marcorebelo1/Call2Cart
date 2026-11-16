> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Fase 3.3 — Mobile, Codex e aprovações

Implementado e testado no PC em **16 de novembro de 2026**, Windows/PowerShell. A app utiliza agora Codex por defeito. **O iPhone não estava disponível**, conforme indicado pelo utilizador; o teste físico fica pendente. O login e as mutações no Continente real também continuam pendentes. Não se avançou para a Fase 4.

**Atualização posterior:** o utilizador confirmou o funcionamento no mobile e pediu preencher as listas de produtos/carrinho. O incremento está em [Produtos e alterações confirmadas](../../backend/tests/SHOPPING_RESULTS.md): novas sessões têm resultados principais com links e alterações estruturadas no Resumo/Histórico. As referências abaixo a listas Codex vazias descrevem a implementação inicial da Fase 3.3.

## 1. Estado encontrado antes das alterações

- Expo SDK 58, React Native 0.88.1, React 19.3 e Expo Router. Home, Resumo, Histórico e Definições em `(tabs)`; `call.tsx` fora desse grupo, sem barra inferior durante a chamada.
- `agent-api.ts` criava `/agent/sessions`, do agente anterior, e consultava o progresso aproximadamente de dois em dois segundos, com timeout HTTP de 5 s e limite total de 7 minutos. Não conhecia os contratos Codex ou as aprovações.
- O contexto `agent-session.tsx` mantinha pedido, ligação, TTS e resultado em memória; tinha um IP e um token demonstrativo diretamente no código. Não guardava o ID ativo para recuperação.
- `use-voice-input.ts` já gravava com `expo-audio`, enviava ao Parakeet, apagava o temporário e devolvia o texto para revisão. Não enviava o pedido ao agente automaticamente. `use-agent-speech.ts` já usava `expo-speech`, com mute, leitura manual e escolha de saída.
- O histórico **já era real**, guardado em JSON por `expo-file-system` no iPhone e `localStorage` na web, sob `call2cart-history-v1`. Os exemplos fictícios do Histórico estavam identificados como demonstração. Não era necessário criar outro armazenamento.
- Resumo e detalhe já aceitavam a descrição final, mas os textos de listas vazias diziam que nada tinha sido adicionado. Isso seria incorreto no Codex, cujo backend atualmente deixa `products` e `cart` vazios.
- No backend, `api/codex.py`, `agents/codex.py` e `approvals/` já implementavam todos os endpoints e estados necessários. **Não foi necessária alteração ao backend de produção, ao raciocínio do agente ou ao MCP nesta fase.** As alterações anteriores no working tree foram preservadas.

## 2. Integração mínima implementada

```text
Voz → transcrição → rascunho revisto ─┐
Texto escrito ───────────────────────┴→ Enviar
    → serviço HTTP existente → sessão Codex no FastAPI
    → observação única em primeiro plano, por GET a cada ~2 s
    → painel da proposta → decisão humana para os mesmos IDs
    → Codex executa/verifica → resumo final → histórico JSON
```

O novo `CodexSession` é apenas o controlador de comunicação/estado da app. Não consulta um LLM, não escolhe produtos, não chama MCP e não executa compras. Reutiliza as funções HTTP de `agent-api.ts`. O Codex no PC conserva todas as decisões de navegação e execução.

O cliente confirma os contratos reais: `POST /agent/codex/sessions` recebe apenas `text`, até 2000 caracteres. GET devolve os estados `running`, `waiting_approval`, `cancelling`, `completed`, `error` e `cancelled`, operações com estado, resumo, proposta pendente e decisões anteriores. Os tipos TypeScript e as validações recusam estados/IDs/propostas inesperados. O texto final vem de `session.description`; não existe parser de produtos nem outra chamada ao modelo.

## 3. Ficheiros criados e modificados

| Ficheiro | Alteração |
| --- | --- |
| `src/services/agent-api.ts` | Tipos/validação Codex, criar/consultar/decidir/cancelar; transporte HTTP e timeout existentes reutilizados. O cliente antigo mantém-se. |
| `src/services/codex-session.ts` — novo | Um observador, suspensão/retoma, cancelamento, decisões, proteção contra respostas antigas e finalização única. |
| `src/services/approval-view.ts` — novo | Apresentação das operações e dos valores recebidos; cálculo do contador. |
| `src/hooks/agent-session.tsx` | Liga o controlador ao contexto existente, AppState, histórico, TTS, configuração e escolha do agente. Inicialização web compatível com hidratação. |
| `src/services/session-history.ts` | Mantém o formato/chave anteriores, acrescenta ficheiro de sessão ativa e grava apenas campos públicos. |
| `src/components/cart-approval.tsx` — novo | Painel na Chamada, dados exatos, prazo e botões de decisão/cancelamento. |
| `src/app/call.tsx` | Progresso real, painel prioritário, limite textual conforme agente e navegação automática para Resumo após estado terminal. |
| `src/app/(tabs)/settings.tsx` | Codex predefinido, agente antigo como opção de desenvolvimento, token vazio em memória, aviso de HTTP local. |
| `src/app/(tabs)/summary.tsx` | Retomar Chamada ativa; resultado mais recente e reprodução manual existentes reutilizados. |
| `src/components/session-details.tsx`, `src/app/(tabs)/history/index.tsx` | Listas estruturadas vazias passam a remeter para o resultado textual, sem negar alterações verificadas. |
| `src/components/agent-result.tsx` | Retira do fluxo visual o caminho técnico `agent.md`, que não corresponde aos diagnósticos Codex. |
| `src/hooks/use-voice-input.ts` | Apenas parametriza a mensagem de tamanho do rascunho: 2000 no Codex, 500 no agente anterior. Captação, preset, transcrição e limpeza preservados. |
| `package.json`, `package-lock.json`, `app.json` | Declara diretamente `expo-asset` 58.0.19, já instalado transitivamente e requerido por `expo-audio`; plugin acrescentado pelo Expo CLI. Sem atualização geral de versões. |
| `tests/codex-harness.cjs`, `tests/codex-session.test.cjs`, `tests/voice-codex.test.cjs` — novos | Contratos, estados, concorrência, persistência, painel e fluxo voz→revisão→Enviar→TTS com APIs nativas simuladas. |
| `backend/tests/mobile_web_fixture.py` — novo | Fixture de teste, só loopback: export web + API Codex real + loja fictícia. Proxy HTTP limitado às rotas de teste, sem alterar CORS no backend. |
| `README.md`, este relatório | Instruções e resultados. |

## 4. Chamada, texto e voz

O design, os controlos, as rotas e as tecnologias de áudio foram preservados. A transcrição apenas substitui o rascunho; **só Enviar cria a sessão**. O campo aceita 2000 caracteres no Codex e mantém 500 na opção antiga.

Durante a execução, a app mostra descrições e estados recebidos em `operations`. Não gera etapas fictícias nem confunde uma ferramenta em curso com concluída. Os IDs e métodos do protocolo não aparecem na interface.

Depois de um resultado terminal confirmado pelo backend, a Chamada navega automaticamente para o Resumo. O TTS existente recebe a descrição final de uma sessão concluída, respeitando mute e primeiro plano; erros e cancelamentos não são apresentados/lidos como sucesso. A leitura manual no Resumo mantém-se. A validação física de áudio continua necessária.

## 5. Aprovações

O painel aparece na própria Chamada, antes do editor do pedido, sem outra aba. Mostra loja, operação, produto e semântica da quantidade. Embalagem, preço total, preço por unidade de medida e substituição só aparecem se recebidos. Não supõe moeda nem calcula quantidades de embalagens por conta própria.

- `add`: unidades a acrescentar; `set_quantity`: total final.
- `remove`: unidades a retirar, ou linha completa quando a quantidade está ausente.
- `clear`: esvaziar todo o carrinho, sem inventar produto/quantidade.
- Aprovar envia `{"approved":true}`; rejeitar envia `false`, mantendo a tarefa.

A decisão usa os IDs exatos da sessão e proposta. Existe bloqueio síncrono antes do POST para impedir duplo toque. A proposta antiga é substituída quando chega outra; GETs anteriores à decisão são ignorados. Durante cancelamento, as decisões ficam bloqueadas.

Aprovar apresenta “Operação autorizada. A aguardar execução e verificação.”, sem declarar produto adicionado. O resultado verificado só aparece na descrição final. Uma falha de rede ou 409 desencadeia consulta de estado, sem repetição automática do POST. Só uma consulta autoritativa que ainda mostre a proposta pendente permite outra tentativa manual.

O contador usa `expires_at`; ao atingir zero, os botões deixam de aceitar a decisão e a app consulta o PC. O controlador também verifica o prazo no momento do toque. O backend continua a decidir a validade: uma proposta que desapareça/expire no servidor deixa de ser utilizável mesmo com tempo local restante. O relógio do dispositivo deve estar correto; não existe sincronização de relógios nesta fase.

## 6. Sessões, rede, cancelamento e segundo plano

O polling usa um timeout sucessivo após cada GET, com um pedido de consulta de cada vez. O observador pertence ao provider da app; navegar entre ecrãs não cria intervalos adicionais. Ao desmontar esse provider, os timers e pedidos locais são interrompidos. **Não se cancela a tarefa do PC por simplesmente suspender ou desmontar a interface.**

`AppState` interrompe a consulta em segundo plano e retoma-a no primeiro plano. Não há tarefas iOS de background, push, WebSocket ou SSE. Reabrir a app pode ser necessário para responder dentro dos cinco minutos.

Falhas temporárias de rede/timeout mantêm a sessão ativa e mostram reconexão, sem reenviar o pedido nem arquivar uma falsa falha Codex. Um token inválido pode ser corrigido em Definições durante a sessão. Uma sessão 404 é apresentada como indisponível, com **resultado desconhecido**; não se inventa um resumo final do backend. Um estado inesperado mantém o contexto e permite consultar/cancelar novamente.

Cancelar guarda a intenção, bloqueia aprovações, envia o POST e continua a consultar. Só `cancelled`, `completed` ou `error` confirmados terminam o acompanhamento. É possível voltar a pedir cancelamento se a comunicação falhar. Se o utilizador cancelar durante a criação, o cliente aguarda o ID e pede cancelamento dessa sessão. Se a resposta de criação se perder antes de existir um ID conhecido, o cliente explica a incerteza e não repete automaticamente o POST; não pode garantir cancelamento de uma sessão que não conseguiu identificar.

## 7. Resumo, histórico e credenciais

O JSON `call2cart-history-v1` mantém-se compatível. Cada resultado substitui a entrada do mesmo ID em vez de duplicá-la. Guardam-se data, pedido, descrição final, estado e atividades públicas. Campos adicionais de transporte, tokens e snapshots não são serializados. Se a leitura do histórico falhar, o ficheiro existente é preservado; não é sobrescrito silenciosamente.

O novo `call2cart-active-codex-v1.json` guarda apenas ID, endereço, pedido e eventual intenção de cancelamento. Depois de reiniciar, o utilizador reintroduz o token e a app retoma por **GET**, sem criar nova sessão. O marcador é retirado após guardar o resultado. Se a gravação do histórico falhar, o resultado permanece em memória e o ID pode permitir nova recuperação posterior.

O token deixou de estar no código e fica **só em memória**, num campo protegido da UI. Não se introduziu persistência insegura nem dependência SecureStore desnecessária. Endereço e seleção do agente continuam em memória fora do contexto de uma sessão ativa. O agente antigo foi preservado e está identificado como desenvolvimento, sem o novo painel de aprovações; o fluxo normal utiliza Codex.

## 8. Testes automatizados

| Verificação | Resultado nesta execução |
| --- | --- |
| `node --test tests/*.test.cjs` | **39 passaram**: 20 existentes e 19 novos. |
| TypeScript `npx tsc --noEmit` | Passou. |
| `npm run lint` | Passou, incluindo regras do React Compiler. |
| Exportação Expo iOS/Hermes e web | Passou; bundle iOS `.hbc` gerado, sem publicar. |
| Backend, módulos separados | **85 passaram**, nos nove módulos existentes, sem alterar testes antigos. |
| Expo Doctor | **19/20** verificações; permanece a recomendação de alinhar versões SDK, descrita abaixo. |
| `git diff --check` | Passou; apenas avisos locais de normalização LF/CRLF. |

Os novos testes verificam contratos exatos, 2000 caracteres, autenticação/erros sem detalhe interno, rejeição com continuação, duplo toque, prazo local e atualização do estado, 409, rede e timeout, GET antigo após decisão, cancelamento durante criação/aprovação, ausência de consultas sobrepostas, suspensão/retoma, recuperação do ID, 404 sem resultado inventado, preservação/serialização do JSON e dados opcionais do painel.

O teste de voz executa os hooks reais com APIs nativas simuladas: gravação → transcrição → revisão **sem iniciar agente** → Enviar explícito → resultado Codex → `expo-speech` em `pt-PT`. Isto não mede reconhecimento de fala humana nem saída áudio num iPhone.

**Limitação da regressão conjunta:** duas tentativas de descoberta monolítica falharam num teste antigo, `test_cancel_waits_for_cleanup_and_keeps_activity`, com `WinError 10053`; uma teve também um ficheiro de log temporário bloqueado (`WinError 32`). Uma execução com imports de pacote ficou bloqueada e foi interrompida. O teste isolado e o módulo `test_agent_api` passaram; todos os 85 testes passaram depois em processos por módulo. A causa dessa instabilidade conjunta não foi demonstrada, e não se apresenta a descoberta monolítica como aprovada. Logs preservados em `backend/tests/artifacts/mobile-integration-regression*.log` e `mobile-regression-by-module/`. Nenhum teste foi omitido ou alterado para esconder a falha.

## 9. Testes reais controlados no PC

Utilizou-se o export web da própria app, Chromium com viewport **390×844**, FastAPI real, Codex app-server real, proxy MCP e Playwright Microsoft, e a loja local da Fase 3.2. O proxy da fixture serve web e API na mesma origem apenas para este teste; não se instalou CORS nem outro serviço de produção.

1. Definições: Codex predefinido, endereço local e token público **da fixture**, sem credenciais de lojas.
2. Pedido textual para A, B e C: aprovar A, rejeitar B, aprovar C. A tarefa continuou após a rejeição.
3. Recarregou-se a interface com C pendente: o token desapareceu, o ID/endereço/pedido foram recuperados; após reintroduzir o token, a mesma proposta reapareceu e a tarefa prosseguiu.
4. A interface navegou para Resumo e mostrou a descrição real, distinguindo A/C adicionados e B rejeitado. Histórico e detalhe abriram a mesma sessão sem duplicação.
5. Uma segunda tarefa pediu B. Cancelou-se pelo painel de aprovação; a app aguardou a confirmação, foi ao Resumo e mostrou **Cancelada**.
6. O servidor da loja confirmou independentemente `{ "A": 1, "C": 1 }` e **apenas duas mutações**, ambas adições aprovadas. B nunca foi adicionado. A última sessão persistiu como cancelada após nova recarga.
7. Os diagnósticos das duas tarefas confirmaram browser fechado, thread descarregada e recursos fechados. Browser de teste e servidores temporários foram encerrados.

Sessões: `24ffb72d318f4b27a275dc15efc8686a` (`completed`) e `723a08d1cfed41d498a83b4564774be2` (`cancelled`). Evidência local ignorada pelo Git: `backend/tests/artifacts/MOBILE_CODEX_UI.json`, diagnósticos `codex-<id>/diagnostic.json` e `mobile-web-approval.png`.

A recarga inicial revelou uma divergência de hidratação web causada pelo estado local ausente no HTML estático. O provider passou a montar os ecrãs dependentes de armazenamento após hidratação, com o snapshot servidor/cliente do React. O export foi repetido; recargas posteriores de Definições e Resumo não apresentaram esse erro. O comportamento nativo mantém inicialização direta.

**Pendentes:** iPhone real, microfone/áudio físicos nesta versão, suspensão/retoma real do iOS, ligação LAN física e Continente autenticado. Não foram executadas mutações em lojas reais, login automático, checkout ou pagamentos.

## 10. Executar no iPhone e no PC

No PC, em `backend/`, com o ambiente e a autenticação Codex preparados nas fases anteriores:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
$env:CALL2CART_CODEX_BROWSER_MODE = 'persistent'
.\start.cmd
```

O `.env` local deve ter `CALL2CART_API_TOKEN`; não versionar o seu valor. Opcionalmente, `CALL2CART_PLAYWRIGHT_CLI` aponta ao `cli.js` Microsoft já instalado. O launcher usa a pasta e ambiente Python corretos; da raiz do projeto usa-se `.\backend\start.cmd`. Se o Call2Cart já estiver ativo na porta 8000, o comando não abre uma segunda instância nem altera a configuração da que está ativa. Não é necessário iniciar um MCP separadamente. Um worker e uma instância de backend por perfil.

Noutro terminal, em `mobile/`:

```powershell
npm ci
npm start -- --clear
```

Abre Expo Go compatível com SDK 58 no iPhone, na mesma rede local do PC. Em Definições seleciona **Codex**, introduz `http://IP-LAN-DO-PC:8000` e o token do backend. `localhost`/`127.0.0.1` no iPhone referem-se ao próprio telefone, não ao PC. Confirma a firewall do Windows para a rede privada se necessário.

**HTTP não cifra o Bearer.** Usar exclusivamente rede local confiável, sem exposição à Internet ou proxy público. O mobile utiliza apenas as rotas públicas da sessão; nunca precisa de conhecer o endpoint interno MCP ou o seu segredo.

Para testar sem contas reais, num terceiro terminal em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m tests.cart_approval_smoke --serve-only
```

Mantém essa janela aberta e copia o URL impresso para o pedido: “Abre URL-DA-LOJA. Adiciona uma unidade de Leite Demo A, uma de Arroz Demo B e uma de Massa Demo C, com aprovações separadas.” **Esse URL loopback destina-se ao browser do agente no PC**; a app continua a contactar o IP LAN do backend.

Roteiro físico pendente:

1. Enviar o pedido textual, observar progresso e barra inferior oculta na Chamada.
2. Aprovar A, rejeitar B, aprovar C; confirmar resultado textual, Resumo automático e Histórico/detalhe.
3. Gravar, parar/transcrever, rever/corrigir e confirmar que nada começa antes de Enviar; ouvir a resposta com mute/altifalante conforme disponível.
4. Cancelar em navegação e durante uma aprovação; aguardar o estado final do PC.
5. Ir para segundo plano e voltar: proposta ainda válida deve reaparecer; após expiração, não deve aceitar decisão.
6. Recarregar a app com sessão ativa, reintroduzir token em Definições e retomar a consulta sem novo pedido. Reabrir depois de terminar deve preservar resumo/histórico.
7. Interromper o Wi-Fi temporariamente e recuperar, sem concluir falsamente que o Codex falhou; testar token inválido e backend reiniciado.

Não usar o Continente real nesse roteiro sem login manual validado e autorização explícita para a mutação.

## 11. Comandos de verificação

```powershell
# mobile/
node --test tests/*.test.cjs
npx tsc --noEmit
npm run lint
npx expo export --platform ios --platform web --output-dir .expo/codex-integration-export
npx expo-doctor

# backend/ — todos os módulos, em processos separados
$failedModules = @()
Get-ChildItem tests -Filter 'test_*.py' | Sort-Object Name | ForEach-Object {
  $testModule = 'tests.' + $_.BaseName
  .\.venv\Scripts\python.exe -m unittest $testModule -q
  if ($LASTEXITCODE -ne 0) { $failedModules += $testModule }
}
if ($failedModules.Count) { throw "Módulos com falhas: $failedModules" }
```

Para reproduzir a validação visual web no PC, após exportar, em `backend/`:

```powershell
.\.venv\Scripts\python.exe -m tests.mobile_web_fixture --playwright-cli $env:CALL2CART_PLAYWRIGHT_CLI
```

Abre o URL `ui` impresso, configura esse mesmo endereço e o token público `local-fixture-only`, e usa o URL `shop` impresso apenas para os pedidos de teste. Essa configuração não é para produção nem para a rede LAN. Encerra com `POST <ui>/__test/stop`; Ctrl+C é alternativa. Não executar suites de browser concorrentes no mesmo perfil.

## 12. Problemas conhecidos e limites

- Expo Doctor passou 19/20: faltam alinhar versões de pacotes SDK 58 já presentes. A declaração direta de `expo-asset` corrigiu a verificação de peers; não se atualizaram `expo`, áudio, speech, router ou safe-area nesta integração. Consultar o resultado completo em `mobile/.expo/codex-expo-doctor.log`. Um export aprovado não substitui o teste no dispositivo.
- A instabilidade da suite Python conjunta descrita acima permanece por diagnosticar. A execução por módulos passou integralmente.
- Sem token após reinício não há polling até o utilizador o reintroduzir. A app não recupera uma sessão que o backend já esqueceu após reiniciar.
- Os ficheiros de histórico/pedido são locais em JSON, sem cifragem adicional nesta fase. Não guardar neles credenciais ou pedidos com informação sensível.
- A aprovação autoriza uma proposta; não é uma prova de execução. Mantém-se a limitação pragmática da Fase 3.2: ferramentas genéricas de clique podem tecnicamente mutar sem aprovação, apesar das instruções do agente. A integração móvel não acrescenta uma barreira absoluta.
- Não há notificações de background, transações, rollback automático, repetição automática de pedidos de criação/decisão ou garantia de continuidade após falha do PC.
- A opção antiga mantém os limites e o fluxo anteriores; a recuperação persistente e o novo painel pertencem ao Codex.

## 13. Próxima fase recomendada

Na Fase 4, começar pelo roteiro físico no iPhone, alinhar as dependências Expo num incremento separado e diagnosticar a instabilidade da suite Python conjunta. Depois rever/retirar o caminho antigo apenas quando o Codex estiver validado no dispositivo, rever o histórico e preparar a demo/documentação final. A validação autenticada do Continente exige intervenção humana e autorização próprias. Nenhuma destas tarefas foi iniciada automaticamente.

Referências confirmadas: [FileSystem SDK 58](https://docs.expo.dev/versions/v58.0.0/sdk/filesystem/), [Speech SDK 58](https://docs.expo.dev/versions/v58.0.0/sdk/speech/), [AppState React Native](https://reactnative.dev/docs/appstate) e [hidratação/snapshot servidor React](https://react.dev/reference/react/useSyncExternalStore#adding-support-for-server-rendering).
