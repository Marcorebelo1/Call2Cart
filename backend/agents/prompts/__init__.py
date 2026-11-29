"""Prompts em ficheiros Markdown, para iterar sem mexer no código."""

from functools import cache
from pathlib import Path


@cache
def load(name: str) -> str:
    return (Path(__file__).with_name(f"{name}.md")).read_text(encoding="utf-8").strip() + "\n"
