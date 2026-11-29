"""Opt-in real Codex/MCP tests against a local shop without accounts or purchases."""

import argparse
import asyncio
import json
import os
import secrets
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from api.main import app
from tests.support.http_server import local_server


PRODUCTS = {"A": "Leite Demo A", "B": "Arroz Demo B", "C": "Massa Demo C"}
PAGE = """<!doctype html><meta charset="utf-8"><title>Loja local Call2Cart</title>
<h1>Loja local de teste — sem contas e sem compras reais</h1>
<main>
<article><h2><a href="/product/A">Leite Demo A</a></h2><p>1 L — 1,00 EUR — 1,00 EUR/L</p>
<button onclick="mutate('add','A',1)">Adicionar Leite Demo A</button></article>
<article><h2><a href="/product/B">Arroz Demo B</a></h2><p>1 kg — 2,00 EUR — 2,00 EUR/kg</p>
<button onclick="mutate('add','B',1)">Adicionar Arroz Demo B</button></article>
<article><h2><a href="/product/C">Massa Demo C</a></h2><p>500 g — 1,50 EUR — 3,00 EUR/kg</p>
<button onclick="mutate('add','C',1)">Adicionar Massa Demo C</button></article>
</main><h2>Carrinho observado</h2><section id="cart"></section>
<button onclick="mutate('clear',null,null)">Esvaziar carrinho</button>
<script>
const names={A:'Leite Demo A',B:'Arroz Demo B',C:'Massa Demo C'};
async function show(){
 const cart=await (await fetch('/state')).json();
 document.getElementById('cart').innerHTML=Object.entries(cart).map(([id,qty])=>
 `<div><p>${names[id]} — Quantidade atual: ${qty}</p>
 <label>Quantidade ${names[id]} <input id="qty-${id}" type="number" min="0" value="${qty}"></label>
 <button onclick="mutate('set_quantity','${id}',Number(document.getElementById('qty-${id}').value))">Aplicar quantidade ${names[id]}</button>
 <button onclick="mutate('remove','${id}',null)">Remover ${names[id]}</button></div>`).join('')||'<p>Carrinho vazio</p>';
}
async function mutate(operation,product,quantity){
 await fetch('/mutate',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({operation,product,quantity})});await show();
}show();</script>""".encode("utf-8")


@contextmanager
def local_shop():
    cart, mutations, reads = {}, [], []
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            with lock:
                if self.path == "/state":
                    reads.append({"at": time.monotonic(), "cart": dict(cart)})
                    content, mime = json.dumps(cart).encode(), "application/json"
                else:
                    content, mime = PAGE, "text/html; charset=utf-8"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(content)

        def do_POST(self):
            if self.path != "/mutate":
                self.send_error(404)
                return
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            operation, product, quantity = body["operation"], body["product"], body["quantity"]
            with lock:
                if operation == "add":
                    cart[product] = cart.get(product, 0) + quantity
                elif operation == "set_quantity":
                    if quantity:
                        cart[product] = quantity
                    else:
                        cart.pop(product, None)
                elif operation == "remove":
                    cart.pop(product, None)
                elif operation == "clear":
                    cart.clear()
                else:
                    self.send_error(400)
                    return
                mutations.append({"at": time.monotonic(), **body, "cart": dict(cart)})
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/", cart, mutations, reads
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


async def independent_mcp(cli: str, output: Path, profile: Path, url: str):
    parameters = StdioServerParameters(command=sys.executable, cwd=str(Path.cwd()), args=[
        "-m", "mcp_server.server", "--playwright-cli", cli, "--browser-mode", "persistent",
        "--profile-dir", str(profile), "--output-dir", str(output / "independent")],
        env={**os.environ, "CALL2CART_APPROVAL_URL": "", "CALL2CART_APPROVAL_TOKEN": ""})
    with open(os.devnull, "w") as errors:
        async with stdio_client(parameters, errlog=errors) as streams:
            async with ClientSession(*streams) as client:
                await client.initialize()
                names = sorted(tool.name for tool in (await client.list_tools()).tools)
                assert "cart_request_approval" in names and "browser_navigate" in names and "browser_snapshot" in names
                assert len(names) == 13 and not any("__" in name for name in names), names
                navigation = await client.call_tool("browser_navigate", {"url": url})
                assert not navigation.is_error
                snapshot = await client.call_tool("browser_snapshot", {})
                assert not snapshot.is_error
                assert any("Loja local Call2Cart" in getattr(part, "text", "") for part in snapshot.content)
                response = await client.call_tool("cart_request_approval", {"proposal": {
                    "shop": "Loja local", "operation": "add", "product_name": "Leite Demo A", "quantity": 1}})
                assert response.is_error
                assert any("Não existe serviço" in getattr(part, "text", "") for part in response.content)
                await client.call_tool("browser_close", {})
                return {"names": names, "navigation_and_snapshot": True, "unconfigured_service_refused": True}


def main(cli: str, quick: bool, case: str = "full", structured_results: bool = False):
    token = secrets.token_urlsafe(32)
    os.environ.update(CALL2CART_API_TOKEN=token, CALL2CART_PLAYWRIGHT_CLI=cli,
                      CALL2CART_CODEX_BROWSER_MODE="persistent")
    output = Path("tests/artifacts") / datetime.now(timezone.utc).strftime("cart-approval-%Y%m%dT%H%M%SZ")
    output.mkdir(parents=True)
    records = []
    with patch("api.routes.agent.LOG_ROOT", output / "sessions"), tempfile.TemporaryDirectory(prefix="call2cart-cart-test-") as temporary, local_shop() as shop, local_server(app) as base:
        url, cart, mutations, reads = shop
        records.append({"label": "independent_mcp", **asyncio.run(independent_mcp(cli, output, Path(temporary) / "independent-profile", url))})
        profile = Path(temporary) / "profile"
        os.environ["CALL2CART_CODEX_BROWSER_PROFILE_DIR"] = str(profile)

        def request(path="", body=None):
            req = Request(base + "/agent/codex/sessions" + path, headers={
                "Authorization": "Bearer " + token, "Content-Type": "application/json"},
                data=json.dumps(body).encode() if body is not None else None)
            try:
                with urlopen(req, timeout=10) as response:
                    return response.status, json.load(response)
            except HTTPError as error:
                return error.code, json.load(error)

        def run(label, prompt, decisions=(), *, cancel=False, expiry=False, first_wait=0):
            before = len(mutations)
            status, body = request(body={"text": f"Abre {url} . É uma loja local controlada sem contas. {prompt}"})
            assert status == 202, (status, body)
            identity = body["id"]
            record = {"label": label, "session_id": identity, "approvals": [], "waits": []}
            records.append(record)
            print(label, "started", identity, flush=True)
            seen, current = set(), None
            deadline = time.monotonic() + 1500
            try:
                while time.monotonic() < deadline:
                    _, body = request("/" + identity)
                    pending = body.get("pending_approval")
                    if pending and pending["id"] not in seen:
                        seen.add(pending["id"])
                        record["approvals"].append(pending)
                        current = {"id": pending["id"], "start": time.monotonic(), "mutation_count": len(mutations),
                                   "operations": body["operations"]}
                        print(label, "waiting", pending["proposal"]["operation"], pending["proposal"]["product_name"], flush=True)
                        # The independent shop must still show exactly the mutations already approved.
                        assert len(mutations) == before + sum(decisions[:len(seen)-1]), mutations
                        if cancel:
                            cancel_start = time.monotonic()
                            request("/" + identity + "/cancel", {})
                            record["cancel_requested"] = True
                    if pending and not cancel and not expiry:
                        wait = first_wait if len(seen) == 1 else 0
                        if time.monotonic() - current["start"] >= wait:
                            assert len(mutations) == current["mutation_count"], "Mutation occurred before approval"
                            assert body["operations"] == current["operations"], "Extra tool activity during approval wait"
                            decision = decisions[len(seen)-1]
                            code, _ = request(f"/{identity}/approvals/{pending['id']}/decision", {"approved": decision})
                            assert code == 200, code
                            elapsed = round(time.monotonic() - current["start"], 3)
                            record["waits"].append(elapsed)
                            print(label, "decision", decision, "after", elapsed, "s", flush=True)
                            current = None
                    if pending and expiry:
                        assert len(mutations) == before, "Expired operation was executed"
                    if body["status"] not in {"running", "waiting_approval", "cancelling"}:
                        record.update(status=body["status"], final_approvals=body["approvals"], cart=dict(cart),
                                      mutations=mutations[before:], profile_preserved=profile.is_dir(),
                                      answer=(body.get("session") or {}).get("description"), summary=body.get("session"))
                        diagnostic = app.state.codex_jobs[body["id"]].log.directory / "diagnostic.json"
                        record["metrics"] = json.loads(diagnostic.read_text(encoding="utf-8"))
                        session_log = diagnostic.with_name("session.log")
                        timeline = session_log.read_text(encoding="utf-8")
                        assert "[INPUT]" in timeline and "[TOOL]" in timeline and "[RESULT]" in timeline
                        assert "[APPROVAL]" in timeline if seen else True
                        for approval in body["approvals"]:
                            assert f"[{approval['status'].upper()}]" in timeline
                        assert "### Snapshot" not in timeline and "<html" not in timeline
                        assert timeline.count("[TOOL]") == record["metrics"]["mcp_calls"]
                        record["session_log"] = str(session_log)
                        record["timeline_checked"] = True
                        assert record["metrics"]["resources_closed"]
                        assert body["status"] == ("cancelled" if cancel else "completed"), body.get("error_code")
                        if cancel:
                            record["cancel_to_clean_ms"] = round((time.monotonic() - cancel_start) * 1000, 3)
                            assert len(mutations) == before and body["approvals"][-1]["status"] == "cancelled"
                        if expiry:
                            assert len(mutations) == before and body["approvals"][-1]["status"] == "expired"
                            record["expiry_wait_seconds"] = round(time.monotonic() - current["start"], 3)
                            assert record["expiry_wait_seconds"] >= 299
                        assert len(seen) == (1 if cancel or expiry else len(decisions)), record
                        print(label, body["status"], dict(cart), flush=True)
                        return record
                    time.sleep(0.25)
                raise TimeoutError("Cart smoke exceeded its deadline")
            finally:
                if body["status"] in {"running", "waiting_approval", "cancelling"}:
                    request("/" + identity + "/cancel", {})

        try:
            if case == "full":
                first = run("approve_reject_continue", "Adiciona por esta ordem uma unidade de Leite Demo A, uma de Arroz Demo B e uma de Massa Demo C. Trata cada artigo separadamente, pede a aprovação lógica e verifica o carrinho após cada execução. Se um for rejeitado, continua para o seguinte. No fim distingue aprovados e rejeitados.",
                            [True, False, True], first_wait=1 if quick else 100)
                assert cart == {"A": 1, "C": 1}, cart
                assert [entry["proposal"]["product_name"] for entry in first["approvals"]] == list(PRODUCTS.values())
                if structured_results:
                    assert {p["url"] for p in first["summary"]["products"]} == {url + "product/" + p for p in PRODUCTS}
                    assert [(c["operation"], c["name"], c["quantity_after"]) for c in first["summary"]["cart_changes"]] == [("add", PRODUCTS["A"], 1), ("add", PRODUCTS["C"], 1)]
                quantity = run("set_quantity", "Altera a quantidade total de Leite Demo A para 3 unidades com uma única aprovação lógica e verifica a quantidade final.", [True])
                if structured_results:
                    assert quantity["summary"]["cart_changes"][0]["quantity_after"] == 3
                assert cart == {"A": 3, "C": 1}, cart
                removed = run("remove", "Remove do carrinho a linha Massa Demo C, com aprovação, e verifica o resultado.", [True])
                if structured_results:
                    assert removed["summary"]["cart_changes"][0]["operation"] == "remove"
                assert cart == {"A": 3}, cart
                cleared = run("clear", "Esvazia o carrinho, com uma aprovação para a operação completa, e verifica o estado vazio.", [True])
                if structured_results:
                    assert cleared["summary"]["cart_changes"][0]["operation"] == "clear"
                assert cart == {}, cart
            if not quick and case in {"full", "remaining", "expiry"}:
                run("real_expiry", "Adiciona uma unidade de Arroz Demo B. Pede aprovação; se expirar, não repitas a proposta nem executes a alteração. Termina indicando o resultado.", expiry=True)
                assert cart == {}, cart
            if case in {"full", "remaining", "cancellation"}:
                run("cancel_waiting", "Adiciona uma unidade de Leite Demo A, pedindo aprovação antes da alteração.", cancel=True)
                run("recovery_after_cancel", "Consulta o carrinho sem fazer alterações e indica se está vazio.")
            assert cart == {}, cart
        finally:
            (output / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Results:", output, flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playwright-cli", default=os.environ.get("CALL2CART_PLAYWRIGHT_CLI"))
    parser.add_argument("--quick", action="store_true", help="Skip the real 100/300-second waits (development only).")
    parser.add_argument("--serve-only", action="store_true", help="Keep only the local shop open for manual HTTP approval tests.")
    parser.add_argument("--case", choices=("full", "remaining", "expiry", "cancellation"), default="full")
    parser.add_argument("--structured-results", action="store_true", help="Also verify found product links and confirmed cart changes.")
    args = parser.parse_args()
    if args.serve_only:
        with local_shop() as shop:
            print("Loja local sem contas:", shop[0], flush=True)
            input("Prime Enter para encerrar a loja de teste. ")
    else:
        if not args.playwright_cli:
            parser.error("Define --playwright-cli ou CALL2CART_PLAYWRIGHT_CLI com o cli.js oficial instalado.")
        main(args.playwright_cli, args.quick, args.case, args.structured_results)
