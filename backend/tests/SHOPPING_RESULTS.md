> **Documento histórico.** Regista a implementação e os testes dessa fase. Módulos, opções e comandos podem ter sido substituídos; consultar o [README atual](../../README.md) e o [relatório de entrega](../../PHASE4_DELIVERY.md).

# Produtos e alterações de carrinho no Resumo e Histórico

Incremento solicitado após a validação mobile da Fase 3.3, em 16 de novembro de 2026.

## Comportamento acordado

- **Produtos encontrados:** até cinco resultados principais apresentados/escolhidos/comparados, com nome e link observado, mesmo se a sua adição for rejeitada.
- **Carrinho:** alterações confirmadas nessa sessão, incluindo adicionar, retirar unidades/linha, definir quantidade e esvaziar. Não representa o carrinho completo da loja.
- O Resumo e o detalhe do Histórico usam a mesma apresentação. Links abrem o website do produto através do componente `ExternalLink` já existente.
- Autorizar não equivale a executar. Rejeições, expirações e operações não verificadas não entram na lista de alterações confirmadas.

## Como os dados chegam à app

O protocolo gerado pela versão instalada do Codex confirma `TurnStartParams.outputSchema`: esquema JSON que restringe a mensagem final. O adaptador usa esse campo para obter `answer`, `products` e `cart_changes` **no mesmo turno**, sem outra chamada ao LLM, extração de produtos a partir de prosa ou nova ferramenta MCP.

O `answer` continua a alimentar `session.description` e o TTS. O backend preenche `session.products` e acrescenta `session.cart_changes`. Os campos e o caminho antigos mantêm-se compatíveis.

```json
{
  "products": [
    {"name": "Produto observado", "url": "https://loja.example/produto/a"}
  ],
  "cart_changes": [
    {
      "approval_id": "identificador-da-proposta",
      "operation": "add",
      "name": "Produto observado",
      "quantity": 2,
      "quantity_after": 3,
      "url": "https://loja.example/produto/a"
    }
  ]
}
```

No exemplo, foram acrescentadas duas unidades e o agente observou três no carrinho depois da operação. Em `set_quantity`, `quantity` é o total autorizado; em `remove`, pode ser omitida/nula para retirar a linha completa. `clear` não tem produto/link e a quantidade final é zero.

## Validação e limites

`agents/results.py` mantém apenas URLs públicas extraídas de resultados de navegação bem-sucedidos em memória, incluindo URLs relativas resolvidas pelo endereço observado da página. Não guarda snapshots. Os links apresentados têm de constar dessa observação; URLs inventadas, com credenciais ou parâmetros sensíveis são excluídas. Não se criou scraping ou classificador de páginas do Continente.

Uma alteração só entra quando o Codex a declara verificada, o `approval_id` corresponde a uma proposta aprovada e existe uma interação seguida de `browser_snapshot`/`browser_find` depois dessa autorização e antes da proposta seguinte. Produto, operação e quantidade autorizada vêm da proposta imutável, não de campos livres do resultado. IDs duplicados/rejeitados/expirados e quantidades finais incompatíveis não são aceites. A apresentação distingue adicionar, remover, alterar quantidade e esvaziar.

Estas verificações não são uma prova absoluta do DOM: o Codex continua responsável por interpretar o estado observado e associar corretamente produto/link/resultado. Mantém-se a limitação pragmática das ferramentas genéricas de navegação. Não se acrescentaram bloqueios rígidos de cliques ou ferramentas de compras próprias.

Se uma execução for interrompida antes de devolver o resultado estruturado, não se transformam autorizações anteriores em alterações confirmadas por inferência. Podem ter existido alterações parciais que não ficaram estruturadas; a ausência de registo não prova que nada foi executado. Uma resposta antiga apenas textual permanece utilizável sem inventar listas.

## Persistência e compatibilidade

O JSON de histórico mantém a chave `call2cart-history-v1`; `cart_changes` é opcional ao ler sessões antigas e tem valor predefinido vazio no backend. A gravação conserva nomes, links, operações e quantidades, retirando campos técnicos adicionais. O histórico existente não é apagado nem migrado destrutivamente.

As sessões antigas que só guardaram descrição não ganham links retroativamente: não há evidência suficiente para os reconstruir com segurança. **Os novos resultados são preenchidos em novas sessões.** O backend local foi atualizado quando não tinha sessões ativas; é necessário recarregar a app se o Expo não tiver aplicado as alterações automaticamente.

## Verificações realizadas

- **44 testes mobile passaram:** inclui links públicos/URLs inválidas, compatibilidade do histórico anterior, gravação e reabertura de alterações nos dois armazenamentos simulados, exclusão de segredos adicionais e apresentação de links e dos quatro tipos de operação no componente partilhado de Resumo/Histórico.
- **94 testes backend passaram em grupos/módulos:** 34 de resultados, resumos, API Codex e aprovações, mais 60 dos restantes módulos. Os testes antigos não foram alterados para esconder incompatibilidades. Continua documentada a instabilidade da descoberta Python monolítica identificada na Fase 3.3.
- TypeScript, lint e exportação Expo iOS/Hermes + web passaram.
- Teste real: FastAPI → Codex → proxy → Playwright, com loja fictícia e perfil temporário. Três produtos com URLs próprias; aprovados A/C, rejeitado B. O resultado devolveu três produtos e **só duas adições confirmadas**, com os links A/C. Depois confirmou quantidade de A para 3, remoção de C e esvaziamento, com operações e quantidades corretas no resumo. Cancelamento e nova consulta também passaram.
- Evidência real: `tests/artifacts/cart-approval-20261116T175211Z/results.json`. Logs da regressão: `shopping-results-unit.log` e `shopping-results-regression/`; export/testes mobile: `mobile/.expo/shopping-results-*.log`. Artefactos ignorados pelo Git.

Comando do teste real, em `backend/`, com o `cli.js` oficial já instalado:

```powershell
.\.venv\Scripts\python.exe -m tests.cart_approval_smoke --quick --structured-results --playwright-cli $env:CALL2CART_PLAYWRIGHT_CLI
```

`--quick` omite as esperas reais de 100/300 segundos, já validadas na Fase 3.2. As aprovações automáticas deste smoke pertencem apenas à loja fictícia controlada.

Não foram feitas mutações em lojas reais. A abertura dos novos links num iPhone físico deve ser confirmada pelo utilizador; as listas foram verificadas com testes do componente e bundles nativos, sem alegar um novo teste físico.

## Ficheiros principais

- Backend: `agents/results.py`, `agents/codex.py`, `api/codex.py`, `agent/session.py`.
- Mobile: `services/session-history.ts`, `components/session-details.tsx`, `app/(tabs)/history/index.tsx`.
- Testes: `test_shopping_results.py`, extensão da fixture/smoke existente e `mobile/tests/shopping-results.test.cjs`.

Não foi iniciada a Fase 4 nem alterada a arquitetura do agente.
