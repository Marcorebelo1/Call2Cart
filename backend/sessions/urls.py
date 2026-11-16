"""Links públicos usados nas propostas e nos resultados de sessão."""

from urllib.parse import parse_qsl, urlsplit


def public_product_url(value: str | None) -> str | None:
    if not value or len(value) > 1500 or "\\" in value or any(character.isspace() for character in value):
        return None
    try:
        url = urlsplit(value)
        if (url.scheme not in {"https", "http"} or not url.hostname or url.username or url.password
                or any(key.lower() in {"token", "password", "access_token", "refresh_token", "id_token", "code", "session", "sessionid", "session_id", "cookie", "authorization"}
                       for key, _ in parse_qsl(url.query))):
            return None
        url.port  # Reject malformed ports without doing DNS/network access.
    except ValueError:
        return None
    return value

