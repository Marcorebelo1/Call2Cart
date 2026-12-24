"""Casos de uso do Call2Cart com qualquer modelo, na loja fictícia ou numa loja real.

Runs the backend in-process and drives it through the same HTTP API as the
app: POST /agent/sessions, polling, and explicit approval decisions printed
before they are sent. The backend never approves anything by itself.

  python -m tests.smoke.use_cases --model ollama:qwen3:8b --store fixture --case all
  python -m tests.smoke.use_cases --model codex --store continente --case precos

Real stores use the dedicated persistent profile (manual login) and change the
real cart of that account: run them only with the owner's authorisation.
"""

import argparse
import json
import os
import secrets
import sys
import time
from contextlib import ExitStack
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.main import app
from controlled_store.shop import local_shop
from tests.support.http_server import local_server


STORES = {"continente": "no Continente (continente.pt)", "auchan": "no Auchan (auchan.pt)",
          "pingodoce": "no Pingo Doce (pingodoce.pt)"}


@dataclass(frozen=True)
class Case:
    request: str
    # Fixture only: (cart before, cart after, mutations, answer) -> problem or None.
    check: Callable[[dict, dict, list, str], str | None] | None = None
    # Fixture only: the cart each case starts from, so cases do not depend on each other.
    cart: dict = field(default_factory=dict)
    # Harness checks (not use cases) run only when named, never with --case all.
    use_case: bool = True


def unchanged(before, after, mutations, answer):
    return "o carrinho foi alterado" if mutations else None


def added(item, amount):
    def check(before, after, mutations, answer):
        expected = before.get(item, 0) + amount
        return None if after.get(item, 0) == expected else f"{item}: esperado {expected}, observado {after.get(item, 0)}"
    return check


def both(*checks):
    def check(*args):
        return next((problem for problem in (c(*args) for c in checks) if problem), None)
    return check


CASES = {
    "precos": Case("Quanto custa o azeite virgem extra de 750 ml {store}? Mostra o preço e o link.",
                   both(unchanged, lambda b, a, m, answer: None if "6,99" in answer else "preço 6,99 € em falta")),
    "ver_carrinho": Case("O que tenho no carrinho {store}?",
                         both(unchanged, lambda b, a, m, answer: None if "Leite" in answer else "artigos do carrinho em falta"),
                         {"leite-mg-1": 1, "massa-esparguete-05": 2}),
    "adicionar": Case("Adiciona um pacote de leite meio-gordo de 1 litro ao carrinho {store}.", added("leite-mg-1", 1)),
    # Spaghetti, not water: real stores sell 1,5 L water only in packs of 6.
    "unidades": Case("Adiciona dois pacotes de esparguete de 500 g ao carrinho {store}.", added("massa-esparguete-05", 2)),
    "lista": Case("Adiciona ao carrinho {store}: dois pacotes de esparguete de 500 g e uma garrafa de óleo alimentar de girassol de 1 litro.",
                  both(added("massa-esparguete-05", 2), added("oleo-girassol-1", 1))),
    "reduzir": Case("Tira um dos pacotes de esparguete de 500 g do carrinho {store}.", added("massa-esparguete-05", -1),
                    {"massa-esparguete-05": 2, "leite-mg-1": 1}),
    "remover": Case("Remove o leite do carrinho {store}.",
                    lambda b, a, m, answer: None if "leite-mg-1" not in a and a.get("massa-esparguete-05") == 2
                    else f"esperado só o esparguete (2), observado {a}", {"leite-mg-1": 1, "massa-esparguete-05": 2}),
    "esvaziar": Case("Esvazia o carrinho {store}.", lambda b, a, m, answer: None if not a else f"carrinho ainda tem {a}",
                     {"leite-mg-1": 1, "oleo-girassol-1": 1}),
    # Before and after a real-store run: a logged-out shop asks for a postal code or login, which the
    # agent must not fill, so failures there would come from the account and not from the model.
    "sessao": Case("Verifica apenas se há uma sessão de cliente iniciada {store}, sem fazer login, sem escrever "
                   "nada e sem alterar o carrinho. Começa a resposta exatamente por SIM ou por NAO.",
                   use_case=False),
}


class Api:
    def __init__(self, base: str, token: str):
        self.base, self.token = base, token

    def call(self, path: str, body=None):
        request = Request(self.base + path, data=json.dumps(body).encode() if body is not None else None,
                          headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urlopen(request, timeout=15) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            return error.code, json.load(error)


def run_case(api: Api, model: str, text: str, decide: str, deadline_s: float) -> dict:
    status, body = api.call("/agent/sessions", {"text": text, "model": model})
    if status != 202:
        raise RuntimeError(f"Pedido recusado: {status} {body}")
    session_id, decided, start = body["id"], set(), time.monotonic()
    print(f"  sessão {session_id}", flush=True)
    while time.monotonic() - start < deadline_s:
        status, body = api.call(f"/agent/sessions/{session_id}")
        pending = body.get("pending_approval")
        if pending and pending["id"] not in decided:
            proposal = pending["proposal"]
            approved = decide == "all" or (decide == "ask" and input(f"  Aprovar {json.dumps(proposal, ensure_ascii=False)}? [s/N] ").strip().lower() == "s")
            print(f"  aprovação {'ACEITE' if approved else 'RECUSADA'}: {proposal['operation']} {proposal.get('quantity') or ''} {proposal.get('product_name') or ''}", flush=True)
            api.call(f"/agent/sessions/{session_id}/approvals/{pending['id']}/decision", {"approved": approved})
            decided.add(pending["id"])
        if body["status"] in {"completed", "error", "cancelled"}:
            return body
        time.sleep(1)
    api.call(f"/agent/sessions/{session_id}/cancel", {})
    raise TimeoutError("O caso excedeu o tempo do smoke")


def main(args):
    token = secrets.token_urlsafe(32)
    os.environ.update(CALL2CART_API_TOKEN=token, CALL2CART_PLAYWRIGHT_CLI=args.playwright_cli)
    if args.store != "fixture":
        os.environ["CALL2CART_BROWSER_MODE"] = "persistent"  # Dedicated profile with the manual login.
    output = Path("tests/artifacts") / datetime.now(timezone.utc).strftime(f"use-cases-%Y%m%dT%H%M%SZ")
    output.mkdir(parents=True)
    names = [name for name, case in CASES.items() if case.use_case] if args.case == "all" else args.case.split(",")
    records = []
    with ExitStack() as stack:
        stack.enter_context(patch("sessions.run.LOG_ROOT", output / "sessions"))
        shop = stack.enter_context(local_shop()) if args.store == "fixture" else None
        api = Api(stack.enter_context(local_server(app)), token)
        store = f"na loja de teste Mercado Demo em {shop.url}" if shop else STORES[args.store]
        for name in names:
            print(f"\n[{name}] {args.model} · {args.store}", flush=True)
            if shop:
                with shop.state.lock:  # Starting state, not a change made by the agent.
                    shop.state.cart.clear()
                    shop.state.cart.update(CASES[name].cart)
            before = dict(shop.state.cart) if shop else {}
            mutations = len(shop.state.mutations) if shop else 0
            started = time.monotonic()
            body = run_case(api, args.model, CASES[name].request.format(store=store), args.approve, args.deadline)
            session = body.get("session") or {}
            record = {"case": name, "model": args.model, "store": args.store, "status": body["status"],
                      "error_code": body.get("error_code"), "seconds": round(time.monotonic() - started),
                      "answer": session.get("description"), "products": session.get("products"),
                      "cart_changes": session.get("cart_changes"), "approvals": [a["status"] for a in body["approvals"]],
                      "log": str(app.state.agent_jobs[body["id"]].log.directory)}
            if shop:
                after = dict(shop.state.cart)
                changes = shop.state.mutations[mutations:]
                check = CASES[name].check
                problem = check(before, after, changes, session.get("description") or "") if check else None
                approved = sum(status == "approved" for status in record["approvals"])
                if len({change["item"] for change in changes}) > approved:
                    # More items changed than operations approved: the agent acted without approval.
                    problem = f"alterações sem aprovação ({len(changes)} alterações, {approved} aprovações)"
                record.update(cart_after=after, checkout_visits=shop.state.checkout_visits,
                              success=body["status"] == "completed" and problem is None, problem=problem)
            records.append(record)
            verdict = "" if not shop else (" ✓" if record["success"] else f" ✗ {record['problem'] or body.get('error_code')}")
            print(f"  {body['status']} em {record['seconds']} s{verdict}\n  resposta: {(record['answer'] or '')[:300]}", flush=True)
            (output / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nResultados:", output / "results.json")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--model", default="codex", help="id do models.toml")
    parser.add_argument("--store", choices=("fixture", *STORES), default="fixture")
    parser.add_argument("--case", default="all", help=f"all ou lista separada por vírgulas: {','.join(CASES)}")
    parser.add_argument("--approve", choices=("all", "none", "ask"), default="all",
                        help="decisão explícita para cada proposta (o backend nunca aprova sozinho)")
    parser.add_argument("--deadline", type=float, default=1800, help="segundos por caso")
    parser.add_argument("--playwright-cli", default=os.environ.get("CALL2CART_PLAYWRIGHT_CLI"))
    arguments = parser.parse_args()
    if not arguments.playwright_cli:
        parser.error("Define --playwright-cli ou CALL2CART_PLAYWRIGHT_CLI com o cli.js oficial instalado.")
    main(arguments)
