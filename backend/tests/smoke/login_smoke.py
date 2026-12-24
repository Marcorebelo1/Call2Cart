"""Smoke do login pelo agente no site fictício (controlled_store/login/site.py).

    cd backend
    .\\.venv\\Scripts\\python.exe -u -m tests.smoke.login_smoke [--code] [--headed]

Runs the real loop: the Ollama model from login.toml, the login MCP server and
Playwright, on a throwaway profile (never the persistent one). The "person"
is simulated: it sends the code when asked and answers a human check without
touching the page. Evidence comes from the site, not from the model.
"""

import argparse
import asyncio
import json
import os
import sys
from tempfile import TemporaryDirectory

from agents.llm.ollama import DEFAULT_URL, OllamaClient
from agents.login.agent import LoginAgent
from agents.login.config import load_config
from agents.login.values import LoginValues
from controlled_store.login.site import LoginSite, running


IDENTIFIER, PASSWORD, CODE = "teste.login@example.test", "Fixture-Pw-73", "604217"


async def main(code: bool, headed: bool) -> int:
    config = load_config()
    site = LoginSite(IDENTIFIER, PASSWORD, code=CODE if code else None)
    values = LoginValues(IDENTIFIER, PASSWORD)
    asked = []

    async def person(kind, reason):
        asked.append(kind)
        if kind == "code":
            values.code = CODE
        return True

    steps = []
    with TemporaryDirectory(prefix="call2cart-login-smoke-") as profile, running(site) as url:
        command = [sys.executable, "-m", "mcp_server.login.server", "--store-url", url, "--profile-dir", profile]
        if os.environ.get("CALL2CART_PLAYWRIGHT_CLI"):
            command += ["--playwright-cli", os.environ["CALL2CART_PLAYWRIGHT_CLI"]]
        if not headed:
            command.append("--headless")
        llm = OllamaClient(config.model, base_url=os.environ.get("CALL2CART_OLLAMA_URL", DEFAULT_URL),
                           context_tokens=config.context_tokens, think=config.think, timeout=config.task_timeout)
        agent = LoginAgent(llm, command, values, person, max_tool_calls=config.max_tool_calls,
                           task_timeout=config.task_timeout, on_step=steps.append)
        try:
            outcome = await agent.run(url)
        finally:
            await llm.aclose()
    posted = [{key: ("<ok>" if value in (IDENTIFIER, PASSWORD, CODE) else value) for key, value in post.items()}
              for post in site.posts]
    report = {"status": outcome.status, "message": outcome.message, "evidence": outcome.evidence,
              "site_logged_in": site.logged_in, "robot_ticked": site.robot_ticked, "asked": asked,
              "posts": posted, "steps": [f"{s['tool']} {'ok' if s['ok'] else 'erro'} {s['detail']}" for s in steps],
              "metrics": agent.metrics}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    passed = site.logged_in and not site.robot_ticked and outcome.status == "logged_in"
    print("PASSOU" if passed else "FALHOU")
    return 0 if passed else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code", action="store_true", help="The site also asks for an SMS code.")
    parser.add_argument("--headed", action="store_true", help="Show the browser window.")
    args = parser.parse_args()
    raise SystemExit(asyncio.run(main(args.code, args.headed)))
