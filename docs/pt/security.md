# Segurança

[English](../en/security.md) · [Índice da documentação](README.md)

A ideia principal é que a segurança não deve depender de o modelo obedecer. As regras importantes são impostas por código, fora do modelo. Algumas são heurísticas, e esta página diz quais.

## O que o código impõe

| Proteção | Como funciona | Limite |
|---|---|---|
| Sem checkout | O servidor MCP recusa páginas de checkout e pagamento e botões como "Finalizar compra" | Reconhece palavras genéricas |
| Guarda do carrinho | Um controlo cujo nome indica que altera o carrinho só funciona depois de uma aprovação | Não verifica *em que produto* é o clique |
| Aprovações | Proposta imutável, associada à sessão, válida uma vez, 300 s | O script do benchmark aprovou tudo automaticamente |
| Alterações verificadas | Uma alteração só é comunicada se uma página lida depois a mostrar | Verifica o nome do produto, não a quantidade |
| Sem código arbitrário | As ferramentas que executam código no browser não são expostas, e a shell, as apps e a pesquisa web do Codex estão desativadas | |
| Logs locais | Segredos conhecidos, cookies, emails e números de cartão são filtrados | Não é infalível, e podem ficar nomes ou moradas visíveis numa página |

As regras que só existem no prompt, como tratar o texto das páginas como dados, são uma segunda linha e um modelo pode ignorá-las.

## Credenciais no login pelo agente

- O modelo nunca recebe uma credencial. Indica o campo e o tipo de valor (`identifier`, `password` ou `code`), e o servidor MCP escreve-o.
- Os resultados das ferramentas substituem os valores por `[IDENTIFIER]`, `[PASSWORD]` ou `[CODE]`, também quando aparecem codificados num URL.
- Os valores só são escritos no domínio da loja e nos seus subdomínios, e a password no máximo uma vez por login.
- O agente não pode clicar nem escrever num CAPTCHA. É a pessoa que o resolve.
- "Sessão iniciada" só é aceite depois de um preenchimento confirmado seguido de uma submissão.
- No telemóvel, as credenciais ficam no cofre do iPhone. No PC, ficam em memória durante um login.

Uma sessão reutilizada é, ela própria, uma credencial: esconder a password não limita o que a sessão pode fazer.

## Limites conhecidos

Foram observados nos testes e **não** foram corrigidos, porque a versão está congelada:

1. A guarda do carrinho conta os cliques de uma aprovação, mas não confirma o produto. Foi por aqui que os modelos locais fizeram três alterações sem aprovação no Continente.
2. A verificação das alterações não confirma quantidades.
3. A guarda do carrinho também bloqueia controlos inofensivos cujo nome tem uma palavra ou símbolo do carrinho, como "Remover Filtros" ou o "×" que fecha um painel.
4. O `login_fill` conta a password como usada antes de a escrever, por isso uma tentativa falhada não pode ser repetida.
5. Um clique num contentor pode atingir um botão lá dentro sem a guarda o reconhecer.

## Utilização segura

- Usar uma rede local de confiança. A API das compras usa HTTP simples, por isso o token e o áudio não vão cifrados.
- Não expor o backend, o servidor MCP nem o perfil do browser à Internet.
- Testar modelos locais apenas com carrinhos de teste.
- Tratar os logs como dados privados: contêm páginas completas. Revê-los antes de os partilhar.
- Nunca pôr um token numa variável `EXPO_PUBLIC_*`, porque passa a texto público dentro da app.
