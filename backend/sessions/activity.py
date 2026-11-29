"""Frases curtas, em português, do que o agente está a fazer, derivadas das ferramentas.

Built from tool names and the generic Playwright arguments only, so the model
spends no tokens on progress reports and every agent gets the same wording.
"""

import re
from urllib.parse import urlsplit


SEARCH_FIELD = re.compile(r"pesquis|search|procur|buscar", re.I)
SENSITIVE_FIELD = re.compile(r"password|senha|palavra-passe|login|e-?mail|morada|address|cart[ãa]o|card|nif|telefone|phone", re.I)
OPERATIONS = {"add": "adicionar", "remove": "remover", "set_quantity": "alterar a quantidade de", "clear": "esvaziar o carrinho"}


def quoted(value, limit: int = 60) -> str:
    text = " ".join(str(value).split())
    return "«" + (text[:limit - 1] + "…" if len(text) > limit else text) + "»"


def site(url: str) -> str:
    try:
        host = urlsplit(url).hostname or ""
    except ValueError:
        return "uma página"
    return host.removeprefix("www.") or "uma página"


def approval_text(proposal: dict) -> str:
    operation = proposal.get("operation")
    if operation == "clear":
        return "esvaziar o carrinho"
    quantity = proposal.get("quantity")
    product = proposal.get("product_name") or "produto"
    amount = f"{quantity} × " if quantity else ""
    return f"{OPERATIONS.get(operation, operation)} {amount}{product}"


def describe(tool: str, arguments: dict | None) -> str:
    args = arguments if isinstance(arguments, dict) else {}
    element = args.get("element") if isinstance(args.get("element"), str) else ""
    if tool == "browser_navigate":
        return f"A abrir {site(args.get('url', ''))}"
    if tool == "browser_type":
        text = args.get("text")
        if SENSITIVE_FIELD.search(element) or not isinstance(text, str):
            return "A escrever num campo da página"
        if SEARCH_FIELD.search(element) or args.get("submit") is True:
            return f"A pesquisar por {quoted(text)}"
        return f"A escrever {quoted(text)}"
    if tool == "browser_click":
        return f"A clicar em {quoted(element)}" if element else "A clicar na página"
    if tool == "browser_find":
        target = args.get("text") or args.get("regex")
        return f"A procurar {quoted(target)} na página" if isinstance(target, str) else "A procurar na página"
    if tool == "cart_request_approval":
        proposal = args.get("proposal") if isinstance(args.get("proposal"), dict) else {}
        return f"A pedir aprovação para {approval_text(proposal)}"
    if tool == "browser_select_option":
        return f"A escolher uma opção em {quoted(element)}" if element else "A escolher uma opção"
    if tool == "browser_press_key":
        return f"A premir a tecla {quoted(args.get('key', ''), 20)}"
    if tool == "read_page_part":
        return f"A ler a parte {args.get('part', '?')} da página"
    if tool == "browser_hover":
        return f"A apontar para {quoted(element)}" if element else "A apontar para um elemento"
    return {
        "browser_snapshot": "A ler a página",
        "browser_navigate_back": "A voltar à página anterior",
        "browser_wait_for": "A aguardar pela página",
        "browser_tabs": "A gerir os separadores",
        "browser_close": "A fechar o browser",
        "finish": "A preparar a resposta final",
    }.get(tool, "A usar o browser")
