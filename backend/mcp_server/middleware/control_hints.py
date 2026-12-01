"""Pistas para controlos sem nome: o que o código da página diz de um ícone.

Generic for any shop. Many sites draw the cart, account or menu as an icon with
no accessible name, so the snapshot shows only `generic [ref=e67]
[cursor=pointer]`. A person sees the icon; the model sees nothing. After each
snapshot this middleware asks the page, with fixed server-side code (never code
from the model), for the words in each unnamed control's id, classes, title,
data attributes and icon file, and writes them next to the same reference:

    - generic [ref=e67] [cursor=pointer] [hint: minicart cart]

Only controls in the page header (banner and navigation landmarks) get hints,
at most MAX_HINTS: that is where the cart, account and menu icons live, and
each hint costs one browser call. The cart guard asks for the words of any
other unnamed control only when the agent clicks it (see page_words).

The model still clicks the reference, so the cart guard keeps seeing what is
clicked. The words come from the page, which is untrusted data like the rest of
the snapshot.
"""

import json
import re

from fastmcp.server.middleware import Middleware


MAX_HINTS = 12
UNNAMED = re.compile(r"^(\s*- (?!link\b)\w+) \[ref=(\w+)\]((?: \[[\w-]+(?:=\w+)?\])*) \[cursor=pointer\](:?)$", re.M)
HEADER = re.compile(r"^(\s*)- (banner|navigation)\b")
# Words from the element and its first icons; no text content, values or URLs beyond the file name.
HINT_SCRIPT = r"""(element) => {
  const words = [];
  const add = value => { if (typeof value === 'string') words.push(...value.split(/[^A-Za-z]+/)); };
  const describe = el => {
    add(el.id); add(el.getAttribute('class')); add(el.getAttribute('title')); add(el.getAttribute('aria-label'));
    for (const attribute of el.attributes) if (attribute.name.startsWith('data-')) add(attribute.name.slice(5));
    const icon = el.getAttribute('href') || el.getAttribute('xlink:href') || el.getAttribute('src') || '';
    add(icon.split(/[/#]/).pop().replace(/\.\w+$/, ''));
  };
  describe(element);
  for (const child of [...element.querySelectorAll('svg, use, img, i')].slice(0, 4)) describe(child);
  return words;
}"""
NOISE = {"col", "d", "flex", "none", "md", "lg", "sm", "xs", "js", "svg", "inline", "wrapper", "icon", "icons", "btn",
         "button", "the", "and", "is", "has", "active", "visible", "hidden", "block", "img", "image", "class"}


def hint_words(words: list) -> str:
    seen = []
    for word in words:
        word = str(word).lower()
        if 2 < len(word) <= 20 and word not in NOISE and word not in seen:
            seen.append(word)
    return " ".join(seen[:8])


def evaluated(result) -> list:
    text = "\n".join(getattr(part, "text", "") or "" for part in getattr(result, "content", None) or [])
    match = re.search(r"### Result\s*\n(.*?)(?:\n###|\Z)", text, re.S)
    try:
        value = json.loads(match.group(1)) if match else []
    except ValueError:
        return []
    return value if isinstance(value, list) else []


async def page_words(browser, ref: str) -> str:
    """The hint words of one element, or "" when the page cannot tell."""
    try:
        result = await browser.call_tool("browser_evaluate", {"function": HINT_SCRIPT, "target": ref}, raise_on_error=False)
    except Exception:
        return ""
    return hint_words(evaluated(result))


def header_refs(text: str) -> list[str]:
    """Unnamed controls inside banner/navigation landmarks, in page order."""
    refs, header_indent = [], None
    for line in text.splitlines():
        indent = len(line) - len(line.lstrip())
        if header_indent is not None and indent <= header_indent and line.strip():
            header_indent = None
        header = HEADER.match(line)
        if header and header_indent is None:
            header_indent = len(header.group(1))
            continue
        unnamed = UNNAMED.match(line)
        if header_indent is not None and unnamed:
            refs.append(unnamed.group(2))
    return refs[:MAX_HINTS]


def with_hints(text: str, hints: dict[str, str]) -> str:
    def line(match):
        hint = hints.get(match.group(2))
        suffix = f" [hint: {hint}]" if hint else ""
        return f"{match.group(1)} [ref={match.group(2)}]{match.group(3)} [cursor=pointer]{suffix}{match.group(4)}"
    return UNNAMED.sub(line, text)


class ControlHints(Middleware):
    def __init__(self, browser):
        self.browser = browser   # The upstream Playwright client; browser_evaluate stays hidden from agents.

    async def hints(self, text: str) -> dict[str, str]:
        found = {}
        for ref in header_refs(text):
            hint = await page_words(self.browser, ref)
            if hint:
                found[ref] = hint
        return found

    async def on_call_tool(self, context, call_next):
        result = await call_next(context)
        if context.message.name != "browser_snapshot":
            return result
        for part in getattr(result, "content", None) or []:
            text = getattr(part, "text", None)
            if isinstance(text, str) and UNNAMED.search(text):
                part.text = with_hints(text, await self.hints(text))
        return result
