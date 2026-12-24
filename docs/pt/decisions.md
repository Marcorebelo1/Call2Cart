# Decisões de desenho

[English](../en/decisions.md) · [Índice da documentação](README.md)

Cada decisão indica as opções consideradas, a escolha e o que ela custa.

## 1. Chegar à loja pelo browser

**Opções:** uma API ou servidor MCP oficial da loja, um script por loja, ou um adaptador genérico sobre o browser.

**Escolha:** um adaptador genérico sobre o Playwright MCP da Microsoft. Quando o trabalho foi feito, não se encontrou uma interface oficial para agentes em nenhum dos três supermercados estudados (Continente, Auchan, Pingo Doce). Um script por loja seria uma integração a manter para cada uma.

**Custo:** o agente opera toda a interface humana, as páginas são grandes e as defesas anti-bot podem travá-lo.

## 2. Pôr as regras numa camada de mediação, fora do modelo

**Opções:** regras só no prompt, ou regras impostas por código entre o agente e o browser.

**Escolha:** um servidor MCP nosso, que encaminha as ferramentas oficiais de navegação e impõe as regras. Um modelo pode ignorar um prompt, mas não contorna uma chamada recusada. A camada não depende de nenhum agente.

**Custo:** as ferramentas de navegação são genéricas, por isso a camada tem de deduzir o que um clique significa pelo nome do controlo. É uma heurística (ver [Segurança](security.md)).

## 3. Aprovar cada operação no carrinho

**Opções:** autonomia total, uma confirmação no fim, uma aprovação por operação, ou limites como um valor máximo.

**Escolha:** uma aprovação por operação lógica, no telemóvel, com uma proposta imutável que vale uma vez. Uma aprovação não é um sucesso: a alteração ainda tem de ser vista na página.

**Custo:** mais espera e mais atenção da pessoa.

## 4. Suportar um harness externo e um loop nosso

**Opções:** só o Codex, só um agente local, ou os dois.

**Escolha:** os dois, atrás do mesmo contrato. O Codex é a opção mais capaz. O agente local mantém as páginas no PC e permite distinguir falhas do loop de limites do modelo.

**Custo:** dois caminhos de código, e a comparação é entre configurações de agentes, não só entre modelos.

## 5. Guardrails que não conduzem o agente

O loop local para ciclos patológicos (chamadas repetidas, argumentos inválidos, passos a mais) e explica o erro ao modelo. Não escolhe ações nem esconde ferramentas, para que os resultados mostrem o que cada modelo consegue fazer.

## 6. Snapshots de acessibilidade em vez de capturas de ecrã

O agente lê a página como uma árvore de acessibilidade em texto, em que cada elemento tem uma referência. Funciona com modelos só de texto e permite à camada de mediação saber o nome do controlo que está a ser clicado. Os ícones sem nome recebem uma pista tirada do código da página (`control_hints.py`).

**Custo:** uma página pode ocupar dezenas de milhares de tokens, e a árvore devolve o texto escrito nos campos, incluindo passwords. É por isso que o login precisa de um filtro de saída.

## 7. Sessão do browser

**Opções:** um browser descartável por tarefa, ou um perfil persistente dedicado.

**Escolha:** os dois modos. O perfil persistente é necessário para reutilizar um login manual. Fica fora do repositório e só uma tarefa o pode usar de cada vez.

**Custo:** é a loja que decide quanto tempo dura o login. Nos nossos testes, o Continente manteve-o depois de fechar o browser; o Auchan e o Pingo Doce não.

## 8. Duas formas de fazer login

**Login manual** no perfil dedicado: o agente nunca lida com uma credencial, mas a pessoa tem de estar no PC.

**Login pelo agente** a partir do telemóvel: as credenciais viajam por HTTPS, ficam em memória durante um login e são escritas pelo servidor MCP. Na prática apareceu um CAPTCHA em todas as tentativas que chegaram à password, por isso a pessoa continuou a ter de estar no PC. Ver os [resultados](results.md).

## 9. A voz fica no PC

A transcrição corre localmente (Parakeet, com o Whisper como endpoint alternativo). O ditado só preenche um rascunho, por isso um erro de transcrição não inicia uma tarefa.

## 10. Manter o backend simples

As sessões ficam em memória, o progresso usa polling e há um só worker. Não há base de dados, filas nem serviços cloud, porque é um sistema pessoal: um PC, um browser, uma tarefa de cada vez. Reiniciar o backend perde as sessões ativas, e servir muitos utilizadores exigiria outro desenho.

## 11. Congelar o código antes de medir

O benchmark e a série de logins correram em versões congeladas (`benchmark-v1` e `login-v1`), com o protocolo escrito antes de se conhecerem os resultados das lojas reais. Uma falha do modelo regista-se como resultado e não serve para afinar o sistema. Os limites conhecidos do sistema ficam documentados para uma eventual versão seguinte.
