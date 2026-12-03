"""Os valores de login da pessoa, em memória, e a sua remoção de tudo o que o modelo lê."""

from dataclasses import dataclass
from urllib.parse import quote, quote_plus


PLACEHOLDERS = {"identifier": "[IDENTIFIER]", "password": "[PASSWORD]", "code": "[CODE]"}


@dataclass
class LoginValues:
    identifier: str
    password: str
    code: str | None = None

    def get(self, name: str) -> str | None:
        return getattr(self, name, None) if name in PLACEHOLDERS else None

    def secrets(self) -> tuple[str, ...]:
        return tuple(value for value in (self.identifier, self.password, self.code) if value)

    def hide(self, text: str) -> str:
        """Replace every value, also URL-encoded, by its placeholder. Longest first."""
        variants = []
        for name, placeholder in PLACEHOLDERS.items():
            value = self.get(name)
            if value:
                variants += [(form, placeholder) for form in {value, quote(value, safe=""), quote_plus(value)}]
        for form, placeholder in sorted(variants, key=lambda item: -len(item[0])):
            text = text.replace(form, placeholder)
        return text
