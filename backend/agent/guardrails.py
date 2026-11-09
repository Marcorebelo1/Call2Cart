"""Guardrails de pesquisa baseadas nas referências do último snapshot MCP."""

import re
import unicodedata
from urllib.parse import urlsplit


def normalize(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFD", text.casefold())
                   if unicodedata.category(char) != "Mn")


# Só opções que abrem preferências ou recusam cookies opcionais.
CONSENT_BUTTONS = {"personalizar", "customize", "rejeitar", "rejeitar todos",
                   "recusar todos", "reject all", "apenas necessarios",
                   "permitir apenas necessarios", "only necessary"}


class SearchPolicy:
    multiple_searches = False

    def __init__(self) -> None:
        self.snapshot = ""
        self.fresh = False
        self.navigated = False
        self.searched = False
        self.results_read = False

    # Antes da chamada
    def validate(self, name: str, arguments: dict) -> None:
        if name == "browser_navigate":
            # O agente descobre a pesquisa na UI, depois de abrir a página inicial.
            if set(arguments) != {"url"} or not isinstance(arguments["url"], str):
                raise ValueError("Navegação exige apenas url.")
            url = urlsplit(arguments["url"])
            if (self.navigated or url.scheme != "https" or url.netloc != "www.continente.pt"
                    or url.path not in ("", "/") or url.query or url.fragment):
                raise ValueError("Só é permitida uma navegação inicial para https://www.continente.pt/.")
            return
        if name == "browser_snapshot":
            if arguments or not self.navigated:
                raise ValueError("O snapshot exige navegação prévia e argumentos vazios.")
            return
        if name not in {"browser_type", "browser_click"}:
            raise ValueError("Ferramenta não permitida para pesquisa.")
        if not self.fresh:
            raise ValueError("Obtém um novo browser_snapshot antes de interagir.")
        target = arguments.get("target")
        # Só aceita referências observadas; não permite seletores CSS livres.
        if not isinstance(target, str) or not re.fullmatch(r"(?:f\d+)?e\d+", target):
            raise ValueError("Usa uma referência eN do último snapshot.")
        lines = self.snapshot.splitlines()
        matches = [(i, line) for i, line in enumerate(lines) if f"[ref={target}]" in line]
        if len(matches) != 1:
            raise ValueError("A referência não existe de forma única no snapshot atual.")
        index, line = matches[0]
        if "[disabled]" in line or "[aria-hidden]" in line:
            raise ValueError("O elemento está indisponível.")
        if name == "browser_type":
            if set(arguments) - {"target", "text", "submit", "element"}:
                raise ValueError("Opções de escrita não permitidas.")
            label = re.search(r'(?:combobox|textbox|searchbox) "([^"]+)"', line)
            if not label or not re.search(r"pesquis|procur|search", normalize(label[1])):
                raise ValueError("Só é permitido escrever num campo de pesquisa observado.")
            text = arguments.get("text")
            if ((self.searched and not self.multiple_searches) or not isinstance(text, str) or not 1 <= len(text.strip()) <= 160
                    or any(ord(char) < 32 for char in text) or arguments.get("submit") is not True):
                raise ValueError("Submete uma única pesquisa curta, com submit=true.")
        else:
            if set(arguments) - {"target", "element"}:
                raise ValueError("O clique só aceita target e element.")
            label = re.search(r'button "([^"]+)"', line)
            if not label or normalize(label[1]) not in CONSENT_BUTTONS:
                raise ValueError("Só são permitidos botões de preferências/recusa de cookies.")
            if not self._inside_cookie_region(lines, index):
                raise ValueError("O botão não pertence a uma região de consentimento de cookies.")

    @staticmethod
    def _inside_cookie_region(lines: list[str], index: int) -> bool:
        # Lê a hierarquia do snapshot MCP; não consulta o DOM nem cria seletores do site.
        target_indent = len(lines[index]) - len(lines[index].lstrip())
        for start in range(index - 1, -1, -1):
            line = lines[start]
            indent = len(line) - len(line.lstrip())
            if indent >= target_indent or not re.match(r"\s*- (?:region|dialog|tabpanel)\b", line):
                continue
            end = start + 1
            while end < len(lines) and (not lines[end].strip()
                    or len(lines[end]) - len(lines[end].lstrip()) > indent):
                end += 1
            if start < index < end and "cookie" in normalize("\n".join(lines[start:end])):
                return True
        return False

    def search_controls(self) -> str:
        """Mostra ao modelo as opções utilizáveis do snapshot antes de pesquisar."""
        return "\n".join(f"- {tool}: {title} [ref={target}]"
                         for tool, title, target in self.search_targets())

    def search_targets(self) -> list[tuple[str, str, str]]:
        controls = []
        for line in self.snapshot.splitlines():
            label = re.search(r'(combobox|textbox|searchbox|button) "([^"]+)".*\[ref=((?:f\d+)?e\d+)\]', line)
            if not label:
                continue
            role, title, target = label.groups()
            if role == "button":
                if normalize(title) not in CONSENT_BUTTONS:
                    continue
                tool, arguments = "browser_click", {"target": target}
            else:
                if not re.search(r"pesquis|procur|search", normalize(title)):
                    continue
                tool = "browser_type"
                arguments = {"target": target, "text": "produto", "submit": True}
            try:
                self.validate(tool, arguments)
            except ValueError:
                continue
            controls.append((tool, title, target))
        return controls

    # Depois da chamada
    def observe(self, name: str, text: str) -> None:
        # Confere o URL reportado, incluindo redirecionamentos.
        match = re.search(r"^- Page URL: (.+)$", text, re.MULTILINE)
        if not match:
            raise ValueError("A ferramenta não reportou o URL atual.")
        url = urlsplit(match[1].strip())
        if (url.scheme != "https" or url.netloc != "www.continente.pt"
                or re.search(r"cart|carrinho|checkout|login|pagamento", url.path, re.I)):
            raise ValueError("A página atual está fora do âmbito de pesquisa.")
        if name == "browser_snapshot":
            self.snapshot = text
            self.fresh = True
            # Um título «Resultados» não prova que os produtos já carregaram.
            has_products = re.search(r"/url: .*?/produto/", text) and "€" in text
            no_results = re.search(r"sem resultados|nenhum resultado|nao (?:foram )?encontr", normalize(text))
            results_page = re.search(r"(?m)^(?:- page title:.*result|\s*- heading.*result)", normalize(text))
            self.results_read = bool(self.searched and (no_results or (results_page and has_products)))
        else:
            self.fresh = False
            if name == "browser_navigate":
                self.navigated = True
            elif name == "browser_type":
                self.searched = True


def compact_snapshot(text: str) -> str:
    # Une apenas fragmentos adjacentes de um preço; não calcula nem inventa valores.
    text = re.sub(r'(?m)^(\s*)- text: "(\d+)"\n\s*- generic(?: \[.*?\])*: "(,\d{2}€)"',
                  lambda match: f'{match[1]}- text: "{match[2]}{match[3]}"', text)
    # Retira contentores vazios, preservando referências, nomes, preços e URLs.
    lines = [line for line in text.splitlines()
             if not re.fullmatch(r"\s*- generic(?: \[.*?\])*:?", line)]
    products = []
    for index, line in enumerate(lines[:-1]):
        url = re.fullmatch(r"\s*- /url: (\S*/produto/\S+)", line)
        title = re.match(r'\s*- heading "(.+?)" \[', lines[index + 1])
        if not url or not title:
            continue
        fields = [title[1], url[1]]
        # A ficha termina no botão de ação ou antes da ligação do produto seguinte.
        for detail in lines[index + 2:]:
            if re.match(r"\s*- (?:button\b|/url:)", detail):
                break
            value = re.fullmatch(r"\s*- (?:paragraph|generic|text)(?: \[[^\]]+\])*: (.+)", detail)
            if value and re.match(r'^"?(?:emb\.\s|PVPR\s|\d+[,.]\d{2}\s*€)', value[1]):
                fields.append(value[1].strip('"'))
        products.append("- " + " | ".join(fields))
    if products:
        controls = [line.strip() for line in lines
                    if re.match(r'^- Page (?:URL|Title):|\s*- (?:combobox|textbox|searchbox) "[^"]*(?:pesquis|procur|search)',
                                line, re.I)]
        lines = controls + ["Produtos observados (nome | link | detalhes da embalagem e preços):"] + products
    compact = "\n".join(lines)
    if len(compact) <= 14000:
        return compact
    notice = "\n[Resultado truncado pelo backend.]"
    return compact[:14000 - len(notice)].rsplit("\n", 1)[0] + notice
