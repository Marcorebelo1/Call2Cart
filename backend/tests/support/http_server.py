"""Servidor HTTP local temporário para verificar a API sem novas dependências."""

import json
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.client import HTTPConnection
from urllib.parse import urlsplit

import uvicorn
from fastapi import FastAPI


class SingleSendConnection(HTTPConnection):
    """Envia cabeçalhos e corpo juntos.

    Separados, a API pode recusar o pedido e fechar a ligação antes de o corpo chegar,
    e o Windows corta-a sem deixar ler a resposta.
    """

    def request(self, *args, **kwargs):
        parts = []
        self.send = parts.append
        try:
            super().request(*args, **kwargs)
        finally:
            del self.send
        self.send(b"".join(parts))


def request_json(url: str, body: bytes | None, headers: dict[str, str]) -> tuple[int, dict]:
    """POST quando há corpo, GET quando não há."""
    target = urlsplit(url)
    connection = SingleSendConnection(target.netloc, timeout=5)
    try:
        connection.request("GET" if body is None else "POST", target.path, body, headers)
        response = connection.getresponse()
        return response.status, json.load(response)
    finally:
        connection.close()


@contextmanager
def local_server(app: FastAPI) -> Iterator[str]:
    # O sistema escolhe uma porta livre; não ocupa o servidor habitual na porta 8000.
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        config = uvicorn.Config(app, log_config=None, access_log=False, log_level="critical")
        server = uvicorn.Server(config)
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = time.monotonic() + 5
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("O servidor de verificação não arrancou.")
                time.sleep(0.02)
            yield f"http://127.0.0.1:{sock.getsockname()[1]}"
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("O servidor de verificação não encerrou.")
