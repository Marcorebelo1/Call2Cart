"""Opt-in web UI fixture: real Codex API + account-free shop, bound to loopback only.

The static Expo web export is served from the same origin as an allowlisted API
proxy, so this test needs no production CORS changes. Its public fixture token
has no value outside this temporary test server. Never use real store accounts.
"""

import argparse
import json
import os
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from api.main import app
from tests.fixtures.shop import local_shop
from tests.support.http_server import local_server


def main(cli: str, export: Path):
    if not (export / "index.html").is_file():
        raise ValueError("Exporta primeiro o bundle web Expo.")
    os.environ.update(CALL2CART_API_TOKEN="local-fixture-only", CALL2CART_PLAYWRIGHT_CLI=cli,
                      CALL2CART_CODEX_BROWSER_MODE="persistent")
    with patch("api.routes.agent.LOG_ROOT", Path("tests/artifacts/mobile-web-sessions")), tempfile.TemporaryDirectory(prefix="call2cart-mobile-test-") as temporary, local_shop() as shop, local_server(app) as backend:
        os.environ["CALL2CART_CODEX_BROWSER_PROFILE_DIR"] = str(Path(temporary) / "profile")
        shop_url, cart, mutations = shop.url, shop.state.cart, shop.state.mutations
        stopped = threading.Event()

        class Handler(SimpleHTTPRequestHandler):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, directory=str(export), **kwargs)

            def log_message(self, *args):
                pass

            def proxy(self):
                body = self.rfile.read(int(self.headers.get("Content-Length", 0))) if self.command == "POST" else None
                req = Request(backend + self.path, data=body, method=self.command,
                              headers={"Authorization": self.headers.get("Authorization", ""), "Content-Type": "application/json"})
                try:
                    response = urlopen(req, timeout=15)
                except HTTPError as error:
                    response = error
                with response:
                    content = response.read()
                    self.send_response(response.code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)

            def do_GET(self):
                path = urlsplit(self.path).path
                if path == "/__test/state":
                    data = json.dumps({"fixture": True, "shop_url": shop_url, "cart": cart, "mutations": mutations}).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(data)
                elif path.startswith("/agent/codex/sessions") or path == "/health":
                    self.proxy()
                else:
                    if path != "/" and (export / (path.lstrip("/") + ".html")).is_file():
                        self.path = path + ".html"
                    super().do_GET()

            def do_POST(self):
                if self.path == "/__test/stop":
                    self.send_response(204)
                    self.end_headers()
                    stopped.set()
                elif self.path.startswith("/agent/codex/sessions"):
                    self.proxy()
                else:
                    self.send_error(404)

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        print(json.dumps({"ui": f"http://127.0.0.1:{server.server_port}", "shop": shop_url,
                          "fixture_token": "local-fixture-only"}), flush=True)
        try:
            while not stopped.wait(1):
                pass
        finally:
            print(json.dumps({"cart": cart, "mutations": mutations}), flush=True)
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--playwright-cli", required=True)
    parser.add_argument("--export", type=Path, default=Path("../mobile/.expo/codex-integration-export"))
    args = parser.parse_args()
    main(args.playwright_cli, args.export.resolve())
