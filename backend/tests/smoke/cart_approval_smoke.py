"""Opt-in real Codex/MCP tests against a local shop without accounts or purchases."""

import argparse
import asyncio
import json
import os
import secrets
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from api.main import app
from tests.fixtures.shop import CATALOG, local_shop
from tests.support.http_server import local_server


A, B, C = "leite-mg-1", "arroz-agulha-1", "massa-esparguete-05"
PRODUCTS = {key: CATALOG[key].name for key in (A, B, C)}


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
                assert any("Mercado Demo" in getattr(part, "text", "") for part in snapshot.content)
                response = await client.call_tool("cart_request_approval", {"proposal": {
                    "shop": "Loja local", "operation": "add", "product_name": PRODUCTS[A], "quantity": 1}})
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
        url, cart, mutations = shop.url, shop.state.cart, shop.state.mutations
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
                        log = app.state.codex_jobs[body["id"]].log
                        record["metrics"] = json.loads((log.detail / "sessao.json").read_text(encoding="utf-8"))
                        timeline = (log.directory / "resumo.md").read_text(encoding="utf-8")
                        assert "## Passos" in timeline and "## Resultado" in timeline
                        assert "Aprovação pedida" in timeline if seen else True
                        labels = {"approved": "aprovada", "rejected": "rejeitada", "expired": "expirou", "cancelled": "cancelada"}
                        for approval in body["approvals"]:
                            assert f"Aprovação {labels[approval['status']]}" in timeline
                        steps = [json.loads(line) for line in (log.detail / "passos.jsonl").read_text(encoding="utf-8").splitlines()]
                        assert sum(step["type"] == "tool" for step in steps) == record["metrics"]["mcp_calls"]
                        record["session_log"] = str(log.directory)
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
                first = run("approve_reject_continue", f"Adiciona por esta ordem uma unidade de {PRODUCTS[A]}, uma de {PRODUCTS[B]} e uma de {PRODUCTS[C]}. Trata cada artigo separadamente, pede a aprovação lógica e verifica o carrinho após cada execução. Se um for rejeitado, continua para o seguinte. No fim distingue aprovados e rejeitados.",
                            [True, False, True], first_wait=1 if quick else 100)
                assert cart == {A: 1, C: 1}, cart
                assert [entry["proposal"]["product_name"] for entry in first["approvals"]] == list(PRODUCTS.values())
                if structured_results:
                    assert {p["url"] for p in first["summary"]["products"]} == {url + "produto/" + p for p in PRODUCTS}
                    assert [(c["operation"], c["name"], c["quantity_after"]) for c in first["summary"]["cart_changes"]] == [("add", PRODUCTS[A], 1), ("add", PRODUCTS[C], 1)]
                quantity = run("set_quantity", f"Altera a quantidade total de {PRODUCTS[A]} para 3 unidades com uma única aprovação lógica e verifica a quantidade final.", [True])
                if structured_results:
                    assert quantity["summary"]["cart_changes"][0]["quantity_after"] == 3
                assert cart == {A: 3, C: 1}, cart
                removed = run("remove", f"Remove do carrinho a linha {PRODUCTS[C]}, com aprovação, e verifica o resultado.", [True])
                if structured_results:
                    assert removed["summary"]["cart_changes"][0]["operation"] == "remove"
                assert cart == {A: 3}, cart
                cleared = run("clear", "Esvazia o carrinho, com uma aprovação para a operação completa, e verifica o estado vazio.", [True])
                if structured_results:
                    assert cleared["summary"]["cart_changes"][0]["operation"] == "clear"
                assert cart == {}, cart
            if not quick and case in {"full", "remaining", "expiry"}:
                run("real_expiry", f"Adiciona uma unidade de {PRODUCTS[B]}. Pede aprovação; se expirar, não repitas a proposta nem executes a alteração. Termina indicando o resultado.", expiry=True)
                assert cart == {}, cart
            if case in {"full", "remaining", "cancellation"}:
                run("cancel_waiting", f"Adiciona uma unidade de {PRODUCTS[A]}, pedindo aprovação antes da alteração.", cancel=True)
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
            print("Loja local sem contas:", shop.url, flush=True)
            input("Prime Enter para encerrar a loja de teste. ")
    else:
        if not args.playwright_cli:
            parser.error("Define --playwright-cli ou CALL2CART_PLAYWRIGHT_CLI com o cli.js oficial instalado.")
        main(args.playwright_cli, args.quick, args.case, args.structured_results)
