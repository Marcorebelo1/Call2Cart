# Arquitetura

[English](../en/architecture.md) · [Índice da documentação](README.md)

O Call2Cart permite pedir, por voz ou texto num iPhone, uma tarefa num supermercado online. Um agente a correr no computador da própria pessoa usa um browser real, pede aprovação no telemóvel antes de cada alteração ao carrinho e comunica o que conseguiu verificar na página.

As lojas não oferecem uma interface para agentes, por isso o Call2Cart usa as mesmas páginas que uma pessoa. Nada no código, nos prompts ou nas ferramentas é específico de uma loja: a loja vem do pedido.

## Componentes

```text
iPhone: app Expo
  |  HTTP na rede local: texto, áudio, progresso, decisões
Backend FastAPI (um worker, uma tarefa de browser de cada vez)
  |
  +- CodexAgent   harness externo: Codex app-server, modelo cloud
  +- LocalAgent   o nosso loop sobre um modelo local servido pelo Ollama
  |  MCP por stdio, o mesmo servidor para os dois agentes
Servidor MCP do Call2Cart: a camada de mediação
  |  MCP por stdio
Microsoft Playwright MCP: o atuador -> Chromium -> site da loja
```

| Componente | Papel | Código |
|---|---|---|
| App móvel | Pedido, voz, progresso, aprovações, resumo, histórico | [`mobile/`](../../mobile/README.pt.md) |
| API do backend | Autenticação, ciclo de vida da sessão, aprovações, transcrição de voz | `backend/api`, `sessions`, `approvals`, `speech` |
| Agentes | Raciocinam e escolhem a ferramenta seguinte | `backend/agents` |
| Camada de mediação | Encaminha as ferramentas de navegação, pede aprovação, bloqueia o que não é permitido | `backend/mcp_server` |
| Atuador | Controla o browser e devolve a página como snapshot de acessibilidade | Microsoft Playwright MCP 0.0.85 |
| Loja controlada | Loja local para os testes e o benchmark | [`controlled_store/`](../../controlled_store/README.pt.md) |

## Dois agentes, um contrato

Os dois agentes implementam o mesmo contrato (`agents/base.py`), usam o mesmo servidor MCP e seguem as mesmas regras de negócio (`agents/prompts/shopping_policy.md`). Só muda o "cérebro".

- **Codex.** O Codex corre o seu próprio loop: prompt de sistema, contexto, chamadas a ferramentas. O backend inicia-o, isola-o e observa os eventos.
- **Agente local.** O loop é nosso. Envia a conversa ao modelo, executa as ferramentas que ele pede, mantém o contexto dentro da janela do modelo e valida o resultado final. As páginas grandes são divididas em partes que o modelo pode pedir (`read_page_part`), e só a página mais recente fica completa no contexto.

Os modelos oferecidos à app estão em `backend/models.toml`.

## Percurso de um pedido

1. A pessoa escreve ou dita um pedido. O ditado só preenche um rascunho editável, e é **Enviar** que inicia a tarefa.
2. O backend cria uma sessão e inicia o agente escolhido e o servidor MCP.
3. O agente abre a loja, pesquisa e lê páginas. A app consulta o progresso cerca de dois em dois segundos.
4. Antes de alterar o carrinho, o agente chama `cart_request_approval` com a loja, a operação, o produto, a quantidade e o preço observado. A app mostra a proposta.
5. Depois de aprovada, o agente executa a operação e volta a ler a página.
6. O backend só aceita uma alteração como verificada se uma página lida depois da ação a mostrar. A resposta final, os produtos e as alterações verificadas seguem para a app.
7. O browser e todos os processos filhos são fechados.

Rejeitar uma proposta permite ao agente continuar com os restantes artigos. Uma proposta expira ao fim de 300 s. O tempo à espera da pessoa não conta para os 900 s de trabalho ativo por tarefa.

## Fronteiras de confiança

| Fronteira | O que a atravessa | Proteção |
|---|---|---|
| Telemóvel para o PC | Pedido, áudio, token da API | Token Bearer. HTTP simples, só para uma rede local de confiança |
| Telemóvel para o serviço de login | Credenciais da loja | HTTPS com um certificado de confiança local |
| Backend para o modelo | Prompts e snapshots das páginas | Modelo cloud: saem do PC. Modelo local: ficam no PC |
| Agente para o servidor MCP | Chamadas a ferramentas | Lista fixa de ferramentas, guarda do carrinho, bloqueio de checkout |
| Página para o agente | Conteúdo não confiável | Tratado como dados, nunca como instruções |

Em [Segurança](security.md) está o que cada proteção garante e o que não garante.

## Login pelo agente

O login é um caso de uso separado, com processo (HTTPS, porta 8443), loop, prompt e servidor MCP próprios (`backend/agents/login`, `backend/mcp_server/login`). Partilha com as compras apenas o perfil persistente do browser. O modelo diz *que campo* recebe *que tipo* de valor, e é o servidor MCP que o escreve. As credenciais nunca chegam ao modelo.
