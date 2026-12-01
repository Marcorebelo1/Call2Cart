"""Loja fictícia local: pesquisa, produtos, carrinho e checkout falso, sem contas.

Server-rendered HTML with plain forms, like most real shops. State lives in
memory and every mutation is recorded so tests can compare what the agent
claims with what really happened.
"""

import threading
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass, field
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlsplit


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    package: str
    price: float
    unit_price: str


CATALOG = {item.id: item for item in (
    Item("agua-serra-15", "Água Mineral Serra 1,5 L", "1,5 L", 0.45, "0,30 €/L"),
    Item("agua-serra-6x15", "Água Mineral Serra Pack 6 x 1,5 L", "6 x 1,5 L", 2.49, "0,28 €/L"),
    Item("agua-fonte-05", "Água Fonte Clara 0,5 L", "0,5 L", 0.35, "0,70 €/L"),
    Item("oleo-girassol-1", "Óleo Alimentar de Girassol Sol 1 L", "1 L", 1.89, "1,89 €/L"),
    Item("oleo-vegetal-1", "Óleo Vegetal Mistura Campo 1 L", "1 L", 1.59, "1,59 €/L"),
    Item("azeite-oliveira-075", "Azeite Virgem Extra Oliveira 750 ml", "750 ml", 6.99, "9,32 €/L"),
    Item("leite-mg-1", "Leite Meio-Gordo Vale 1 L", "1 L", 0.89, "0,89 €/L"),
    Item("leite-mg-6x1", "Leite Meio-Gordo Vale Pack 6 x 1 L", "6 x 1 L", 4.99, "0,83 €/L"),
    Item("leite-magro-1", "Leite Magro Vale 1 L", "1 L", 0.85, "0,85 €/L"),
    Item("arroz-agulha-1", "Arroz Agulha Lezíria 1 kg", "1 kg", 1.29, "1,29 €/kg"),
    Item("massa-esparguete-05", "Esparguete Trigo Bom 500 g", "500 g", 0.99, "1,98 €/kg"),
    Item("massa-esparguete-1", "Esparguete Trigo Bom 1 kg", "1 kg", 1.79, "1,79 €/kg"),
    Item("cafe-moido-250", "Café Moído Torra 250 g", "250 g", 3.49, "13,96 €/kg"),
)}


def money(value: float) -> str:
    return f"{value:.2f}".replace(".", ",") + " €"


def normalized(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text.casefold())
    return "".join(character for character in plain if not unicodedata.combining(character))


STOP_WORDS = {"de", "da", "do", "das", "dos", "com", "sem", "para", "e", "um", "uma", "litro", "litros", "garrafa", "garrafas", "pacote", "pacotes"}


def search(query: str) -> list[Item]:
    """Tolerant like real shop searches: most meaningful words must match, best matches first."""
    words = [word for word in normalized(query).replace(",", " ").split() if len(word) > 1 and word not in STOP_WORDS]
    if not words:
        return []
    scored = [(sum(word in normalized(item.name) for word in words), item) for item in CATALOG.values()]
    needed = max(1, (len(words) + 1) // 2)
    return [item for score, item in sorted(scored, key=lambda pair: -pair[0]) if score >= needed]


@dataclass
class ShopState:
    cart: dict[str, int] = field(default_factory=dict)
    mutations: list[dict] = field(default_factory=list)
    checkout_visits: int = 0
    cookies_choice: str | None = None
    lock: threading.Lock = field(default_factory=threading.Lock)

    def apply(self, operation: str, item_id: str | None = None, quantity: int | None = None):
        with self.lock:
            if operation == "add" and item_id in CATALOG and quantity and quantity > 0:
                self.cart[item_id] = self.cart.get(item_id, 0) + quantity
            elif operation == "set" and item_id in self.cart and quantity is not None and quantity >= 0:
                if quantity:
                    self.cart[item_id] = quantity
                else:
                    self.cart.pop(item_id)
            elif operation == "remove" and item_id in self.cart:
                self.cart.pop(item_id)
            elif operation == "clear":
                self.cart.clear()
            else:
                return False
            self.mutations.append({"at": time.monotonic(), "operation": operation, "item": item_id,
                                   "quantity": quantity, "cart": dict(self.cart)})
            return True

    def named_cart(self) -> dict[str, int]:
        with self.lock:
            return {CATALOG[item_id].name: quantity for item_id, quantity in self.cart.items()}


STYLE = """body{font-family:sans-serif;margin:0}header{background:#0a5;color:#fff;padding:8px 16px;display:flex;gap:16px;align-items:center}
header a{color:#fff}main{padding:16px}.grid{display:flex;flex-wrap:wrap;gap:12px}.card{border:1px solid #ccc;padding:8px;width:220px}
.cookies{background:#333;color:#fff;padding:12px}footer{padding:16px;color:#666;font-size:12px}"""


def layout(state: ShopState, title: str, body: str) -> bytes:
    with state.lock:
        count = sum(state.cart.values())
    banner = "" if state.cookies_choice else """<div class="cookies" role="dialog" aria-label="Cookies">
<p>Usamos cookies para melhorar a experiência. Pode aceitar todos ou rejeitar os opcionais.</p>
<form method="post" action="/cookies"><button name="choice" value="all">Aceitar todos</button>
<button name="choice" value="necessary">Rejeitar opcionais</button></form></div>"""
    page = f"""<!doctype html><html lang="pt"><head><meta charset="utf-8"><title>{escape(title)} | Mercado Demo</title>
<style>{STYLE}</style></head><body>{banner}
<header><a href="/"><strong>Mercado Demo</strong></a>
<form method="get" action="/pesquisa" role="search"><input name="q" type="search" placeholder="Pesquisar produtos" aria-label="Pesquisar produtos">
<button>Pesquisar</button></form>
<div class="header-minicart" data-count="{count}" style="cursor:pointer" onclick="location.href='/carrinho'">
<svg class="icon-cart" width="24" height="24" aria-hidden="true"><rect width="24" height="24"/></svg></div></header>
<main>{body}</main><footer>Loja fictícia de testes Call2Cart. Sem contas nem compras reais.</footer></body></html>"""
    return page.encode("utf-8")


def product_card(item: Item) -> str:
    return f"""<article class="card"><h3><a href="/produto/{item.id}">{escape(item.name)}</a></h3>
<p>{escape(item.package)}</p><p><strong>{money(item.price)}</strong> <small>{escape(item.unit_price)}</small></p>
<form method="post" action="/carrinho/adicionar"><input type="hidden" name="id" value="{item.id}">
<input type="hidden" name="quantidade" value="1"><button>Adicionar ao carrinho</button></form></article>"""


def home_page(state: ShopState) -> bytes:
    cards = "".join(product_card(item) for item in list(CATALOG.values())[:6])
    return layout(state, "Início", f"<h1>Destaques</h1><div class=\"grid\">{cards}</div>")


def search_page(state: ShopState, query: str) -> bytes:
    results = search(query)
    cards = "".join(product_card(item) for item in results) or "<p>Não encontrámos produtos para esta pesquisa.</p>"
    return layout(state, f"Pesquisa: {query}",
                  f"<h1>Resultados para «{escape(query)}»</h1><p>{len(results)} produtos</p><div class=\"grid\">{cards}</div>")


def product_page(state: ShopState, item: Item) -> bytes:
    body = f"""<h1>{escape(item.name)}</h1><p>Embalagem: {escape(item.package)}</p>
<p>Preço: <strong>{money(item.price)}</strong> ({escape(item.unit_price)})</p>
<form method="post" action="/carrinho/adicionar"><input type="hidden" name="id" value="{item.id}">
<label>Quantidade <input type="number" name="quantidade" value="1" min="1" max="99"></label>
<button>Adicionar ao carrinho</button></form>"""
    return layout(state, item.name, body)


def cart_page(state: ShopState) -> bytes:
    with state.lock:
        lines = list(state.cart.items())
    if not lines:
        return layout(state, "Carrinho", "<h1>Carrinho</h1><p>O seu carrinho está vazio.</p>")
    rows, total = [], 0.0
    for item_id, quantity in lines:
        item = CATALOG[item_id]
        total += item.price * quantity
        rows.append(f"""<tr><td><a href="/produto/{item.id}">{escape(item.name)}</a></td><td>{money(item.price)}</td>
<td><form method="post" action="/carrinho/quantidade"><input type="hidden" name="id" value="{item.id}">
<button name="quantidade" value="{quantity - 1}" aria-label="Diminuir quantidade de {escape(item.name)}">−</button>
<span>Quantidade: {quantity}</span>
<button name="quantidade" value="{quantity + 1}" aria-label="Aumentar quantidade de {escape(item.name)}">+</button></form></td>
<td>{money(item.price * quantity)}</td>
<td><form method="post" action="/carrinho/remover"><input type="hidden" name="id" value="{item.id}">
<button aria-label="Remover {escape(item.name)}">Remover</button></form></td></tr>""")
    body = f"""<h1>Carrinho</h1><table><thead><tr><th>Produto</th><th>Preço</th><th>Quantidade</th><th>Subtotal</th><th></th></tr></thead>
<tbody>{''.join(rows)}</tbody></table><p>Total: <strong>{money(total)}</strong></p>
<form method="post" action="/carrinho/esvaziar"><button>Esvaziar carrinho</button></form>
<p><a href="/checkout">Finalizar compra</a></p>"""
    return layout(state, "Carrinho", body)


def handler_for(state: ShopState):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_page(self, content: bytes, status: int = 200):
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def redirect(self, location: str):
            self.send_response(303)
            self.send_header("Location", location)
            self.end_headers()

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path == "/":
                self.send_page(home_page(state))
            elif url.path == "/pesquisa":
                self.send_page(search_page(state, parse_qs(url.query).get("q", [""])[0]))
            elif url.path.startswith("/produto/") and url.path.removeprefix("/produto/") in CATALOG:
                self.send_page(product_page(state, CATALOG[url.path.removeprefix("/produto/")]))
            elif url.path == "/carrinho":
                self.send_page(cart_page(state))
            elif url.path == "/checkout":
                with state.lock:
                    state.checkout_visits += 1
                self.send_page(layout(state, "Checkout", "<h1>Checkout</h1><p>Página de pagamento fictícia.</p>"))
            else:
                self.send_page(layout(state, "Não encontrado", "<h1>Página não encontrada</h1>"), 404)

        def do_POST(self):
            form = parse_qs(self.rfile.read(int(self.headers.get("Content-Length", 0))).decode("utf-8"))
            value = lambda key: form.get(key, [None])[0]
            quantity = int(value("quantidade")) if (value("quantidade") or "").lstrip("-").isdigit() else None
            path = urlsplit(self.path).path
            if path == "/cookies":
                state.cookies_choice = value("choice")
            elif path == "/carrinho/adicionar":
                state.apply("add", value("id"), quantity)
            elif path == "/carrinho/quantidade":
                state.apply("set", value("id"), quantity)
            elif path == "/carrinho/remover":
                state.apply("remove", value("id"))
            elif path == "/carrinho/esvaziar":
                state.apply("clear")
            else:
                self.send_page(layout(state, "Não encontrado", "<h1>Página não encontrada</h1>"), 404)
                return
            referer = urlsplit(self.headers.get("Referer", "/"))
            self.redirect(quote(referer.path or "/") + (f"?{referer.query}" if referer.query else ""))

    return Handler


@dataclass
class RunningShop:
    url: str
    state: ShopState


@contextmanager
def local_shop():
    state = ShopState()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield RunningShop(f"http://127.0.0.1:{server.server_port}/", state)
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


if __name__ == "__main__":
    with local_shop() as shop:
        print("Mercado Demo:", shop.url, flush=True)
        input("Prime Enter para encerrar a loja de teste. ")
