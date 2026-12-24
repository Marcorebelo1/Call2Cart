# App móvel

[English](../en/mobile-app.md) · [Índice da documentação](README.md)

Uma app para iPhone feita com React Native e Expo. É só a interface: o agente, o browser e os modelos correm no PC.

## Ecrãs

| Ecrã | Para que serve |
|---|---|
| Início | Iniciar uma chamada ou retomar a que está em curso |
| Chamada | Escrever ou ditar o pedido, seguir o progresso, aprovar ou rejeitar alterações, cancelar |
| Resumo | Resultado da última sessão: resposta, produtos com links, alterações verificadas no carrinho |
| Histórico | Sessões anteriores, incluindo erros e cancelamentos, com o modelo usado |
| Definições | Endereço do PC, token de acesso, modelo, leitura automática e login na loja |

## Voz

- A gravação é enviada para o PC, transcrita lá e apagada do telemóvel.
- O texto preenche um rascunho editável. **Só Enviar inicia uma tarefa.**
- A resposta final pode ser lida em voz alta pelo telemóvel.

## Aprovações

O painel de aprovação mostra a loja, a operação, o produto, a quantidade e, quando são conhecidos, a embalagem e os preços. Aprovar autoriza essa operação uma vez. A app diz então que está a aguardar a execução e a verificação, sem anunciar sucesso.

Uma decisão nunca é repetida automaticamente depois de um erro de rede. A app consulta primeiro o estado no PC.

## Rede e recuperação

- A app consulta o progresso cerca de dois em dois segundos enquanto está em primeiro plano. Fechá-la ou suspendê-la não cancela a tarefa no PC.
- Depois de reiniciar, a app retoma a sessão ativa quando o token volta a ser introduzido.
- Se o PC já não conhecer a sessão, o resultado aparece como desconhecido.

## O que fica guardado

| Dados | Onde |
|---|---|
| Histórico, sessão ativa, modelo escolhido | No telemóvel |
| Credenciais da loja para o login pelo agente | Cofre do iPhone, só neste dispositivo |
| Token da API | Só em memória; volta a pedir-se depois de recarregar |

Detalhes técnicos: [`mobile/README.pt.md`](../../mobile/README.pt.md).
