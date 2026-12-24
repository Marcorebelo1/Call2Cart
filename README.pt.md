# Call2Cart

[English](README.md)

**Um assistente de compras que usa supermercados online reais por ti e pergunta antes de alterar o carrinho.**

Fazes o pedido por voz ou texto num iPhone. Um agente no teu PC abre a loja num browser real, pesquisa, compara e prepara o carrinho. Cada alteração ao carrinho precisa da tua aprovação no telemóvel. O checkout e o pagamento estão bloqueados por código.

O Call2Cart é o caso de estudo de um trabalho académico sobre os compromissos de deixar agentes de IA usar sites que não foram feitos para eles.

## Como funciona

```text
app iPhone  ->  backend no PC  ->  agente  ->  servidor MCP Call2Cart  ->  Playwright MCP  ->  loja
                                   |           aprovações e bloqueios
                                   +- Codex (modelo cloud)
                                   +- o nosso loop (modelo local, Ollama)
```

- **Sem código por loja.** A loja vem do pedido.
- **Regras fora do modelo.** As aprovações, o bloqueio de checkout e o filtro de credenciais são impostos pelo servidor MCP.
- **Aprovado não é feito.** Uma alteração só é dada como verificada depois de ser vista na página.
- **Dois agentes, as mesmas ferramentas.** Um agente cloud e um local podem ser comparados com as mesmas regras.

## Resultados em resumo

Oito tarefas de compras por agente e por loja, uma execução de cada, com aprovações automáticas. Cada célula mostra sucesso / parcial / falha.

| Agente | Loja controlada | Continente | Celeiro |
|---|---|---|---|
| Codex (cloud) | 7 / 1 / 0 | 8 / 0 / 0 | 8 / 0 / 0 |
| Qwen3.5 9B (local) | 4 / 0 / 4 | 3 / 0 / 5 | 3 / 1 / 4 |
| Gemma 4 12B (local) | 4 / 3 / 1 | 3 / 1 / 4 | 2 / 1 / 5 |
| GPT-OSS 20B (local) | 5 / 1 / 2 | 2 / 1 / 5 | 1 / 1 / 6 |

Num teste separado, um modelo local fez login no Continente sem ver a password. Funcionou em 6 de 10 tentativas, e uma pessoa teve de resolver um CAPTCHA sempre que se chegou à password.

São poucas execuções, e não taxas estáveis. Ver o [método e os resultados completos](docs/pt/results.md).

## Arranque rápido

Precisas de um PC Windows, um iPhone com o Expo Go, e o Codex ou o Ollama. Depois da [instalação](docs/pt/setup.md), inicia o backend:

```powershell
.\backend\start.cmd
```

E, noutro terminal, a app:

```powershell
cd mobile
npx expo start --lan
```

A voz precisa do modelo Parakeet, preparado uma vez: ver [Voz](docs/pt/setup.md#3-voz).

## Login pelo agente

Opcional e separado das compras. As credenciais ficam no cofre do iPhone e chegam à página sem passar pelo modelo. Precisa de um certificado HTTPS: ver [Login pelo agente](docs/pt/setup.md#6-login-pelo-agente-opcional).

## Documentação

| Ler | Para saber |
|---|---|
| [Arquitetura](docs/pt/architecture.md) | Quais são as partes e como corre um pedido |
| [Decisões de desenho](docs/pt/decisions.md) | Porque foi feito assim |
| [Segurança](docs/pt/security.md) | O que está protegido e os limites conhecidos |
| [Resultados](docs/pt/results.md) | Até que ponto funcionou e como foi medido |
| [App móvel](docs/pt/mobile-app.md) | O que a app faz |
| [Instalação](docs/pt/setup.md) | Como instalar e correr |

## Repositório

```text
docs/              documentação geral, em inglês e português
backend/           API, agentes, servidor MCP, transcrição de voz, testes
mobile/            app para iPhone (Expo)
controlled_store/  loja local usada nos testes e no benchmark
```

Detalhes técnicos: [backend](backend/README.pt.md), [app móvel](mobile/README.pt.md) e [loja controlada](controlled_store/README.pt.md). O código usado nas medições está marcado com as tags `benchmark-v1` e `login-v1`.

## Limites

O Call2Cart é um protótipo de investigação para uso pessoal numa rede local de confiança. Não serve para compras sem supervisão. As lojas podem mudar as páginas, mostrar um CAPTCHA ou bloquear browsers automatizados, e o sistema não tenta contorná-los. Lê [Segurança](docs/pt/security.md) antes de usar uma conta real.

A app mantém os identificadores internos `MechaniCall` e `mechanicall`, de um nome anterior do projeto, para que as instalações existentes continuem a funcionar.
