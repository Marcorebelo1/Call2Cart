"""Patch target for agents.codex.agent.AppServer: a real AppServer running fake_codex.py."""

import sys
from pathlib import Path

from agents.codex.app_server import AppServer


FAKE_CODEX = Path(__file__).with_name("fake_codex.py")


def fake_app_server(scenario: str, created: list):
    def factory(settings, output, callback, command=None):
        client = AppServer(settings, output, callback, command=[sys.executable, str(FAKE_CODEX), scenario])
        created.append(client)
        return client
    return factory
