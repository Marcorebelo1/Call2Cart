"""Cronologia privada de ações observadas; nunca recebe dumps de protocolo."""

import json
import logging
import math
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


WARNING = "Não foi possível escrever o log Call2Cart; a execução continua sem esse registo."
URL_PATTERN = re.compile(r"https?://[^\s<>\"']+", re.I)
SECRET_FIELD = r"(?:[A-Za-z][A-Za-z0-9_]*_)?(?:password|passwd|pwd|senha|palavra[-_ ]passe|api[-_ ]?key|x-api-key|access[-_ ]?token|refresh[-_ ]?token|id[-_ ]?token|token|secret|client[-_ ]secret)"


class Redactor:
    def __init__(self, secrets=()):
        self.secrets = tuple(value for value in (*secrets, *(os.environ.get(key, "") for key in
            ("CALL2CART_API_TOKEN", "CALL2CART_APPROVAL_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY"))) if value)

    def text(self, value: str) -> str:
        for secret in self.secrets:
            pattern = re.escape(secret)
            if len(secret) < 6:
                pattern = r"(?<!\w)" + pattern + r"(?!\w)"
            value = re.sub(pattern, "[REDACTED]", value)
        value = re.sub(r"(?im)\b(?:authorization|proxy-authorization|set-cookie|cookies?)\s*[:=][^\r\n]+",
                       lambda m: m[0].split(":" if ":" in m[0] else "=", 1)[0] + ": [REDACTED]", value)
        value = re.sub(r"(?i)\bBearer\s+[\w.~+/=-]+", "Bearer [REDACTED]", value)
        value = re.sub(r"(?i)(\b" + SECRET_FIELD + r"[\"']?\s*(?:[:=]|\bé\b|\bis\b)\s*)"
                       r"(?:\"[^\"]*\"|'[^']*'|[^\s,;}&]+)", r"\1[REDACTED]", value)
        value = re.sub(r"\b(?:sk-(?:proj-)?[\w-]{12,}|gh[pousr]_[\w]{20,}|xox[baprs]-[\w-]+|AIza[\w-]{20,})",
                       "[REDACTED]", value)
        value = re.sub(r"[\w.%+-]+@[\w.-]+\.[A-Za-z]{2,}", "[REDACTED]", value)
        value = re.sub(r"\b(?:\d[ -]?){13,19}\b", "[REDACTED]", value)
        return URL_PATTERN.sub(lambda match: self.url(match[0]), value)

    def url(self, value: str) -> str:
        try:
            url = urlsplit(value)
            if url.scheme not in {"http", "https"} or not url.hostname or "\\" in value:
                return "[REDACTED]"
            host = f"[{url.hostname}]" if ":" in url.hostname else url.hostname
            origin = host + (f":{url.port}" if url.port else "")
            if re.search(r"(?:login|signin|sign-in|oauth|auth|callback|password|checkout|account)", url.path, re.I):
                return urlunsplit((url.scheme, origin, "/[REDACTED]", "", ""))
            query = []
            for key, val in parse_qsl(url.query):
                if key.lower() in {"q", "query", "search", "page", "sort"}:
                    # Nested URLs/identifiers in query values are not useful public destinations.
                    if not re.search(r"https?://|@", val) and len(val) <= 200:
                        query.append((key, self.text(val)))
            return urlunsplit((url.scheme, origin, url.path, urlencode(query), ""))
        except ValueError:
            return "[REDACTED]"


def safe_id(value) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[\w./-]{1,128}", value) else "indisponível"


def error_signal(error) -> str:
    message = error.get("message", "") if isinstance(error, dict) else ""
    if isinstance(message, str):
        for pattern, label in ((r"timeout|timed out", "timeout"), (r"not found|not visible", "elemento indisponível"),
                               (r"network|connection", "ligação"), (r"already in use", "browser ocupado")):
            if re.search(pattern, message, re.I):
                return label
    return "detalhe bruto omitido"


def tool_arguments(tool: str, arguments, redact: Redactor) -> dict:
    if not isinstance(arguments, dict):
        return {}
    result = {}
    # These are the generic fields supplied by Playwright, not DOM classifications.
    for field, label in {"element": "Elemento", "target": "Referência"}.items():
        if tool in {"browser_click", "browser_type", "browser_select_option", "browser_hover"}:
            if isinstance(arguments.get(field), str):
                if field == "target":
                    result[label] = arguments[field] if re.fullmatch(r"e\d+|\[ref=e\d+\]", arguments[field]) else "[OMITIDO: seletor]"
                else:
                    result[label] = redact.text(arguments[field][:240])
    if tool == "browser_navigate" and isinstance(arguments.get("url"), str):
        result["URL"] = redact.url(arguments["url"])
    if tool == "browser_type":
        element = arguments.get("element", "")
        search = isinstance(element, str) and re.search(r"\b(?:pesquis\w*|search\w*|procur\w*|buscar)\b", element, re.I)
        sensitive = re.search(r"password|senha|login|email|morada|address|cartão|card|account|checkout", str(element), re.I)
        text = arguments.get("text")
        result["Texto"] = redact.text(text[:2000]) if search and not sensitive and isinstance(text, str) else "[OMITIDO: campo não identificado como pesquisa]"
    if tool == "browser_find":
        for field in ("text", "regex"):
            if isinstance(arguments.get(field), str):
                result["Pesquisa"] = redact.text(arguments[field][:240])
    if tool == "browser_select_option":
        element = str(arguments.get("element", ""))
        # An unknown dropdown may contain a saved address/account/payment option.
        if re.search(r"sort|orden|quantidade|quantity|tamanho|size|cor\b|color", element, re.I):
            values = arguments.get("values")
            if isinstance(values, list) and all(isinstance(value, str) for value in values):
                result["Opções"] = ", ".join(redact.text(value[:120]) for value in values[:8])
    return result


def proposal_details(proposal: dict, redact: Redactor, *, labels=True) -> dict:
    fields = {"shop": "Loja", "operation": "Operação", "product_name": "Produto", "quantity": "Quantidade",
              "total_price": "Preço total", "unit_price": "Preço unitário", "currency": "Moeda"}
    return {(label if labels else key): redact.text(proposal[key])[:240] if isinstance(proposal[key], str) else proposal[key]
            for key, label in fields.items()
            if proposal.get(key) is not None and isinstance(proposal[key], (str, int, float))}


class SessionLog:
    def __init__(self, root: Path, session_id: str, request: str, started_at: datetime, *, secrets=()):
        self.redact = Redactor(secrets)
        local = started_at.astimezone()
        self.session_id, self.started_at = session_id, local.isoformat(timespec="seconds")
        self.directory = root / local.strftime("%Y-%m-%d") / f"{local:%H-%M-%S}_{session_id[:8]}"
        self.ready = self.enabled = False
        self.warned = False
        try:
            try:
                self.directory.mkdir(parents=True, exist_ok=False)
            except FileExistsError:
                self.directory = self.directory.with_name(f"{local:%H-%M-%S}_{session_id}")
                self.directory.mkdir(parents=True, exist_ok=False)
            self.ready = self.enabled = True
        except OSError:
            self.warning()
        self.record("INFO", "Sessão iniciada", Sessão=session_id)
        self.record("INPUT", request)

    def warning(self):
        if not self.warned:
            logging.getLogger("call2cart.logs").warning(WARNING)
            self.warned = True

    def record(self, kind: str, message: str, **details):
        if not self.enabled:
            return
        # Escape line/control characters so user/page text cannot forge log events.
        def line(value):
            return json.dumps(self.redact.text(str(value)), ensure_ascii=False)[1:-1]
        stamp = datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")
        entry = f"[{stamp}] [{kind}] {line(message)}\n"
        entry += "".join(f"    {key}: {line(value)}\n" for key, value in details.items() if value is not None)
        try:
            with (self.directory / "session.log").open("a", encoding="utf-8") as stream:
                stream.write(entry)
                stream.flush()
        except (OSError, UnicodeError):
            self.enabled = False
            self.warning()

    def diagnostic(self, metrics: dict):
        try:
            self._diagnostic(metrics)
        except (OSError, UnicodeError, ValueError, TypeError, AttributeError, KeyError):
            self.warning()

    def _diagnostic(self, metrics: dict):
        # Keep existing technical metrics, never arbitrary callback/browser data.
        data = {"session_id": self.session_id, "started_at": self.started_at}
        text_keys = {"status", "error_code", "model", "browser_mode", "approvals_reviewer", "turn_error_kind"}
        for key, value in metrics.items():
            if isinstance(value, bool) or (isinstance(value, (int, float)) and math.isfinite(value)):
                data[key] = value
            elif key in text_keys and (value is None or isinstance(value, str)):
                data[key] = self.redact.text(value)[:240] if value else value
        data["tokens"] = {key: value for key, value in metrics.get("tokens", {}).items()
                          if key in {"inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens", "totalTokens"}
                          and isinstance(value, int) and value >= 0}
        data["tools"] = [{key: (self.redact.text(safe_id(value)) if isinstance(value, str) else value)
                           for key, value in row.items() if key in {"id", "tool", "status", "started_ms", "finished_ms", "duration_ms"}
                           and (value is None or isinstance(value, (str, int, float)))} for row in metrics.get("tools", [])]
        data["approvals"] = [{"id": safe_id(row["id"]), "status": safe_id(row["status"]),
                              **{key: self.redact.text(row[key]) for key in ("created_at", "expires_at") if isinstance(row.get(key), str)},
                              "proposal": proposal_details(row["proposal"], self.redact, labels=False)}
                             for row in metrics.get("approvals", [])]
        for key in ("mcp_tools", "turn_error_signals"):
            data[key] = [safe_id(value) for value in metrics.get(key, [])]
        sandbox = metrics.get("sandbox", {})
        data["sandbox"] = {"type": safe_id(sandbox.get("type"))} if isinstance(sandbox, dict) else {}
        if isinstance(sandbox, dict) and isinstance(sandbox.get("networkAccess"), bool):
            data["sandbox"]["networkAccess"] = sandbox["networkAccess"]
        try:
            (self.directory / "diagnostic.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        except (OSError, UnicodeError):
            self.warning()
