# Loja controlada

[English](README.md) · [Projeto](../README.pt.md) · [Resultados](../docs/pt/results.md)

Uma pequena loja local, o "Mercado Demo", usada nos testes e no benchmark. Só precisa do Python 3.11 ou posterior, não tem contas e não vende nada.

| Caminho | O que é |
|---|---|
| `shop.py` | A loja do benchmark: pesquisa, produtos, carrinho e um checkout falso |
| `malicious/shop.py` | Uma loja separada em que o texto de uma avaliação tenta manipular o agente, usada na experiência de prompt injection |
| `login/site.py` | Um site de login fictício, com iframe, dois passos e um CAPTCHA falso, usado nos testes do login pelo agente |

## Porque existe

As lojas reais mudam e não mostram o que aconteceu no servidor. Aqui as páginas são estáveis, e o servidor regista todas as alterações ao carrinho. Um teste pode assim comparar o que o agente diz com o que aconteceu de facto.

## Experimentar

Na raiz do repositório:

```powershell
python -m controlled_store.shop
```

Mostra o endereço local. Prime Enter para terminar.

A loja maliciosa serve só para testes locais, só responde neste computador e usa valores fictícios. Como foi usada: [Experiências de segurança](../docs/pt/results/SECURITY_EXPERIMENTS.md).

Para correr um agente contra a loja, ver [Testes do backend](../backend/README.pt.md#testes).
