"""Histórico enviado ao modelo: só a página mais recente fica completa, paginada se for grande.

Old page snapshots are the bulk of the tokens and are stale anyway. They are
replaced by a short note; every call, every small result and the model's own
messages stay. A page too large for the model's window is split into parts at
line boundaries: the model gets part 1 and asks for the next ones with
read_page_part, so nothing is cut away. As a last resort a result that still
does not fit is shortened with an explicit note, because Ollama would otherwise
drop the beginning of the conversation (the instructions) without warning.
"""

PAGE_RESULT_CHARS = 2000      # Results this large are page contents.
CHARS_PER_TOKEN = 3.5         # Rough estimate; good enough to stay inside num_ctx.
PART_SHARE = 0.4              # Share of the context window one page part may use.
OMITTED = "[Older page content omitted. Call browser_snapshot or browser_find to look at the current page.]"
PAGE_TOOL = "read_page_part"
PAGE_TOOL_SCHEMA = {"type": "function", "function": {
    "name": PAGE_TOOL,
    "description": "Read another part of the last page result that was too large to show at once.",
    "parameters": {"type": "object", "properties": {"part": {"type": "integer", "minimum": 1}}, "required": ["part"]},
}}


def estimate_tokens(messages: list[dict]) -> int:
    return round(sum(len(message.get("content") or "") + 80 for message in messages) / CHARS_PER_TOKEN)


def split_lines(text: str, size: int) -> list[str]:
    parts, current = [], ""
    for line in text.splitlines(keepends=True):
        # A single line longer than a part is cut where it must be.
        for piece in (line[start:start + size] for start in range(0, len(line), size)):
            if current and len(current) + len(piece) > size:
                parts.append(current)
                current = ""
            current += piece
    return [*parts, current] if current else parts


class Conversation:
    def __init__(self, system: str, request: str, context_tokens: int):
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": request}]
        self.context_tokens = context_tokens
        self.parts: list[str] = []
        self.truncated_results = self.paged_results = 0

    def assistant(self, content: str, tool_calls: list):
        self.messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls})

    def user(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def tool(self, name: str, call_id: str, content: str):
        if len(content) > PAGE_RESULT_CHARS:
            self.omit_old_pages()
            self.parts = split_lines(content, self.part_size())
            if len(self.parts) > 1:
                self.paged_results += 1
                content = self.part_text(1)
            content = self.fit(content)
        self.append(name, call_id, content)

    def page_part(self, call_id: str, arguments: dict):
        """Answer read_page_part from the stored parts of the last large result."""
        part = arguments.get("part")
        if not self.parts or len(self.parts) == 1:
            content = "Error: there is no large page result to continue. Call browser_snapshot to read the page."
        elif not isinstance(part, int) or not 1 <= part <= len(self.parts):
            content = f"Error: part must be a number from 1 to {len(self.parts)}."
        else:
            self.omit_old_pages()
            content = self.fit(self.part_text(part))
        self.append(PAGE_TOOL, call_id, content)

    def part_text(self, part: int) -> str:
        total = len(self.parts)
        follow = (f" Call {PAGE_TOOL} with part={part + 1} to keep reading this page." if part < total
                  else " This is the last part.")
        return f"[Page part {part} of {total}.{follow}]\n{self.parts[part - 1]}"

    def omit_old_pages(self):
        for message in self.messages:
            if message["role"] == "tool" and len(message["content"]) > PAGE_RESULT_CHARS:
                message["content"] = OMITTED

    def append(self, name: str, call_id: str, content: str):
        self.messages.append({"role": "tool", "tool_name": name, "tool_call_id": call_id, "content": content})

    def budget(self) -> int:
        """Characters still free, keeping a quarter of the window for the model's reply and reasoning."""
        return int((self.context_tokens * 0.75 - estimate_tokens(self.messages)) * CHARS_PER_TOKEN)

    def part_size(self) -> int:
        # At most a share of the window, and never more than what is free now (minus the part header).
        share = int(self.context_tokens * PART_SHARE * CHARS_PER_TOKEN)
        return max(1000, min(share, int(self.budget() * 0.9) - 200))

    def fit(self, content: str) -> str:
        budget = self.budget()
        if len(content) <= budget:
            return content
        self.truncated_results += 1
        kept = max(budget, 1000)
        return (content[:kept] + f"\n[Result shortened: {len(content) - kept} more characters did not fit. "
                "Use browser_find to look for specific text on this page.]")
