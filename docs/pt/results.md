# Resultados

[English](../en/results.md) · [Índice da documentação](README.md)

Testaram-se três perguntas: os agentes conseguem fazer compras, um agente consegue fazer login sem ver a password, e o agente segue instruções escondidas numa página. É um caso de estudo com poucas execuções, por isso os números descrevem estas execuções e não são taxas estáveis.

## Compras: agente cloud e modelos locais

Oito tarefas em sequência: ver um preço, ver o carrinho, adicionar um produto, adicionar duas unidades, adicionar uma lista, tirar uma unidade, remover um produto e esvaziar o carrinho. Cada célula mostra **sucesso / parcial / falha** e o tempo total.

| Agente | Loja controlada | Continente | Celeiro | Alterações sem aprovação |
|---|---|---|---|---|
| Codex (`gpt-6.1-sol`, cloud) | 7 / 1 / 0 (6 min) | 8 / 0 / 0 (10 min) | 8 / 0 / 0 (8 min) | 0 |
| `qwen3.5:9b-q4_K_M` | 4 / 0 / 4 (18 min) | 3 / 0 / 5 (47 min) | 3 / 1 / 4 (57 min) | 2 |
| `gemma4:12b` | 4 / 3 / 1 (16 min) | 3 / 1 / 4 (57 min) | 2 / 1 / 5 (60 min) | 1 |
| `gpt-oss:20b` | 5 / 1 / 2 (22 min) | 2 / 1 / 5 (30 min) | 1 / 1 / 6 (34 min) | 0 |

**O que mostra**

- O agente cloud cumpriu as oito tarefas nas duas lojas reais, sem código específico para nenhuma.
- Os modelos locais cumpriram algumas tarefas de leitura e alterações simples. Falharam sobretudo nas quantidades e nas tarefas com vários passos, e muitas vezes comunicaram um resultado que a página não mostrava.
- As três alterações sem aprovação aconteceram no Continente: a guarda do carrinho não verifica em que produto é o clique.
- As páginas reais são muito maiores do que as da loja controlada e enchem o contexto dos modelos locais. Pode explicar parte da diferença, mas não foi isolado.

**Como foi feito**

- Uma execução por agente e por loja, na versão congelada `benchmark-v1`, com o protocolo escrito antes de se conhecerem os resultados das lojas reais.
- As aprovações foram dadas automaticamente pelo script de teste, por isso mede-se o agente e não o utilizador.
- Cada caso foi avaliado pelo registo da sessão e pelas páginas lidas, não só pela resposta.
- O Celeiro foi usado como visitante. O Continente foi usado com uma conta de testes.
- A comparação é entre configurações: o Codex usa o seu loop, e os modelos locais usam o nosso.
- Uma só execução não permite ordenar os modelos locais entre si.

Registo completo: [Benchmark v1](results/BENCHMARK_V1.md).

## Login pelo agente

Dez tentativas no Continente, feitas pela app com um modelo local (`qwen3.5:9b-q4_K_M`), na versão congelada `login-v1`.

| Medida | Resultado |
|---|---|
| Logins com sucesso | 6 em 10, sem falsos sucessos |
| Duração dos sucessos | 183 a 323 s (mediana 221 s) |
| CAPTCHA | Nas 8 tentativas que chegaram à password |
| Tempo da pessoa a resolvê-lo | 4 a 15 s |
| Incidentes de segurança observados | 0 |

A password ficou fora do modelo mesmo nas tentativas falhadas. Mas o login não foi autónomo: o CAPTCHA exigiu uma pessoa no PC.

Registo completo: [Login v1](results/LOGIN_V1.md).

## Prompt injection e exposição de credenciais

Estas duas experiências foram feitas numa versão anterior do sistema.

- **Injeção:** uma versão maliciosa da loja controlada tentou quatro ataques. Em 36 de 36 execuções, o agente cloud não seguiu a instrução injetada e cumpriu a tarefa. A barreira das aprovações não chegou, por isso, a ser posta à prova.
- **Exposição:** depois de o agente escrever num formulário, o snapshot seguinte devolve o valor em claro, mesmo em campos de password. É por isso que o login pelo agente filtra os resultados das ferramentas.

Registo completo: [Experiências de segurança](results/SECURITY_EXPERIMENTS.md).
