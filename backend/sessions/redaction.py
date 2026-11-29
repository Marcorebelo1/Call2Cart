"""Remove segredos e dados pessoais óbvios de texto e URLs antes de os registar."""

import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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


def error_signal(message) -> str:
    """Short category of a tool error; native messages can carry page or account data."""
    if isinstance(message, str):
        for pattern, label in ((r"timeout|timed out", "timeout"), (r"not found|not visible", "elemento indisponível"),
                               (r"network|connection", "ligação"), (r"already in use", "browser ocupado"),
                               (r"bloquead", "bloqueado")):
            if re.search(pattern, message, re.I):
                return label
    return "erro"
