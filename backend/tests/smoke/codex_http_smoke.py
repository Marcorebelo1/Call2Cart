"""Opt-in real HTTP → app-server → MCP tests; public browsing only."""

import argparse
import json
import os
import secrets
import signal
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from api.main import app
from tests.support.http_server import local_server


def main(cli: str | None, cancel_only: bool = False):
    token = secrets.token_urlsafe(32)
    os.environ["CALL2CART_API_TOKEN"] = token
    if cli:
        os.environ["CALL2CART_PLAYWRIGHT_CLI"] = cli
    output = Path("tests/artifacts") / datetime.now(timezone.utc).strftime("codex-http-%Y%m%dT%H%M%SZ")
    output.mkdir(parents=True)
    results = []
    with patch("api.routes.agent.LOG_ROOT", output / "sessions"), local_server(app) as base:
        def request(path="", body=None):
            req = Request(base + "/agent/codex/sessions" + path,
                          data=json.dumps(body).encode() if body is not None else None,
                          headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
            start = time.perf_counter()
            try:
                with urlopen(req, timeout=10) as response:
                    return response.status, json.load(response), round((time.perf_counter()-start)*1000, 3)
            except HTTPError as error:
                return error.code, json.load(error), round((time.perf_counter()-start)*1000, 3)

        def start(label, text):
            status, body, latency = request(body={"text": text})
            assert status == 202, (label, status)
            result = {"label": label, "id": body["id"], "post_latency_ms": latency,
                      "polls": 0, "observed": [], "max_get_latency_ms": 0}
            results.append(result)
            print(label, "202", latency, "ms", flush=True)
            return result

        def poll(result, *, cancel=False, crash=False):
            deadline = time.monotonic() + 920
            seen = set()
            acted = False
            while time.monotonic() < deadline:
                status, body, latency = request("/" + result["id"])
                assert status == 200
                result["polls"] += 1
                result["max_get_latency_ms"] = max(result["max_get_latency_ms"], latency)
                for operation in body["operations"]:
                    identity = (operation["id"], operation["status"])
                    if identity not in seen:
                        seen.add(identity)
                        result["observed"].append(operation)
                        print(result["label"], operation["status"], operation["description"], flush=True)
                assert len({op["id"] for op in body["operations"]}) == len(body["operations"])
                metrics_file = app.state.codex_jobs[body["id"]].log.directory / "playwright" / "metrics.jsonl"
                proxy_running = False
                if cancel and metrics_file.exists():
                    lines = metrics_file.read_text(encoding="utf-8").splitlines()
                    if lines:
                        try:
                            proxy_running = json.loads(lines[-1]).get("event") == "tool_started"
                        except json.JSONDecodeError:
                            pass
                if cancel and not acted and proxy_running:
                    _, response, latency = request("/" + result["id"] + "/cancel", body={})
                    result["cancel_response"] = response["status"]
                    result["cancel_during_proxy_call"] = True
                    result["cancel_started"] = time.monotonic()
                    acted = True
                if crash and not acted:
                    # Kill only the app-server started by this test's HTTP session.
                    job = app.state.codex_jobs[result["id"]]
                    if job.client and job.client.process:
                        os.kill(job.client.process.pid, signal.SIGTERM)
                        acted = True
                if body["status"] not in {"running", "cancelling"}:
                    result["status"] = body["status"]
                    result["answer"] = (body.get("session") or {}).get("description")
                    diagnostic = app.state.codex_jobs[body["id"]].log.directory / "diagnostic.json"
                    # Terminal state and diagnostics are written on the same event-loop tick.
                    result["metrics"] = json.loads(diagnostic.read_text(encoding="utf-8"))
                    assert result["metrics"]["resources_closed"]
                    if cancel:
                        assert acted, "Task completed before a running tool could be cancelled."
                        result["cancel_to_clean_ms"] = round((time.monotonic()-result.pop("cancel_started"))*1000, 3)
                    print(result["label"], body["status"], flush=True)
                    return
                time.sleep(0.15)
            raise TimeoutError("HTTP smoke exceeded the task deadline")

        try:
            if cancel_only:
                cancellation = start("cancellation_in_proxy", "Pesquisa leite meio-gordo no Continente e apresenta opções com preço e quantidade.")
                poll(cancellation, cancel=True)
                assert cancellation["status"] == "cancelled"
                recovery = start("recovery", "Responde apenas: Recursos libertados. Não uses ferramentas neste teste.")
                poll(recovery)
                assert recovery["status"] == "completed"
                return
            initialization = start("initialization", "Responde apenas: Ligação Call2Cart confirmada. Não uses ferramentas neste teste.")
            poll(initialization)
            assert initialization["status"] == "completed"
            search = start("continente", "Pesquisa leite meio-gordo no Continente e apresenta três opções com preço e quantidade.")
            status, _, _ = request(body={"text": "Segundo pedido concorrente."})
            assert status == 409
            search["concurrent_status"] = status
            poll(search)
            assert search["status"] == "completed" and search["metrics"]["mcp_calls"] > 0
            cancellation = start("cancellation", "Pesquisa leite meio-gordo no Continente e compara opções públicas com preço e quantidade.")
            poll(cancellation, cancel=True)
            assert cancellation["status"] == "cancelled"
            failure = start("process_failure", "Responde apenas: teste de comunicação.")
            poll(failure, crash=True)
            assert failure["status"] == "error"
            recovery = start("recovery", "Responde apenas: Recursos libertados. Não uses ferramentas neste teste.")
            poll(recovery)
            assert recovery["status"] == "completed"
            generalization = start("pingo_doce", "Pesquisa leite meio-gordo no website do Pingo Doce e apresenta até três opções com preço e quantidade observados.")
            poll(generalization)
            assert generalization["status"] == "completed" and generalization["metrics"]["mcp_calls"] > 0
        finally:
            (output / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Resultados:", output, flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playwright-cli")
    parser.add_argument("--cancel-only", action="store_true")
    args = parser.parse_args()
    main(args.playwright_cli, args.cancel_only)
