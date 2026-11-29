"""Histórico enviado ao modelo: só a página mais recente fica completa.

Old page snapshots are the bulk of the tokens and are stale anyway. They are
replaced by a short note; every call, every small result and the model's own
messages stay. If one result alone would not fit the model's context, it is
shortened with an explicit note, because Ollama would otherwise drop the
beginning of the conversation (the instructions) without warning.
"""

PAGE_RESULT_CHARS = 2000      # Results this large are page contents.
CHARS_PER_TOKEN = 3.5         # Rough estimate; good enough to stay inside num_ctx.
OMITTED = "[Older page content omitted. Call browser_snapshot or browser_find to look at the current page.]"


def estimate_tokens(messages: list[dict]) -> int:
    return round(sum(len(message.get("content") or "") + 80 for message in messages) / CHARS_PER_TOKEN)


class Conversation:
    def __init__(self, system: str, request: str, context_tokens: int):
        self.messages = [{"role": "system", "content": system}, {"role": "user", "content": request}]
        self.context_tokens = context_tokens
        self.truncated_results = 0

    def assistant(self, content: str, tool_calls: list):
        self.messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls})

    def user(self, content: str):
        self.messages.append({"role": "user", "content": content})

    def tool(self, name: str, call_id: str, content: str):
        if len(content) > PAGE_RESULT_CHARS:
            for message in self.messages:
                if message["role"] == "tool" and len(message["content"]) > PAGE_RESULT_CHARS:
                    message["content"] = OMITTED
            content = self.fit(content)
        self.messages.append({"role": "tool", "tool_name": name, "tool_call_id": call_id, "content": content})

    def fit(self, content: str) -> str:
        # Keep a quarter of the window for the model's reply and reasoning.
        budget = int((self.context_tokens * 0.75 - estimate_tokens(self.messages)) * CHARS_PER_TOKEN)
        if len(content) <= budget:
            return content
        self.truncated_results += 1
        kept = max(budget, 1000)
        return (content[:kept] + f"\n[Result shortened: {len(content) - kept} more characters did not fit. "
                "Use browser_find to look for specific text on this page.]")
