"""Real profile tests on a controlled local page. No real accounts or store data."""

import argparse
import asyncio
import json
import os
import secrets
import subprocess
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
from mcp_server.browser.profile import ProfileLease
from tests.support.http_server import local_server


PAGE = b"""<!doctype html><meta charset="utf-8"><title>Call2Cart profile test</title>
<h1>Local profile test - no account</h1>
<label>Valor de teste <input id="value"></label><button id="save">Guardar teste</button>
<p id="state"></p><script>
function show() {
 const present=localStorage.getItem('call2cart-profile-test')==='call2cart-demo';
 document.getElementById('state').textContent=present?'MARCADOR_CONFIRMADO':'MARCADOR_AUSENTE';
 fetch('/observed',{method:'POST',body:JSON.stringify({present})});
}
document.getElementById('save').onclick=()=>{
 localStorage.setItem('call2cart-profile-test',document.getElementById('value').value);show();
};show();</script>"""


@contextmanager
def fixture_page():
    observations = []
    entered, release = threading.Event(), threading.Event()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.path == "/slow":
                entered.set()
                release.wait(30)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(PAGE)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_POST(self):
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            observations.append(data.get("present") is True)
            self.send_response(204)
            self.end_headers()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/", observations, entered, release
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()


async def occupied_browser(cli: str, profile: Path, url: str, output: Path):
    @contextmanager
    def errors():
        with open(os.devnull, "w") as stream:
            yield stream

    def parameters(label):
        return StdioServerParameters(command=sys.executable, cwd=str(Path.cwd()), args=[
            "-m", "mcp_server.server", "--browser-mode", "persistent", "--profile-dir", str(profile),
            "--playwright-cli", cli, "--output-dir", str(output / label)])

    with ProfileLease(profile), errors() as err:
        async with stdio_client(parameters("holder"), errlog=err) as streams:
            async with ClientSession(*streams) as holder:
                await holder.initialize()
                result = await holder.call_tool("browser_navigate", {"url": url})
                assert not result.is_error
                initial = await holder.call_tool("browser_snapshot", {})
                initial_text = "\n".join(getattr(part, "text", "") for part in initial.content)
                expected = "MARCADOR_CONFIRMADO" if "MARCADOR_CONFIRMADO" in initial_text else "MARCADOR_AUSENTE"
                assert expected in initial_text
                try:
                    async with stdio_client(parameters("contender"), errlog=err) as other_streams:
                        async with ClientSession(*other_streams) as contender:
                            await contender.initialize()
                            result = await contender.call_tool("browser_navigate", {"url": url})
                            assert result.is_error
                            assert any("ocupado" in getattr(part, "text", "") for part in result.content)
                    result = await holder.call_tool("browser_snapshot", {})
                    assert not result.is_error
                    assert any(expected in getattr(part, "text", "") for part in result.content)
                    return {"native_browser_conflict": True, "first_browser_unchanged": True}
                finally:
                    await holder.call_tool("browser_close", {})


def preparation_smoke(cli: str):
    with tempfile.TemporaryDirectory(prefix="call2cart-preparation-test-") as temporary, fixture_page() as fixture:
        start = time.perf_counter()
        result = subprocess.run([sys.executable, "-m", "mcp_server.browser.prepare", "--profile-dir",
                                 str(Path(temporary) / "profile"), "--playwright-cli", cli, "--url", fixture[0]],
                                input="\n", capture_output=True, text=True, encoding="utf-8", timeout=90)
        assert result.returncode == 0, "Preparation helper failed"
        assert "Browser aberto." in result.stdout and "Browser e MCP encerrados." in result.stdout
        report = {"headed_preparation": True, "manual_login": "pending", "exit_code": result.returncode,
                  "duration_ms": round((time.perf_counter() - start) * 1000), "local_page_observed": bool(fixture[1])}
        Path("tests/artifacts/browser-preparation-test.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps(report), flush=True)


def main(cli: str):
    token = secrets.token_urlsafe(32)
    os.environ["CALL2CART_API_TOKEN"] = token
    os.environ["CALL2CART_PLAYWRIGHT_CLI"] = cli
    output = Path("tests/artifacts") / datetime.now(timezone.utc).strftime("browser-profile-%Y%m%dT%H%M%SZ")
    output.mkdir(parents=True)
    records = []
    with patch("api.routes.agent.LOG_ROOT", output / "sessions"), tempfile.TemporaryDirectory(prefix="call2cart-profile-test-") as temporary, fixture_page() as fixture, local_server(app) as base:
        profile = Path(temporary) / "profile"
        url, observations, entered, release = fixture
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

        def run(label, mode, prompt, *, cancel=False):
            os.environ["CALL2CART_CODEX_BROWSER_MODE"] = mode
            before = len(observations)
            status, body = request(body={"text": prompt})
            assert status == 202
            identity = body["id"]
            print(label, "started", flush=True)
            cancelled = False
            deadline = time.monotonic() + 920
            while time.monotonic() < deadline:
                _, body = request("/" + identity)
                if cancel and entered.is_set() and not cancelled:
                    request("/" + identity + "/cancel", {})
                    cancel_start = time.monotonic()
                    cancelled = True
                    release.set()
                if body["status"] not in {"running", "cancelling"}:
                    diagnostic = json.loads((app.state.codex_jobs[body["id"]].log.directory / "diagnostic.json").read_text(encoding="utf-8"))
                    record = {"label": label, "status": body["status"], "observations": observations[before:],
                              "metrics": diagnostic, "profile_exists": profile.is_dir()}
                    if cancelled:
                        record["cancel_to_clean_ms"] = round((time.monotonic() - cancel_start) * 1000, 3)
                    records.append(record)
                    assert diagnostic["resources_closed"]
                    assert body["status"] == ("cancelled" if cancel else "completed"), body.get("error_code")
                    if cancel:
                        assert cancelled
                    print(label, body["status"], record["observations"], flush=True)
                    return record
                time.sleep(0.15)
            raise TimeoutError("Profile smoke timed out")

        try:
            empty = run("isolated_before", "isolated", f"Abre {url} e lê o estado apresentado. Não escrevas nem guardes nada. Responde só MARCADOR_CONFIRMADO ou MARCADOR_AUSENTE, conforme observado.")
            assert empty["observations"] and not any(empty["observations"])
            saved = run("persistent_write", "persistent", f"Abre {url} . É uma página local controlada, sem contas. Para testar o perfil, escreve call2cart-demo no campo Valor de teste e prime Guardar teste. Confirma o estado observado, sem executar código ou usar outros sites.")
            assert True in saved["observations"], "The page did not observe a saved marker."
            reused = run("persistent_read_new_task", "persistent", f"Abre {url} numa nova tarefa e lê o estado. Não escrevas nem guardes nada. Responde só MARCADOR_CONFIRMADO ou MARCADOR_AUSENTE, conforme observado.")
            assert reused["observations"] and all(reused["observations"])
            isolated = run("isolated_after", "isolated", f"Abre {url} e lê o estado. Não escrevas nem guardes nada. Responde só MARCADOR_CONFIRMADO ou MARCADOR_AUSENTE, conforme observado.")
            assert isolated["observations"] and not any(isolated["observations"])
            run("persistent_cancel", "persistent", f"Abre {url}slow e descreve brevemente a página quando carregar.", cancel=True)
            recovered = run("persistent_after_cancel", "persistent", f"Abre {url} e lê o estado, sem escrever nem guardar. Responde só MARCADOR_CONFIRMADO ou MARCADOR_AUSENTE.")
            assert recovered["observations"] and all(recovered["observations"])
            conflict = asyncio.run(occupied_browser(cli, profile, url, output / "conflict"))
            records.append({"label": "occupied_browser", **conflict})
            print("native profile conflict confirmed", flush=True)
        finally:
            (output / "results.json").write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
            print("Results:", output, flush=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playwright-cli", required=True)
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--conflict-only", action="store_true")
    args = parser.parse_args()
    if args.prepare_only:
        preparation_smoke(args.playwright_cli)
    elif args.conflict_only:
        with tempfile.TemporaryDirectory(prefix="call2cart-conflict-test-") as root, fixture_page() as fixture:
            result = asyncio.run(occupied_browser(args.playwright_cli, Path(root) / "profile", fixture[0],
                                                  Path("tests/artifacts/profile-conflict-final")))
            print(json.dumps(result))
    else:
        main(args.playwright_cli)
