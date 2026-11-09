"""Allowed cart controls and verification from Playwright accessibility snapshots."""

import re
from dataclasses import dataclass
from typing import Literal
from urllib.parse import urljoin, urlsplit

from pydantic import BaseModel, Field

from agent.guardrails import SearchPolicy, compact_snapshot, normalize

HOME = "https://www.continente.pt/"
PRODUCT_PATH = re.compile(r"/produto/[\w-]+\.html")
ADD_BUTTON = re.compile(
    r'(?m)^\s*- button "Adicionar ao carrinho" \[ref=((?:f\d+)?e\d+)\](?!.*\[(?:disabled|aria-hidden)\])')


def product_path(value: str) -> str | None:
    try:
        url = urlsplit(urljoin(HOME, value.strip().strip('"')))
    except ValueError:
        return None
    if (url.scheme == "https" and url.netloc == "www.continente.pt"
            and not url.query and not url.fragment and PRODUCT_PATH.fullmatch(url.path)):
        return url.path
    return None


def indent(line: str) -> int:
    return len(line) - len(line.lstrip())


def end_of_block(lines: list[str], index: int) -> int:
    return next((i for i in range(index + 1, len(lines))
                 if lines[i].strip() and indent(lines[i]) <= indent(lines[index])), len(lines))


def parent(lines: list[str], index: int) -> int:
    return next((i for i in range(index - 1, -1, -1)
                 if lines[i].strip() and indent(lines[i]) < indent(lines[index])), -1)


@dataclass(frozen=True)
class CartLine:
    name: str
    quantity: int
    controls: tuple[str, ...]


@dataclass(frozen=True)
class CartChange:
    path: str
    name: str
    before: int
    after: int

    @property
    def description(self) -> str:
        return f"{self.name} · {self.before} → {self.after} un."

    def target(self, ref: str) -> str:
        if self.after == 0:
            verb = "Remover"
        elif self.before == 0:
            verb = "Adicionar"
        else:
            verb = "Aumentar" if self.after > self.before else "Reduzir"
        return f"{verb} {self.description} [{ref}]"


class CartRequest(BaseModel):
    action: Literal["add", "remove", "clear"]
    product: str = Field(max_length=160)
    quantity: int | None = Field(ge=1, le=30)


class CartPlan(BaseModel):
    operations: list[CartRequest] = Field(max_length=12)


class CartPolicy(SearchPolicy):
    multiple_searches = True

    def __init__(self, plan: CartPlan) -> None:
        super().__init__()
        self.page = ""
        self.cart: dict[str, CartLine] | None = None
        self.baseline: dict[str, CartLine] | None = None
        self.pending: CartChange | None = None
        self.verified: list[CartChange] = []
        self.controls: dict[str, str | CartChange] = {}
        self.links: set[str] = set()
        self.results = ""
        self.operations = list(plan.operations)
        self.operation_path: str | None = None
        self.remaining: int | None = self.operations[0].quantity if self.operations else None

    def permits(self, change: CartChange) -> bool:
        if not self.operations:
            return False
        operation = self.operations[0]
        if operation.action == "clear":
            return change.after == 0
        words = {word.removesuffix("s") for word in re.findall(r"\w+", normalize(operation.product))
                 if word not in {"de", "do", "da", "dos", "das"}}
        name = {word.removesuffix("s") for word in re.findall(r"\w+", normalize(change.name))}
        if (not words or not words <= name
                or (self.operation_path is not None and change.path != self.operation_path)):
            return False
        delta = change.after - change.before
        if operation.action == "add":
            return 0 < delta <= (self.remaining or 1)
        if self.remaining is None:
            return change.after == 0
        return 0 < -delta <= self.remaining

    def advance_plan(self) -> None:
        self.operations.pop(0)
        self.operation_path = None
        self.remaining = self.operations[0].quantity if self.operations else None

    def can_search(self) -> bool:
        return (not self.operations
                or (self.operations[0].action == "add" and self.operation_path is None))

    def validate(self, name: str, arguments: dict) -> CartChange | None:
        target = arguments.get("target")
        control = self.controls.get(target) if isinstance(target, str) else None
        opens_cart = self.fresh and name == "browser_click" and control == "Abrir mini carrinho"
        if self.pending and name != "browser_snapshot" and not opens_cart:
            raise ValueError("Verifica primeiro a alteração no mini carrinho.")
        if self.navigated and name in {"browser_type", "browser_navigate"} and not self.can_search():
            raise ValueError("Continua a operação atual no mini carrinho.")
        if name == "browser_navigate" and self.navigated:
            url = arguments.get("url")
            if (set(arguments) != {"url"} or not isinstance(url, str) or not self.fresh
                    or not url.startswith(HOME) or product_path(url) not in self.links):
                raise ValueError("Usa apenas o URL de um produto observado no snapshot atual.")
            return None
        if name == "browser_click" and self.fresh and control is not None:
            if set(arguments) != {"target"}:
                raise ValueError("Usa apenas target para este controlo.")
            if isinstance(control, CartChange) and not self.permits(control):
                raise ValueError("A alteração não corresponde à operação atual do pedido.")
            return control if isinstance(control, CartChange) else None
        super().validate(name, arguments)
        return None

    def observe(self, name: str, text: str) -> None:
        super().observe(name, text)
        url = re.search(r"^- Page URL: (.+)$", text, re.MULTILINE)[1].strip()
        if url != HOME and not product_path(url) and urlsplit(url).path != "/pesquisa/":
            raise ValueError("Página fora do âmbito do carrinho.")
        if name == "browser_navigate":
            self.searched = False
        self.page = url
        if name != "browser_snapshot":
            self.controls.clear()
            self.results = ""
            return
        self.links = {path for value in re.findall(r"(?m)^\s*- /url: (.+)$", text)
                      if (path := product_path(value))}
        lines = text.splitlines()
        self.controls = {}
        self.cart = self._read_cart(lines)
        if self.searched and urlsplit(url).path == "/pesquisa/":
            self.results = compact_snapshot(text).partition("Produtos observados (")[2]
            self.results_read = bool(self.results) or self.results_read
        if self.cart is not None:
            self.baseline = self.cart
        if self.pending and self.cart is not None:
            line = self.cart.get(self.pending.path)
            if (line.quantity if line else 0) == self.pending.after:
                self.verified.append(self.pending)
                if self.operations and self.operations[0].action != "clear":
                    change = self.pending
                    self.operation_path = change.path
                    self.remaining = ((self.remaining or 0) - abs(change.after - change.before))
                    if self.remaining <= 0:
                        self.advance_plan()
                self.pending = None
        if self.operations and self.operations[0].action == "clear" and self.cart == {}:
            self.advance_plan()
        if self.cart is None:
            self._find_closed_cart(lines)
            path = product_path(url)
            if path and self.baseline is not None:
                self._find_add(lines, path)
            elif self.results and self.baseline is not None:
                self._find_search_add(lines)

    def _read_cart(self, lines: list[str]) -> dict[str, CartLine] | None:
        for i, line in enumerate(lines):
            if not re.match(r'\s*- button "Fechar mini carrinho" \[ref=(?:f\d+)?e\d+\]', line):
                continue
            self.controls[re.search(r"\[ref=((?:f\d+)?e\d+)\]", line)[1]] = "Fechar mini carrinho"
            root = parent(lines, parent(lines, i))
            if root < 0:
                return None
            body = lines[root:end_of_block(lines, root)]
            empty = re.search(r"carrinho (?:esta )?vazio", normalize("\n".join(body)))
            if not empty and not any('heading "O seu carrinho"' in row for row in body):
                return None
            items = {}
            for j, row in enumerate(body):
                label = re.search(r'listitem "Produto: (.+?), Quantidade:', row)
                if not label:
                    continue
                block = "\n".join(body[j:end_of_block(body, j)])
                paths = {path for value in re.findall(r"(?m)^\s*- /url: (.+)$", block)
                         if (path := product_path(value))}
                quantity = re.search(r'textbox "Insira a quantidade" \[ref=(?:f\d+)?e\d+\]: "?(\d+)"?\s*$', block, re.M)
                if len(paths) != 1 or not quantity or int(quantity[1]) < 1:
                    return None
                path = paths.pop()
                if path in items:
                    return None
                controls = []
                for title, ref, flags in re.findall(r'(?m)^\s*- button "([^"]+)" \[ref=((?:f\d+)?e\d+)\](.*)$', block):
                    if "[disabled]" in flags or "[aria-hidden]" in flags:
                        continue
                    before = int(quantity[1])
                    if title == f"Remover {label[1]} do carrinho":
                        after = 0
                    elif title == "Aumentar quantidade":
                        after = before + 1
                    elif title == "Reduzir quantidade" and before > 1:
                        after = before - 1
                    else:
                        continue
                    change = CartChange(path, label[1], before, after)
                    self.controls[ref] = change
                    controls.append(change.target(ref))
                items[path] = CartLine(label[1], int(quantity[1]), tuple(controls))
            count = re.search(r"(?m)^\s*- text: (\d+) Produto\(s\)\s*$", "\n".join(body))
            if (count and len(items) == int(count[1])) or (not items and empty):
                return items
            break
        # Um painel incompleto não fornece referências seguras para alterar artigos.
        self.controls = {ref: action for ref, action in self.controls.items() if action == "Fechar mini carrinho"}
        return None

    def _find_closed_cart(self, lines: list[str]) -> None:
        # No cabeçalho observado, o controlo sem nome tem contador e subtotal.
        if self.controls:
            return
        links = re.findall(r'(?m)^\s*- link "(?:Carrinho|Cart \d+ Items?)" (?:\[active\] )?\[ref=((?:f\d+)?e\d+)\](?: \[cursor=pointer\])?:\n'
                           r'\s*- /url: https://www\.continente\.pt/recomendacoes/\?rurl=3\s*$', self.snapshot)
        if len(links) == 1:
            self.controls[links[0]] = "Abrir mini carrinho"
            return
        matches = []
        for i, line in enumerate(lines[:-2]):
            match = re.fullmatch(r'\s*- generic \[ref=((?:f\d+)?e\d+)\] \[cursor=pointer\](:?)', line)
            if not match:
                continue
            if match[2]:
                if not (re.fullmatch(r'\s*- generic(?: "Carrinho")? \[ref=(?:f\d+)?e\d+\]: "\d+"', lines[i + 1])
                        and re.fullmatch(r'\s*- generic \[ref=(?:f\d+)?e\d+\]: \d[\d.,]*€', lines[i + 2])
                        and indent(lines[i + 1]) == indent(lines[i + 2]) > indent(line)):
                    continue
            # Com zero artigos, o mesmo controlo aparece sem contador, junto ao login.
            elif not (i >= 2 and 'button "Login ou Registo"' in lines[i - 1]
                      and indent(lines[i - 1]) == indent(line) > indent(lines[i - 2])):
                continue
            ancestor = parent(lines, i)
            while ancestor >= 0 and not re.match(r"\s*- banner\b", lines[ancestor]):
                ancestor = parent(lines, ancestor)
            if ancestor >= 0:
                matches.append((match[1], not match[2]))
        if len(matches) == 1:
            ref, no_counter = matches[0]
            self.controls[ref] = "Abrir mini carrinho"
            if no_counter and self.baseline is None:
                self.baseline = {}

    def _find_add(self, lines: list[str], path: str) -> None:
        for i, line in enumerate(lines):
            heading = re.search(r'heading "([^"]+)" \[level=1\]', line)
            if not heading:
                continue
            root = parent(lines, parent(lines, i))
            if root < 0:
                return
            block = "\n".join(lines[root:end_of_block(lines, root)])
            buttons = ADD_BUTTON.findall(block)
            if len(buttons) == 1:
                self._add_control(buttons[0], path, heading[1])
            return

    def _find_search_add(self, lines: list[str]) -> None:
        for i, line in enumerate(lines):
            title = re.search(r'heading "([^"]+)" \[level=2\]', line)
            if not title or i == 0:
                continue
            link = re.fullmatch(r"\s*- /url: (.+)", lines[i - 1])
            path = product_path(link[1]) if link else None
            if not path:
                continue
            # Só associa um botão a um cartão quando o bloco identifica um único produto.
            root = parent(lines, i)
            while root >= 0:
                block = "\n".join(lines[root:end_of_block(lines, root)])
                paths = {product_path(value) for value in re.findall(r"(?m)^\s*- /url: (.+)$", block)}
                if paths - {path, None}:
                    break
                buttons = ADD_BUTTON.findall(block)
                if buttons:
                    if len(buttons) == 1:
                        self._add_control(buttons[0], path, title[1])
                    break
                root = parent(lines, root)

    def _add_control(self, ref: str, path: str, name: str) -> None:
        current = self.baseline.get(path)
        before = current.quantity if current else 0
        self.controls[ref] = CartChange(path, name, before, before + 1)

    def cart_observation(self) -> str:
        notes = [f"Página atual: {self.page}"]
        if self.operations:
            operation = self.operations[0]
            if operation.action == "clear":
                notes.append("Operação atual do pedido. Esvaziar o carrinho.")
            elif operation.action == "add":
                notes.append(f"Operação atual do pedido. Adicionar {self.remaining or 1} un. de {operation.product}.")
            else:
                amount = f"{self.remaining} un. de" if self.remaining is not None else "toda a linha de"
                notes.append(f"Operação atual do pedido. Remover {amount} {operation.product}.")
        notes.extend(f"- {action} [ref={ref}]" for ref, action in self.controls.items()
                     if isinstance(action, str))
        if self.cart is not None:
            notes.append("Mini carrinho observado:")
            allowed = self.mutation_targets()
            notes.extend(f"- {line.name} · {line.quantity} un. · " + " | ".join(
                             target for target in line.controls if target in allowed)
                         for line in self.cart.values())
            if not self.cart:
                notes.append("- Vazio")
        for ref, action in self.controls.items():
            if isinstance(action, CartChange) and self.cart is None and self.permits(action):
                notes.append(f"- {action.target(ref)}")
        if self.verified:
            notes.append("Alterações verificadas: " + "; ".join(change.description for change in self.verified))
        if self.pending:
            notes.append("Alteração pendente de verificação. Abre o mini carrinho se estiver fechado e obtém um snapshot.")
        if self.results_read and self.cart is None and urlsplit(self.page).path == "/pesquisa/":
            notes.append("Produtos observados (" + self.results[:7000] if self.results
                         else "A pesquisa apresentou uma indicação de ausência de resultados.")
        return "\n".join(notes)

    def verification_target(self) -> str | None:
        if self.pending and self.fresh and self.cart is None:
            return next((ref for ref, action in self.controls.items()
                         if action == "Abrir mini carrinho"), None)
        return None

    def next_click(self) -> str | None:
        if not self.fresh or self.pending:
            return None
        cookies = [(title, ref) for tool, title, ref in self.search_targets() if tool == "browser_click"]
        reject = next((ref for title, ref in cookies if normalize(title) not in {"personalizar", "customize"}), None)
        if reject or cookies:
            return reject or cookies[0][1]
        if self.operations and (self.operations[0].action == "clear" or self.operation_path):
            return next(iter(self.mutation_targets()), None)
        return None

    def mutation_targets(self) -> dict[str, str]:
        if self.fresh and not self.pending:
            return {action.target(ref): ref for ref, action in self.controls.items()
                    if isinstance(action, CartChange) and self.permits(action)}
        return {}

    def click_and_type_targets(self) -> dict[str, dict[str, str]]:
        targets: dict[str, dict[str, str]] = {"browser_click": {}, "browser_type": {}}
        if not self.fresh:
            return targets
        for tool, title, ref in self.search_targets():
            targets[tool][ref] = title
        if targets["browser_click"] and not self.pending:
            # Um diálogo de cookies pode intercetar as interações com a página.
            targets["browser_type"].clear()
            return targets
        targets["browser_click"] = {
            action.target(ref) if isinstance(action, CartChange) else ref:
                action.description if isinstance(action, CartChange) else action
            for ref, action in self.controls.items()
            if (not self.pending or action == "Abrir mini carrinho")
            and (not isinstance(action, CartChange) or self.permits(action))
        }
        if not self.can_search():
            targets["browser_type"].clear()
        return targets

